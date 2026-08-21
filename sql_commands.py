from sql_utils import *
from loan_notifications import notify_available_reservations

RESERVATION_HOLD_DAYS = 7

def update_reserved_books(library):
    """Houdt de reserveringswachtrij in sync met de boekstatussen (set-based, één transactie)."""
    promoted = []
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("""UPDATE {0} b SET state = 'available'
                        WHERE b.state = 'reserved'
                        AND NOT EXISTS (SELECT 1 FROM {1} r
                                        WHERE r.book_uuid = b.uuid AND r.status = 'active')""").format(
                books_table(library),
                reservations_table(library),
            ))
            cur.execute(sql.SQL("""UPDATE {0} b SET state = 'reserved'
                        WHERE b.state = 'available'
                        AND EXISTS (SELECT 1 FROM {1} r
                                    WHERE r.book_uuid = b.uuid AND r.status = 'active')""").format(
                books_table(library),
                reservations_table(library),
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
                books_table(library),
                reservations_table(library),
            ), (RESERVATION_HOLD_DAYS,))
            promoted = cur.fetchall()
        conn.commit()
    if promoted:
        notify_available_reservations(promoted, library)


def expire_reservations(library):
    """Verloopt reserveringen waarvan de uiterste datum verstreken is en telt dit als gemist."""
    rows = sql_command(
        sql.SQL("""SELECT id, book_uuid, user_uuid FROM {0}
                   WHERE status = 'active' AND expires_at IS NOT NULL AND expires_at < now()""").format(
            reservations_table(library)
        )
    )
    if rows:
        queries = []
        for rid, _book_uuid, user_uuid in rows:
            queries.append(
                (sql.SQL("UPDATE {0} SET status = 'expired' WHERE id = %s").format(reservations_table(library)), (rid,))
            )
            queries.append(
                (sql.SQL("UPDATE {0} SET missed_reservations = missed_reservations + 1 WHERE uuid = %s").format(
                    users_table(library)
                ), (user_uuid,))
            )
        sql_transaction(queries)
    update_reserved_books(library)
