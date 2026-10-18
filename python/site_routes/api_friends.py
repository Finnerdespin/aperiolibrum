"""Vrienden: verzoeken, vriendenlijst en boekaanbevelingen.

Alles speelt zich af binnen één bibliotheek. De hele module valt onder de
add-on `vrienden` (zie `subscription_allows`); elke route weigert met 403 als
de bibliotheek de add-on niet heeft.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import hmac
import bcrypt
import json
import secrets
from uuid import uuid4, UUID
from flask import jsonify

from python.sql_utils import *
from python.utils import *
from python.utils import _save_session_user
from python.mail import send_email
from python.sql_commands import update_reserved_books, expire_reservations, EXPIRE_THROTTLE_SECONDS
from python.loan_notifications import notify_available_reservations, notify_loaned_reservation
from python.bug_reports import build_issue_body, clean_text, resolve_labels
from python.moderation import moderate_text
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
from python.moderation import moderate_text

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *

NOTE_MAX_LENGTH = 500


def _require_friends():
    """Gedeelde check: ingelogd én de add-on `vrienden`.

    Geeft `((library, user_uuid), None)` bij succes, anders `(None, respons)`.
    """
    if not logged_in():
        return None, (jsonify({"status": "fail", "message": "Geen toegang"}), 401)
    library = session.get("library")
    if not subscription_allows("vrienden"):
        return None, (jsonify({"status": "fail", "message": "Vrienden is niet beschikbaar voor dit abonnement"}), 403)
    return (library, str(session.get("user"))), None


def _parse_uuid(value):
    """Valideert een uuid-string; geeft None terug bij onzin."""
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _friend_pair(a, b):
    """Genormaliseerde volgorde (kleinste uuid eerst) zoals de DB-CHECK eist."""
    return (a, b) if a < b else (b, a)


def _are_friends(library, a, b):
    if not a or not b or a == b:
        return False
    low, high = _friend_pair(a, b)
    rows = sql_command(
        sql.SQL("SELECT 1 FROM {0} WHERE user_a = %s AND user_b = %s").format(find_table("friendships", library)),
        (low, high),
    )
    return bool(rows)


def _member_exists(library, user_uuid):
    rows = sql_command(
        sql.SQL("SELECT 1 FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
        (user_uuid,),
    )
    return bool(rows)


def _is_recommend_blocked(library, user_uuid):
    """True als deze gebruiker geband is voor het aanbevelen van boeken."""
    rows = sql_command(
        sql.SQL("SELECT recommend_blocked FROM {0} WHERE uuid = %s").format(
            find_table("db_users", library)
        ),
        (user_uuid,),
    )
    return bool(rows) and bool(rows[0][0])


@api_routes.route("/api/friends/list", methods=["GET"])
@limiter.limit("60 per minute")
def list_friends():
    context, error = _require_friends()
    if error:
        return error
    library, user_uuid = context

    try:
        rows = sql_command(
            sql.SQL("""
                SELECT u.uuid, {2}, u.avatar_url, f.created_at
                FROM {0} f
                JOIN {1} u ON u.uuid = CASE WHEN f.user_a = %s THEN f.user_b ELSE f.user_a END
                WHERE f.user_a = %s OR f.user_b = %s
                ORDER BY {2}
            """).format(
                find_table("friendships", library),
                find_table("db_users", library),
                full_name_sql(),
            ),
            (user_uuid, user_uuid, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij list_friends")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    friends = [
        {"uuid": str(r[0]), "name": r[1], "avatar": r[2] or ""}
        for r in rows
    ]
    return jsonify({"status": "success", "friends": friends}), 200


@api_routes.route("/api/friends/requests", methods=["GET"])
@limiter.limit("60 per minute")
def list_friend_requests():
    context, error = _require_friends()
    if error:
        return error
    library, user_uuid = context

    try:
        incoming = sql_command(
            sql.SQL("""
                SELECT r.id, r.sender_uuid, {2}, u.avatar_url, r.created_at
                FROM {0} r
                JOIN {1} u ON u.uuid = r.sender_uuid
                WHERE r.receiver_uuid = %s AND r.status = 'pending'
                ORDER BY r.created_at DESC
            """).format(
                find_table("friend_requests", library),
                find_table("db_users", library),
                full_name_sql(),
            ),
            (user_uuid,),
        )
        outgoing = sql_command(
            sql.SQL("""
                SELECT r.id, r.receiver_uuid, {2}, u.avatar_url, r.created_at
                FROM {0} r
                JOIN {1} u ON u.uuid = r.receiver_uuid
                WHERE r.sender_uuid = %s AND r.status = 'pending'
                ORDER BY r.created_at DESC
            """).format(
                find_table("friend_requests", library),
                find_table("db_users", library),
                full_name_sql(),
            ),
            (user_uuid,),
        )
    except Exception:
        logger.exception("Database error bij list_friend_requests")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    def shape(rows):
        return [
            {"id": int(r[0]), "uuid": str(r[1]), "name": r[2], "avatar": r[3] or ""}
            for r in rows
        ]

    return jsonify({
        "status": "success",
        "incoming": shape(incoming),
        "outgoing": shape(outgoing),
    }), 200


@api_routes.route("/api/friends/request", methods=["POST"])
@limiter.limit("20 per minute")
def create_friend_request():
    context, error = _require_friends()
    if error:
        return error
    library, user_uuid = context

    receiver = _parse_uuid((request.get_json(silent=True) or {}).get("receiver_uuid"))
    if not receiver:
        return jsonify({"status": "fail", "message": "Ongeldige gebruiker"}), 400
    if receiver == user_uuid:
        return jsonify({"status": "fail", "message": "Je kunt jezelf geen verzoek sturen"}), 400

    try:
        if not _member_exists(library, receiver):
            return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404
        if _are_friends(library, user_uuid, receiver):
            return jsonify({"status": "fail", "message": "Jullie zijn al vrienden"}), 409

        existing = sql_command(
            sql.SQL("""
                SELECT id, sender_uuid FROM {0}
                WHERE (sender_uuid = %s AND receiver_uuid = %s)
                   OR (sender_uuid = %s AND receiver_uuid = %s)
                ORDER BY created_at DESC LIMIT 1
            """).format(find_table("friend_requests", library)),
            (user_uuid, receiver, receiver, user_uuid),
        )
        if existing:
            if str(existing[0][1]) == receiver:
                return jsonify({
                    "status": "fail",
                    "message": "Deze persoon heeft jou al een verzoek gestuurd.",
                }), 409
            return jsonify({"status": "fail", "message": "Er loopt al een verzoek"}), 409

        sql_execute(
            sql.SQL("INSERT INTO {0} (sender_uuid, receiver_uuid) VALUES (%s, %s)").format(
                find_table("friend_requests", library)
            ),
            (user_uuid, receiver),
        )
    except Exception:
        logger.exception("Database error bij create_friend_request")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Vriendverzoek verzonden"}), 200


def _decide_friend_request(request_id, new_status):
    """Aanvaardt of weigert een inkomend verzoek; legt bij 'accepted' de vriendschap vast."""
    context, error = _require_friends()
    if error:
        return error
    library, user_uuid = context

    try:
        rows = sql_command(
            sql.SQL("SELECT sender_uuid FROM {0} WHERE id = %s AND receiver_uuid = %s AND status = 'pending'").format(
                find_table("friend_requests", library)
            ),
            (request_id, user_uuid),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Verzoek niet gevonden"}), 404

        sender = str(rows[0][0])
        low, high = _friend_pair(sender, user_uuid)

        if new_status == "accepted":
            sql_execute(
                sql.SQL("INSERT INTO {0} (user_a, user_b) VALUES (%s, %s) ON CONFLICT DO NOTHING").format(
                    find_table("friendships", library)
                ),
                (low, high),
            )

        sql_execute(
            sql.SQL("UPDATE {0} SET status = %s, decided_at = now() WHERE id = %s").format(
                find_table("friend_requests", library)
            ),
            (new_status, request_id),
        )
    except Exception:
        logger.exception("Database error bij %s", new_status)
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    message = "Vriendverzoek aanvaard" if new_status == "accepted" else "Vriendverzoek geweigerd"
    return jsonify({"status": "success", "message": message}), 200


@api_routes.route("/api/friends/request/<int:request_id>/accept", methods=["POST"])
@limiter.limit("30 per minute")
def accept_friend_request(request_id):
    return _decide_friend_request(request_id, "accepted")


@api_routes.route("/api/friends/request/<int:request_id>/decline", methods=["POST"])
@limiter.limit("30 per minute")
def decline_friend_request(request_id):
    return _decide_friend_request(request_id, "declined")


@api_routes.route("/api/friends/<friend_uuid>", methods=["DELETE"])
@limiter.limit("30 per minute")
def remove_friend(friend_uuid):
    context, error = _require_friends()
    if error:
        return error
    library, user_uuid = context

    friend = _parse_uuid(friend_uuid)
    if not friend:
        return jsonify({"status": "fail", "message": "Ongeldige gebruiker"}), 400

    low, high = _friend_pair(user_uuid, friend)
    try:
        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE user_a = %s AND user_b = %s").format(
                find_table("friendships", library)
            ),
            (low, high),
        )
    except Exception:
        logger.exception("Database error bij remove_friend")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Vriendschap beëindigd"}), 200


@api_routes.route("/api/friends/recommendations", methods=["GET"])
@limiter.limit("60 per minute")
def list_recommendations():
    context, error = _require_friends()
    if error:
        return error
    library, user_uuid = context

    try:
        received = sql_command(
            sql.SQL("""
                SELECT r.id, b.uuid, b.name, b.code, {3}, r.note,
                       r.created_at, r.read_at
                FROM {0} r
                JOIN {1} b ON b.uuid = r.book_uuid
                JOIN {2} u ON u.uuid = r.sender_uuid
                WHERE r.receiver_uuid = %s AND r.moderation_status <> 'blocked'
                ORDER BY r.created_at DESC
            """).format(
                find_table("book_recommendations", library),
                find_table("books", library),
                find_table("db_users", library),
                full_name_sql(),
            ),
            (user_uuid,),
        )
        sent = sql_command(
            sql.SQL("""
                SELECT r.id, b.uuid, b.name, b.code, {3}, r.note,
                       r.created_at, r.read_at
                FROM {0} r
                JOIN {1} b ON b.uuid = r.book_uuid
                JOIN {2} u ON u.uuid = r.receiver_uuid
                WHERE r.sender_uuid = %s AND r.moderation_status <> 'blocked'
                ORDER BY r.created_at DESC
            """).format(
                find_table("book_recommendations", library),
                find_table("books", library),
                find_table("db_users", library),
                full_name_sql(),
            ),
            (user_uuid,),
        )
    except Exception:
        logger.exception("Database error bij list_recommendations")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    def shape(rows):
        return [
            {
                "id": int(r[0]),
                "book_uuid": str(r[1]),
                "book_name": r[2],
                "book_code": r[3] or "",
                "person": r[4],
                "note": r[5] or "",
                "created_at": r[6].isoformat() if r[6] else None,
                "read": bool(r[7]),
            }
            for r in rows
        ]

    return jsonify({"status": "success", "received": shape(received), "sent": shape(sent)}), 200


@api_routes.route("/api/friends/recommend", methods=["POST"])
@limiter.limit("30 per minute")
def recommend_book():
    context, error = _require_friends()
    if error:
        return error
    library, user_uuid = context

    payload = request.get_json(silent=True) or {}
    receiver = _parse_uuid(payload.get("receiver_uuid"))
    book_uuid = _parse_uuid(payload.get("book_uuid"))
    note = clean_text(payload.get("note") or "", NOTE_MAX_LENGTH) or ""

    if not receiver or not book_uuid:
        return jsonify({"status": "fail", "message": "Kies een vriend en een boek"}), 400

    action = "allow"
    try:
        if _is_recommend_blocked(library, user_uuid):
            return jsonify({
                "status": "fail",
                "message": "Je kunt geen boeken meer aanbevelen.",
                "code": "blocked",
            }), 403

        if not _are_friends(library, user_uuid, receiver):
            return jsonify({"status": "fail", "message": "Je kunt alleen aan vrienden aanbevelen"}), 403

        book = sql_command(
            sql.SQL("SELECT 1 FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not book:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404

        # ---- moderatie van de notitie ----
        verdict = moderate_text(note) if note else {
            "action": "allow", "category": "safe", "severity": 0,
            "toxicity": None, "reason": "Geen notitie om te beoordelen.",
        }
        if verdict is None:
            # Moderator onbereikbaar: wél versturen, maar laten nakijken.
            verdict = {
                "action": "queue", "category": "unavailable", "severity": 1,
                "toxicity": None, "reason": "Moderator onbereikbaar.",
            }
        action = verdict.get("action", "allow")

        if action == "block":
            # Afzender permanent bannen; bericht niet versturen.
            sql_execute(
                sql.SQL("UPDATE {0} SET recommend_blocked = true WHERE uuid = %s").format(
                    find_table("db_users", library)
                ),
                (user_uuid,),
            )
            return jsonify({
                "status": "fail",
                "message": "Je bericht is geblokkeerd door de moderatie.",
                "code": "blocked",
            }), 403

        moderation_status = "approved" if action == "allow" else "pending"
        rows = sql_command(
            sql.SQL("""
                INSERT INTO {0} (sender_uuid, receiver_uuid, book_uuid, note,
                                  moderation_status, ai_action, ai_toxicity)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """).format(find_table("book_recommendations", library)),
            (user_uuid, receiver, book_uuid, note or None,
             moderation_status, action, verdict.get("toxicity")),
        )
        recommendation_id = int(rows[0][0]) if rows else None

        # Verdachte berichten naar de globale wachtrij voor de super_owner.
        # Best-efforts: als dit faalt blijft de aanbeveling gewoon staan.
        if moderation_status == "pending" and recommendation_id is not None:
            try:
                sql_execute(
                    "INSERT INTO public.moderation_queue "
                    "(library, recommendation_id, sender_uuid, receiver_uuid, book_uuid, "
                    " message, ai_action, ai_category, ai_severity, ai_toxicity, ai_reason) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (library, recommendation_id, user_uuid, receiver, book_uuid,
                     note or None, action, verdict.get("category"),
                     verdict.get("severity"), verdict.get("toxicity"),
                     verdict.get("reason")),
                )
            except Exception:
                logger.exception("Kon moderatiewachtrij niet vullen")
    except Exception:
        logger.exception("Database error bij recommend_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if action == "queue":
        return jsonify({
            "status": "success",
            "message": "Boek aanbevolen (wordt nog even nagekeken)",
        }), 200
    return jsonify({"status": "success", "message": "Boek aanbevolen"}), 200


@api_routes.route("/api/friends/recommendation/<int:recommendation_id>/read", methods=["POST"])
@limiter.limit("60 per minute")
def mark_recommendation_read(recommendation_id):
    context, error = _require_friends()
    if error:
        return error
    library, user_uuid = context

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET read_at = now() WHERE id = %s AND receiver_uuid = %s AND read_at IS NULL").format(
                find_table("book_recommendations", library)
            ),
            (recommendation_id, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij mark_recommendation_read")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Gemarkeerd als gelezen"}), 200


@api_routes.route("/api/friends/search-books", methods=["GET"])
@limiter.limit("60 per minute")
def search_friend_books():
    context, error = _require_friends()
    if error:
        return error
    library, _user_uuid = context

    term = (request.args.get("q") or "").strip()
    if len(term) < 2:
        return jsonify({"status": "success", "books": []}), 200

    like = f"%{term}%"
    try:
        rows = sql_command(
            sql.SQL("""
                SELECT uuid, name, code
                FROM {0}
                WHERE name ILIKE %s OR code ILIKE %s
                ORDER BY name
                LIMIT 20
            """).format(find_table("books", library)),
            (like, like),
        )
    except Exception:
        logger.exception("Database error bij search_friend_books")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    books = [{"uuid": str(r[0]), "name": r[1], "code": r[2] or ""} for r in rows]
    return jsonify({"status": "success", "books": books}), 200
