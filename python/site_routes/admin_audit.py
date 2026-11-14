"""Lezen van het beheer-auditlog (`public.admin_audit`).

`python/audit.py` schrijft hier best-effort elke beheersactie naartoe. Deze
route toont de laatste regels, optioneel gefilterd op bibliotheek.
"""
from psycopg import sql

from flask import jsonify, request

from python.db import db_query
from python.utils import admin_required
from ._shared import api_routes, logger


@api_routes.route("/api/admin/audit", methods=["GET"])
@admin_required
def list_admin_audit():
    library = (request.args.get("library") or "").strip()
    try:
        limit = int(request.args.get("limit") or 200)
    except (TypeError, ValueError):
        limit = 200
    limit = max(1, min(limit, 500))

    query = sql.SQL(
        "SELECT id, created_at, actor_library, actor_uuid, actor_name, action, "
        "target_library, detail FROM public.admin_audit"
    )
    params = []
    if library:
        query = sql.SQL("{0} WHERE actor_library = %s OR target_library = %s").format(query)
        params.extend([library, library])
    query = sql.SQL("{0} ORDER BY created_at DESC, id DESC LIMIT %s").format(query)
    params.append(limit)

    try:
        rows = db_query(query, tuple(params))
    except Exception:
        logger.exception("Database error bij list_admin_audit")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    entries = [
        {
            "id": r[0],
            "created_at": r[1].isoformat() if r[1] else None,
            "actor_library": r[2],
            "actor_uuid": str(r[3]) if r[3] else None,
            "actor_name": r[4],
            "action": r[5],
            "target_library": r[6],
            "detail": r[7],
        }
        for r in rows
    ]
    return jsonify({"status": "success", "entries": entries}), 200
