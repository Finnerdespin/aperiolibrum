"""Datatoegang voor het administrator-portaal.

Het portaal draait bewust met de **owner**-rol (niet de beperkte `app_role`
van de hoofdbapp): dit is de vertrouwde super_owner-console die alle
bibliotheken en globale configuratietabellen beheert en die DDL (nieuwe
bibliotheek) moet kunnen uitvoeren.

`RESET ROLE` hoort een sessie terug te zetten naar de rol waarmee de
`DATABASE_URL`-gebruiker verbindt. In Supabase is dat de eigenaar (`postgres`);
de aanname in dit bestand is dus dat er géén `ALTER ROLE <user> SET role =
app_role` bestaat (die zou `RESET ROLE` juist op `app_role` laten landen en het
portaal stil laten falen). Die aanname is niet stilzwijgend: `_configure_connection`
controleert na `RESET ROLE` de effectieve rol en weigert luidruchtig als die
`app_role` is.

Belangrijk: de rol en `default_transaction_read_only` worden rond elke
transactie hersteld, net als in de hoofdbapp (`python/sql_utils.py`). De
Supabase-pooler kan de sessie tussen transacties door terugzetten op
`app_role`/read-only. `default_transaction_read_only` wordt bij `BEGIN`
vastgesteld en moet dus buiten de transactie gezet worden; `RESET ROLE` gebeurt
zowel buiten als binnen de transactie, omdat in transaction-poolermodus per
transactie een andere backend bedient kan worden.

De pool is bovendien zo ingericht dat een dode of half-open verbinding nooit
een request kan blokkeren: geen vasthouden van idle verbindingen, geen
lege-query-healthcheck en een korte timeout. Zie `get_pool()`.

Aanbevolen voor Render: zet `ADMIN_DATABASE_URL` op de **session-pooler**
(poort 5432) i.p.v. de transaction-pooler (poort 6543). In session-modus
krijgt elke verbinding een eigen backend, waardoor de rol en
`default_transaction_read_only` stabiel blijven en het portaal zeker als
eigenaar (inclusief DDL) werkt. Zonder die variabele valt het portaal terug
op `DATABASE_URL`.
"""
import os
import time
import logging
import threading

import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool, PoolTimeout

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("ADMIN_DATABASE_URL") or os.getenv("DATABASE_URL")
if DATABASE_URL is None:
    raise ValueError(
        "DATABASE_URL omgevingsvariabele is niet ingesteld! "
        "Gebruik ADMIN_DATABASE_URL als het portaal een eigen "
        "database-URL nodig heeft."
    )

_pool = None
_pool_lock = threading.Lock()


def _configure_connection(conn):
    """Controleert bij elke nieuwe verbinding dat `RESET ROLE` naar de eigenaar
    leidt (zie module-docstring) en faalt luidruchtig als dat niet zo is.

    `SET default_transaction_read_only = off` zet de sessie expliciet op
    schrijfbaar: de pooler kan een sessie read-only achterlaten, en dan faalt
    elke schrijfactie met "cannot execute ... in a read-only transaction".
    """
    with conn.cursor() as cur:
        cur.execute("RESET ROLE")
        cur.execute("SET default_transaction_read_only = off")
        cur.execute(
            "SELECT current_user, current_setting('default_transaction_read_only')"
        )
        row = cur.fetchone()
    conn.commit()
    current_role = row[0] if row else None
    read_only = row[1] if row else None
    if current_role == "app_role" or read_only == "on":
        raise RuntimeError(
            "Portaal-verbinding draait niet als eigenaar na RESET ROLE "
            f"(rol={current_role!r}, read_only={read_only!r}). Controleer de "
            "DATABASE_URL (pooler-poort) en de rol-instellingen."
        )
    logger.debug(
        "Portaal-DB-verbinding gemaakt als rol '%s' (read_only=%s)",
        current_role,
        read_only,
    )


def _pool_stats():
    """Korte pool-snapshot voor foutmeldingen (zie `_with_retry`)."""
    pool = _pool
    if pool is None:
        return "pool nog niet aangemaakt"
    try:
        stats = pool.get_stats()
    except Exception as exc:  # pragma: no cover - alleen voor diagnostiek
        return f"stats niet beschikbaar ({exc})"
    return (
        f"size={stats.get('pool_size')} available={stats.get('pool_available')} "
        f"requests={stats.get('requests_num')} waiting={stats.get('requests_waiting')} "
        f"timeouts={stats.get('requests_timeout')} broken={stats.get('connections_broken')}"
    )


