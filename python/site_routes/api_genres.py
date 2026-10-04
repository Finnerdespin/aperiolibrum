"""Genres aanmaken, hernoemen en verwijderen.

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


@api_routes.route("/api/genres", methods=["POST"])
def create_genre():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    code = normalize_code(data.get("code"))
    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        existing = sql_command(
            sql.SQL("SELECT name FROM {0} WHERE LOWER(TRIM(name)) = LOWER(%s)").format(find_table("genres", library)),
            (name,),
        )
    except Exception:
        existing = []
    if existing:
        return jsonify({"status": "fail", "message": f"Dit genre bestaat al ({existing[0][0]})"}), 409

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (name, number_of_books, code) VALUES (%s, 0, %s)").format(find_table("genres", library)),
            (name, code),
        )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Dit genre bestaat al"}), 409
    except Exception:
        logger.exception("Database error bij create_genre")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre toegevoegd"}), 200

@api_routes.route("/api/genres/rename", methods=["POST"])
def rename_genre():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    old_name = (data.get("old_name") or "").strip()
    new_name = (data.get("new_name") or "").strip()
    new_code = normalize_code(data.get("code"))
    if not old_name or not new_name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        existing = sql_command(
            sql.SQL("SELECT name FROM {0} WHERE LOWER(TRIM(name)) = LOWER(%s) AND name <> %s").format(find_table("genres", library)),
            (new_name, old_name),
        )
    except Exception:
        existing = []
    if existing:
        return jsonify({"status": "fail", "message": f"Dit genre bestaat al ({existing[0][0]})"}), 409

    try:
        queries = [
            (sql.SQL("UPDATE {0} SET name = %s, code = %s WHERE name = %s").format(find_table("genres", library)), (new_name, new_code, old_name)),
            (sql.SQL("UPDATE {0} SET genre = %s WHERE genre = %s").format(find_table("books", library)), (new_name, old_name)),
        ]
        if new_code:
            queries.append(
                (sql.SQL("UPDATE {0} SET code = {1} || SUBSTRING(code FROM '[0-9]+$') WHERE genre = %s AND code ~ '[0-9]+$'").format(
                    find_table("books", library),
                    sql.Literal(new_code),
                ), (new_name,))
            )
        sql_transaction(queries)
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Dit genre bestaat al"}), 409
    except Exception:
        logger.exception("Database error bij rename_genre")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre hernoemd"}), 200

@api_routes.route("/api/genres/delete", methods=["POST"])
def delete_genre():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        sql_transaction(
            [
                (sql.SQL("DELETE FROM {0} WHERE name = %s").format(find_table("genres", library)), (name,)),
                (sql.SQL("UPDATE {0} SET genre = NULL WHERE genre = %s").format(find_table("books", library)), (name,)),
            ]
        )
    except Exception:
        logger.exception("Database error bij delete_genre")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre verwijderd"}), 200
