"""Verlanglijst en boekensuggesties voor lezers.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import jsonify
from python.sql_utils import *
from python.utils import *
from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


def _wl(library):
    return sql.Identifier("books", library + "_wishlist")

def _sg(library):
    return sql.Identifier("books", library + "_book_suggestions")


@csrf.exempt
@api_routes.route("/api/wishlist", methods=["GET"])
@limiter.limit("60 per minute")
def list_wishlist():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        rows = sql_command(
            sql.SQL("""SELECT w.id, w.book_uuid, b.name, b.code, w.added_at
                       FROM {0} w JOIN {1} b ON b.uuid = w.book_uuid
                       WHERE w.user_uuid = %s ORDER BY w.added_at DESC""").format(
                _wl(library), find_table("books", library)),
            (user_uuid,),
        )
        items = [{"id": r[0], "book_uuid": str(r[1]), "name": r[2], "code": r[3],
                  "added_at": r[4].isoformat() if r[4] else None} for r in rows]
    except Exception:
        logger.exception("Database error bij list_wishlist")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "items": items}), 200


@csrf.exempt
@api_routes.route("/api/wishlist/<book_uuid>", methods=["POST"])
@limiter.limit("30 per minute")
def add_to_wishlist(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        sql_command(
            sql.SQL("INSERT INTO {0} (user_uuid, book_uuid) VALUES (%s, %s) ON CONFLICT (user_uuid, book_uuid) DO NOTHING").format(_wl(library)),
            (user_uuid, book_uuid),
        )
    except Exception:
        logger.exception("Database error bij add_to_wishlist")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "message": "Toegevoegd aan verlanglijst"}), 200


@csrf.exempt
@api_routes.route("/api/wishlist/<book_uuid>", methods=["DELETE"])
@limiter.limit("30 per minute")
def remove_from_wishlist(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE user_uuid = %s AND book_uuid = %s").format(_wl(library)),
            (user_uuid, book_uuid),
        )
    except Exception:
        logger.exception("Database error bij remove_from_wishlist")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "message": "Verwijderd uit verlanglijst"}), 200


@csrf.exempt
@api_routes.route("/api/book-suggestions", methods=["GET"])
@limiter.limit("30 per minute")
def list_suggestions():
    library = session.get("library")
    role = session.get("user_role")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    is_admin = role in ("super_owner", "owner", "co-owner", "admin")
    try:
        if is_admin:
            rows = sql_command(
                sql.SQL("""SELECT s.id, s.user_uuid, {0}, s.title, s.author, s.note, s.status, s.created_at
                           FROM {1} s JOIN {2} u ON u.uuid = s.user_uuid
                           ORDER BY s.created_at DESC""").format(
                    full_name_sql(), _sg(library), find_table("db_users", library)),
            )
        else:
            rows = sql_command(
                sql.SQL("""SELECT s.id, s.user_uuid, {0}, s.title, s.author, s.note, s.status, s.created_at
                           FROM {1} s JOIN {2} u ON u.uuid = s.user_uuid
                           WHERE s.user_uuid = %s ORDER BY s.created_at DESC""").format(
                    full_name_sql(), _sg(library), find_table("db_users", library)),
                (user_uuid,),
            )
        items = [{"id": r[0], "user_uuid": str(r[1]), "user": r[2], "title": r[3],
                  "author": r[4], "note": r[5], "status": r[6],
                  "created_at": r[7].isoformat() if r[7] else None} for r in rows]
    except Exception:
        logger.exception("Database error bij list_suggestions")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "suggestions": items, "is_admin": is_admin}), 200


@csrf.exempt
@api_routes.route("/api/book-suggestions", methods=["POST"])
@limiter.limit("10 per minute")
def create_suggestion():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    author = (data.get("author") or "").strip() or None
    note = (data.get("note") or "").strip() or None
    if not title:
        return jsonify({"status": "fail", "message": "Titel is verplicht"}), 400
    if len(title) > 200:
        return jsonify({"status": "fail", "message": "Titel te lang"}), 400

    # dubbele suggestie herkenbaar maken
    try:
        dup = sql_command(
            sql.SQL("SELECT id FROM {0} WHERE LOWER(title) = LOWER(%s) AND LOWER(COALESCE(author,'')) = LOWER(COALESCE(%s,''))").format(_sg(library)),
            (title, author),
        )
        duplicate_of = dup[0][0] if dup else None

        sql_command(
            sql.SQL("INSERT INTO {0} (user_uuid, title, author, note) VALUES (%s, %s, %s, %s)").format(_sg(library)),
            (user_uuid, title, author, note),
        )
    except Exception:
        logger.exception("Database error bij create_suggestion")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    resp = {"status": "success", "message": "Suggestie ingediend"}
    if duplicate_of:
        resp["duplicate_of"] = duplicate_of
        resp["message"] = "Suggestie ingediend (mogelijk duplicaat van een eerdere suggestie)"
    return jsonify(resp), 200


@csrf.exempt
@api_routes.route("/api/book-suggestions/<int:suggestion_id>/status", methods=["POST"])
@limiter.limit("30 per minute")
def update_suggestion_status(suggestion_id):
    library = session.get("library")
    role = session.get("user_role")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    status = (data.get("status") or "").strip().lower()
    if status not in ("new", "reviewed", "handled"):
        return jsonify({"status": "fail", "message": "Ongeldige status"}), 400

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET status = %s, handled_by = %s, handled_at = now() WHERE id = %s").format(_sg(library)),
            (status, user_uuid, suggestion_id),
        )
    except Exception:
        logger.exception("Database error bij update_suggestion_status")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Status bijgewerkt"}), 200
