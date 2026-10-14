"""Inloggen via een eenmalige verificatielink.

Het genereren/beheren van die links (en het per gebruiker wisselen van
`can_report`) gebeurt in het aparte administrator-portaal. Deze module bevat
alleen nog het endpoint waarmee de ontvanger van de link daadwerkelijk inlogt.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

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
