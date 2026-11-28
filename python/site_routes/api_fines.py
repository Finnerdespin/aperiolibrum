"""Te-laat boetes: overzicht en betaling."""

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
    is_staff = role in ("super_owner", "owner", "co-owner", "admin", "leerkracht")
    target = request.args.get("user_uuid")
    # Staf ziet standaard alle boetes; een specifieke gebruiker kan worden opgevraagd.
    # Gewone leden zien alleen hun eigen boetes.
    if not is_staff:
        target = user_uuid
    if target and target != user_uuid and not is_staff:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        if target:
            rows = sql_command(
                sql.SQL("""SELECT f.id, f.user_uuid, f.loan_uuid, f.amount, f.reason, f.created_at, f.paid_at, {0}
                           FROM {1} f
                           LEFT JOIN {2} u ON u.uuid = f.user_uuid
                           WHERE f.user_uuid = %s ORDER BY f.created_at DESC""").format(
                    full_name_sql(),
                    sql.Identifier("books", library + "_fines"),
                    find_table("db_users", library),
                ),
                (target,),
            )
        else:
            rows = sql_command(
                sql.SQL("""SELECT f.id, f.user_uuid, f.loan_uuid, f.amount, f.reason, f.created_at, f.paid_at, {0}
                           FROM {1} f
                           LEFT JOIN {2} u ON u.uuid = f.user_uuid
                           ORDER BY f.created_at DESC""").format(
                    full_name_sql(),
                    sql.Identifier("books", library + "_fines"),
                    find_table("db_users", library),
                ),
            )
        items = [
            {"id": r[0], "user_uuid": str(r[1]), "loan_uuid": str(r[2]) if r[2] else None,
             "amount": float(r[3]), "reason": r[4],
             "created_at": r[5].isoformat() if r[5] else None,
             "paid_at": r[6].isoformat() if r[6] else None,
             "paid": bool(r[6]),
             "user_name": r[7] or str(r[1])}
            for r in (rows or [])
        ]
        return jsonify({"status": "success", "fines": items}), 200
    except Exception:
        logger.exception("Database error bij list_fines")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/fines/<int:fine_id>/pay", methods=["POST"])
@limiter.limit("10 per minute")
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
        from python.audit import log_event
        try:
            log_event("fine_paid", library=library, user_uuid=session.get("user"),
                      user_name=session.get("user_name"),
                      detail=f"Boete {fine_id} als betaald gemarkeerd")
        except Exception:
            logger.exception("Audit log mislukt bij pay_fine")
        return jsonify({"status": "success", "message": "Boete betaald"}), 200
    except Exception:
        logger.exception("Database error bij pay_fine")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
