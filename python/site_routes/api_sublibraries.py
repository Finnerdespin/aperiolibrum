"""Deelbibs (sub-bibliotheken): aanmaken, beheren, toegang verlenen.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import jsonify, request

from python.sql_utils import *
from python.utils import *
from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


# ============================================================
# Gedeelde helpers (ook gebruikt door api_books.py)
# ============================================================
def normalize_sub_library_id(library, raw):
    """Zet een ruwe sub_library_id om naar int of None.

    Leeg/None betekent de hoofdbib. Bij een ongeldige of onbekende deelbib
    volgt een ValueError met een Nederlandse melding voor de API-response.
    """
    if raw is None or raw == "":
        return None
    try:
        sub_id = int(raw)
    except (TypeError, ValueError):
        raise ValueError("Ongeldige deelbib")
    try:
        exists = sql_command(
            sql.SQL("SELECT 1 FROM {0} WHERE id = %s").format(find_table("sub_libraries", library)),
            (sub_id,),
        )
    except Exception:
        raise ValueError("Deelbib niet gevonden")
    if not exists:
        raise ValueError("Deelbib niet gevonden")
    return sub_id


def user_sub_library_ids(library, user_uuid):
    """Set met sub_library_id's waarvoor dit lid toegang heeft."""
    try:
        rows = sql_command(
            sql.SQL("SELECT sub_library_id FROM {0} WHERE user_uuid = %s").format(
                find_table("sub_library_access", library)
            ),
            (user_uuid,),
        )
        return {r[0] for r in (rows or [])}
    except Exception:
        return set()



# ============================================================
# Lijst deelbibs
# ============================================================
@api_routes.route("/api/sublibraries", methods=["GET"])
def list_sublibraries():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Niet ingelogd"}), 401

    role = session.get("user_role")
    is_staff = role in ("super_owner", "owner", "co-owner", "admin", "leerkracht")

    # Gewone leden zien alleen deelbibs waarvoor ze toegang hebben; staf ziet alles.
    accessible = None
    if not is_staff:
        accessible = user_sub_library_ids(library, user_uuid)

    try:
        rows = sql_command(
            sql.SQL(
                "SELECT s.id, s.name, s.description, "
                "(SELECT COUNT(*) FROM {2} b WHERE b.sub_library_id = s.id) AS book_count, "
                "(SELECT COUNT(*) FROM {3} a WHERE a.sub_library_id = s.id) AS member_count "
                "FROM {0} s ORDER BY s.name"
            ).format(
                find_table("sub_libraries", library),
                find_table("sub_libraries", library),
                find_table("books", library),
                find_table("sub_library_access", library),
            )
        )
    except Exception:
        logger.exception("Database error bij list_sublibraries")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    items = []
    for r in (rows or []):
        if accessible is not None and r[0] not in accessible:
            continue
        items.append({"id": r[0], "name": r[1], "description": r[2], "book_count": r[3], "member_count": r[4]})
    return jsonify({"status": "success", "sub_libraries": items}), 200


# ============================================================
# Aanmaken deelbib
# ============================================================
@csrf.exempt
@api_routes.route("/api/sublibraries", methods=["POST"])
@limiter.limit("20 per minute")
def create_sublibrary():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip() or None
    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (name, description) VALUES (%s, %s)").format(
                find_table("sub_libraries", library)
            ),
            (name, description),
        )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Deze deelbib bestaat al"}), 409
    except Exception:
        logger.exception("Database error bij create_sublibrary")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Deelbib aangemaakt"}), 200


# ============================================================
# Bijwerken deelbib
# ============================================================
@csrf.exempt
@api_routes.route("/api/sublibraries/<int:sub_id>", methods=["POST"])
@limiter.limit("20 per minute")
def update_sublibrary(sub_id):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip() or None
    description = data.get("description")
    if description is not None:
        description = description.strip() or None

    try:
        if name:
            sql_execute(
                sql.SQL("UPDATE {0} SET name = %s WHERE id = %s").format(
                    find_table("sub_libraries", library)
                ),
                (name, sub_id),
            )
        if description is not None:
            sql_execute(
                sql.SQL("UPDATE {0} SET description = %s WHERE id = %s").format(
                    find_table("sub_libraries", library)
                ),
                (description, sub_id),
            )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Deze naam bestaat al"}), 409
    except Exception:
        logger.exception("Database error bij update_sublibrary")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Deelbib bijgewerkt"}), 200


