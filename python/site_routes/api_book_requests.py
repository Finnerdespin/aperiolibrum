"""Boek-aanvragen: indienen, stemmen, status beheren en verwijderen.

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
from python.moderation_queue import moderate_and_queue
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
@api_routes.route("/api/book-requests", methods=["POST"])
@limiter.limit("10 per minute")
def create_book_request():
    if not logged_in():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 401
    library = session.get("library")
    if not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Boek aanvragen is niet beschikbaar voor dit abonnement"}), 403

    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    author = (payload.get("author") or "").strip()
    if len(title) < 2:
        return jsonify({"status": "fail", "message": "Geef minimaal een titel mee"}), 400
    if len(title) > 200 or len(author) > 200:
        return jsonify({"status": "fail", "message": "Titel of auteur is te lang"}), 400

    request_uuid = None
    try:
        rows = sql_command(
            sql.SQL(
                "INSERT INTO {0} (title, author, requested_by) VALUES (%s, %s, %s) RETURNING uuid"
            ).format(find_table("book_requests", library)),
            (title, author, session.get("user")),
        )
        request_uuid = rows[0][0] if rows else None
    except Exception:
        logger.exception("Database error bij create_book_request")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    # AI-moderatie van titel + auteur; verdachte aanvragen blijven staan maar
    # komen in de wachtrij voor de super_owner.
    if request_uuid is not None:
        combined = f"{title} — {author}" if author else title
        moderate_and_queue(
            library=library,
            entity_type="book_request",
            entity_id=str(request_uuid),
            message=combined,
            author_uuid=session.get("user"),
            entity_label=title,
        )

    return jsonify({"status": "success", "message": "Aanvraag toegevoegd"}), 200

@csrf.exempt
@api_routes.route("/api/book-requests/<request_uuid>/vote", methods=["POST", "DELETE"])
@limiter.limit("20 per 10 minutes")
def toggle_book_request_vote(request_uuid):
    if not logged_in():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 401
    library = session.get("library")
    if not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Boek aanvragen is niet beschikbaar voor dit abonnement"}), 403

    user_uuid = session.get("user")
    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("book_requests", library)),
            (request_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Aanvraag niet gevonden"}), 404

        if request.method == "POST":
            sql_execute(
                sql.SQL("INSERT INTO {0} (request_uuid, user_uuid) VALUES (%s, %s) ON CONFLICT DO NOTHING").format(
                    find_table("book_request_votes", library)
                ),
                (request_uuid, user_uuid),
            )
            return jsonify({"status": "success", "message": "Gestemd"}), 200

        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE request_uuid = %s AND user_uuid = %s").format(
                find_table("book_request_votes", library)
            ),
            (request_uuid, user_uuid),
        )
        return jsonify({"status": "success", "message": "Stem ingetrokken"}), 200
    except Exception:
        logger.exception("Database error bij toggle_book_request_vote")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/book-requests/<request_uuid>/status", methods=["POST"])
@limiter.limit("30 per minute")
def update_book_request_status(request_uuid):
    if not logged_in() or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    library = session.get("library")
    if not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Boek aanvragen is niet beschikbaar voor dit abonnement"}), 403

    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("open", "gekocht", "geweigerd"):
        return jsonify({"status": "fail", "message": "Ongeldige status"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("book_requests", library)),
            (request_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Aanvraag niet gevonden"}), 404

        sql_execute(
            sql.SQL("UPDATE {0} SET status = %s WHERE uuid = %s").format(find_table("book_requests", library)),
            (status, request_uuid),
        )
        return jsonify({"status": "success", "message": "Status bijgewerkt"}), 200
    except Exception:
        logger.exception("Database error bij update_book_request_status")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@csrf.exempt
@api_routes.route("/api/book-requests/<request_uuid>", methods=["DELETE"])
@limiter.limit("30 per minute")
def delete_book_request(request_uuid):
    if not logged_in():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 401
    library = session.get("library")
    if not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Boek aanvragen is niet beschikbaar voor dit abonnement"}), 403

    user_uuid = session.get("user")
    try:
        rows = sql_command(
            sql.SQL("SELECT requested_by FROM {0} WHERE uuid = %s").format(find_table("book_requests", library)),
            (request_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Aanvraag niet gevonden"}), 404

        is_own = str(rows[0][0]) == user_uuid
        if not (is_own or is_allowed_to("admin")):
            return jsonify({"status": "fail", "message": "Je mag deze aanvraag niet verwijderen"}), 403

        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE request_uuid = %s").format(
                find_table("book_request_votes", library)
            ),
            (request_uuid,),
        )
        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(
                find_table("book_requests", library)
            ),
            (request_uuid,),
        )
        return jsonify({"status": "success", "message": "Aanvraag verwijderd"}), 200
    except Exception:
        logger.exception("Database error bij delete_book_request")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
