"""Barcode-bridge: een telefoon koppelen en gescande barcodes doorsturen.

De desktop toont een zescijferige koppelcode; de (niet-ingelogde) telefoon
wisselt die code voor een apparaat-token. Scans worden in globale tabellen
bewaard en door /books/ en /kiosk/ opgehaald via `GET /api/barcode/pending`.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""
import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from flask import current_app, has_app_context, jsonify, request

from python.sql_utils import *
from python.utils import *

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *

PAIRING_LIFETIME_HOURS = 24
MAX_SCAN_TEXT_LEN = 128
MAX_DEVICE_NAME_LEN = 80
MAX_PENDING_SCANS = 100
SCAN_TEXT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,127}$")
SCAN_FORMAT_RE = re.compile(r"^[A-Za-z0-9_-]{0,20}$")

PAIRINGS = sql.Identifier("public", "barcode_pairings")
SCANS = sql.Identifier("public", "barcode_scans")


def _secret_key():
    """SECRET_KEY uit de app-config (of omgeving, voor standalone gebruik)."""
    if has_app_context():
        config_key = current_app.config.get("SECRET_KEY")
        if config_key:
            return config_key
    return os.getenv("SECRET_KEY") or ""


def _token_hash(token):
    """SHA256(SECRET_KEY + token); alleen de hash staat in de database."""
    secret = _secret_key()
    if not secret:
        raise RuntimeError("SECRET_KEY ontbreekt voor de barcode-bridge")
    return hashlib.sha256((secret + token).encode("utf-8")).hexdigest()


def _require_bridge():
    """Geeft ((library, user_uuid), None) of (None, foutrespons)."""
    if not logged_in():
        return None, (jsonify({"status": "fail", "message": "Geen toegang"}), 401)
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return None, (jsonify({"status": "fail", "message": "Geen toegang"}), 401)
    if session.get("user_role") not in BOOK_MANAGE_ROLES:
        return None, (jsonify({"status": "fail", "message": "Geen toegang"}), 403)
    if not subscription_allows("barcode_bridge", library):
        return None, (jsonify({"status": "fail", "message": "Add-on niet actief"}), 403)
    return (library, user_uuid), None


@api_routes.route("/api/barcode/pairing", methods=["POST"])
@limiter.limit("10 per minute")
def barcode_create_pairing():
    """Maakt een nieuwe koppelcode (24 u) en vervangt eerdere koppelingen."""
    ctx, err = _require_bridge()
    if err:
        return err
    library, user_uuid = ctx

    code = f"{secrets.randbelow(1_000_000):06d}"
    # Eenmalig bootstrap-token: de telefoon krijgt bij het koppelen een nieuw
    # apparaat-token en laat de hash daarvan opslaan.
    bootstrap_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=PAIRING_LIFETIME_HOURS)
    pairing_id = str(uuid4())
    user_name = str(session.get("user_name") or "").strip()[:MAX_DEVICE_NAME_LEN] or None

    try:
        sql_transaction([
            (
                sql.SQL(
                    "UPDATE {} SET revoked_at = now() "
                    "WHERE library = %s AND user_uuid = %s AND revoked_at IS NULL"
                ).format(PAIRINGS),
                (library, user_uuid),
            ),
            (
                sql.SQL(
                    "INSERT INTO {} (id, code, token_hash, library, user_uuid, user_name, expires_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)"
                ).format(PAIRINGS),
                (pairing_id, code, _token_hash(bootstrap_token), library, user_uuid, user_name, expires_at),
            ),
        ])
    except Exception:
        logger.exception("Database error bij barcode_create_pairing")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({
        "status": "success",
        "code": code,
        "token": bootstrap_token,
        "expires_at": expires_at.isoformat(),
    }), 200


@api_routes.route("/api/barcode/pairing", methods=["GET"])
@limiter.limit("60 per minute")
def barcode_get_pairing():
    """Geeft de actieve koppelcode en vervaltijd van deze gebruiker terug."""
    ctx, err = _require_bridge()
    if err:
        return err
    library, user_uuid = ctx
    try:
        rows = sql_command(
            sql.SQL(
                "SELECT code, expires_at FROM {} "
                "WHERE library = %s AND user_uuid = %s AND revoked_at IS NULL AND expires_at > now() "
                "ORDER BY created_at DESC LIMIT 1"
            ).format(PAIRINGS),
            (library, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij barcode_get_pairing")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    pairing = None
    if rows:
        pairing = {
            "code": rows[0][0],
            "expires_at": rows[0][1].isoformat() if rows[0][1] else None,
        }
    return jsonify({"status": "success", "pairing": pairing}), 200


@api_routes.route("/api/barcode/pairing/revoke", methods=["POST"])
@limiter.limit("10 per minute")
def barcode_revoke_pairing():
    """Herroept alle actieve koppelingen van deze gebruiker."""
    ctx, err = _require_bridge()
    if err:
        return err
    library, user_uuid = ctx
    try:
        revoked = sql_execute(
            sql.SQL(
                "UPDATE {} SET revoked_at = now() "
                "WHERE library = %s AND user_uuid = %s AND revoked_at IS NULL"
            ).format(PAIRINGS),
            (library, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij barcode_revoke_pairing")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "revoked": revoked}), 200


@csrf.exempt
@api_routes.route("/api/barcode/pair", methods=["POST"])
@limiter.limit("6 per minute")
def barcode_pair_device():
    """Wisselt een koppelcode voor een apparaat-token (telefoon, niet ingelogd).

    Het optionele `token` is het bootstrap-token van `/api/barcode/pairing`
    (bijvoorbeeld uit een QR-code); als het meegestuurd wordt, moet het kloppen.
    Bij succes wordt de hash vervangen door die van het nieuwe apparaat-token:
    dus een ouder apparaat verliest meteen zijn toegang.
    """
    data = request.get_json(silent=True) or {}
    code = str(data.get("code") or "").strip()
    if not re.fullmatch(r"\d{6}", code):
        return jsonify({"status": "fail", "message": "Ongeldige koppelcode"}), 400
    device_name = str(data.get("device_name") or "").strip()[:MAX_DEVICE_NAME_LEN] or None
    bootstrap_token = str(data.get("token") or "").strip()
    if not bootstrap_token:
        return jsonify({"status": "fail", "message": "Koppeltoken ontbreekt"}), 400

    try:
        bootstrap_hash = _token_hash(bootstrap_token)
    except RuntimeError:
        logger.exception("SECRET_KEY ontbreekt bij barcode_pair_device")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    try:
        rows = sql_command(
            sql.SQL(
                "SELECT id, token_hash, expires_at FROM {} "
                "WHERE code = %s AND revoked_at IS NULL AND expires_at > now() "
                "ORDER BY created_at DESC LIMIT 1"
            ).format(PAIRINGS),
            (code,),
        )
    except Exception:
        logger.exception("Database error bij barcode_pair_device")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Ongeldige of verlopen koppelcode"}), 404
    if not hmac.compare_digest(bootstrap_hash, rows[0][1]):
        return jsonify({"status": "fail", "message": "Ongeldige koppeltoken"}), 403

    device_token = secrets.token_urlsafe(32)
    try:
        updated = sql_command(
            sql.SQL(
                "UPDATE {} SET token_hash = %s, last_seen_at = now(), "
                "user_name = COALESCE(%s, user_name) "
                "WHERE id = %s AND revoked_at IS NULL AND expires_at > now() "
                "AND token_hash = %s "
                "RETURNING id, expires_at"
            ).format(PAIRINGS),
            (_token_hash(device_token), device_name, rows[0][0], bootstrap_hash),
        )
    except Exception:
        logger.exception("Database error bij barcode_pair_device (token opslaan)")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not updated:
        return jsonify({"status": "fail", "message": "Ongeldige of verlopen koppelcode"}), 404

    return jsonify({
        "status": "success",
        "token": device_token,
        "expires_at": updated[0][1].isoformat() if updated[0][1] else None,
    }), 200


@csrf.exempt
@api_routes.route("/api/barcode/ingest", methods=["POST"])
@limiter.limit("60 per minute")
def barcode_ingest_scan():
    """Slaat één gescande barcode op voor de gekoppelde telefoon."""
    data = request.get_json(silent=True) or {}
    token = str(data.get("token") or "").strip()
    text = str(data.get("text") or "").strip()
    scan_format = str(data.get("format") or "").strip()

    if not token or len(token) > 200:
        return jsonify({"status": "fail", "message": "Ongeldig apparaat-token"}), 401
    if not text or len(text) > MAX_SCAN_TEXT_LEN or not SCAN_TEXT_RE.fullmatch(text):
        return jsonify({"status": "fail", "message": "Ongeldige scan"}), 400
    if not SCAN_FORMAT_RE.fullmatch(scan_format):
        return jsonify({"status": "fail", "message": "Ongeldig barcodeformaat"}), 400

    try:
        token_hash = _token_hash(token)
    except RuntimeError:
        logger.exception("SECRET_KEY ontbreekt bij barcode_ingest_scan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    try:
        rows = sql_command(
            sql.SQL(
                "SELECT id FROM {} "
                "WHERE token_hash = %s AND revoked_at IS NULL AND expires_at > now()"
            ).format(PAIRINGS),
            (token_hash,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Ongeldig of verlopen apparaat"}), 401
        sql_transaction([
            (
                sql.SQL("INSERT INTO {} (pairing_id, text, format) VALUES (%s, %s, %s)").format(SCANS),
                (rows[0][0], text, scan_format or None),
            ),
            (
                sql.SQL("UPDATE {} SET last_seen_at = now() WHERE id = %s").format(PAIRINGS),
                (rows[0][0],),
            ),
        ])
    except Exception:
        logger.exception("Database error bij barcode_ingest_scan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success"}), 200


@api_routes.route("/api/barcode/pending", methods=["GET"])
@limiter.limit("120 per minute")
def barcode_pending_scans():
    """Haalt nieuwe scans op en claimt ze atomisch (exact één keer geleverd)."""
    ctx, err = _require_bridge()
    if err:
        return err
    library, user_uuid = ctx

    def claim(cur):
        cur.execute(
            sql.SQL(
                "SELECT s.id FROM {0} s "
                "JOIN {1} p ON p.id = s.pairing_id "
                "WHERE p.library = %s AND p.user_uuid = %s "
                "AND p.revoked_at IS NULL AND p.expires_at > now() "
                "AND s.delivered_at IS NULL "
                "ORDER BY s.id LIMIT %s"
            ).format(SCANS, PAIRINGS),
            (library, user_uuid, MAX_PENDING_SCANS),
        )
        scan_ids = [row[0] for row in cur.fetchall()]
        if not scan_ids:
            return []
        cur.execute(
            sql.SQL(
                "UPDATE {0} SET delivered_at = now() "
                "WHERE id = ANY(%s) AND delivered_at IS NULL "
                "RETURNING id, text, format, created_at"
            ).format(SCANS),
            (scan_ids,),
        )
        return [
            {
                "id": row[0],
                "text": row[1],
                "format": row[2],
                "created_at": row[3].isoformat() if row[3] else None,
            }
            for row in cur.fetchall()
        ]

    try:
        scans = sql_transaction_fn(claim)
    except Exception:
        logger.exception("Database error bij barcode_pending_scans")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "scans": scans}), 200
