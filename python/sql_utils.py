import os
import re
import time
import logging
import contextvars
from typing import Optional
import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool
import threading

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL")
if DATABASE_URL is None:
    raise ValueError("DATABASE_URL omgevingsvariabele is niet ingesteld!")

# ==========================================
# RLS: Huidige bibliotheek via contextvars
# ==========================================
_current_library: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "_current_library", default=None
)

# Volgnummers die binnen één request al zijn uitgegeven, per tabel en prefix.
# Daardoor geven opeenvolgende counter-rondes in dezelfde import geen dubbele codes.
_code_reservations: contextvars.ContextVar[Optional[dict]] = contextvars.ContextVar(
    "_code_reservations", default=None
)

def set_current_library(library):
    """Stelt de huidige bibliotheek in voor RLS policies."""
    _current_library.set(library)

def clear_current_library():
    """Wist de huidige bibliotheek setting."""
    _current_library.set(None)

def clear_code_reservations():
    """Wist de volgnummer-reserveringen aan het einde van een request."""
    _code_reservations.set(None)

def _reservations_for(table_ident):
    """Geeft de gedeelde reserveringen voor deze tabel binnen deze request."""
    alles = _code_reservations.get()
    if alles is None:
        alles = {}
        _code_reservations.set(alles)
    # repr() is een stabiele sleutel voor Identifier/Composed, zonder connectie.
    return alles.setdefault(repr(table_ident), {})

def _set_rls_context(cur):
    """Voert SET ROLE + SET LOCAL app.current_library uit voor RLS."""
    conn = cur.connection
    if getattr(conn, "prepare_threshold", None) is not None:
        # Server-side prepared statements (psycopg3) kunnen bij pool-hergebruik
        # met SET ROLE leiden tot DuplicatePreparedStatement; hou ze uit.
        conn.prepare_threshold = None
    lib = _current_library.get() or ""
    cur.execute("SET ROLE app_role")
    cur.execute(sql.SQL("SET LOCAL app.current_library = {}").format(sql.Literal(lib)))

def _configure_connection(conn):
    """Zet de sessie terug naar de rol van de connection-eigenaar.

    De Supabase transaction-pooler (poort 6543) start de sessie als
    `app_role` met `default_transaction_read_only = on`. Elke BEGIN is dan
    read-only en elke schrijfactie faalt met "cannot execute ... in a
    read-only transaction" (zo ook het inloggen: de sessie-token wordt in
    `library_sessions` weggeschreven).

    Een `RESET ROLE` buiten de transactie zet de sessie-instelling terug
    naar de rol van de eigenaar (`default_transaction_read_only = off`).
    Per query doet `_set_rls_context()` daarna weer `SET ROLE app_role`,
    dus RLS en de tenant-context blijven ongewijzigd werken.

    De controle is luidruchtig: als de verbinding als `app_role` blijft
    hangen of read-only blijft, is het schrijven kapot en moet dat meteen
    duidelijk zijn in plaats van stiekem 500'en.
    """
    with conn.cursor() as cur:
        cur.execute("RESET ROLE")
        cur.execute("SELECT current_user, current_setting('default_transaction_read_only')")
        row = cur.fetchone()
    conn.rollback()
    role = row[0] if row else None
    read_only = row[1] if row else None
    if role == "app_role" or read_only == "on":
        raise RuntimeError(
            "DB-verbinding blijft read-only of draait als 'app_role' na RESET ROLE; "
            f"rol={role!r} default_transaction_read_only={read_only!r}. "
            "Controleer de DATABASE_URL (pooler-poort) en de rol-instellingen."
        )
    logger.debug("DB-verbinding gemaakt als rol '%s' (read_only=%s)", role, read_only)


_pool = None
_pool_lock = threading.Lock()

def get_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = ConnectionPool(
                    conninfo=str(DATABASE_URL),
                    min_size=4,
                    max_size=25,
                    timeout=30.0,
                    # Verbindingen recyclen vóór de Supabase-pooler/loadbalancer ze
                    # zelf sluit, zodat een doodgetrokken verbinding niet bij de
                    # volgende query klapt ("SSL error: decryption failed").
                    max_lifetime=1800.0,
                    max_idle=300.0,
                    # Sessie terugzetten naar de eigenaar, zodat transacties niet
                    # read-only zijn (zie _configure_connection).
                    configure=_configure_connection,
                    kwargs={"prepare_threshold": None},
                )
    return _pool


def _with_retry(operation):
    """Voert een operatie uit en returnt netwerkfouten zónder de pool uit te putten."""
    max_retries = 3
    for attempt in range(max_retries):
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
    def run():
        with get_pool().connection(timeout=10) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    _set_rls_context(cur)
                    cur.execute(query, params or ())
                    if cur.description:
                        return cur.fetchall()
                    return []

    return _with_retry(run)


def sql_execute(sql_query, params=()):
    """Voert een SQL query uit die de database wijzigt (INSERT/UPDATE/DELETE)."""
    def run():
        with get_pool().connection(timeout=10) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    _set_rls_context(cur)
                    cur.execute(sql_query, params)
                    return cur.rowcount

    return _with_retry(run)


def sql_transaction(queries):
    """Voert meerdere SQL queries uit in één transactie met automatische rollback bij fouten."""
    def run():
        results = []
        with get_pool().connection(timeout=10) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    _set_rls_context(cur)
                    for query, params in queries:
                        cur.execute(query, params)
                        if cur.description is not None:
                            results.append(cur.fetchall())
                        else:
                            results.append([])
        return results

    return _with_retry(run)


