"""Geheime instellingen via een eenmalige link: ledenlijst,
link genereren, can_report en inloggen met die link.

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


@api_routes.route("/api/secret/members")
def secret_members():
    if session.get("user_role") != "super_owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    library = (request.args.get("library") or "").strip()
    if not library:
        return jsonify({"status": "fail", "message": "Geen bibliotheek opgegeven"}), 400

    set_current_library(library)
    try:
        query = sql.SQL("SELECT uuid, {0}, hashed_password, can_report FROM {1} ORDER BY last_name NULLS LAST, first_name").format(
            full_name_sql(),
            find_table("db_users", library),
        )
        rows = sql_command(query)
        members = [
            {
                "uuid": str(r[0]),
                "name": r[1],
                "has_password": bool(r[2] and str(r[2]).strip() not in ("", "NULL")),
                "can_report": bool(r[3]),
            }
            for r in rows
        ]
        return jsonify({"status": "success", "members": members})
    except Exception:
        logger.exception("Database error bij secret_members")
        return jsonify({"status": "fail", "message": "Onbekende bibliotheek"}), 400

@csrf.exempt
@api_routes.route("/api/secret/generate-link", methods=["POST"])
@limiter.limit("30 per minute")
def secret_generate_link():
    if session.get("user_role") != "super_owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    set_current_library(library)
    try:
        query = sql.SQL("SELECT uuid, hashed_password FROM {0} WHERE uuid = %s").format(find_table("db_users", library))
        rows = sql_command(query, (user_uuid,))

        if not rows:
            return jsonify({"status": "fail", "message": "Persoon niet gevonden"}), 404

        hp = rows[0][1]
        if not hp or str(hp).strip() in ("", "NULL"):
            return jsonify({"status": "fail", "message": "Dit account heeft geen wachtwoord en kan niet inloggen."}), 400

        _ensure_verify_links_table()
        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(days=VERIFY_LINK_EXPIRY_DAYS)

        sql_execute(
            "INSERT INTO public.verify_links (token, library, user_uuid, expires_at) VALUES (%s, %s, %s, %s)",
            (token, library, user_uuid, expires),
        )

        origin = request.host_url.rstrip("/")
        return jsonify({"status": "success", "url": f"{origin}/secret_settings/{token}", "expires_days": VERIFY_LINK_EXPIRY_DAYS})

    except Exception:
        logger.exception("Database error bij secret_generate_link")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/secret/can-report", methods=["POST"])
@limiter.limit("30 per minute")
def secret_can_report():
    """Laat de super_eigenaar per gebruiker van elke bibliotheek can_report wisselen."""
    if session.get("user_role") != "super_owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    value = bool(data.get("value"))

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    set_current_library(library)
    try:
        query = sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("db_users", library))
        rows = sql_command(query, (user_uuid,))
        if not rows:
            return jsonify({"status": "fail", "message": "Persoon niet gevonden"}), 404

        update_q = sql.SQL("UPDATE {0} SET can_report = %s WHERE uuid = %s").format(find_table("db_users", library))
        sql_execute(update_q, (value, user_uuid))

        return jsonify({"status": "success", "can_report": value})
    except Exception:
        logger.exception("Database error bij secret_can_report")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/secret/verify-login", methods=["POST"])
@limiter.limit("10 per minute")
def secret_verify_login():
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()
    email = normalize_email(data.get("email"))
    password = data.get("password") or ""

    if not token or not email:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        trows = sql_command(
            "SELECT library, user_uuid, used_at, expires_at FROM public.verify_links WHERE token = %s",
            (token,),
        )
        if not trows:
            return jsonify({"status": "fail", "message": "Deze link bestaat niet (meer)."}), 404

        t_library, t_user_uuid, used_at, expires_at = trows[0]

        now = datetime.now(timezone.utc)
        if used_at is not None:
            return jsonify({"status": "fail", "message": "Deze link is al gebruikt."}), 410

        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
        if now > exp:
            return jsonify({"status": "fail", "message": "Deze link is verlopen."}), 410

        set_current_library(t_library)
        user, fail = _check_credentials(t_library, email, password)
        if fail:
            response, status = fail
            return response, status

        user_uuid, full_name, role, is_beta_tester, can_report = user[0], user[1], user[2], bool(user[3]), bool(user[4])
        if str(user_uuid) != str(t_user_uuid):
            return jsonify({"status": "fail", "message": "Dit account hoort niet bij deze verificatielink."}), 403

        sql_execute("UPDATE public.verify_links SET used_at = now() WHERE token = %s", (token,))

        session.clear()
        session["library"] = t_library
        session["user"] = str(user_uuid)
        session["user_name"] = full_name
        session["user_role"] = role
        session["is_beta"] = is_beta_tester or library_beta_always_on(t_library)
        session["can_report"] = can_report
        _notify_verification_success(full_name, t_library)

        award_welcome(t_library, str(t_user_uuid))
        granted = roll_login_boost(t_library, str(t_user_uuid))
        if granted:
            session["pending_xp_boost"] = granted

        return jsonify({"status": "success", "user": full_name, "role": role}), 200

    except Exception:
        logger.exception("Database error bij secret_verify_login")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