def get_pool():
    """Dubbel-gecontroleerde lock (zelfde opzet als de hoofdbapp)."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = ConnectionPool(
                    conninfo=str(DATABASE_URL),
                    # GEEN idle verbindingen vasthouden (min_size=0) en ze
                    # snel recyclen: het portaal staat meestal stil, terwijl
                    # de Supabase-pooler/loadbalancer een stille TCP-verbinding
                    # na een tijd sluit. Een dode verbinding uit de pool
                    # uitdelen zou de query laten hangen (en de request met
                    # een 500 beantwoorden). Met een korte max_idle/max_lifetime
                    # is een verbinding nooit ouder dan de pooler-'idle'-
                    # time-out; de hoofdbapp doet hetzelfde.
                    min_size=0,
                    max_size=4,
                    # Snel falen i.p.v. 10s per poging vastlopen: het portaal
                    # hoeft geen 20s op een 500 te wachten.
                    timeout=5.0,
                    max_lifetime=300.0,
                    max_idle=30.0,
                    # GEEN `check=ConnectionPool.check_connection`: die stuurt
                    # een lege query ('') naar de pooler. De hoofdbapp werkt
                    # zonder die healthcheck en dat is de bewezen configuratie.
                    # Een dode verbinding wordt hierbij door psycopg zelf
                    # gemeld (OperationalError) en `_with_retry` pakt dat op.
                    # Rol-aanname luidruchtig verifiëren bij elke nieuwe verbinding.
                    configure=_configure_connection,
                    kwargs={
                        "prepare_threshold": None,
                        # Afbakenen: een half-open/hangende socket faalt binnen
                        # ~10s (keepalives + tcp_user_timeout) en de connect zelf
                        # binnen 5s, zodat de poolwerker niet vastloopt en weer
                        # nieuwe verbindingen kan aanmaken.
                        "connect_timeout": 5,
                        "keepalives": 1,
                        "keepalives_idle": 30,
                        "keepalives_interval": 10,
                        "keepalives_count": 5,
                        "tcp_user_timeout": 10000,
                    },
                )
    return _pool


def _with_retry(operation, attempts=3):
    """Herhaal een operatie bij verbindingsverlies, zodat één dode pool-verbinding
    geen 500 oplevert. Veilige keuze: de transactie is bij zo'n fout nog niet
    gecommit, dus opnieuw uitvoeren kan geen dubbele writes geven.

    Een `PoolTimeout` wordt maar **één** keer herhaald: die fout is een volle of
    tijdelijk vastlopende pool, en meerdere 5s-pogingen zou de
    gunicorn-timeout (30s) raken.
    """
    for attempt in range(attempts):
        try:
            return operation()
        except PoolTimeout as exc:
            if attempt >= 1:
                logger.error("Pool leeg/vol: %s (%s)", exc, _pool_stats())
                raise
            logger.warning("Pool-leeg (poging %d): %s", attempt + 1, exc)
            time.sleep(0.2)
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            logger.warning(
                "Database netwerkfout (poging %d/%d): %s (%s)",
                attempt + 1,
                attempts,
                exc,
                _pool_stats(),
            )
            if attempt == attempts - 1:
                raise
            time.sleep(0.3 * (attempt + 1))


def _reset_session(conn):
    """Zet de sessie terug op de eigenaar, vóór de transactie begint.

    `default_transaction_read_only` wordt bij `BEGIN` vastgesteld, dus die moet
    buiten de transactie gezet worden. `RESET ROLE` gebeurt óók buiten de
    transactie (de sessie-instelling wordt vastgelegd) én binnen de
    transactie: in transaction-poolermodus (poort 6543) kan de pooler per
    transactie een andere backend bedienen, en alleen binnen de transactie
    weten we zeker dat de backend die ons de query uitvoert als eigenaar draait.
    """
    with conn.cursor() as cur:
        cur.execute("RESET ROLE")
        cur.execute("SET default_transaction_read_only = off")
    conn.commit()


def _run(query, params, fetch):
    def run():
        with get_pool().connection(timeout=5) as conn:
            _reset_session(conn)
            with conn.transaction():
                with conn.cursor() as cur:
                    # Zekerheid: de backend die deze transactie bedient draait
                    # als de eigenaar (niet `app_role`).
                    cur.execute("RESET ROLE")
                    cur.execute(query, params or ())
                    if fetch and cur.description:
                        return cur.fetchall()
                    return cur.rowcount if not fetch else []

    return _with_retry(run)


def db_query(query, params=None):
    """SELECT (fetchall). Geeft [] terug als het statement geen rijen oplevert."""
    return _run(query, params, True)


def db_execute(query, params=()):
    """INSERT/UPDATE/DELETE. Geeft het aantal geraakte rijen terug."""
    return _run(query, params, False)


def db_transaction(statements):
    """Voert `[(query, params), ...]` uit in één transactie (alles-of-niets)."""
    def run():
        with get_pool().connection(timeout=5) as conn:
            _reset_session(conn)
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("RESET ROLE")
                    results = []
                    for query, params in statements:
                        cur.execute(query, params or ())
                        results.append(cur.fetchall() if cur.description else [])
                    return results

    return _with_retry(run)


def db_execute_many(statements):
    """Voert losse SQL-statements (zonder params) na elkaar uit in één transactie.

    Bedoeld voor DDL bij het aanmaken van een bibliotheek: als één statement
    faalt, rolt de hele bibliotheek-creatie terug.
    """
    def run():
        with get_pool().connection(timeout=5) as conn:
            _reset_session(conn)
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("RESET ROLE")
                    for stmt in statements:
                        cur.execute(stmt)

    return _with_retry(run)


def find_table(schema, library):
    return sql.Identifier(schema, library)
