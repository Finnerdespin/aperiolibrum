"""Te-laat boetes (Koha-inspired): overzicht en betaling."""

from flask import jsonify, request, session

from python.sql_utils import *
from python.utils import *
from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


@api_routes.route("/api/fines", methods=["GET"])
def list_fines():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    role = session.get("user_role")
    target = request.args.get("user_uuid") or user_uuid
    if target != user_uuid and role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        rows = sql_command(
            sql.SQL("""SELECT id, user_uuid, loan_uuid, amount, reason, created_at, paid_at
                       FROM {0} WHERE user_uuid = %s ORDER BY created_at DESC""").format(
                sql.Identifier("books", library + "_fines")
            ),
            (target,),
        )
        items = [
            {"id": r[0], "user_uuid": str(r[1]), "loan_uuid": str(r[2]) if r[2] else None,
             "amount": float(r[3]), "reason": r[4],
             "created_at": r[5].isoformat() if r[5] else None,
             "paid_at": r[6].isoformat() if r[6] else None,
             "paid": bool(r[6])}
            for r in (rows or [])
        ]
        return jsonify({"status": "success", "fines": items}), 200
    except Exception:
        logger.exception("Database error bij list_fines")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/fines/<int:fine_id>/pay", methods=["POST"])
@csrf.exempt
def pay_fine(fine_id):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET paid_at = now() WHERE id = %s").format(
                sql.Identifier("books", library + "_fines")
            ),
            (fine_id,),
        )
        return jsonify({"status": "success", "message": "Boete betaald"}), 200
    except Exception:
        logger.exception("Database error bij pay_fine")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
