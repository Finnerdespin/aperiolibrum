"""Boeken: overzicht, unieke boekcode-suggestie en CRUD.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import hmac
import bcrypt
import json
import secrets
from uuid import uuid4
from flask import jsonify

from python.sql_utils import *
from python.utils import *
from python.utils import _save_session_user
from python.mail import send_email
from python.sql_commands import update_reserved_books, expire_reservations, EXPIRE_THROTTLE_SECONDS
from python.loan_notifications import notify_available_reservations, notify_loaned_reservation
from python.bug_reports import build_issue_body, clean_text, resolve_labels
from python.achievements import (
    ACHIEVEMENT_BY_KEY,
    award_welcome,
    award_after_lending,
    award_after_reservation,
    award_after_return,
    sync_badge_achievement,
    award,
    revoke,
    add_xp_log,
    total_xp,
    get_level_progress,
    add_xp_boost,
    get_active_boost,
    roll_login_boost,
    award_loan_xp,
)

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


@api_routes.route("/api/books/all")
def api_books_all():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    role = session.get("user_role")
    include_code = role in ("super_owner", "owner", "co-owner", "admin", "leerkracht")

    # Tags (Koha-inspiratie): per boek een lijst van tags
    tags_by_book = {}
    try:
        trows = sql_command(
            "SELECT book_uuid, tag FROM public.book_tags WHERE library = %s",
            (library,),
        )
        for tuuid, tag in trows:
            tags_by_book.setdefault(str(tuuid), []).append(tag)
    except Exception:
        logger.exception("Kon tags niet ophalen")

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, name, state, genre, code, cover_url, isbn, collection_status FROM {} ORDER BY name").format(find_table("books", library))
        )
        books = [{
            "uuid": str(r[0]),
            "name": r[1],
            "state": r[2],
            "genre": r[3],
            "cover_url": r[5] or None,
            "isbn": r[6] or None,
            "collection_status": r[7] or "active",
            "tags": tags_by_book.get(str(r[0]), []),
            **({"code": r[4]} if include_code else {}),
        } for r in rows]
    except Exception:
        logger.exception("Database error bij api_books_all (books fetch)")
        books = []

    try:
        genre_rows = sql_command(
            sql.SQL("SELECT name FROM {0} ORDER BY name").format(find_table("genres", library))
        )
        genres = [r[0] for r in genre_rows]
    except Exception:
        logger.exception("Database error bij api_books_all (genres fetch)")
        genres = []

    reservations = {}
    my_active = 0
    missed = 0

    try:
        expire_reservations(library, throttle_seconds=EXPIRE_THROTTLE_SECONDS)
    except Exception:
        logger.exception("Error bij expire_reservations in api_books_all")

    if books:
        try:
            rrows = sql_command(
                sql.SQL("""SELECT r.book_uuid, r.user_uuid, {0}
                           FROM {1} r
                           JOIN {2} u ON u.uuid = r.user_uuid
                           WHERE r.status = 'active'
                           ORDER BY r.reserved_at""").format(
                    full_name_sql(),
                    find_table("reservations", library),
                    find_table("db_users", library),
                )
            )
            for ruuid, ru, rname in rrows:
                reservations.setdefault(str(ruuid), []).append({"uuid": str(ru), "name": rname})
        except Exception:
            logger.exception("Database error bij api_books_all (reservations fetch)")

        try:
            count_rows = sql_command(
                sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND status = 'active'").format(
                    find_table("reservations", library)
                ),
                (user_uuid,),
            )
            my_active = count_rows[0][0] if count_rows and count_rows[0][0] else 0

            strike_rows = sql_command(
                sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
                (user_uuid,),
            )
            missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
        except Exception:
            logger.exception("Database error bij api_books_all (user status fetch)")

    for book in books:
        book["reservers"] = reservations.get(book["uuid"], [])
        book["reserved_by_me"] = any(r["uuid"] == user_uuid for r in book["reservers"])

    reserve_allowed = my_active < RESERVATION_MAX_ACTIVE and missed < RESERVATION_MAX_MISSED

    return jsonify({
        "books": books,
        "genres": genres,
        "reserve_allowed": reserve_allowed,
        "my_active": my_active,
        "missed": missed,
    })

def _book_code_exists(library, code, exclude_book_uuid=None):
    """Geeft True als een boekcode al voorkomt in de bibliotheek (optioneel eigen uuid uitsluiten)."""
    query = sql.SQL("SELECT 1 FROM {0} WHERE LOWER(code) = LOWER(%s)").format(find_table("books", library))
    params = [code]
    if exclude_book_uuid:
        query = query + sql.SQL(" AND uuid <> %s")
        params.append(exclude_book_uuid)
    return bool(sql_command(query, tuple(params)))

def _suggested_book_code(library, name, genre):
    """Berekent de automatisch voorgestelde boekcode volgens het ingestelde codesysteem."""
    code_system = "genre"
    custom_prefix = None
    try:
        rows = sql_command("SELECT book_code_system, book_code_custom_prefix FROM all_dbs WHERE name_db = %s", (library,))
        if rows and rows[0][0]:
            code_system = rows[0][0]
            custom_prefix = rows[0][1]
    except Exception:
        pass

    if code_system == "custom":
        return None
    if code_system == "custom_prefix" and custom_prefix:
        prefix = normalize_code(custom_prefix)
        if prefix:
            return f"{prefix}{next_code(find_table('books', library), prefix)}"
    if genre:
        if code_system == "initials":
            first = name.split()[0] if name else ""
            last = name.split()[-1] if name and len(name.split()) > 1 else first
            prefix = initials_code(first, last)
            if prefix:
                return f"{prefix}{next_code(find_table('books', library), prefix)}"
        else:
            prefix = genre_code_prefix(library, genre)
            if prefix:
                return f"{prefix}{next_code(find_table('books', library), prefix)}"
    return None

MAX_COVER_BYTES = 5 * 1024 * 1024
_COVER_SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)


def _detect_image_mime(data):
    """Bepaalt het afbeeldingstype aan de hand van de magic bytes (of None)."""
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    for signature, mime in _COVER_SIGNATURES:
        if data.startswith(signature):
            return mime
    return None


def _validated_cover(cover_file):
    """Leest en valideert een geüploade cover.

    Vertrouwt niet op het door de client opgegeven MIME-type: het type wordt
    bepaald uit de magic bytes en er geldt een maximale bestandsgrootte.
    Geeft (bytes, mime) terug, of (None, None) als het bestand onbruikbaar is.
    """
    if not cover_file or not cover_file.filename:
        return None, None
    img_bytes = cover_file.read(MAX_COVER_BYTES + 1)
    if not img_bytes or len(img_bytes) > MAX_COVER_BYTES:
        return None, None
    mime = _detect_image_mime(img_bytes)
    if not mime:
        return None, None
    return img_bytes, mime


@api_routes.route("/api/books/suggest-code", methods=["GET"])
def suggest_book_code():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    name = (request.args.get("name") or "").strip()
    genre = (request.args.get("genre") or "").strip() or None
    code = _suggested_book_code(library, name, genre)
    return jsonify({"status": "success", "code": code}), 200

@api_routes.route("/api/books", methods=["POST"])
def create_book():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or request.form
    name = (data.get("name") or "").strip()
    genre = (data.get("genre") or "").strip() or None
    code_override = (data.get("code") or "").strip() or None
    isbn = (data.get("isbn") or "").strip() or None
    cover_file = request.files.get("cover")
    if not name:
        return jsonify({"status": "fail", "message": "Titel is verplicht"}), 400

    code = None
    if code_override:
        code = normalize_code(code_override)
        if not code:
            return jsonify({"status": "fail", "message": "Ongeldige code"}), 400
        if _book_code_exists(library, code):
            return jsonify({"status": "fail", "message": f"Code '{code}' is al in gebruik in deze bibliotheek"}), 409
    else:
        code = _suggested_book_code(library, name, genre)

    book_uuid = str(uuid4())
    try:
        sql_transaction(
            [
                (sql.SQL("INSERT INTO {0} (uuid, name, genre, state, code, isbn) VALUES (%s, %s, %s, 'available', %s, %s)").format(find_table("books", library)), (book_uuid, name, genre, code, isbn)),
                (sql.SQL("UPDATE {0} SET number_of_books = number_of_books + 1 WHERE name = %s").format(find_table("genres", library)), (genre,)),
            ]
        )
    except Exception:
        logger.exception("Database error bij create_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if cover_file and cover_file.filename:
        try:
            from python.storage import upload_book_cover
            img_bytes, cover_mime = _validated_cover(cover_file)
            if img_bytes:
                public_url = upload_book_cover(book_uuid, img_bytes, cover_mime)
                sql_execute(
                    sql.SQL("UPDATE {0} SET cover_url = %s WHERE uuid = %s").format(find_table("books", library)),
                    (public_url, book_uuid),
                )
        except Exception:
            logger.exception("Cover verwerking mislukt voor %s", book_uuid)

    return jsonify({"status": "success", "message": "Boek toegevoegd"}), 200

@api_routes.route("/api/books/<book_uuid>", methods=["POST"])
def edit_book(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or request.form or {}
    cover_file = request.files.get("cover")
    new_name = (data.get("name") or "").strip()
    new_genre = (data.get("genre") or "").strip() or None
    new_isbn = (data.get("isbn") or "").strip() or None
    code_override = (data.get("code") or "").strip() or None
    if not new_name:
        return jsonify({"status": "fail", "message": "Titel is verplicht"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT genre FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        old_genre = rows[0][0]

        queries = []
        new_code = None
        code_changed = old_genre != new_genre or bool(code_override)
        if code_override:
            new_code = normalize_code(code_override)
            if not new_code:
                return jsonify({"status": "fail", "message": "Ongeldige code"}), 400
        elif old_genre != new_genre:
            new_code = _suggested_book_code(library, new_name, new_genre)

        if code_changed and new_code and _book_code_exists(library, new_code, exclude_book_uuid=book_uuid):
            return jsonify({"status": "fail", "message": f"Code '{new_code}' is al in gebruik in deze bibliotheek"}), 409

        if old_genre != new_genre:
            if old_genre:
                queries.append((sql.SQL("UPDATE {0} SET number_of_books = number_of_books - 1 WHERE name = %s").format(find_table("genres", library)), (old_genre,)))
            if new_genre:
                queries.append((sql.SQL("UPDATE {0} SET number_of_books = number_of_books + 1 WHERE name = %s").format(find_table("genres", library)), (new_genre,)))

        if code_changed:
            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s, genre = %s, code = %s, isbn = %s WHERE uuid = %s").format(find_table("books", library)), (new_name, new_genre, new_code, new_isbn, book_uuid))
            )
        elif old_genre != new_genre:
            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s, genre = %s, isbn = %s WHERE uuid = %s").format(find_table("books", library)), (new_name, new_genre, new_isbn, book_uuid))
            )
        else:
            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s, isbn = %s WHERE uuid = %s").format(find_table("books", library)), (new_name, new_isbn, book_uuid))
            )

        sql_transaction(queries)
    except Exception:
        logger.exception("Database error bij edit_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if cover_file and cover_file.filename:
        try:
            from python.storage import upload_book_cover
            img_bytes, cover_mime = _validated_cover(cover_file)
            if img_bytes:
                public_url = upload_book_cover(book_uuid, img_bytes, cover_mime)
                sql_execute(
                    sql.SQL("UPDATE {0} SET cover_url = %s WHERE uuid = %s").format(find_table("books", library)),
                    (public_url, book_uuid),
                )
        except Exception:
            logger.exception("Cover verwerking mislukt voor %s", book_uuid)

    return jsonify({"status": "success", "message": "Boek bewerkt"}), 200

@api_routes.route("/api/books/<book_uuid>", methods=["DELETE"])
def delete_book(book_uuid):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        rows = sql_command(
            sql.SQL("SELECT genre FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        genre = rows[0][0]

        queries = [
            (sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(find_table("books", library)), (book_uuid,)),
        ]
        if genre:
            queries.append(
                (sql.SQL("UPDATE {0} SET number_of_books = number_of_books - 1 WHERE name = %s").format(find_table("genres", library)), (genre,))
            )
        sql_transaction(queries)
    except Exception:
        logger.exception("Database error bij delete_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    try:
        from python.storage import delete_book_cover
        delete_book_cover(book_uuid)
    except Exception:
        logger.exception("Cover-opschoning mislukt bij delete_book")

    return jsonify({"status": "success", "message": "Boek verwijderd"}), 200


@api_routes.route("/api/books/<book_uuid>/collection-status", methods=["POST"])
@limiter.limit("30 per minute")
def update_collection_status(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip().lower()
    note = (data.get("note") or "").strip() or None
    allowed = {"active", "damaged", "lost", "withdrawn"}
    if new_status not in allowed:
        return jsonify({"status": "fail", "message": "Ongeldige status"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT collection_status FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        old_status = rows[0][0] or "active"
        if old_status == new_status:
            return jsonify({"status": "success", "message": "Status ongewijzigd"}), 200

        state_rows = sql_command(
            sql.SQL("SELECT state FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        state = state_rows[0][0] if state_rows else None
        if state == "loaned" and new_status in ("lost", "withdrawn"):
            return jsonify({"status": "fail", "message": "Boek is nog uitgeleend; eerst terugnemen"}), 400

        sql_transaction([
            (sql.SQL("UPDATE {0} SET collection_status = %s WHERE uuid = %s").format(find_table("books", library)), (new_status, book_uuid)),
            (sql.SQL("INSERT INTO {0} (book_uuid, old_status, new_status, changed_by, note) VALUES (%s, %s, %s, %s, %s)").format(
                sql.Identifier("books", library + "_status_history")), (book_uuid, old_status, new_status, session.get("user"), note)),
        ])
    except Exception:
        logger.exception("Database error bij update_collection_status")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Status bijgewerkt naar %s" % new_status}), 200


# ── Tags (Koha-inspiratie) ─────────────────────────────────────────────────────

@api_routes.route("/api/books/<book_uuid>/tags", methods=["GET"])
def get_book_tags(book_uuid):
    library = session.get("library")
    if not library:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        rows = sql_command(
            "SELECT tag FROM public.book_tags WHERE library = %s AND book_uuid = %s ORDER BY tag",
            (library, book_uuid),
        )
        return jsonify({"status": "success", "tags": [r[0] for r in rows]}), 200
    except Exception:
        logger.exception("Database error bij get_book_tags")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/books/<book_uuid>/tags", methods=["POST"])
@limiter.limit("30 per minute")
def add_book_tag(book_uuid):
    library = session.get("library")
    if not library:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    data = request.get_json(silent=True) or {}
    tag = (data.get("tag") or "").strip().lower()
    if not tag or len(tag) > 40:
        return jsonify({"status": "fail", "message": "Ongeldige tag"}), 400
    try:
        sql_execute(
            "INSERT INTO public.book_tags (library, book_uuid, tag) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (library, book_uuid, tag),
        )
    except Exception:
        logger.exception("Database error bij add_book_tag")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "tag": tag}), 200


@csrf.exempt
@api_routes.route("/api/books/<book_uuid>/tags", methods=["DELETE"])
@limiter.limit("30 per minute")
def remove_book_tag(book_uuid):
    library = session.get("library")
    if not library:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    data = request.get_json(silent=True) or {}
    tag = (data.get("tag") or "").strip().lower()
    if not tag:
        return jsonify({"status": "fail", "message": "Ongeldige tag"}), 400
    try:
        sql_execute(
            "DELETE FROM public.book_tags WHERE library = %s AND book_uuid = %s AND tag = %s",
            (library, book_uuid, tag),
        )
    except Exception:
        logger.exception("Database error bij remove_book_tag")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success"}), 200
