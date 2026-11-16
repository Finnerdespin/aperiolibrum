"""Boek-tags (Koha-inspired): taggen en filteren."""

from flask import jsonify, request, session

from python.sql_utils import *
from python.utils import *
from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


@api_routes.route("/api/books/<book_uuid>/tags", methods=["GET"])
def list_book_tags(book_uuid):
    library = session.get("library")
    if not library:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        rows = sql_command(
            sql.SQL("""SELECT t.name FROM {0} bt JOIN {1} t ON t.id = bt.tag_id
                       WHERE bt.book_uuid = %s ORDER BY t.name""").format(
                sql.Identifier("books", library + "_book_tags"),
                sql.Identifier("books", library + "_tags"),
            ),
            (book_uuid,),
        )
        return jsonify({"status": "success", "tags": [r[0] for r in (rows or [])]}), 200
    except Exception:
        logger.exception("Database error bij list_book_tags")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/books/<book_uuid>/tags", methods=["POST"])
@csrf.exempt
def add_book_tag(book_uuid):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip().lower()
    if not name:
        return jsonify({"status": "fail", "message": "Tag verplicht"}), 400
    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (name) VALUES (%s) ON CONFLICT (name) DO NOTHING").format(
                sql.Identifier("books", library + "_tags")
            ),
            (name,),
        )
        rows = sql_command(
            sql.SQL("SELECT id FROM {0} WHERE name = %s").format(
                sql.Identifier("books", library + "_tags")
            ),
            (name,),
        )
        tag_id = rows[0][0]
        sql_execute(
            sql.SQL("INSERT INTO {0} (book_uuid, tag_id) VALUES (%s, %s) ON CONFLICT DO NOTHING").format(
                sql.Identifier("books", library + "_book_tags")
            ),
            (book_uuid, tag_id),
        )
        return jsonify({"status": "success", "tag": name}), 200
    except Exception:
        logger.exception("Database error bij add_book_tag")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
