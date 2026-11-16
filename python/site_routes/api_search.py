"""Geavanceerd zoeken (Koha-inspired): multi-veld zoek met filters."""

from flask import jsonify, request, session

from python.sql_utils import *
from python.utils import *
from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


@api_routes.route("/api/books/search", methods=["GET"])
def advanced_search():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    q = (request.args.get("q") or "").strip()
    genre = (request.args.get("genre") or "").strip()
    state = (request.args.get("state") or "").strip()
    collection_status = (request.args.get("collection_status") or "").strip()

    try:
        parts = [sql.SQL("SELECT uuid, name, state, genre, cover_url, isbn, collection_status FROM {0} WHERE 1=1").format(find_table("books", library))]
        params = []
        if q:
            parts.append(sql.SQL(" AND (name ILIKE %s OR isbn ILIKE %s)"))
            params += [f"%{q}%", f"%{q}%"]
        if genre:
            parts.append(sql.SQL(" AND genre = %s"))
            params.append(genre)
        if state:
            parts.append(sql.SQL(" AND state = %s"))
            params.append(state)
        if collection_status:
            parts.append(sql.SQL(" AND collection_status = %s"))
            params.append(collection_status)
        parts.append(sql.SQL(" ORDER BY name LIMIT 100"))
        query = sql.Composed(parts)
        rows = sql_command(query, tuple(params))
        items = [
            {"uuid": str(r[0]), "name": r[1], "state": r[2], "genre": r[3],
             "cover_url": r[4], "isbn": r[5], "collection_status": r[6] or "active"}
            for r in (rows or [])
        ]
        return jsonify({"status": "success", "books": items, "count": len(items)}), 200
    except Exception:
        logger.exception("Database error bij advanced_search")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
