"""Boekruilen (swaps) tussen leden.

Een ruil is een voorstel: een lid geeft een boek dat het in handen houdt via
een actieve lening in de ruil voor een boek dat een ander lid in handen heeft.
Bij accept door de ontvanger wordt de "holding" van beide actieve leningen
overgedragen (de lening van de afgelegger gaat naar de ontvanger en vice versa).
"""

from flask import jsonify, request, session
from psycopg import sql

from python.sql_utils import sql_command, sql_execute, find_table
from python.utils import full_name_sql

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


def _swap_table(library):
    return sql.Identifier("books", library + "_swaps")


def _loan_table(library):
    return find_table("loans", library)


def _get_my_swaps(library, user_uuid):
    """Geeft de swaps van/bij de gebruiker terug met namen van beide leden."""
    rows = sql_command(
        sql.SQL(
            """SELECT s.id, s.from_user_uuid, s.to_user_uuid, s.from_book_uuid, s.to_book_uuid,
                      s.status, s.created_at, s.updated_at,
                      trim(concat_ws(' ', u1.first_name, u1.middle_name, u1.last_name)) AS from_user_name,
                      trim(concat_ws(' ', u2.first_name, u2.middle_name, u2.last_name)) AS to_user_name
               FROM {0} s
               LEFT JOIN {1} u1 ON u1.uuid = s.from_user_uuid
               LEFT JOIN {2} u2 ON u2.uuid = s.to_user_uuid
               WHERE s.from_user_uuid = %s OR s.to_user_uuid = %s
               ORDER BY s.created_at DESC"""
        ).format(_swap_table(library), find_table("db_users", library), find_table("db_users", library)),
        (user_uuid, user_uuid),
    )
    swaps = []
    for r in (rows or []):
        swaps.append(
            {
                "id": r[0],
                "from_user_uuid": str(r[1]),
                "from_user_name": r[8] or str(r[1]),
                "to_user_uuid": str(r[2]),
                "to_user_name": r[9] or str(r[2]),
                "from_book_uuid": str(r[3]),
                "to_book_uuid": str(r[4]),
                "status": r[5],
                "created_at": r[6].isoformat() if r[6] else None,
                "updated_at": r[7].isoformat() if r[7] else None,
            }
        )
    return swaps


def _get_swap_candidates(library, user_uuid):
    """Geeft boeken die momenteel uitgeleend zijn aan een ander lid (ruiltargets)."""
    rows = sql_command(
        sql.SQL(
            """SELECT l.book_uuid, l.user_uuid, b.name, b.code
               FROM {0} l JOIN {1} b ON b.uuid = l.book_uuid
               WHERE l.returned_at IS NULL AND l.user_uuid <> %s
               ORDER BY l.loaned_at DESC
               LIMIT 100"""
        ).format(find_table("loans", library), find_table("books", library)),
        (user_uuid,),
    )
    candidates = []
    for r in (rows or []):
        candidates.append(
            {
                "book_uuid": str(r[0]),
                "holder_user_uuid": str(r[1]),
                "name": r[2],
                "code": r[3],
            }
        )
    return candidates


def _get_my_active_loans(library, user_uuid):
    """Geeft de actieve leningen van de gebruiker (met boekinfo) — ruilbronnen."""
    rows = sql_command(
        sql.SQL(
            """SELECT l.id, l.book_uuid, b.name, b.code
               FROM {0} l JOIN {1} b ON b.uuid = l.book_uuid
               WHERE l.user_uuid = %s AND l.returned_at IS NULL
               ORDER BY l.loaned_at DESC"""
        ).format(find_table("loans", library), find_table("books", library)),
        (user_uuid,),
    )
    loans = []
    for r in (rows or []):
        loans.append(
            {
                "loan_id": r[0],
                "book_uuid": str(r[1]),
                "name": r[2],
                "code": r[3],
            }
        )
    return loans


@api_routes.route("/api/swaps", methods=["POST"])
@limiter.limit("10 per minute")
@csrf.exempt
def create_swap():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    loan_uuid_raw = str(data.get("loan_uuid") or "")
    wanted_book_uuid = str(data.get("wanted_book_uuid") or "")
    if not loan_uuid_raw or not wanted_book_uuid:
        return jsonify({"status": "fail", "message": "Lening en gewenst boek zijn verplicht"}), 400
    try:
        loan_id = int(loan_uuid_raw)
    except (TypeError, ValueError):
        return jsonify({"status": "fail", "message": "Ongeldige lening"}), 400

    loan_rows = sql_command(
        sql.SQL("SELECT id, book_uuid, user_uuid FROM {0} WHERE id = %s AND returned_at IS NULL").format(_loan_table(library)),
        (loan_id,),
    )
    if not loan_rows:
        return jsonify({"status": "fail", "message": "Lening niet gevonden"}), 404
    loan = loan_rows[0]
    if str(loan[2]) != str(user_uuid):
        return jsonify({"status": "fail", "message": "Geen toegang tot deze lening"}), 403
    if str(loan[1]) == wanted_book_uuid:
        return jsonify({"status": "fail", "message": "Dit boek heb je al in handen"}), 400

    holder_rows = sql_command(
        sql.SQL("SELECT id, user_uuid FROM {0} WHERE book_uuid = %s AND returned_at IS NULL").format(_loan_table(library)),
        (wanted_book_uuid,),
    )
    if not holder_rows:
        return jsonify({"status": "fail", "message": "Het gewenste boek is momenteel niet uitgeleend"}), 404
    to_user = str(holder_rows[0][1])
    if to_user == str(user_uuid):
        return jsonify({"status": "fail", "message": "Je bezit al dit boek"}), 400

    swap_table = _swap_table(library)
    sql_execute(
        sql.SQL(
            "INSERT INTO {0} (from_user_uuid, to_user_uuid, from_book_uuid, to_book_uuid, status) VALUES (%s, %s, %s, %s, %s)"
        ).format(swap_table),
        (user_uuid, to_user, str(loan[1]), wanted_book_uuid, "pending"),
    )
    swap_rows = sql_command(
        sql.SQL(
            "SELECT id FROM {0} WHERE from_user_uuid = %s AND to_user_uuid = %s AND from_book_uuid = %s AND to_book_uuid = %s AND status = %s ORDER BY id DESC LIMIT 1"
        ).format(swap_table),
        (user_uuid, to_user, str(loan[1]), wanted_book_uuid, "pending"),
    )
    return jsonify({"status": "success", "message": "Ruilvoorstel ingediend", "swap_id": swap_rows[0][0] if swap_rows else None}), 200