def sql_transaction_fn(fn):
    """Voert fn(cursor) uit binnen één transactie en geeft de return-waarde van fn terug.

    fn mag zelf extra cursor-aanroepen doen en de RLS-context tussentijds
    aanpassen met `refresh_rls_context(cur, library)`. Bij een exception rolt
    de hele transactie terug; nuttig wanneer het gevolg van statement 1 (bv. het
    RETURNING van een DELETE) de parameters van statement 2 bepaalt.
    """
    def run():
        with get_pool().connection(timeout=10) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    _set_rls_context(cur)
                    return fn(cur)

    return _with_retry(run)


def sql_transaction_bulk(steps):
    """Voert meerdere stappen in één transactie uit met executemany ondersteuning."""
    def run():
        with get_pool().connection(timeout=10) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    _set_rls_context(cur)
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


def refresh_rls_context(cur, library):
    """Herstelt de RLS-context binnen een lopende transactie.

    Nodig als de bibliotheek pas binnen de transactie bekend wordt (bv. uit een
    DELETE ... RETURNING); `sql_transaction_fn` heeft de context al gezet met
    de waarden die toen in de contextvar stonden.
    """
    set_current_library(library)
    _set_rls_context(cur)


def first_alpha(s):
    """Geeft de eerste letter van een string terug, of 'X' als die er niet is."""
    for ch in (s or ""):
        if ch.isalpha():
            return ch.upper()
    return "X"


def initials_code(first_name, last_name):
    """Geeft een initiaalcode zoals 'FR' voor 'Finn Rijnhout'."""
    return first_alpha(first_name) + first_alpha(last_name)


def _lowest_free(used):
    """Geeft het laagste positieve getal dat niet bezet is."""
    n = 1
    while n in used:
        n += 1
    return n


class _CodeCounters(dict):
    """dict prefix→laatst uitgegeven nummer, met gedeelde bezette nummers."""

    def __init__(self, initial, reserved):
        super().__init__(initial)
        self.reserved = reserved


def next_code(table_ident, prefix):
    """Geeft het laagste vrije volgnummer voor een code met het gegeven voorvoegsel.

    Laagste-vrije in plaats van MAX+1, zodat een nummer dat vrijkomt (bijv.
    FVR4 na verwijdering) weer gebruikt kan worden.
    """
    rows = sql_command(
        sql.SQL("""SELECT SUBSTRING(code FROM '[0-9]+$')
                   FROM {0}
                   WHERE code ILIKE %s
                     AND SUBSTRING(code FROM '[0-9]+$') ~ '[0-9]+$'""").format(table_ident),
        (prefix + "%",),
    )
    used = {int(r[0]) for r in rows if r[0]}
    return _lowest_free(used)


def next_code_counters(table_ident, prefixes):
    """Seed de tellers met het laagste vrije nummer per prefix (zie next_code).

    De return-vorm blijft een dict prefix→nummer: de waarde is het laatst bezette
    nummer, zodat bump_code_counter() het volgende vrije nummer oplevert. Bezette
    én in deze request al gereserveerde nummers worden meegenomen, zodat twee
    counter-rondes binnen dezelfde import elkaar niet overlappen.
    """
    prefixes = list(dict.fromkeys(p for p in prefixes if p))
    reserved = _reservations_for(table_ident)
    counters = _CodeCounters({p: 0 for p in prefixes}, reserved)
    if not prefixes:
        return counters

    for p in prefixes:
        rows = sql_command(
            sql.SQL("""SELECT SUBSTRING(code FROM '[0-9]+$')
                       FROM {0}
                       WHERE code ILIKE %s
                         AND SUBSTRING(code FROM '[0-9]+$') ~ '[0-9]+$'""").format(table_ident),
            (p + "%",),
        )
        used = {int(r[0]) for r in rows if r[0]}
        taken = reserved.setdefault(p, set())
        taken.update(used)
        counters[p] = _lowest_free(taken) - 1

    return counters


def bump_code_counter(counters, prefix):
    """Geeft de volgende vrije code en houdt reserveringen binnen de request bij."""
    reserved = getattr(counters, "reserved", None)
    if reserved is None:
        # Gewone dict (oud gebruik): behoud het oude optelgedrag.
        counters[prefix] = counters.get(prefix, 0) + 1
        return f"{prefix}{counters[prefix]}"
    taken = reserved.setdefault(prefix, set())
    n = counters.get(prefix, 0) + 1
    while n in taken:
        n += 1
    counters[prefix] = n
    taken.add(n)
    return f"{prefix}{n}"


def normalize_code(value):
    """Geeft een genormaliseerde code terug (hoofdletters, alleen alfanumeriek)."""
    code = re.sub(r"[^A-Za-z0-9]", "", (value or "")).upper()
    return code or None


def genre_code_part(genre_name):
    """Haalt het codegedeelte uit een genrenaam. 'NFG (Non Fictie Geschiedenis)' -> 'NFG', anders None."""
    match = re.match(r"^([A-Za-z0-9]+)\s*\(", (genre_name or "").strip())
    return match.group(1) if match else None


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
    token = genre_code_part(genre_name)
    return normalize_code(token if token else genre_name)