# ============================================================
# Verwijderen deelbib
# ============================================================
@csrf.exempt
@api_routes.route("/api/sublibraries/<int:sub_id>", methods=["DELETE"])
@limiter.limit("20 per minute")
def delete_sublibrary(sub_id):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE id = %s").format(
                find_table("sub_libraries", library)
            ),
            (sub_id,),
        )
    except Exception:
        logger.exception("Database error bij delete_sublibrary")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Deelbib verwijderd"}), 200


# ============================================================
# Leden met toegang
# ============================================================
@api_routes.route("/api/sublibraries/<int:sub_id>/members", methods=["GET"])
def list_sublibrary_members(sub_id):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        rows = sql_command(
            sql.SQL(
                "SELECT u.uuid, u.first_name, u.last_name, u.code "
                "FROM {1} a JOIN {2} u ON u.uuid = a.user_uuid "
                "WHERE a.sub_library_id = %s ORDER BY u.last_name"
            ).format(
                find_table("sub_library_access", library),
                find_table("sub_library_access", library),
                find_table("db_users", library),
            ),
            (sub_id,),
        )
    except Exception:
        logger.exception("Database error bij list_sublibrary_members")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    items = [{"uuid": str(r[0]), "name": f"{r[1]} {r[2]}", "code": r[3]} for r in (rows or [])]
    return jsonify({"status": "success", "members": items}), 200


# ============================================================
# Toegang toevoegen/intrekken
# ============================================================
@csrf.exempt
@api_routes.route("/api/sublibraries/<int:sub_id>/members", methods=["POST"])
@limiter.limit("30 per minute")
def manage_sublibrary_members(sub_id):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    user_uuids = data.get("user_uuids") or []
    action = (data.get("action") or "").strip()

    if action not in ("add", "remove"):
        return jsonify({"status": "fail", "message": "Ongeldige actie"}), 400
    if not user_uuids:
        return jsonify({"status": "fail", "message": "Geen gebruikers opgegeven"}), 400

    try:
        if action == "add":
            for uid in user_uuids:
                sql_execute(
                    sql.SQL("INSERT INTO {0} (sub_library_id, user_uuid) VALUES (%s, %s) ON CONFLICT DO NOTHING").format(
                        find_table("sub_library_access", library)
                    ),
                    (sub_id, uid),
                )
        else:
            for uid in user_uuids:
                sql_execute(
                    sql.SQL("DELETE FROM {0} WHERE sub_library_id = %s AND user_uuid = %s").format(
                        find_table("sub_library_access", library)
                    ),
                    (sub_id, uid),
                )
    except Exception:
        logger.exception("Database error bij manage_sublibrary_members")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Toegang bijgewerkt"}), 200


# ============================================================
# Kandidaten (leden zonder toegang)
# ============================================================
@api_routes.route("/api/sublibraries/<int:sub_id>/candidates", methods=["GET"])
def list_sublibrary_candidates(sub_id):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    q = (request.args.get("q") or "").strip()

    try:
        if q:
            rows = sql_command(
                sql.SQL(
                    "SELECT u.uuid, u.first_name, u.last_name, u.code "
                    "FROM {0} u "
                    "WHERE u.uuid NOT IN (SELECT user_uuid FROM {1} WHERE sub_library_id = %s) "
                    "AND (LOWER(u.first_name) LIKE %s OR LOWER(u.last_name) LIKE %s OR LOWER(u.code) LIKE %s) "
                    "ORDER BY u.last_name LIMIT 50"
                ).format(
                    find_table("db_users", library),
                    find_table("sub_library_access", library),
                ),
                (sub_id, f"%{q.lower()}%", f"%{q.lower()}%", f"%{q.lower()}%"),
            )
        else:
            rows = sql_command(
                sql.SQL(
                    "SELECT u.uuid, u.first_name, u.last_name, u.code "
                    "FROM {0} u "
                    "WHERE u.uuid NOT IN (SELECT user_uuid FROM {1} WHERE sub_library_id = %s) "
                    "ORDER BY u.last_name LIMIT 50"
                ).format(
                    find_table("db_users", library),
                    find_table("sub_library_access", library),
                ),
                (sub_id,),
            )
    except Exception:
        logger.exception("Database error bij list_sublibrary_candidates")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    items = [{"uuid": str(r[0]), "name": f"{r[1]} {r[2]}", "code": r[3]} for r in (rows or [])]
    return jsonify({"status": "success", "members": items}), 200