@api_routes.route("/api/swaps", methods=["GET"])
@limiter.limit("30 per minute")
def list_swaps():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        swaps = _get_my_swaps(library, user_uuid)
        return jsonify({"status": "success", "swaps": swaps}), 200
    except Exception:
        logger.exception("Database error bij list_swaps")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/swaps/candidates", methods=["GET"])
@limiter.limit("30 per minute")
def list_swap_candidates():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        candidates = _get_swap_candidates(library, user_uuid)
        return jsonify({"status": "success", "candidates": candidates}), 200
    except Exception:
        logger.exception("Database error bij list_swap_candidates")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/swaps/my-loans", methods=["GET"])
@limiter.limit("30 per minute")
def list_my_active_loans():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        loans = _get_my_active_loans(library, user_uuid)
        return jsonify({"status": "success", "loans": loans}), 200
    except Exception:
        logger.exception("Database error bij list_my_active_loans")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/swaps/<int:swap_id>/accept", methods=["POST"])
@limiter.limit("10 per minute")
@csrf.exempt
def accept_swap(swap_id):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    swap_rows = sql_command(
        sql.SQL("SELECT id, from_user_uuid, to_user_uuid, from_book_uuid, to_book_uuid, status FROM {0} WHERE id = %s").format(_swap_table(library)),
        (swap_id,),
    )
    if not swap_rows:
        return jsonify({"status": "fail", "message": "Ruil niet gevonden"}), 404
    swap = swap_rows[0]
    if str(swap[2]) != str(user_uuid):
        return jsonify({"status": "fail", "message": "Geen toegang tot deze ruil"}), 403
    if swap[5] != "pending":
        return jsonify({"status": "fail", "message": "Deze ruil is al afgehandeld"}), 400

    # Wissel de "holdings": de lening van de afgelegger (from_book) gaat naar de
    # ontvanger (to_user), de lening van de ontvanger (to_book) gaat naar de afgelegger.
    sql_execute(
        sql.SQL("UPDATE {0} SET user_uuid = %s WHERE book_uuid = %s AND user_uuid = %s AND returned_at IS NULL").format(_loan_table(library)),
        (str(swap[2]), str(swap[3]), str(swap[1])),
    )
    sql_execute(
        sql.SQL("UPDATE {0} SET user_uuid = %s WHERE book_uuid = %s AND user_uuid = %s AND returned_at IS NULL").format(_loan_table(library)),
        (str(swap[1]), str(swap[4]), str(swap[2])),
    )
    sql_execute(
        sql.SQL("UPDATE {0} SET status = %s, updated_at = now() WHERE id = %s").format(_swap_table(library)),
        ("accepted", swap_id),
    )
    return jsonify({"status": "success", "message": "Ruil geaccepteerd"}), 200


@api_routes.route("/api/swaps/<int:swap_id>/decline", methods=["POST"])
@limiter.limit("10 per minute")
@csrf.exempt
def decline_swap(swap_id):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    swap_rows = sql_command(
        sql.SQL("SELECT id, from_user_uuid, to_user_uuid, status FROM {0} WHERE id = %s").format(_swap_table(library)),
        (swap_id,),
    )
    if not swap_rows:
        return jsonify({"status": "fail", "message": "Ruil niet gevonden"}), 404
    swap = swap_rows[0]
    if str(swap[2]) != str(user_uuid):
        return jsonify({"status": "fail", "message": "Geen toegang tot deze ruil"}), 403
    if swap[3] != "pending":
        return jsonify({"status": "fail", "message": "Deze ruil is al afgehandeld"}), 400
    sql_execute(
        sql.SQL("UPDATE {0} SET status = %s, updated_at = now() WHERE id = %s").format(_swap_table(library)),
        ("declined", swap_id),
    )
    return jsonify({"status": "success", "message": "Ruil afgekeurd"}), 200


@api_routes.route("/api/swaps/<int:swap_id>/cancel", methods=["POST"])
@limiter.limit("10 per minute")
@csrf.exempt
def cancel_swap(swap_id):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    swap_rows = sql_command(
        sql.SQL("SELECT id, from_user_uuid, to_user_uuid, status FROM {0} WHERE id = %s").format(_swap_table(library)),
        (swap_id,),
    )
    if not swap_rows:
        return jsonify({"status": "fail", "message": "Ruil niet gevonden"}), 404
    swap = swap_rows[0]
    if str(swap[1]) != str(user_uuid):
        return jsonify({"status": "fail", "message": "Geen toegang tot deze ruil"}), 403
    if swap[3] != "pending":
        return jsonify({"status": "fail", "message": "Deze ruil is al afgehandeld"}), 400
    sql_execute(
        sql.SQL("UPDATE {0} SET status = %s, updated_at = now() WHERE id = %s").format(_swap_table(library)),
        ("cancelled", swap_id),
    )
    return jsonify({"status": "success", "message": "Ruil ingetrokken"}), 200
