"""Eigen account: GDPR-export en -verwijdering, avatar, instellingen,
profiel en Google Books-boekzoekactie.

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
from python.moderation_queue import moderate_and_queue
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
from python.settings import set_user_setting, USER_SETTINGS

@api_routes.route("/api/me/export", methods=["GET"])
def gdpr_export_my_data():
    """Exporteer alle persoonsgegevens van de ingelogde gebruiker (GDPR-artikel 15)."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        user_rows = sql_command(
            sql.SQL("SELECT first_name, middle_name, last_name, role, email, code, created_at, bio, favorite_book FROM {0} WHERE uuid = %s").format(
                find_table("db_users", library)
            ),
            (user_uuid,),
        )
        if not user_rows:
            return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

        u = user_rows[0]
        from python.google_books import parse_stored_favorite
        user_data = {
            "uuid": user_uuid,
            "first_name": u[0], "middle_name": u[1], "last_name": u[2],
            "role": u[3], "email": u[4], "code": u[5],
            "created_at": str(u[6]) if u[6] else None,
            "bio": u[7],
            "favorite_book": parse_stored_favorite(u[8]),
        }

        loan_rows = sql_command(
            sql.SQL("SELECT book_uuid, due_date, returned_at, created_at FROM {0} WHERE user_uuid = %s ORDER BY created_at").format(
                find_table("loans", library)
            ),
            (user_uuid,),
        )
        loans = [{"book_uuid": str(r[0]), "due_date": str(r[1]) if r[1] else None,
                   "returned_at": str(r[2]) if r[2] else None, "created_at": str(r[3]) if r[3] else None}
                  for r in loan_rows]

        res_rows = sql_command(
            sql.SQL("SELECT book_uuid, status, reserved_at, expires_at FROM {0} WHERE user_uuid = %s ORDER BY reserved_at").format(
                find_table("reservations", library)
            ),
            (user_uuid,),
        )
        reservations = [{"book_uuid": str(r[0]), "status": r[1],
                          "reserved_at": str(r[2]) if r[2] else None,
                          "expires_at": str(r[3]) if r[3] else None}
                         for r in res_rows]

        from python.audit import log_event
        log_event("gdpr_export", library=library, user_uuid=user_uuid,
                  user_name=session.get("user_name"))

        return jsonify({"status": "success", "user": user_data, "loans": loans, "reservations": reservations}), 200
    except Exception:
        logger.exception("GDPR export fout")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@api_routes.route("/api/me/delete", methods=["POST"])
def gdpr_delete_my_data():
    """Verwijder alle persoonsgegevens van de ingelogde gebruiker (GDPR 'right to be forgotten').

    Actieve leningen moeten eerst teruggebracht worden. Daarna worden alle
    sporen geanonimiseerd: naam → 'Verwijderd', email → NULL, wachtwoord → NULL,
    inlogcodes → NULL.
    """
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        active = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND returned_at IS NULL").format(
                find_table("loans", library)
            ),
            (user_uuid,),
        )
        if active and active[0][0] > 0:
            return jsonify({"status": "fail", "message": "Je hebt nog openstaande uitleningen. Breng deze eerst terug."}), 400

        queries = [
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(find_table("loans", library)), (user_uuid,)),
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(find_table("reservations", library)), (user_uuid,)),
            (sql.SQL("""UPDATE {0} SET
                first_name = 'Verwijderd', middle_name = NULL, last_name = 'Gebruiker',
                email = NULL, code = NULL, hashed_password = NULL, use_password = FALSE,
                login_code = NULL, login_code_ip = NULL, login_code_expires_at = NULL,
                failed_login_attempts = NULL, locked_until = NULL,
                role = 'user', can_report = FALSE, is_beta_tester = FALSE, avatar_url = NULL,
                bio = NULL, favorite_book = NULL
                WHERE uuid = %s""").format(find_table("db_users", library)), (user_uuid,)),
        ]
        sql_transaction(queries)
        update_reserved_books(library)
    except Exception:
        logger.exception("GDPR delete fout")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.storage import delete_avatar
    try:
        delete_avatar(user_uuid)
    except Exception:
        logger.exception("Storage delete mislukt bij GDPR delete")

    from python.audit import log_event
    log_event("gdpr_delete", library=library, user_uuid=user_uuid,
              user_name=session.get("user_name"))

    session.clear()
    return jsonify({"status": "success", "message": "Je gegevens zijn verwijderd."}), 200

