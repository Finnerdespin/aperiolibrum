from python.sql_utils import *
from python.loan_notifications import notify_available_reservations
import threading
import time

RESERVATION_HOLD_DAYS = 7

EXPIRE_THROTTLE_SECONDS = 60

_expire_lock = threading.Lock()
_next_expire_check = 0.0


def update_reserved_books(library):
    """Houdt de reserveringswachtrij in sync met de boekstatussen (set-based, één transactie)."""
    promoted = []
    with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("""UPDATE {0} b SET state = 'available'
                        WHERE b.state = 'reserved'
                        AND NOT EXISTS (SELECT 1 FROM {1} r
                                        WHERE r.book_uuid = b.uuid AND r.status = 'active')""").format(
                find_table("books", library),
                find_table("reservations", library),
            ))
            cur.execute(sql.SQL("""UPDATE {0} b SET state = 'reserved'
                        WHERE b.state = 'available'
                        AND EXISTS (SELECT 1 FROM {1} r
                                    WHERE r.book_uuid = b.uuid AND r.status = 'active')""").format(
                find_table("books", library),
                find_table("reservations", library),
            ))
            cur.execute(sql.SQL("""UPDATE {1} r SET expires_at = now() + make_interval(days => %s)
                        WHERE r.expires_at IS NULL
                        AND r.id IN (
                            SELECT s.id FROM (
                                SELECT DISTINCT ON (book_uuid) id, book_uuid
                                FROM {1}
                                WHERE status = 'active'
                                ORDER BY book_uuid, reserved_at
                            ) s
                            JOIN {0} b ON b.uuid = s.book_uuid
                            WHERE b.state = 'reserved'
                        ) RETURNING r.book_uuid, r.user_uuid""").format(
                find_table("books", library),
                find_table("reservations", library),
            ), (RESERVATION_HOLD_DAYS,))
            promoted = cur.fetchall()
        conn.commit()
    if promoted:
        notify_available_reservations(promoted, library)


def expire_reservations(library, throttle_seconds=None):
    """Verloopt reserveringen waarvan de uiterste datum verstreken is en telt dit als gemist.

    Met throttle_seconds wordt de controle overgeslagen wanneer ze kort ervoor
    al gedraaid heeft (bedoeld voor read-paths). Default wordt ze altijd
    uitgevoerd, bijvoorbeeld na een mutatie.
    """
    global _next_expire_check
    if throttle_seconds is not None:
        if time.monotonic() < _next_expire_check:
            return
        with _expire_lock:
            if time.monotonic() < _next_expire_check:
                return
            _next_expire_check = time.monotonic() + throttle_seconds

    with pool.connection(timeout=POOL_WAIT_TIMEOUT) as conn:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("""WITH expired AS (
                        UPDATE {0} r SET status = 'expired'
                        WHERE r.status = 'active'
                          AND r.expires_at IS NOT NULL
                          AND r.expires_at < now()
                        RETURNING r.user_uuid
                    )
                    UPDATE {1} u
                    SET missed_reservations = missed_reservations + 1
                    WHERE u.uuid IN (SELECT DISTINCT user_uuid FROM expired)""").format(
                find_table("reservations", library),
                find_table("db_users", library),
            ))
        conn.commit()

    update_reserved_books(library)
