"""Beheer van `public.bug_report_labels` (labels in de bug-melder).

De hoofdbapp leest deze tabel (`python/bug_reports.py`) in plaats van het oude
JSON-bestand. De tabel wordt geseed vanuit `python/bootstrap.py`.
"""
from flask import jsonify, request

from python.db import db_query, db_execute
from python.audit import log_event
from python.utils import admin_required
from ._shared import api_routes, limiter, logger


@api_routes.route("/api/admin/bug-labels", methods=["GET"])
@admin_required
def list_bug_labels():
    try:
        rows = db_query("SELECT id, name, color, git_name, sort_order FROM public.bug_report_labels ORDER BY sort_order, id")
        labels = [
            {"id": r[0], "name": r[1], "color": r[2], "git_name": r[3], "sort_order": r[4]}
            for r in rows
        ]
        return jsonify({"status": "success", "labels": labels}), 200
    except Exception:
        logger.exception("Database error bij list_bug_labels")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/admin/bug-labels/upsert", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def upsert_bug_label():
    data = request.get_json(silent=True) or {}
    label_id = data.get("id")
    name = (data.get("name") or "").strip()
    color = (data.get("color") or "").strip().lstrip("#").lower() or "ededed"
    git_name = (data.get("git_name") or "").strip() or None
    sort_order = data.get("sort_order")
    try:
        sort_order = int(sort_order) if sort_order not in (None, "") else 0
    except (TypeError, ValueError):
        sort_order = 0

    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht."}), 400
    if len(color) != 6 or any(c not in "0123456789abcdef" for c in color):
        return jsonify({"status": "fail", "message": "Kleur moet een hex-waarde zijn (bv. d73a4a)."}), 400

    try:
        if label_id:
            db_execute(
                "UPDATE public.bug_report_labels SET name = %s, color = %s, git_name = %s, sort_order = %s WHERE id = %s",
                (name, color, git_name, sort_order, label_id),
            )
        else:
            db_execute(
                "INSERT INTO public.bug_report_labels (name, color, git_name, sort_order) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (name) DO UPDATE SET color = EXCLUDED.color, git_name = EXCLUDED.git_name, sort_order = EXCLUDED.sort_order",
                (name, color, git_name, sort_order),
            )
    except Exception:
        logger.exception("Database error bij upsert_bug_label")
        return jsonify({"status": "fail", "message": "Opslaan mislukt (naam moet uniek zijn)."}), 500

    log_event("bug_label.upsert", detail=name)
    return jsonify({"status": "success", "message": "Opgeslagen."}), 200


@api_routes.route("/api/admin/bug-labels/delete", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def delete_bug_label():
    data = request.get_json(silent=True) or {}
    label_id = data.get("id")
    if not label_id:
        return jsonify({"status": "fail", "message": "Geen label opgegeven."}), 400

    try:
        db_execute("DELETE FROM public.bug_report_labels WHERE id = %s", (label_id,))
    except Exception:
        logger.exception("Database error bij delete_bug_label")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("bug_label.delete", detail=str(label_id))
    return jsonify({"status": "success", "message": "Verwijderd."}), 200