def _validate_avatar_data_url(data_url):
    """Valideert een data-URL en geeft (mime_type, bytes) terug, of (None, None)."""
    if not data_url or not isinstance(data_url, str):
        return None, None
    try:
        header, _, b64 = data_url.partition(";base64,")
        if not header.startswith("data:image/") or not b64:
            return None, None
        mime = header[len("data:"):]
        if len(b64) > AVATAR_MAX_BASE64_LENGTH:
            return None, None
        import base64
        img_bytes = base64.b64decode(b64, validate=True)
    except Exception:
        return None, None
    if not img_bytes:
        return None, None
    try:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(img_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in AVATAR_ALLOWED_FORMATS:
                return None, None
            if img.width > AVATAR_MAX_DIMENSION or img.height > AVATAR_MAX_DIMENSION:
                return None, None
            img.verify()
    except Exception:
        return None, None
    return mime, img_bytes

@csrf.exempt
@api_routes.route("/api/me/avatar", methods=["POST"])
@limiter.limit("20 per minute")
def update_my_avatar():
    """Stelt de eigen profielfoto in (Supabase Storage, objectnaam = user_uuid) of wist deze met avatar=''."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    from python.storage import upload_avatar, delete_avatar, avatar_public_url

    data = request.get_json(silent=True) or {}
    avatar = (data.get("avatar") or "").strip()

    if not avatar:
        try:
            delete_avatar(user_uuid)
            sql_execute(
                sql.SQL("UPDATE {0} SET avatar_url = NULL WHERE uuid = %s").format(find_table("db_users", library)),
                (user_uuid,),
            )
        except ValueError as ve:
            logger.error("Storage niet geconfigureerd bij avatar wissen: %s", ve)
            return jsonify({"status": "fail", "message": "Opslag niet geconfigureerd"}), 500
        except Exception:
            logger.exception("Database error bij avatar wissen")
            return jsonify({"status": "fail", "message": "Serverfout"}), 500
        session["avatar_url"] = ""
        session["avatar_url_user"] = user_uuid
        return jsonify({"status": "success", "message": "Profielfoto verwijderd.", "avatar_url": ""}), 200

    mime, img_bytes = _validate_avatar_data_url(avatar)
    if not img_bytes:
        return jsonify({"status": "fail", "message": "Ongeldige of te grote afbeelding."}), 400

    try:
        public_url = upload_avatar(user_uuid, img_bytes, mime)
        sql_execute(
            sql.SQL("UPDATE {0} SET avatar_url = %s WHERE uuid = %s").format(find_table("db_users", library)),
            (public_url, user_uuid),
        )
    except ValueError as ve:
        logger.error("Storage niet geconfigureerd bij avatar opslaan: %s", ve)
        return jsonify({"status": "fail", "message": "Opslag niet geconfigureerd"}), 500
    except Exception:
        logger.exception("Database error bij avatar opslaan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("avatar_changed", library=library, user_uuid=user_uuid,
              user_name=session.get("user_name"))
    session["avatar_url"] = public_url
    session["avatar_url_user"] = user_uuid
    return jsonify({"status": "success", "message": "Profielfoto opgeslagen.", "avatar_url": avatar_public_url(user_uuid)}), 200

@csrf.exempt
@api_routes.route("/api/me/settings", methods=["POST"])
@limiter.limit("20 per minute")
def update_my_settings():
    """Wijzigt per-gebruiker voorkeuren (momenteel email_notifications)."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    if "email_notifications" in data:
        if not subscription_allows("e-mail_meldingen"):
            return jsonify({
                "status": "fail",
                "message": "E-mailmeldingen is een betaalde add-on die niet voor deze bibliotheek is geactiveerd.",
            }), 403
        value = bool(data.get("email_notifications"))
        try:
            sql_execute(
                sql.SQL("UPDATE {0} SET email_notifications = %s WHERE uuid = %s").format(find_table("db_users", library)),
                (value, user_uuid),
            )
        except Exception:
            logger.exception("Database error bij update_my_settings")
            return jsonify({"status": "fail", "message": "Serverfout"}), 500

    # Overige per-gebruiker instellingen
    for key in ("theme", "language", "timezone", "dashboard_period",
                "notify_reminders", "notify_overdue", "profile_visibility"):
        if key in data:
            col = USER_SETTINGS[key][0]
            val = data.get(key)
            if key in ("notify_reminders", "notify_overdue"):
                val = bool(val)
            try:
                set_user_setting(library, user_uuid, key, val)
            except Exception:
                logger.exception("Database error bij update_my_settings (%s)", key)

    return jsonify({"status": "success", "message": "Instellingen opgeslagen."}), 200

@api_routes.route("/api/books/google-search", methods=["GET"])
@limiter.limit("30 per minute")
def search_books_google():
    """Server-side zoekproxy naar Google Books, gebruikt voor het favoriete boek op het profiel.

    Los van `/api/books/search`, dat zoekt in de eigen boekencatalogus.
    """
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    query = (request.args.get("q") or "").strip()
    if not query:
        return jsonify({"status": "fail", "message": "Geef een zoekterm op."}), 400
    if len(query) > 100:
        query = query[:100]

    from python.google_books import search_books, GoogleBooksError, GoogleBooksRateLimit
    try:
        items = search_books(query)
    except GoogleBooksRateLimit:
        return jsonify({"status": "fail", "message": "Google Books-quota is tijdelijk bereikt. Probeer het later opnieuw."}), 429
    except GoogleBooksError:
        return jsonify({"status": "fail", "message": "Google Books is nu niet bereikbaar. Probeer het straks opnieuw."}), 502
    return jsonify({"status": "success", "items": items}), 200

@csrf.exempt
@api_routes.route("/api/me/profile", methods=["POST"])
@limiter.limit("20 per minute")
def update_my_profile():
    """Slaat de persoonlijke profielgegevens op: bio en favoriete boek (via Google Books)."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    bio = (data.get("bio") or "").strip()
    if len(bio) > 600:
        return jsonify({"status": "fail", "message": "De bio mag maximaal 600 tekens bevatten."}), 400

    from python.google_books import serialize_favorite
    favorite = None
    if data.get("favorite_book"):
        favorite = serialize_favorite(data.get("favorite_book"))
        if favorite is None:
            return jsonify({"status": "fail", "message": "Ongeldige boekgegevens."}), 400
    favorite_json = json.dumps(favorite, ensure_ascii=False) if favorite else None

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET bio = %s, favorite_book = %s WHERE uuid = %s").format(find_table("db_users", library)),
            (bio or None, favorite_json, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij update_my_profile")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("profile_changed", library=library, user_uuid=user_uuid, user_name=session.get("user_name"))

    # AI-moderatie van de bio; verdachte bio's blijven staan maar komen in de
    # wachtrij voor de super_owner.
    if bio:
        moderate_and_queue(
            library=library,
            entity_type="user_bio",
            entity_id=str(user_uuid),
            message=bio,
            author_uuid=user_uuid,
            entity_label=session.get("user_name"),
        )

    return jsonify({"status": "success", "message": "Profiel opgeslagen."}), 200
