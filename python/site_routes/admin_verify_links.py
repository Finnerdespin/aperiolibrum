"""Beheer van `public.verify_links` (eenmalige verificatielinks).

De link zelf wijst naar de **hoofdbapp** (`/secret_settings/<token>`); het
portaal genereert en beheert ze. Zet `MAIN_APP_URL` in de omgeving (bv.
https://aperiolibrum.com) zodat de juiste origin in de link komt.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone

from psycopg import sql

from flask import jsonify, request

from python.db import db_query, db_execute, find_table
from python.utils import full_name_sql
from python.audit import log_event
from python.utils import admin_required
from ._shared import api_routes, limiter, logger

VERIFY_LINK_EXPIRY_DAYS = 7


def _main_app_url():
    url = (os.getenv("MAIN_APP_URL") or "").rstrip("/")
    if url and not url.startswith("http"):
        url = "https://" + url
    return url


@api_routes.route("/api/admin/verify-links", methods=["GET"])
@admin_required
def list_verify_links():
    try:
        rows = db_query(
            "SELECT token, library, user_uuid, created_at, used_at, expires_at "
            "FROM public.verify_links ORDER BY created_at DESC LIMIT 500"
        )
    except Exception:
        logger.exception("Database error bij list_verify_links")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    # Naam per (library, user) opzoeken — één query per bibliotheek.
    names = {}
    for lib in {r[1] for r in rows}:
        try:
            urows = db_query(
                sql.SQL("SELECT uuid, {0} FROM {1}").format(full_name_sql(), find_table("db_users", lib))
            )
            for uu, nm in urows:
                names[(lib, str(uu))] = nm
        except Exception:
            logger.exception("Kon namen van %s niet ophalen", lib)

    links = [
        {
            "token": r[0],
            "library": r[1],
            "user_uuid": str(r[2]),
            "user_name": names.get((r[1], str(r[2])), ""),
            "created_at": r[3].isoformat() if r[3] else None,
            "used_at": r[4].isoformat() if r[4] else None,
            "expires_at": r[5].isoformat() if r[5] else None,
        }
        for r in rows
    ]
    return jsonify({"status": "success", "links": links}), 200


@api_routes.route("/api/admin/verify-links/create", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
def create_verify_link():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens."}), 400

    try:
        rows = db_query(
            sql.SQL("SELECT hashed_password FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Persoon niet gevonden."}), 404
        hp = rows[0][0]
        if not hp or str(hp).strip() in ("", "NULL"):
            return jsonify({"status": "fail", "message": "Dit account heeft geen wachtwoord."}), 400

        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(days=VERIFY_LINK_EXPIRY_DAYS)
        db_execute(
            "INSERT INTO public.verify_links (token, library, user_uuid, expires_at) VALUES (%s, %s, %s, %s)",
            (token, library, user_uuid, expires),
        )
    except Exception:
        logger.exception("Database error bij create_verify_link")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    path = f"/secret_settings/{token}"
    base = _main_app_url()
    url = f"{base}{path}" if base else path
    log_event("verify_link.create", target_library=library, detail=user_uuid)
    return jsonify({"status": "success", "url": url, "token": token, "expires_days": VERIFY_LINK_EXPIRY_DAYS}), 200


@api_routes.route("/api/admin/verify-links/delete", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def delete_verify_link():
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()
    if not token:
        return jsonify({"status": "fail", "message": "Geen token opgegeven."}), 400

    try:
        db_execute("DELETE FROM public.verify_links WHERE token = %s", (token,))
    except Exception:
        logger.exception("Database error bij delete_verify_link")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("verify_link.delete", detail=token[:8])
    return jsonify({"status": "success", "message": "Verwijderd."}), 200
