"""Prestaties en XP: achievements, xp-punten en boosts toewijzen.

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
@api_routes.route("/api/session/notify-boost", methods=["POST"])
@limiter.limit("60 per minute")
def notify_session_boost():
    """Haalt de login-boost-aankondiging uit de sessie zodat de banner maar één keer getoond wordt."""
    granted = session.pop("pending_xp_boost", None)
    return jsonify({"status": "success", "multiplier": granted}), 200

@csrf.exempt
@api_routes.route("/api/members/<user_uuid>/achievements/<achievement_key>", methods=["POST", "DELETE"])
@limiter.limit("20 per minute")
def manage_member_achievement(user_uuid, achievement_key):
    """Laat de eigenaar of super-eigenaar prestaties toekennen of intrekken."""
    library = session.get("library")
    if not library or not is_allowed_to("owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    if not subscription_allows("prestaties"):
        return jsonify({
            "status": "fail",
            "message": "Prestaties is een betaalde add-on die niet voor deze bibliotheek is geactiveerd.",
        }), 403

    if achievement_key not in ACHIEVEMENT_BY_KEY:
        return jsonify({"status": "fail", "message": "Onbekende prestatie"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404

        if request.method == "POST":
            award(library, user_uuid, [achievement_key])
            sync_badge_achievement(library, user_uuid)
            return jsonify({"status": "success", "message": "Prestatie toegekend"}), 200

        revoke(library, user_uuid, [achievement_key])
        return jsonify({"status": "success", "message": "Prestatie ingetrokken"}), 200
    except Exception:
        logger.exception("Database error bij manage_member_achievement")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/members/<user_uuid>/xp", methods=["POST"])
@limiter.limit("20 per minute")
def manage_member_xp(user_uuid):
    """Laat de eigenaar of super-eigenaar XP toevoegen of afnemen."""
    library = session.get("library")
    if not library or not is_allowed_to("owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    if not subscription_allows("xp"):
        return jsonify({
            "status": "fail",
            "message": "XP is een betaalde add-on die niet voor deze bibliotheek is geactiveerd.",
        }), 403

    data = request.get_json(silent=True) or {}
    try:
        amount = int(data.get("amount"))
    except (TypeError, ValueError):
        return jsonify({"status": "fail", "message": "Ongeldig XP-bedrag"}), 400
    if amount == 0 or not (-1000 <= amount <= 1000):
        return jsonify({"status": "fail", "message": "Bedrag moet niet-nul zijn en tussen -1000 en 1000 liggen."}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404

        add_xp_log(library, user_uuid, amount, "handmatig")
        progress = get_level_progress(total_xp(library, user_uuid))
        return jsonify({
            "status": "success",
            "message": "XP toegevoegd" if amount > 0 else "XP ingetrokken",
            "progress": progress,
        }), 200
    except Exception:
        logger.exception("Database error bij manage_member_xp")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/members/<user_uuid>/xp-boost", methods=["POST"])
@limiter.limit("20 per minute")
def manage_member_xp_boost(user_uuid):
    """Laat de eigenaar of super-eigenaar een XP-boost aan een lid geven."""
    library = session.get("library")
    if not library or not is_allowed_to("owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    if not subscription_allows("xp"):
        return jsonify({
            "status": "fail",
            "message": "XP is een betaalde add-on die niet voor deze bibliotheek is geactiveerd.",
        }), 403

    data = request.get_json(silent=True) or {}
    try:
        multiplier = int(data.get("multiplier"))
    except (TypeError, ValueError):
        return jsonify({"status": "fail", "message": "Ongeldige multiplier"}), 400
    if not (2 <= multiplier <= 10):
        return jsonify({"status": "fail", "message": "Multiplier moet tussen 2 en 10 liggen."}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404

        new_mult = add_xp_boost(library, user_uuid, multiplier, "handmatig")
        active = get_active_boost(library, user_uuid)
        progress = get_level_progress(total_xp(library, user_uuid))
        return jsonify({
            "status": "success",
            "message": "XP-boost toegekend",
            "multiplier": new_mult,
            "expires_at": active["expires_at"].isoformat() if active else None,
            "progress": progress,
        }), 200
    except Exception:
        logger.exception("Database error bij manage_member_xp_boost")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
