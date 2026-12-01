"""Uitlenen, terugbrengen en verlengen van een uitlening.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import jsonify

from python.sql_utils import *
from python.utils import *
from python.sql_commands import update_reserved_books, expire_reservations, EXPIRE_THROTTLE_SECONDS
from python.loan_notifications import notify_available_reservations, notify_loaned_reservation
from python.bug_reports import build_issue_body, clean_text, resolve_labels
from python.achievements import (
    ACHIEVEMENT_BY_KEY,
    award_welcome,
    award_after_lending,
    award_after_reservation,
    award_after_return,
    sync_badge_achievement,
    award,
    revoke,
    add_xp_log,
    total_xp,
    get_level_progress,
    add_xp_boost,
    get_active_boost,
    roll_login_boost,
    award_loan_xp,
    reward_shared_book,
)

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *
from python.settings import library_setting

@api_routes.route("/api/loans", methods=["POST"])
def create_loan():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    book_uuid = (data.get("book_uuid") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    due_date = (data.get("due_date") or "").strip() or None
    class_name = (data.get("class_name") or "").strip() or None
    subject = (data.get("subject") or "").strip() or None

    if not book_uuid or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    # Vakantie: schuif inleverdatum op als die in een vakantieperiode valt
    if due_date:
        try:
            from datetime import date as _d
            dd = _d.fromisoformat(due_date)
        except ValueError:
            return jsonify({"status": "fail", "message": "Ongeldige datum"}), 400
        try:
            from python.site_routes.api_vacations import check_vacation_conflict, VacationLookupError
            new_dd = check_vacation_conflict(library, dd)
            if new_dd != dd:
                due_date = new_dd.isoformat()
        except VacationLookupError:
            logger.exception("Vakantie-check mislukt (lookup)")
            return jsonify({"status": "fail", "message": "Vakantiegegevens konden niet worden geladen; probeer het later opnieuw."}), 500
        except Exception:
            logger.exception("Vakantie-check mislukt")
            return jsonify({"status": "fail", "message": "Vakantiegegevens konden niet worden geladen; probeer het later opnieuw."}), 500

    if role == "leerkracht" and (not class_name or not subject):
        return jsonify({"status": "fail", "message": "Klas en vak zijn verplicht bij het uitlenen"}), 400

    my_uuid = session.get("user")
    if role == "leerkracht" and str(user_uuid) != str(my_uuid):
        return jsonify({"status": "fail", "message": "Een leerkracht kan alleen aan zichzelf uitlenen"}), 403

    try:
        expire_reservations(library)

        def _create(cur):
            cur.execute(
                sql.SQL("SELECT state, collection_status FROM {0} WHERE uuid = %s FOR UPDATE").format(find_table("books", library)),
                (book_uuid,),
            )
            row = cur.fetchone()
            if not row:
                raise ValueError("not_found")
            state = row[0]
            collection_status = row[1] or "active"
            if collection_status != "active":
                raise ValueError("collection_status")
            if state == "loaned":
                raise ValueError("loaned")

            if state == "reserved":
                cur.execute(
                    sql.SQL("""SELECT user_uuid FROM {0}
                               WHERE book_uuid = %s AND status = 'active'
                               ORDER BY reserved_at LIMIT 1 FOR UPDATE""").format(find_table("reservations", library)),
                    (book_uuid,),
                )
                rrow = cur.fetchone()
                if not rrow:
                    raise ValueError("server")
                if str(rrow[0]) != str(user_uuid):
                    raise ValueError("reserved_other")

            cur.execute(
                sql.SQL("INSERT INTO {0} (book_uuid, user_uuid, due_date, class_name, subject) VALUES (%s, %s, %s, %s, %s)").format(find_table("loans", library)),
                (book_uuid, user_uuid, due_date, class_name, subject),
            )
            cur.execute(
                sql.SQL("UPDATE {0} SET state = 'loaned' WHERE uuid = %s").format(find_table("books", library)),
                (book_uuid,),
            )
            if state == "reserved":
                cur.execute(
                    sql.SQL("""UPDATE {0} SET status = 'fulfilled' WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format(
                        find_table("reservations", library)
                    ), (book_uuid, user_uuid))
            else:
                cur.execute(
                    sql.SQL("""DELETE FROM {0} WHERE book_uuid = %s AND user_uuid = %s""").format(
                        find_table("reservations", library)
                    ), (book_uuid, user_uuid))
            return state

        try:
            _create_ret = sql_transaction_fn(_create)
        except ValueError as ve:
            msg = {
                "not_found": "Boek niet gevonden",
                "collection_status": "Dit boek is niet beschikbaar",
                "loaned": "Dit boek is al uitgeleend",
                "reserved_other": "Dit boek is gereserveerd voor iemand anders",
                "server": "Serverfout",
            }.get(str(ve), "Serverfout")
            return jsonify({"status": "fail", "message": msg}), 400
    except Exception:
        logger.exception("Database error bij create_loan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    award_after_lending(library, user_uuid)
    sync_badge_achievement(library, user_uuid)
    award_loan_xp(library, user_uuid)

    return jsonify({"status": "success", "message": "Boek uitgeleend"}), 200

@api_routes.route("/api/loans/<book_uuid>/return", methods=["POST"])
def return_loan(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        borrower_rows = sql_command(
            sql.SQL("SELECT id, user_uuid, due_date FROM {0} WHERE book_uuid = %s AND returned_at IS NULL LIMIT 1").format(
                find_table("loans", library)
            ),
            (book_uuid,),
        )
        loan_id = borrower_rows[0][0] if borrower_rows else None
        borrower_uuid = str(borrower_rows[0][1]) if borrower_rows and borrower_rows[0][1] else None
        due_date = borrower_rows[0][2] if borrower_rows else None

        if role == "leerkracht" and borrower_uuid != str(session.get("user")):
            return jsonify({"status": "fail", "message": "Een leerkracht kan alleen eigen uitleningen terugbrengen"}), 403

        sql_transaction(
            [
                (sql.SQL("UPDATE {0} SET returned_at = now() WHERE book_uuid = %s AND returned_at IS NULL").format(find_table("loans", library)), (book_uuid,)),
                (sql.SQL("UPDATE {0} SET state = 'available' WHERE uuid = %s").format(find_table("books", library)), (book_uuid,)),
            ]
        )
        update_reserved_books(library)

        # Te-laat boete aanmaken (indien van toepassing)
        fine_failed = False
        if borrower_uuid and due_date is not None:
            try:
                from datetime import datetime, timezone, date
                now = datetime.now(timezone.utc).date()
                dd = due_date if isinstance(due_date, date) else due_date.date() if hasattr(due_date, "date") else due_date
                days_late = (now - dd).days
                grace = int(library_setting(library, "fine_grace_days", 0))
                billable_late = days_late - grace
                if billable_late > 0:
                    days_late = billable_late
                    # Config ophalen
                    cfg = sql_command("SELECT fine_per_day, fine_escalation, fine_max FROM all_dbs WHERE name_db = %s", (library,))
                    per_day = float(cfg[0][0]) if cfg and cfg[0][0] is not None else 0.25
                    escalation = float(cfg[0][1]) if cfg and cfg[0][1] is not None else 0.10
                    fine_max = float(cfg[0][2]) if cfg and cfg[0][2] is not None else 25.00
                    # Aantal eerdere boetes voor deze gebruiker (escalatie)
                    past = sql_command(
                        sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s").format(
                            sql.Identifier("books", library + "_fines")
                        ),
                        (borrower_uuid,),
                    )
                    past_count = past[0][0] if past else 0
                    multiplier = 1.0 + (past_count * escalation)
                    amount = per_day * days_late * multiplier
                    if amount > fine_max:
                        amount = fine_max
                    if amount > 0:
                        sql_execute(
                            sql.SQL("INSERT INTO {0} (user_uuid, loan_uuid, amount, reason) VALUES (%s, %s, %s, %s)").format(
                                sql.Identifier("books", library + "_fines")
                            ),
                            (borrower_uuid, loan_id, round(amount, 2), f"Te laat inleveren ({days_late} dag(en))"),
                        )
            except Exception:
                fine_failed = True
                logger.exception("Kon boete niet aanmaken bij inlevering (library=%s, loan_id=%r)", library, loan_id)
    except Exception:
        logger.exception("Database error bij return_loan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if borrower_uuid:
        award_after_return(library, borrower_uuid)
        sync_badge_achievement(library, borrower_uuid)
        reward_shared_book(library, borrower_uuid, book_uuid)

    if fine_failed:
        return jsonify({"status": "success", "message": "Boek teruggebracht", "fine_warning": "Boete kon niet worden aangemaakt; zie de logs."}), 200
    return jsonify({"status": "success", "message": "Boek teruggebracht"}), 200

@api_routes.route("/api/loans/<book_uuid>/extend", methods=["POST"])
def extend_loan(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    due_date = (data.get("due_date") or "").strip()
    if not due_date:
        return jsonify({"status": "fail", "message": "Nieuwe inleverdatum is verplicht"}), 400

    # Vakantiecorrectie (issue #127): dezelfde regels als bij het aanmaken van een lening.
    try:
        from datetime import date as _date
        _dd = _date.fromisoformat(due_date)
    except ValueError:
        return jsonify({"status": "fail", "message": "Ongeldige datum"}), 400
    from .api_vacations import _adjust_due_date, VacationLookupError
    try:
        _adjusted = _adjust_due_date(library, _dd)
    except VacationLookupError:
        logger.exception("Vakantiecorrectie mislukt (lookup)")
        return jsonify({"status": "fail", "message": "Vakantiegegevens konden niet worden geladen; probeer het later opnieuw."}), 500
    if _adjusted is None:
        return jsonify({"status": "fail", "message": "Kon geen geldige inleverdatum buiten vakantieperiodes bepalen"}), 400
    due_date = _adjusted.isoformat()

    try:
        if role == "leerkracht":
            borrower_rows = sql_command(
                sql.SQL("SELECT user_uuid FROM {0} WHERE book_uuid = %s AND returned_at IS NULL LIMIT 1").format(
                    find_table("loans", library)
                ),
                (book_uuid,),
            )
            borrower_uuid = str(borrower_rows[0][0]) if borrower_rows and borrower_rows[0][0] else None
            if borrower_uuid != str(session.get("user")):
                return jsonify({"status": "fail", "message": "Een leerkracht kan alleen eigen uitleningen verlengen"}), 403

        sql_execute(
            sql.SQL("UPDATE {0} SET due_date = %s, overdue_notified_at = NULL WHERE book_uuid = %s AND returned_at IS NULL").format(find_table("loans", library)),
            (due_date, book_uuid),
        )
    except Exception:
        logger.exception("Database error bij extend_loan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Inleverdatum verlengd"}), 200
