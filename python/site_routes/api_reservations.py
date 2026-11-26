"""Reserveren en annuleren van boeken, plus snel een lid toevoegen.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import hmac
import bcrypt
import json
import secrets
from uuid import uuid4
from flask import jsonify

from python.sql_utils import *
from python.utils import *
from python.utils import _save_session_user
from python.mail import send_email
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
)

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *
from python.settings import library_setting, library_setting_int_list, library_setting_str_list, parse_int_list, parse_str_list

@api_routes.route("/api/books/<book_uuid>/reserve", methods=["POST"])
def reserve_book(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        expire_reservations(library)

        def _reserve(cur):
            # Atomair claimen (issue #124): alles binnen één transactie met
            # rijvergrendeling, zodat gelijktijdige requests geen dubbele
            # actieve reserveringen kunnen maken.
            cur.execute(
                sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s FOR UPDATE").format(find_table("db_users", library)),
                (user_uuid,),
            )
            row = cur.fetchone()
            missed = row[0] if row and row[0] else 0
            _max_missed = int(library_setting(library, "reservation_max_missed", 5))
            if missed >= _max_missed:
                raise ValueError("missed_limit")

            cur.execute(
                sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND status = 'active'").format(
                    find_table("reservations", library)
                ),
                (user_uuid,),
            )
            active_count = cur.fetchone()[0] or 0
            _max_active = int(library_setting(library, "reservation_max_active", 5))
            if active_count >= _max_active:
                raise ValueError("active_limit")

            cur.execute(
                sql.SQL("SELECT state, collection_status FROM {0} WHERE uuid = %s FOR UPDATE").format(find_table("books", library)),
                (book_uuid,),
            )
            brow = cur.fetchone()
            if not brow:
                raise ValueError("not_found")
            state = brow[0]
            collection_status = brow[1] or "active"
            if collection_status != "active":
                raise ValueError("collection_status")

            cur.execute(
                sql.SQL("""SELECT id FROM {0}
                           WHERE book_uuid = %s AND user_uuid = %s AND status = 'active' FOR UPDATE""").format(
                    find_table("reservations", library)
                ),
                (book_uuid, user_uuid),
            )
            if cur.fetchone():
                raise ValueError("duplicate")

            if state == "available":
                cur.execute(
                    sql.SQL("UPDATE {0} SET state = 'reserved' WHERE uuid = %s").format(find_table("books", library)),
                    (book_uuid,),
                )
                cur.execute(
                    sql.SQL("""INSERT INTO {0} (book_uuid, user_uuid, status, expires_at)
                                VALUES (%s, %s, 'active', now() + make_interval(days => %s))""").format(find_table("reservations", library)),
                    (book_uuid, user_uuid, int(library_setting(library, "reservation_hold_days", 7))),
                )
            else:
                cur.execute(
                    sql.SQL("""INSERT INTO {0} (book_uuid, user_uuid, status, expires_at)
                                VALUES (%s, %s, 'active', NULL)""").format(find_table("reservations", library)),
                    (book_uuid, user_uuid),
                )
            return state

        state = sql_transaction_fn(_reserve)
    except ValueError as ve:
        msg = {
            "missed_limit": f"Je kunt niet meer reserveren: je hebt de maximaal {int(library_setting(library, 'reservation_max_missed', 5))} gemiste reserveringen bereikt. Vraag de beheerder om dit te resetten.",
            "active_limit": f"Maximaal {int(library_setting(library, 'reservation_max_active', 5))} actieve reserveringen",
            "not_found": "Boek niet gevonden",
            "collection_status": "Dit boek is niet beschikbaar",
            "duplicate": "Je hebt dit boek al gereserveerd",
        }.get(str(ve), "Ongeldige aanvraag")
        return jsonify({"status": "fail", "message": msg}), 400
    except Exception:
        logger.exception("Database error bij reserve_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if state == "available":
        notify_available_reservations([(book_uuid, user_uuid)], library)
    elif state == "loaned":
        notify_loaned_reservation(library, book_uuid, user_uuid)

    award_after_reservation(library, user_uuid)
    sync_badge_achievement(library, user_uuid)

    return jsonify({"status": "success", "message": "Boek gereserveerd"}), 200

@api_routes.route("/api/books/<book_uuid>/reserve", methods=["DELETE"])
def cancel_reservation(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("""UPDATE {0} SET status = 'cancelled'
                       WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format(
                find_table("reservations", library)
            ),
            (book_uuid, user_uuid),
        )
        update_reserved_books(library)
    except Exception:
        logger.exception("Database error bij cancel_reservation")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Reservering geannuleerd"}), 200

@api_routes.route("/api/users/quick-add", methods=["POST"])
def quick_add_user():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    parts = (data.get("name") or "").split()
    if len(parts) < 2:
        return jsonify({"status": "fail", "message": "Gebruik een voornaam en achternaam."}), 400

    first_name, last_name = parts[0], parts[-1]
    middle_name = " ".join(parts[1:-1]) or None
    if len(first_name) > 60 or len(last_name) > 60:
        return jsonify({"status": "fail", "message": "De ingevulde naam is te lang."}), 400

    full_name = " ".join(part for part in (first_name, middle_name, last_name) if part)

    try:
        existing = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE LOWER(TRIM({1})) = %s LIMIT 1").format(
                find_table("db_users", library),
                full_name_sql(),
            ),
            (full_name.lower(),),
        )
        if existing:
            return jsonify({"status": "fail", "message": "Deze gebruiker bestaat al."}), 409

        user_table = find_table("db_users", library)
        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(user_table, prefix)}"

        from python.settings import library_setting as _ls
        _email_default = bool(_ls(library, "email_notifications_default", True))
        rows = sql_command(
            sql.SQL("""INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email, email_notifications)
                       VALUES (%s, %s, %s, 'user', FALSE, 'NULL', %s, NULL, %s) RETURNING uuid""").format(
                user_table
            ),
            (first_name, middle_name, last_name, code, _email_default),
        )
        user_uuid = str(rows[0][0])
    except Exception:
        logger.exception("Database error bij quick_add_user")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({
        "status": "success",
        "uuid": user_uuid,
        "name": full_name,
        "message": "Gebruiker toegevoegd",
    }), 201
