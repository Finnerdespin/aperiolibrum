"""Ledenbeheer: aanmaken, wijzigen, rol, wachtwoord, verwijderen
en anonimiseren.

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


@api_routes.route("/api/members", methods=["POST"])
def create_member():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    first_name = (data.get("first_name") or "").strip()
    middle_name = (data.get("middle_name") or "").strip() or None
    last_name = (data.get("last_name") or "").strip()
    new_role = (data.get("role") or "user").strip()
    email = (data.get("email") or "").strip() or None

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400
    if email and not is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres"}), 400

    email = normalize_email(email)
    if new_role not in ("user", "leerkracht", "admin", "co-owner", "owner"):
        return jsonify({"status": "fail", "message": "Ongeldige rol"}), 400
    if new_role in ("admin", "co-owner", "owner") and not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Alleen de eigenaar of co-eigenaar kan deze rol toekennen"}), 403

    try:
        suffix = load_email_suffix(library)
        if email:
            if not email_allowed(email, suffix):
                return jsonify({"status": "fail", "message": suffix_rejected_message(suffix)}), 400
            if email_conflict(library, email):
                return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409

        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(find_table('db_users', library), prefix)}"

        query = sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email) VALUES (%s, %s, %s, %s, FALSE, 'NULL', %s, %s)").format(
            find_table("db_users", library)
        )
        sql_execute(query, (first_name, middle_name, last_name, new_role, code, email))

        return jsonify({"status": "success", "message": "Lid toegevoegd"}), 200

    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409
    except Exception:
        logger.exception("Database error bij create_member")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/members/<user_uuid>/password/change", methods=["POST"])
@limiter.limit("5 per 10 minutes")
def change_member_password(user_uuid):
    library = session.get("library")
    current_user = session.get("user")
    if not library or not current_user:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if current_user != user_uuid:
        return jsonify({"status": "fail", "message": "Je kunt alleen je eigen wachtwoord wijzigen"}), 403

    data = request.get_json(silent=True) or {}
    old_password = data.get("old_password") or ""
    new_password = data.get("new_password") or ""

    if not old_password or not new_password:
        return jsonify({"status": "fail", "message": "Beide wachtwoorden zijn verplicht"}), 400
    if len(new_password) < 8:
        return jsonify({"status": "fail", "message": "Wachtwoord moet minimaal 8 tekens bevatten"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT hashed_password FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
    except Exception:
        logger.exception("Database error bij change_member_password")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

    hashed = rows[0][0]
    if not hashed or str(hashed).strip() in ("", "NULL"):
        return jsonify({"status": "fail", "message": "Je hebt nog geen wachtwoord ingesteld"}), 400

    if isinstance(hashed, str):
        hashed = hashed.encode("utf-8")
    try:
        valid = bcrypt.checkpw(old_password.encode("utf-8"), hashed)
    except (ValueError, TypeError):
        valid = False

    if not valid:
        return jsonify({"status": "fail", "message": "Huidig wachtwoord is onjuist"}), 401

    new_hashed = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET hashed_password = %s WHERE uuid = %s").format(find_table("db_users", library)),
            (new_hashed, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij update hashed_password")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("password_changed", library=library, user_uuid=user_uuid,
              user_name=session.get("user_name"))

    return jsonify({"status": "success", "message": "Wachtwoord gewijzigd"}), 200

@api_routes.route("/api/members/<user_uuid>/info", methods=["POST"])
def update_member_info(user_uuid):
    """Wijzigt naam en/of code van een lid. Toegestaan voor owner, co-owner en admin."""
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    first_name = (data.get("first_name") or "").strip()
    middle_name = (data.get("middle_name") or "").strip() or None
    last_name = (data.get("last_name") or "").strip()
    code = normalize_code(data.get("code"))
    email = (data.get("email") or "").strip() or None

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400
    if email and not is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres"}), 400
    email = normalize_email(email)

    try:
        rows = sql_command(
            sql.SQL("SELECT code, role FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        current_code, target_role = rows[0][0], rows[0][1]

        actor_rank = roles.get(str(session.get("user_role")), 0)
        target_rank = roles.get(str(target_role), 0)
        if target_rank > actor_rank:
            return jsonify({"status": "fail", "message": "Je kunt de gegevens van een lid met een hogere rol niet wijzigen"}), 403

        suffix = load_email_suffix(library)
        if email:
            if not email_allowed(email, suffix):
                return jsonify({"status": "fail", "message": suffix_rejected_message(suffix)}), 400
            if email_conflict(library, email, exclude_uuid=user_uuid):
                return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409

        if not code:
            code = current_code

        sql_execute(
            sql.SQL("UPDATE {0} SET first_name = %s, middle_name = %s, last_name = %s, code = %s, email = %s WHERE uuid = %s").format(
                find_table("db_users", library)
            ),
            (first_name, middle_name, last_name, code, email, user_uuid),
        )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409
    except Exception:
        logger.exception("Database error bij update_member_info")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Naam en code bijgewerkt"}), 200

@api_routes.route("/api/members/<user_uuid>/role", methods=["POST"])
def update_member_role(user_uuid):
    """Wijzigt de rol van een lid."""
    library = session.get("library")
    if not library or not (is_allowed_to("co-owner") or is_allowed_to("admin")):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    new_role = (data.get("role") or "").strip()
    if new_role not in ("user", "leerkracht", "admin", "co-owner", "owner"):
        return jsonify({"status": "fail", "message": "Ongeldige rol"}), 400
    if new_role in ("admin", "co-owner", "owner") and not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Alleen de eigenaar of co-eigenaar kan deze rol toekennen"}), 403

    try:
        rows = sql_command(
            sql.SQL("SELECT role FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        current_role = rows[0][0]

        if str(session.get("user")) == user_uuid and new_role != current_role:
            return jsonify({"status": "fail", "message": "Je kunt je eigen rol niet wijzigen"}), 400
        if current_role == "super_owner" and not is_allowed_to("super_owner"):
            return jsonify({"status": "fail", "message": "Alleen de super-eigenaar kan deze rol wijzigen"}), 403
        if current_role == "owner" and not is_allowed_to("owner"):
            return jsonify({"status": "fail", "message": "Alleen de eigenaar kan de rol van een eigenaar wijzigen"}), 403

        actor_rank = roles.get(str(session.get("user_role")), 0)
        target_rank = roles.get(str(current_role), 0)
        if actor_rank < target_rank:
            return jsonify({"status": "fail", "message": "Je kunt de rol van een lid met een hogere rol niet wijzigen"}), 403
        if actor_rank < roles.get(new_role, 0):
            return jsonify({"status": "fail", "message": "Je kunt deze rol niet toekennen"}), 403

        sql_execute(
            sql.SQL("UPDATE {0} SET role = %s WHERE uuid = %s").format(find_table("db_users", library)),
            (new_role, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij update_member_role")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("role_changed", library=library, user_uuid=session.get("user"),
              user_name=session.get("user_name"), target_uuid=user_uuid,
              detail=f"new_role={new_role}")

    return jsonify({"status": "success", "message": "Rol bijgewerkt"}), 200

@api_routes.route("/api/members/<user_uuid>/reservations/reset", methods=["POST"])
def reset_member_reservations(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "super_owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET missed_reservations = 0 WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
    except Exception:
        logger.exception("Database error bij reset_member_reservations")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Gemiste reserveringen gereset"}), 200

@api_routes.route("/api/members/<user_uuid>", methods=["DELETE"])
def delete_member(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "super_owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if str(session.get("user")) == user_uuid:
        return jsonify({"status": "fail", "message": "Je kunt jezelf niet verwijderen"}), 400

    try:
        target_role_rows = sql_command(
            sql.SQL("SELECT role FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not target_role_rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        if target_role_rows[0][0] == "super_owner" and role != "super_owner":
            return jsonify({"status": "fail", "message": "Alleen de super-eigenaar kan dit lid verwijderen"}), 403

        active = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND returned_at IS NULL").format(
                find_table("loans", library)
            ),
            (user_uuid,),
        )
        if active and active[0][0] > 0:
            return jsonify({"status": "fail", "message": "Deze gebruiker heeft nog openstaande uitleningen"}), 400

        queries = [
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(find_table("loans", library)), (user_uuid,)),
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(find_table("reservations", library)), (user_uuid,)),
            (sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(find_table("db_users", library)), (user_uuid,)),
        ]

        sql_transaction(queries)
        update_reserved_books(library)
    except Exception:
        logger.exception("Database error bij delete_member")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.storage import delete_avatar
    try:
        delete_avatar(user_uuid)
    except Exception:
        logger.exception("Storage delete mislukt bij lid verwijderen")

    from python.audit import log_event
    log_event("member_deleted", library=library, user_uuid=session.get("user"),
              user_name=session.get("user_name"), target_uuid=user_uuid)

    return jsonify({"status": "success", "message": "Lid verwijderd"}), 200

@api_routes.route("/api/members/<user_uuid>/anonymize", methods=["POST"])
def anonymize_member(user_uuid):
    """Anonimiseer een lid: velden worden gewist maar het record blijft bestaan (voor leninghistorie)."""
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "super_owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if str(session.get("user")) == user_uuid:
        return jsonify({"status": "fail", "message": "Je kunt jezelf niet anonimiseren"}), 400

    try:
        target_rows = sql_command(
            sql.SQL("SELECT role FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not target_rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        if target_rows[0][0] == "super_owner" and role != "super_owner":
            return jsonify({"status": "fail", "message": "Alleen de super-eigenaar kan dit lid anonimiseren"}), 403

        queries = [
            (sql.SQL("""UPDATE {0} SET
                first_name = 'Anoniem', middle_name = NULL, last_name = 'Gebruiker',
                email = NULL, code = NULL, hashed_password = NULL, use_password = FALSE,
                login_code = NULL, login_code_ip = NULL, login_code_expires_at = NULL,
                failed_login_attempts = NULL, locked_until = NULL,
                role = 'user', can_report = FALSE, is_beta_tester = FALSE, missed_reservations = 0,
                avatar_url = NULL, bio = NULL, favorite_book = NULL
                WHERE uuid = %s""").format(find_table("db_users", library)), (user_uuid,)),
        ]
        sql_transaction(queries)
    except Exception:
        logger.exception("Anonymize fout")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.storage import delete_avatar
    try:
        delete_avatar(user_uuid)
    except Exception:
        logger.exception("Storage delete mislukt bij anonimiseren")

    from python.audit import log_event
    log_event("member_anonymized", library=library, user_uuid=session.get("user"),
              user_name=session.get("user_name"), target_uuid=user_uuid)

    return jsonify({"status": "success", "message": "Lid geanonimiseerd"}), 200
