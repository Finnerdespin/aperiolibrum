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

def set_current_library(library):
    """Stelt de huidige bibliotheek in voor RLS policies."""
    _current_library.set(library)

def clear_current_library():
    """Wist de huidige bibliotheek setting."""
    _current_library.set(None)

def _set_rls_context(cur):
<<<<<<< HEAD
    """Voert SET ROLE + SET LOCAL app.current_library uit voor RLS.

    Er wordt ALTIJD naar de beperkte `app_role` geschakeld, ook zonder
    bibliotheek-context. Zonder deze stap draaien queries als de superuser/
    table-owner (BYPASSRLS), waardoor de row-level policies niet meetellen:
    een aanvraag zonder (juiste) bibliotheek zou dan alle rijen van alle
    bibliotheken kunnen lezen. Met `app.current_library = ''` zijn de policies
    fail-closed (0 rijen) totdat `set_current_library()` de juiste naam zet.
    """
=======
    """Voert SET ROLE + SET LOCAL app.current_library uit voor RLS."""
>>>>>>> origin/main
    conn = cur.connection
    if getattr(conn, "prepare_threshold", None) is not None:
        # Server-side prepared statements (psycopg3) kunnen bij pool-hergebruik
        # met SET ROLE leiden tot DuplicatePreparedStatement; hou ze uit.
        conn.prepare_threshold = None
<<<<<<< HEAD
    lib = _current_library.get() or ""
    cur.execute("SET ROLE app_role")
    cur.execute(sql.SQL("SET LOCAL app.current_library = {}").format(sql.Literal(lib)))
=======
    lib = _current_library.get()
    if lib:
        cur.execute("SET ROLE app_role")
        cur.execute(sql.SQL("SET LOCAL app.current_library = {}").format(sql.Literal(lib)))
>>>>>>> origin/main

_pool = None
_pool_lock = threading.Lock()

def get_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = ConnectionPool(
                    conninfo=str(DATABASE_URL),
                    min_size=2,
                    max_size=10,
                    timeout=10.0,
                    # Verbindingen recyclen vóór de Supabase-pooler/loadbalancer ze
                    # zelf sluit, zodat een doodgetrokken verbinding niet bij de
                    # volgende query klapt ("SSL error: decryption failed").
                    max_lifetime=1800.0,
                    max_idle=300.0,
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
    """Geeft het laagste vrije volgnummer voor een code met het gegeven voorvoegsel."""
    rows = sql_command(
        sql.SQL("""SELECT SUBSTRING(code FROM '[0-9]+$')
                   FROM {0}
                   WHERE code ILIKE %s
                     AND SUBSTRING(code FROM '[0-9]+$') ~ '[0-9]+$'""").format(table_ident),
        (prefix + "%",),
    )
    used = {int(r[0]) for r in rows if r[0]}
    n = 1
    while n in used:
        n += 1
    return n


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
