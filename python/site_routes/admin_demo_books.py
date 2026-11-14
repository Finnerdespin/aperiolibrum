"""Beheer van `public.demo_books` (demoboeken op de landingspagina)."""
from flask import jsonify, request

from python.db import db_query, db_execute
from python.audit import log_event
from python.utils import admin_required
from ._shared import api_routes, limiter, logger

ALLOWED_STATES = ("available", "loaned", "reserved", "lost")


@api_routes.route("/api/admin/demo-books", methods=["GET"])
@admin_required
def list_demo_books():
    try:
        rows = db_query("SELECT uuid, name, genre, state FROM public.demo_books ORDER BY name")
        books = [{"uuid": str(r[0]), "name": r[1], "genre": r[2], "state": r[3]} for r in rows]
        return jsonify({"status": "success", "books": books, "states": list(ALLOWED_STATES)}), 200
    except Exception:
        logger.exception("Database error bij list_demo_books")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/admin/demo-books/create", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def create_demo_book():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    genre = (data.get("genre") or "").strip() or None
    state = (data.get("state") or "available").strip()

    if not name:
        return jsonify({"status": "fail", "message": "Titel is verplicht."}), 400
    if state not in ALLOWED_STATES:
        return jsonify({"status": "fail", "message": "Ongeldige status."}), 400

    try:
        db_execute("INSERT INTO public.demo_books (name, genre, state) VALUES (%s, %s, %s)", (name, genre, state))
    except Exception:
        logger.exception("Database error bij create_demo_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("demo_book.create", detail=name)
    return jsonify({"status": "success", "message": "Demoboek toegevoegd."}), 200


@api_routes.route("/api/admin/demo-books/update", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def update_demo_book():
    data = request.get_json(silent=True) or {}
    uuid = (data.get("uuid") or "").strip()
    name = (data.get("name") or "").strip()
    genre = (data.get("genre") or "").strip() or None
    state = (data.get("state") or "available").strip()

    if not uuid or not name:
        return jsonify({"status": "fail", "message": "Incomplete gegevens."}), 400
    if state not in ALLOWED_STATES:
        return jsonify({"status": "fail", "message": "Ongeldige status."}), 400

    try:
        db_execute("UPDATE public.demo_books SET name = %s, genre = %s, state = %s WHERE uuid = %s", (name, genre, state, uuid))
    except Exception:
        logger.exception("Database error bij update_demo_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("demo_book.update", detail=uuid)
    return jsonify({"status": "success", "message": "Opgeslagen."}), 200


@api_routes.route("/api/admin/demo-books/delete", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def delete_demo_book():
    data = request.get_json(silent=True) or {}
    uuid = (data.get("uuid") or "").strip()
    if not uuid:
        return jsonify({"status": "fail", "message": "Geen demoboek opgegeven."}), 400

    try:
        db_execute("DELETE FROM public.demo_books WHERE uuid = %s", (uuid,))
    except Exception:
        logger.exception("Database error bij delete_demo_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("demo_book.delete", detail=uuid)
    return jsonify({"status": "success", "message": "Verwijderd."}), 200
