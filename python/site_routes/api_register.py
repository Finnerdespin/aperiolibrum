"""Registratie en eerste login: start, code ophalen/invullen en
wachtwoord instellen.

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


@csrf.exempt
@api_routes.route("/api/register/start", methods=["POST"])
@limiter.limit("3 per 10 minutes")
def register_start():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    token = (data.get("token") or "").strip()
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    email = normalize_email(data.get("email"))

    if not library or not first_name or not last_name or not email:
        return jsonify({"status": "fail", "message": "Vul je voornaam, achternaam en e-mailadres in."}), 400
    if len(first_name) > 60 or len(last_name) > 60:
        return jsonify({"status": "fail", "message": "De ingevulde naam is te lang."}), 400
    if not is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres."}), 400

    set_current_library(library)
    try:
        suffix = load_email_suffix(library)
        if not email_allowed(email, suffix):
            return jsonify({"status": "fail", "message": suffix_rejected_message(suffix)}), 403

        user_table = find_table("db_users", library)

        # Bestaat er al een account met dit e-mailadres? Zonder wachtwoord is de
        # registratie niet afgerond: hervat die (nieuwe code sturen) i.p.v. te
        # botsen op de unieke e-mailindex. Mét wachtwoord: stuur naar inloggen.
        existing_q = sql.SQL(
            "SELECT uuid, {name_sql}, hashed_password FROM {table} "
            "WHERE lower(TRIM(email)) = lower(TRIM(%s)) LIMIT 1"
        ).format(table=user_table, name_sql=full_name_sql())
        existing = sql_command(existing_q, (email,))

        if existing:
            existing_uuid, existing_name, existing_hash = existing[0]
            has_password = existing_hash is not None and str(existing_hash).strip() not in ("", "NULL")
            if has_password:
                return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres. Log in met je wachtwoord."}), 409
            award_welcome(library, existing_uuid)
            send_login_code(library, existing_uuid, existing_name, email)
            return jsonify({"status": "code_sent", "user_uuid": str(existing_uuid), "name": existing_name}), 200

        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(user_table, prefix)}"

        query = sql.SQL("""
            INSERT INTO {table} (first_name, last_name, role, use_password, hashed_password, code, email)
            VALUES (%s, %s, 'user', FALSE, 'NULL', %s, %s)
            RETURNING uuid, {name_sql};
        """).format(
            table=user_table,
            name_sql=full_name_sql()
        )

        rows = sql_command(query, (first_name, last_name, code, email))
        if not rows:
            return jsonify({"status": "fail", "message": "Kon het account niet aanmaken."}), 500

        user_uuid, full_name = rows[0]

        award_welcome(library, user_uuid)

        if token:
            _save_session_user(library, full_name, token)

        send_login_code(library, user_uuid, full_name, email)
        return jsonify({"status": "code_sent", "user_uuid": str(user_uuid), "name": full_name}), 200

    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres. Log in met je wachtwoord."}), 409
    except Exception:
        logger.exception("Database of systeemfout tijdens registratie")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/login/first-code", methods=["POST"])
@limiter.limit("3 per 10 minutes")
def login_first_code():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    set_current_library(library)
    try:
        query = sql.SQL("SELECT first_login_done, {0}, email FROM {1} WHERE uuid = %s").format(
            full_name_sql(), find_table("db_users", library)
        )
        rows = sql_command(query, (user_uuid,))

        if not rows:
            return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

        first_login_done, full_name, recipient_email = rows[0]

        if first_login_done:
            return jsonify({"status": "fail", "message": "Dit is niet de eerste keer"}), 403

        if not recipient_email:
            return jsonify({"status": "fail", "message": "Er is geen e-mailadres bekend voor dit account. Vraag de beheerder om dit toe te voegen."}), 400

        send_login_code(library, user_uuid, full_name, recipient_email)
        return jsonify({"status": "success"}), 200

    except Exception:
        logger.exception("Fout bij versturen van first-login-code")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/login/check-code", methods=["POST"])
@limiter.limit("5 per minute")
def login_check_code():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    code = (data.get("code") or "").strip()

    if not library or not user_uuid or not code:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    set_current_library(library)
    ip = client_ip()

    try:
        now = datetime.now(timezone.utc)
        expire_q = sql.SQL(
            "UPDATE {0} SET login_code = NULL, login_code_ip = NULL, login_code_expires_at = NULL "
            "WHERE uuid = %s AND login_code = %s AND login_code_expires_at > now() "
            "RETURNING role, is_beta_tester, can_report, login_code_ip"
        ).format(find_table("db_users", library))
        result = sql_command(expire_q, (user_uuid, code))

        if not result:
            existing = sql_command(
                sql.SQL("SELECT login_code, login_code_ip, login_code_expires_at FROM {0} WHERE uuid = %s").format(
                    find_table("db_users", library)
                ),
                (user_uuid,),
            )
            if not existing or not existing[0][0]:
                return jsonify({"status": "fail", "message": "Geen code aangevraagd"}), 400
            stored_code, stored_ip, expires_at = existing[0]
            if expires_at and expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at and now > expires_at:
                return jsonify({"status": "fail", "message": "Code verlopen"}), 401
            return jsonify({"status": "fail", "message": "Ongeldige code"}), 401

        role, is_beta_tester, can_report, stored_ip = result[0][0], result[0][1], result[0][2], result[0][3]

        if ip_network_prefix(stored_ip) != ip_network_prefix(ip):
            return jsonify({"status": "fail", "message": "Code is aangevraagd vanaf een ander netwerk. Vraag een nieuwe code."}), 401

        name_query = sql.SQL("SELECT {0} FROM {1} WHERE uuid = %s").format(
            full_name_sql(), find_table("db_users", library)
        )
        name_rows = sql_command(name_query, (user_uuid,))
        full_name = name_rows[0][0] if name_rows else ""

        session.clear()
        session["library"] = library
        session["user"] = user_uuid
        session["user_name"] = full_name
        session["user_role"] = role
        session["is_beta"] = bool(is_beta_tester) or library_beta_always_on(library)
        session["can_report"] = bool(can_report)

        hashed_q = sql.SQL("SELECT hashed_password FROM {0} WHERE uuid = %s").format(find_table("db_users", library))
        hp_rows = sql_command(hashed_q, (user_uuid,))
        hashed_password = hp_rows[0][0] if hp_rows else None
        has_password = hashed_password is not None and str(hashed_password).strip() not in ("", "NULL")

        award_welcome(library, user_uuid)
        granted = roll_login_boost(library, user_uuid)
        if granted:
            session["pending_xp_boost"] = granted

        return jsonify({"status": "success", "role": role, "has_password": has_password}), 200

    except Exception:
        logger.exception("Database error bij login_check_code")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/login/set-password", methods=["POST"])
def login_set_password():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    password = data.get("password") or ""
    if len(password) < 8:
        return jsonify({"status": "fail", "message": "Wachtwoord moet minimaal 8 tekens bevatten"}), 400

    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    try:
        update_q = sql.SQL("UPDATE {0} SET hashed_password = %s, use_password = TRUE, first_login_done = TRUE WHERE uuid = %s").format(
            find_table("db_users", library)
        )
        sql_execute(update_q, (hashed, user_uuid))

        try:
            query = sql.SQL("SELECT first_name, email FROM {0} WHERE uuid = %s").format(find_table("db_users", library))
            rows = sql_command(query, (user_uuid,))
            if rows and rows[0][1]:
                send_email(
                    WELCOME_MAIL_TEMPLATE_ID,
                    WELCOME_MAIL_SENDER_NAME,
                    WELCOME_MAIL_SENDER_EMAIL,
                    rows[0][1],
                    first_name=rows[0][0] or "",
                    library_name=library,
                    login_url=f"{base_url()}/login/",
                    support_mail=SUPPORT_EMAIL,
                )
        except Exception:
            logger.exception("Kon welcome-mail niet versturen")

        return jsonify({"status": "success", "message": "Wachtwoord ingesteld"}), 200

    except Exception:
        logger.exception("Database error bij login_set_password")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
