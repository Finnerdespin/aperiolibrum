"""Gebruikersflags per bibliotheek (`db_users.<lib>`).

Beheer van `is_beta_tester`, `can_report`, `email_notifications`, `role` en het
ontgrendelen van een account. In het portaal mag élke rol (incl. `super_owner`)
worden toegekend; de hoofdbapp toont super_owner nooit in een dropdown.
"""
from psycopg import sql

from flask import jsonify, request, session

from python.db import db_query, db_execute, find_table
from python.utils import full_name_sql, ASSIGNABLE_ROLES, ROLE_LABELS
from python.audit import log_event
from python.utils import admin_required
from ._shared import api_routes, limiter, logger


@api_routes.route("/api/admin/users", methods=["GET"])
@admin_required
def list_users():
    library = (request.args.get("library") or "").strip()
    if not library:
        return jsonify({"status": "fail", "message": "Geen bibliotheek opgegeven."}), 400

    try:
        query = sql.SQL(
            "SELECT uuid, {0}, email, role, is_beta_tester, can_report, email_notifications, "
            "failed_login_attempts, locked_until, hashed_password "
            "FROM {1} ORDER BY role, last_name NULLS LAST, first_name"
        ).format(full_name_sql(), find_table("db_users", library))
        rows = db_query(query)
    except Exception:
        logger.exception("Database error bij list_users")
        return jsonify({"status": "fail", "message": "Onbekende bibliotheek."}), 400

    users = [
        {
            "uuid": str(r[0]),
            "name": r[1],
            "email": r[2],
            "role": r[3],
            "role_label": ROLE_LABELS.get(r[3], r[3]),
            "is_beta_tester": bool(r[4]),
            "can_report": bool(r[5]),
            "email_notifications": bool(r[6]),
            "failed_login_attempts": r[7] or 0,
            "locked_until": r[8].isoformat() if r[8] else None,
            "has_password": bool(r[9] and str(r[9]).strip() not in ("", "NULL")),
        }
        for r in rows
    ]
    return jsonify({"status": "success", "users": users, "roles": ASSIGNABLE_ROLES}), 200


@api_routes.route("/api/admin/users/update", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def update_user():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    field = (data.get("field") or "").strip()
    value = data.get("value")

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens."}), 400

    table = find_table("db_users", library)

    try:
        if not db_query(sql.SQL("SELECT 1 FROM {0} WHERE uuid = %s").format(table), (user_uuid,)):
            return jsonify({"status": "fail", "message": "Gebruiker niet gevonden."}), 404

        if field in ("is_beta_tester", "can_report", "email_notifications"):
            db_execute(sql.SQL("UPDATE {0} SET {c} = %s WHERE uuid = %s").format(table, c=sql.Identifier(field)), (bool(value), user_uuid))
        elif field == "role":
            if value not in ASSIGNABLE_ROLES:
                return jsonify({"status": "fail", "message": "Ongeldige rol."}), 400
            if str(user_uuid) == str(session.get("user")):
                return jsonify({"status": "fail", "message": "Je kunt je eigen rol niet wijzigen."}), 400
            db_execute(sql.SQL("UPDATE {0} SET role = %s WHERE uuid = %s").format(table), (value, user_uuid))
        elif field == "unlock":
            db_execute(sql.SQL("UPDATE {0} SET failed_login_attempts = 0, locked_until = NULL WHERE uuid = %s").format(table), (user_uuid,))
        else:
            return jsonify({"status": "fail", "message": "Onbekend veld."}), 400
    except Exception:
        logger.exception("Database error bij update_user")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("user.update", target_library=library, detail=f"{user_uuid}: {field} = {value!r}")
    return jsonify({"status": "success", "message": "Opgeslagen."}), 200
