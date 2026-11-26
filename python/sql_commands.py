from python.sql_utils import *
from python.sql_utils import _set_rls_context
from python.settings import library_setting
from python.loan_notifications import notify_available_reservations
import threading
import time

RESERVATION_HOLD_DAYS = 7
EXPIRE_THROTTLE_SECONDS = 60

_expire_lock = threading.Lock()
_next_expire_check = 0.0


def update_reserved_books(library, conn=None):
    """Houdt de reserveringswachtrij in sync met de boekstatussen (set-based, één transactie).

    Retourneert een lijst met gepromoveerde reserveringen in plaats van deze zelf te notificeren.
    Accepteert een optionele bestaande verbinding om geneste pool-aanvragen te voorkomen.
    """
    if conn is None:
        # Als er geen actieve verbinding is meegegeven, openen we er zelf één
        with get_pool().connection(timeout=10.00) as local_conn:
            result = _execute_update_reserved_books(local_conn, library)
            local_conn.commit()
            return result
    else:
        # Hergebruik de bestaande verbinding van de overkoepelende functie
        return _execute_update_reserved_books(conn, library)


def _execute_update_reserved_books(conn, library):
    """Interne helperfunctie die de daadwerkelijke SQL-queries uitvoert op de meegegeven connectie."""
    promoted = []
    with conn.cursor() as cur:
        _set_rls_context(cur)
        # 1. Zet boeken naar 'available' als er geen actieve reservering meer voor is
        cur.execute(sql.SQL("""UPDATE {0} b
                               SET state = 'available'
                               WHERE b.state = 'reserved'
                                 AND NOT EXISTS (SELECT 1 FROM {1} r
                                   WHERE r.book_uuid = b.uuid
                                 AND r.status = 'active')""").format(
            find_table("books", library),
            find_table("reservations", library),
        ))

        # 2. Zet boeken naar 'reserved' als er wel een actieve reservering voor is
        cur.execute(sql.SQL("""UPDATE {0} b
                               SET state = 'reserved'
                               WHERE b.state = 'available'
                                 AND EXISTS (SELECT 1 FROM {1} r
                                   WHERE r.book_uuid = b.uuid
                                 AND r.status = 'active')""").format(
            find_table("books", library),
            find_table("reservations", library),
        ))

        # 3. Ken een verloopdatum toe aan de oudste actieve reservering voor gereserveerde boeken
        cur.execute(sql.SQL("""UPDATE {1} r
                               SET expires_at = now() + make_interval(days => %s)
                               WHERE r.expires_at IS NULL
                                 AND r.id IN (
                                   SELECT s.id FROM (
                                   SELECT DISTINCT ON (book_uuid) id
                                   , book_uuid
                                   FROM {1}
                                   WHERE status = 'active'
                                   ORDER BY book_uuid
                                   , reserved_at
                                   ) s
                                   JOIN {0} b ON b.uuid = s.book_uuid
                                   WHERE b.state = 'reserved'
                                   ) RETURNING r.book_uuid
                                   , r.user_uuid""").format(
            find_table("books", library),
            find_table("reservations", library),
        ), (int(library_setting(library, "reservation_hold_days", 7)),))

        promoted = cur.fetchall()

    return promoted  # Geef de lijst met notificatiedata terug naar boven


def expire_reservations(library, throttle_seconds=None):
    """Verloopt reserveringen waarvan de uiterste datum verstreken is en telt dit als gemist.

    Met throttle_seconds wordt de controle overgeslagen wanneer ze kort ervoor
    al gedraaid heeft (bedoeld voor read-paths). Default wordt ze altijd
    uitgevoerd, bijvoorbeeld na een mutatie.
    """
    global _next_expire_check
    if throttle_seconds is not None:
        with _expire_lock:
            if time.monotonic() < _next_expire_check:
                return
            _next_expire_check = time.monotonic() + throttle_seconds

    promoted_reservations = []

    # Open exact één verbinding voor de gehele database-operatie van deze thread
    with get_pool().connection(timeout=10.00) as conn:
        with conn.cursor() as cur:
            _set_rls_context(cur)
            # Verloop actieve reserveringen en verhoog de teller voor gemiste reserveringen
            cur.execute(sql.SQL("""WITH expired AS (
            UPDATE {0} r
            SET status = 'expired'
            WHERE r.status = 'active'
              AND r.expires_at IS NOT NULL
              AND r.expires_at
                < now()
                RETURNING r.user_uuid
                )
            UPDATE {1} u
            SET missed_reservations = missed_reservations + 1
            WHERE u.uuid IN (SELECT DISTINCT user_uuid FROM expired)""").format(
                find_table("reservations", library),
                find_table("db_users", library),
            ))
        conn.commit()

        # Voer de boekensync uit over DEZELFDE verbinding (voorkomt pool-starvatie)
        promoted_reservations = update_reserved_books(library, conn=conn)

    # <--- De databaseverbinding is HIER gesloten en direct teruggegeven aan de pool! --->

    # Stuur nu pas de notificaties uit. Mocht de mailserver traag reageren,
    # dan blokkeert dat in ieder geval geen databaseverbindingen meer.
    if promoted_reservations:
        notify_available_reservations(promoted_reservations, library)
