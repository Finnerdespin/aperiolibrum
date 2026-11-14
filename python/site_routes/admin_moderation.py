"""Beheer van de moderatiewachtrij (`public.moderation_queue`).

De hoofdbapp vult de wachtrij met AI-gemarkeerde inhoud (profieltekst,
boekaanbevelingen, boekaanvragen, bugmeldingen) en met meldingen van gebruikers.
Hier kijkt de super_owner ernaar en kiest `allow` (laten staan) of `block`
(verbergen/verwijderen).

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""
from datetime import datetime, timezone

from psycopg import sql

from flask import jsonify, session

from python.db import db_query, db_execute, find_table
from python.audit import log_event
from python.utils import admin_required
from ._shared import api_routes, limiter, logger

ENTITY_LABELS = {
    "book_recommendation": "Boekaanbeveling",
    "book_request": "Boekaanvraag",
    "user_bio": "Profieltekst",
    "bug_report": "Bugmelding",
}


def _resolve_user_names(rows):
    """Zoekt de display-namen van auteur/melder per bibliotheek op."""
    names = {}
    by_library = {}
    for r in rows:
        for uuid_val in (r["author_uuid"], r["reporter_uuid"]):
            if uuid_val:
                by_library.setdefault(r["library"], set()).add(uuid_val)

    for library, uuids in by_library.items():
        if not library:
            continue
        try:
            found = db_query(
                sql.SQL(
                    "SELECT uuid, trim(concat_ws(' ', first_name, last_name)) "
                    "FROM {0} WHERE uuid = ANY(%s)"
                ).format(find_table("db_users", library)),
                (list(uuids),),
            )
            for uuid_val, name in found:
                names[(library, str(uuid_val))] = name
        except Exception:
            logger.exception("Kon namen niet ophalen voor %s", library)
    return names


@api_routes.route("/api/admin/moderation", methods=["GET"])
@admin_required
def list_moderation_queue():
    """Toont alle openstaande (pending) moderatie-items."""
    try:
        rows = db_query(
            "SELECT id, created_at, library, entity_type, entity_id, entity_label, "
            "author_uuid, reporter_uuid, source, message, ai_action, ai_category, "
            "ai_severity, ai_toxicity, ai_reason "
            "FROM public.moderation_queue WHERE status = 'pending' ORDER BY created_at"
        )
    except Exception:
        logger.exception("Database error bij list_moderation_queue")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    as_dicts = [
        {
            "id": r[0], "created_at": r[1], "library": r[2],
            "entity_type": r[3], "entity_id": r[4], "entity_label": r[5],
            "author_uuid": r[6], "reporter_uuid": r[7], "source": r[8],
            "message": r[9], "ai_action": r[10], "ai_category": r[11],
            "ai_severity": r[12], "ai_toxicity": r[13], "ai_reason": r[14],
        }
        for r in rows
    ]
    names = _resolve_user_names(as_dicts)

    for item in as_dicts:
        item["entity_type_label"] = ENTITY_LABELS.get(item["entity_type"], item["entity_type"])
        item["author_name"] = names.get((item["library"], str(item["author_uuid"]))) or "Onbekend"
        item["reporter_name"] = (
            names.get((item["library"], str(item["reporter_uuid"]))) if item["reporter_uuid"] else None
        )
        if item.get("created_at"):
            item["created_at"] = item["created_at"].isoformat()
        item["author_uuid"] = str(item["author_uuid"]) if item["author_uuid"] else None
        item["reporter_uuid"] = str(item["reporter_uuid"]) if item["reporter_uuid"] else None

    return jsonify({"status": "success", "items": as_dicts}), 200


def _hide_entity(library, entity_type, entity_id):
    """Verbergt/verwijdert de geblokkeerde inhoud in het bibliotheek-schema."""
    if not library or not entity_id:
        return
    if entity_type == "book_recommendation":
        db_execute(
            sql.SQL("DELETE FROM {0} WHERE id = %s").format(
                find_table("book_recommendations", library)
            ),
            (entity_id,),
        )
    elif entity_type == "book_request":
        db_execute(
            sql.SQL("DELETE FROM {0} WHERE request_uuid = %s").format(
                find_table("book_request_votes", library)
            ),
            (entity_id,),
        )
        db_execute(
            sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(
                find_table("book_requests", library)
            ),
            (entity_id,),
        )
    elif entity_type == "user_bio":
        db_execute(
            sql.SQL("UPDATE {0} SET bio = NULL WHERE uuid = %s").format(
                find_table("db_users", library)
            ),
            (entity_id,),
        )
    # 'bug_report': het issue staat op GitHub en is daar al zichtbaar voor de
    # maintainers; er is niets in de app te verbergen.


def _review(queue_id, new_status):
    """Verwerkt één moderatiebeslissing (toestaan/blokkeren)."""
    rows = db_query(
        "SELECT library, entity_type, entity_id, status "
        "FROM public.moderation_queue WHERE id = %s",
        (queue_id,),
    )
    if not rows:
        return jsonify({"status": "fail", "message": "Item niet gevonden."}), 404

    library, entity_type, entity_id, current_status = rows[0]
    if current_status != "pending":
        return jsonify({"status": "fail", "message": "Dit item is al beoordeeld."}), 409

    reviewer = session.get("user")
    now = datetime.now(timezone.utc)
    blocked = new_status == "blocked"

    try:
        db_execute(
            "UPDATE public.moderation_queue "
            "SET status = %s, reviewed_at = %s, reviewed_by = %s WHERE id = %s",
            (new_status, now, reviewer, queue_id),
        )
    except Exception:
        logger.exception("Database error bij moderatiebeslissing %s", queue_id)
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if blocked:
        try:
            _hide_entity(library, entity_type, entity_id)
        except Exception:
            # De beslissing staat al vast; het verbergen is best-effort.
            logger.exception(
                "Kon geblokkeerde inhoud niet verbergen (%s #%s)", entity_type, entity_id
            )

    log_event(
        f"moderation.{'block' if blocked else 'allow'}",
        target_library=library,
        detail=f"queue#{queue_id} ({entity_type}#{entity_id}) -> {new_status}",
    )
    message = "Inhoud geblokkeerd." if blocked else "Inhoud goedgekeurd."
    return jsonify({"status": "success", "message": message}), 200


@api_routes.route("/api/admin/moderation/<int:queue_id>/allow", methods=["POST"])
@limiter.limit("120 per minute")
@admin_required
def moderation_allow(queue_id):
    return _review(queue_id, "allowed")


@api_routes.route("/api/admin/moderation/<int:queue_id>/block", methods=["POST"])
@limiter.limit("120 per minute")
@admin_required
def moderation_block(queue_id):
    return _review(queue_id, "blocked")
