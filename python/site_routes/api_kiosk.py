"""Kiosk-API: boekcodes scannen, leden zoeken, leningen tonen en de kiosk ontgrendelen.

De daadwerkelijke uitlening/terugbrenging loopt via de bestaande
`POST /api/loans` en `POST /api/loans/<uuid>/return`, zodat reserveringen,
XP en prestaties ongewijzigd blijven werken.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import re
from datetime import date
from uuid import UUID

import bcrypt
from flask import jsonify

from python.sql_utils import *
from python.utils import *

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *
from python.settings import library_setting_str_list

def _require_kiosk():
    """Toegang tot de kiosk-endpoints: geeft (library, None) of (None, respons)."""
    if not logged_in():
        return None, (jsonify({"status": "fail", "message": "Geen toegang"}), 401)
    library = session.get("library")
    if not library or session.get("user_role") not in library_setting_str_list(library, "kiosk_roles", ["super_owner","owner","co-owner","admin"]):
        return None, (jsonify({"status": "fail", "message": "Geen toegang"}), 403)
    if not subscription_allows("kiosk"):
        return None, (jsonify({"status": "fail", "message": "Kiosk is niet beschikbaar"}), 403)
    return library, None


@api_routes.route("/api/kiosk/book")
@limiter.limit("120 per minute")
def kiosk_book_by_code():
    """Zoekt één boek op de gescande code, inclusief lener en reservatie."""
    library, err = _require_kiosk()
    if err:
        return err

    code = normalize_code(request.args.get("code", ""))
    if not code:
        return jsonify({"status": "fail", "message": "Geen code gescand"}), 400

    try:
        rows = sql_command(
            sql.SQL("""SELECT b.uuid, b.name, b.state, b.genre, b.cover_url, b.code,
                              l.due_date, {0}
                       FROM {1} b
                       LEFT JOIN {2} l ON l.book_uuid = b.uuid AND l.returned_at IS NULL
                       LEFT JOIN {3} u ON u.uuid = l.user_uuid
                       WHERE regexp_replace(UPPER(COALESCE(b.code, '')), '[^A-Z0-9]', '', 'g') = %s
                       LIMIT 1""").format(
                full_name_sql(),
                find_table("books", library),
                find_table("loans", library),
                find_table("db_users", library),
            ),
            (code,),
        )
    except Exception:
        logger.exception("Database error bij kiosk_book_by_code")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": f"Geen boek gevonden met code {code}"}), 404

    book_uuid, name, state, genre, cover_url, stored_code, due_date, borrower = rows[0]
    book = {
        "uuid": str(book_uuid),
        "name": name,
        "state": state,
        "genre": genre,
        "cover_url": cover_url or None,
        "code": stored_code or "",
        "due_date": due_date.isoformat() if due_date else None,
        "borrower": borrower,
        "reserved_for": None,
    }

    if state == "reserved":
        try:
            reserved = sql_command(
                sql.SQL("""SELECT {0}
                           FROM {1} r
                           JOIN {2} u ON u.uuid = r.user_uuid
                           WHERE r.book_uuid = %s AND r.status = 'active'
                           ORDER BY r.reserved_at LIMIT 1""").format(
                    full_name_sql(),
                    find_table("reservations", library),
                    find_table("db_users", library),
                ),
                (book_uuid,),
            )
            book["reserved_for"] = reserved[0][0] if reserved else None
        except Exception:
            logger.exception("Database error bij kiosk_book_by_code (reservatie)")

    return jsonify({"status": "success", "book": book})


@api_routes.route("/api/kiosk/books")
@limiter.limit("60 per minute")
def kiosk_books_search():
    """Zoekt boeken op titel, genre of code.

    Zonder barcode-scanner moet een lid een boek toch kunnen vinden; de
    kiosk zit achter dezelfde poortwachter als de andere kiosk-endpoints.
    """
    library, err = _require_kiosk()
    if err:
        return err

    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify({"status": "success", "books": []})

    code = normalize_code(q)
    try:
        rows = sql_command(
            sql.SQL("""SELECT b.uuid, b.name, b.genre, b.cover_url, b.code,
                              CASE WHEN l.book_uuid IS NOT NULL THEN 'loaned' ELSE b.state END,
                              l.due_date, {0}
                       FROM {1} b
                       LEFT JOIN {2} l ON l.book_uuid = b.uuid AND l.returned_at IS NULL
                       LEFT JOIN {3} u ON u.uuid = l.user_uuid
                       WHERE b.name ILIKE %s
                          OR COALESCE(b.genre, '') ILIKE %s
                          OR regexp_replace(UPPER(COALESCE(b.code, '')), '[^A-Z0-9]', '', 'g') = %s
                       ORDER BY b.name
                       LIMIT 12""").format(
                full_name_sql(),
                find_table("books", library),
                find_table("loans", library),
                find_table("db_users", library),
            ),
            (f"%{q}%", f"%{q}%", code),
        )
    except Exception:
        logger.exception("Database error bij kiosk_books_search")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    books = [
        {
            "uuid": str(r[0]),
            "name": r[1],
            "genre": r[2] or "",
            "cover_url": r[3] or None,
            "code": r[4] or "",
            "state": r[5],
            "due_date": r[6].isoformat() if r[6] else None,
            "borrower": r[7],
        }
        for r in rows
    ]
    return jsonify({"status": "success", "books": books})


@api_routes.route("/api/kiosk/members")
@limiter.limit("60 per minute")
def kiosk_members():
    """Zoekt leden op lidcode, e-mail of naam; een exacte code-match komt eerst."""
    library, err = _require_kiosk()
    if err:
        return err

    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify({"status": "success", "members": []})

    name_expr = full_name_sql()
    try:
        rows = sql_command(
            sql.SQL("""SELECT uuid, {0}, code, avatar_url, email
                       FROM {1}
                       WHERE UPPER(COALESCE(code, '')) = UPPER(%s)
                          OR email ILIKE %s
                          OR {0} ILIKE %s
                       ORDER BY (UPPER(COALESCE(code, '')) = UPPER(%s)) DESC, last_name, first_name
                       LIMIT 12""").format(name_expr, find_table("db_users", library)),
            (q, f"%{q}%", f"%{q}%", q),
        )
    except Exception:
        logger.exception("Database error bij kiosk_members")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    members = [
        {
            "uuid": str(r[0]),
            "name": r[1],
            "code": r[2] or "",
            "avatar_url": r[3] or None,
            "email": r[4] or None,
        }
        for r in rows
    ]
    return jsonify({"status": "success", "members": members})


@api_routes.route("/api/kiosk/members/<user_uuid>/loans")
@limiter.limit("60 per minute")
def kiosk_member_loans(user_uuid):
    """Geeft de openstaande leningen van één lid (voor de bevestigingskaart)."""
    library, err = _require_kiosk()
    if err:
        return err

    try:
        target = str(UUID(str(user_uuid)))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"status": "fail", "message": "Ongeldig lid"}), 400

    try:
        rows = sql_command(
            sql.SQL("""SELECT b.uuid, b.name, l.due_date
                       FROM {0} l
                       JOIN {1} b ON b.uuid = l.book_uuid
                       WHERE l.user_uuid = %s AND l.returned_at IS NULL
                       ORDER BY l.due_date NULLS LAST, b.name""").format(
                find_table("loans", library),
                find_table("books", library),
            ),
            (target,),
        )
    except Exception:
        logger.exception("Database error bij kiosk_member_loans")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    today = date.today()
    loans = [
        {
            "uuid": str(r[0]),
            "name": r[1],
            "due_date": r[2].isoformat() if r[2] else None,
            "overdue": bool(r[2] and r[2] < today),
        }
        for r in rows
    ]
    return jsonify({"status": "success", "count": len(loans), "loans": loans})


@csrf.exempt
@api_routes.route("/api/kiosk/unlock", methods=["POST"])
@limiter.limit("10 per minute")
def kiosk_unlock():
    """Controleert de bibliotheek-PIN; bij succes mag het kiosk-scherm verlaten worden."""
    library, err = _require_kiosk()
    if err:
        return err

    payload = request.get_json(silent=True) or {}
    pin = str(payload.get("pin") or "").strip()
    pattern = r"\d{%d,%d}" % (KIOSK_PIN_MIN_DIGITS, KIOSK_PIN_MAX_DIGITS)
    if not re.fullmatch(pattern, pin):
        return jsonify({
            "status": "fail",
            "message": f"De PIN bestaat uit {KIOSK_PIN_MIN_DIGITS} tot {KIOSK_PIN_MAX_DIGITS} cijfers.",
        }), 400

    try:
        rows = sql_command("SELECT kiosk_pin FROM all_dbs WHERE name_db = %s", (library,))
    except Exception:
        logger.exception("Database error bij kiosk_unlock")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    stored = rows[0][0] if rows and rows[0][0] else None
    if not stored:
        return jsonify({"status": "fail", "message": "Er is nog geen kiosk-PIN ingesteld."}), 400

    try:
        ok = bcrypt.checkpw(pin.encode("utf-8"), stored.encode("utf-8"))
    except ValueError:
        logger.exception("Ongeldige kiosk_hash in all_dbs.kiosk_pin")
        ok = False

    if not ok:
        return jsonify({"status": "fail", "message": "Verkeerde PIN."}), 403
    return jsonify({"status": "success"}), 200
