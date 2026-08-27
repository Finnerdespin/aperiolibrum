import os
import re
import time
import logging
import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool, PoolTimeout

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL")
if DATABASE_URL is None:
    raise ValueError("DATABASE_URL omgevingsvariabele is niet ingesteld!")

POOL_WAIT_TIMEOUT = 10.0

# Connection pool initialisatie
pool = ConnectionPool(
    DATABASE_URL,
    min_size=2,              # Minimaal 2 actieve verbindingen paraat
    max_size=20,             # Maximaal 20 verbindingen voor pieken
    timeout=POOL_WAIT_TIMEOUT, # Consistent 10 seconden wachttijd
    max_idle=300,            # Ongebruikte verbindingen na 5 minuten sluiten
    max_lifetime=180,        # Elke 3 minuten verversen tegen netwerk-drops
    check=ConnectionPool.check_connection,
    reset=lambda conn: conn.rollback(),
    kwargs={
        "connect_timeout": 3,
        "keepalives": 1,
        "keepalives_idle": 10,
        "keepalives_interval": 5,
        "keepalives_count": 3,
        "autocommit": True,
    },
)


def _with_retry(operation):
    """Voert een operatie uit en returnt netwerkfouten zónder de pool uit te putten."""
    max_retries = 3
    for attempt in range(max_retries):
        stats = pool.get_stats()
        print(f"Pool status: {stats}")
        try:
            return operation()
        except (psycopg.OperationalError, psycopg.InterfaceError) as e:
            logger.warning(f"Database netwerkfout (poging {attempt + 1}/{max_retries}): {e}")
            if attempt == max_retries - 1:
                raise e
            time.sleep(0.5 * (attempt + 1))
        except Exception as e:
            raise e


def sql_command(query, params=None):
    """Voert een single-shot SQL-commando uit en geeft de verbinding gegarandeerd direct vrij."""
    if hasattr(pool, "get_stats"):
        stats = pool.get_stats()
        logger.info(f"[POOL DEBUG] In gebruik: {stats.get('connections_in_use')} / Max: 20")

    def run():
        with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute(query, params)
                if cur.description is not None:
                    return cur.fetchall()
                return []

    return _with_retry(run)


def sql_execute(sql_query, params=()):
    """Voert een SQL query uit die de database wijzigt (INSERT/UPDATE/DELETE)."""
    if hasattr(pool, "get_stats"):
        stats = pool.get_stats()
        logger.info(f"[POOL DEBUG] In gebruik: {stats.get('connections_in_use')} / Max: 20")

    def run():
        with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
            with conn.cursor() as cur:
                cur.execute(sql_query, params)
                conn.commit()

    return _with_retry(run)


def sql_transaction(queries):
    """Voert meerdere SQL queries uit in één transactie met automatische rollback bij fouten."""
    if hasattr(pool, "get_stats"):
        stats = pool.get_stats()
        logger.info(f"[POOL DEBUG] In gebruik: {stats.get('connections_in_use')} / Max: 20")

    def run():
        results = []
        with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    for query, params in queries:
                        cur.execute(query, params)
                        if cur.description is not None:
                            results.append(cur.fetchall())
                        else:
                            results.append([])
        return results

    return _with_retry(run)


def sql_transaction_bulk(steps):
    """Voert meerdere stappen in één transactie uit met executemany ondersteuning."""
    if hasattr(pool, "get_stats"):
        stats = pool.get_stats()
        logger.info(f"[POOL DEBUG] In gebruik: {stats.get('connections_in_use')} / Max: 20")

    def run():
        with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    for query, rows in steps:
                        if isinstance(rows, list):
                            if rows:
                                cur.executemany(query, rows)
                        else:
                            cur.execute(query, rows)

    return _with_retry(run)


# ==========================================
# HELPER FUNCTIES
# ==========================================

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
    prefixes = list(dict.fromkeys(p for p in prefixes if p))
    counters = {p: 0 for p in prefixes}
    if not prefixes:
        return counters

    for p in prefixes:
        rows = sql_command(
            sql.SQL("SELECT COALESCE(MAX(SUBSTRING(code FROM '[0-9]+$')::int), 0) FROM {0} WHERE code ILIKE %s").format(
                table_ident
            ),
            (p + "%",),
        )
        if rows and rows[0][0]:
            counters[p] = rows[0][0]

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
        logger.exception("Database error bij ophalen genre_code_prefix")
        rows = []
    if rows and rows[0][0]:
        return rows[0][0]
    return normalize_code(genre_name)