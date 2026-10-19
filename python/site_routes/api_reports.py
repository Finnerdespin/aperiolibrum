"""Gebruikersrapporten: leden kunnen inhoud van anderen melden.

Gemelde inhoud komt in `public.moderation_queue` (bron `user`); de super_owner
beoordeelt ze in het administrator-portaal en kan de inhoud blokkeren.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import jsonify

from python.sql_utils import *
from python.utils import *

from python.moderation_queue import enqueue, already_reported

from ._shared import api_routes, csrf, limiter, logger

# Alleen inhoud die leden zelf kunnen zien, mag gemeld worden.
REPORTABLE = ("book_recommendation", "book_request")


@csrf.exempt
@api_routes.route("/api/report", methods=["POST"])
@limiter.limit("20 per minute")
def report_content():
    """Meldt één item (boekaanbeveling of boekaanvraag) aan de moderatie."""
    if not logged_in():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 401
    library = session.get("library")
    user_uuid = session.get("user")

    payload = request.get_json(silent=True) or {}
    entity_type = (payload.get("entity_type") or "").strip()
    entity_id = str(payload.get("entity_id") or "").strip()
    if entity_type not in REPORTABLE or not entity_id:
        return jsonify({"status": "fail", "message": "Ongeldige melding"}), 400

    if entity_type == "book_recommendation" and not subscription_allows("vrienden"):
        return jsonify({"status": "fail", "message": "Onbekende aanbeveling"}), 404
    if entity_type == "book_request" and not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Onbekende aanvraag"}), 404

    message = None
    author_uuid = None
    entity_label = None
    try:
        if entity_type == "book_recommendation":
            rows = sql_command(
                sql.SQL(
                    "SELECT sender_uuid, receiver_uuid, note FROM {0} WHERE id = %s"
                ).format(find_table("book_recommendations", library)),
                (entity_id,),
            )
            if not rows:
                return jsonify({"status": "fail", "message": "Aanbeveling niet gevonden"}), 404
            sender, receiver, note = rows[0]
            if str(user_uuid) not in (str(sender), str(receiver)):
                return jsonify({"status": "fail", "message": "Je kunt deze aanbeveling niet melden"}), 403
            message, author_uuid = note, sender
        else:  # book_request
            rows = sql_command(
                sql.SQL(
                    "SELECT title, author, requested_by FROM {0} WHERE uuid = %s"
                ).format(find_table("book_requests", library)),
                (entity_id,),
            )
            if not rows:
                return jsonify({"status": "fail", "message": "Aanvraag niet gevonden"}), 404
            title, author, requested_by = rows[0]
            entity_label = title
            message = f"{title} — {author}" if author else title
            author_uuid = requested_by
    except Exception:
        logger.exception("Database error bij report_content")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if already_reported(entity_type, entity_id, user_uuid):
        return jsonify({"status": "success", "message": "Je had dit al gemeld."}), 200

    enqueue(
        library=library,
        entity_type=entity_type,
        entity_id=entity_id,
        message=message,
        author_uuid=author_uuid,
        reporter_uuid=user_uuid,
        source="user",
        entity_label=entity_label,
    )
    return jsonify({"status": "success", "message": "Bedankt, we kijken ernaar."}), 200
