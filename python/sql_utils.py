from psycopg import sql
from psycopg_pool import ConnectionPool, PoolTimeout
import os
import re
import time
import psycopg

import logging
logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL")
if DATABASE_URL is None: exit()

POOL_WAIT_TIMEOUT = 10
DB_MAX_ATTEMPTS = 3

# Warme pool: bij transaction pooling (Supavisor, poort 6543) kosten inactieve
# verbindingen serverzijde niets, en per query een nieuwe TCP/TLS-handshake
# (NullConnectionPool) zou elke pagina merkbaar trager maken.
pool = ConnectionPool(
    DATABASE_URL,
    min_size=2,
    max_size=10,
    timeout=POOL_WAIT_TIMEOUT,
    max_idle=60,
    max_lifetime=600,
    reconnect_timeout=60,
    check=ConnectionPool.check_connection,
    kwargs={
        "keepalives": 1,
        "keepalives_idle": 30,
        "keepalives_interval": 10,
        "keepalives_count": 3,
        "connect_timeout": 5,
        "prepare_threshold": None,
    },
)

_CODE_SUFFIX_RE = re.compile(r"(\d+)$")


def _with_retry(operation):
    """Voert een database-operatie uit en herprobeert tijdelijke verbindingsfouten."""
    pool_timeouts = 0
    for attempt in range(1, DB_MAX_ATTEMPTS + 1):
        try:
            return operation()
        except PoolTimeout:
            # Faalt al vóór er iets uitgevoerd is, dus opnieuw is veilig;
            # maar hooguit één keer (anders hangt een request 3× de timeout).
            if pool_timeouts:
                raise
            pool_timeouts = 1
            logger.warning(
                "Pooltime-out (poging %d/%d), opnieuw proberen",
                attempt,
                DB_MAX_ATTEMPTS,
            )
        except psycopg.OperationalError:
            if attempt == DB_MAX_ATTEMPTS:
                raise
            logger.warning(
                "Verbindingsfout (poging %d/%d), opnieuw proberen",
                attempt,
                DB_MAX_ATTEMPTS,
                exc_info=True,
            )
            time.sleep(0.5 * attempt)


def sql_command(sql_query, params=()):
    """Voert een SQL query veilig uit met parameters."""
    def run():
        with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
            with conn.cursor() as cur:
                cur.execute(sql_query, params)
                return cur.fetchall()
    return _with_retry(run)


def sql_execute(sql_query, params=()):
    """Voert een SQL query uit die de database wijzigt (INSERT/UPDATE/DELETE)."""
    def run():
        with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
            with conn.cursor() as cur:
                cur.execute(sql_query, params)
                conn.commit()
    _with_retry(run)


def sql_transaction(queries):
    """Voert meerdere SQL queries uit in één transactie.

    Geeft een lijst terug met per query de opgehaalde rijen (leeg als de query
    geen resultaten produceert).
    """
    def run():
        results = []
        with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
            with conn.cursor() as cur:
                for query, params in queries:
                    cur.execute(query, params)
                    results.append(cur.fetchall() if cur.description else [])
            conn.commit()
        return results
    return _with_retry(run)


def sql_transaction_bulk(steps):
    """Voert meerdere stappen in één transactie uit.

    Elke stap is (query, params). Is params een lijst van parameter-tuples,
    dan wordt de stap als bulk via executemany verwerkt.
    """
    def run():
        with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
            with conn.cursor() as cur:
                for query, rows in steps:
                    if isinstance(rows, list):
                        if rows:
                            cur.executemany(query, rows)
                    else:
                        cur.execute(query, rows)
            conn.commit()
    _with_retry(run)


def find_table(table_type, library):
    return sql.Identifier(table_type, library)


def first_alpha(s):
    """Geeft de eerste letter van een string terug, of 'X' als die er niet is."""
    for ch in (s or ""):
        if ch.isalpha():
            return ch.upper()
    return "X"


def initials_code(first_name, last_name):
    """Geeft een initiaalcode zoals 'FR' voor 'Finn Rijnhout'."""
    return first_alpha(first_name) + first_alpha(last_name)


def next_code(table_ident, prefix):
    """Geeft het volgende volgnummer voor een code met het gegeven voorvoegsel."""
    rows = sql_command(
        sql.SQL("SELECT COALESCE(MAX(SUBSTRING(code FROM '[0-9]+$')::int), 0) FROM {0} WHERE code ILIKE %s").format(
            table_ident
        ),
        (prefix + "%",),
    )
    return (rows[0][0] if rows and rows[0][0] else 0) + 1


def next_code_counters(table_ident, prefixes):
    """Geeft per voorvoegsel het eerstvolgende volgnummer terug (één query i.p.v. per code)."""
    prefixes = list(dict.fromkeys(p for p in prefixes if p))
    counters = {p: 0 for p in prefixes}
    if not prefixes:
        return counters
    rows = sql_command(
        sql.SQL("SELECT code FROM {0} WHERE code IS NOT NULL").format(table_ident)
    )
    upper = {p: p.upper() for p in prefixes}
    for (code,) in rows:
        if not code:
            continue
        m = _CODE_SUFFIX_RE.search(code)
        if not m:
            continue
        num = int(m.group(1))
        head = code[:m.start()].upper()
        for p, pu in upper.items():
            if head.startswith(pu) and num > counters[p]:
                counters[p] = num
    return counters


def bump_code_counter(counters, prefix):
    """Verhoogt de teller voor het voorvoegsel en geeft de nieuwe code terug."""
    counters[prefix] = counters.get(prefix, 0) + 1
    return f"{prefix}{counters[prefix]}"


def normalize_code(value):
    """Geeft een genormaliseerde code terug (hoofdletters, alleen alfanumeriek)."""
    code = re.sub(r"[^A-Za-z0-9]", "", (value or "")).upper()
    return code or None


def genre_code_prefix(library, genre_name):
    """Geeft het codevoorvoegsel voor een genre: de eigen code, of afgeleid van de naam."""
    if not genre_name:
        return None
    try:
        rows = sql_command(
            sql.SQL("SELECT code FROM {0} WHERE name = %s").format(find_table("genres", library)),
            (genre_name,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []
    if rows and rows[0][0]:
        return rows[0][0]
    return normalize_code(genre_name)
