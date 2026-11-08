"""Vakantieperiodes en automatische uitleenverlenging.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from datetime import date, timedelta
from flask import jsonify

from python.sql_utils import *
from python.utils import *
from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


def _vac(library):
    return sql.Identifier("books", library + "_vacations")


def _adjust_due_date(library, due_date):
    """Past een inleverdatum aan op basis van vakantieperiodes.

    - PAUZE: schuif de datum op tot na de vakantieperiode.
    - STOP: schuif de datum terug tot vóór de vakantieperiode. Alleen relevante
      (nog niet afgelopen) STOP-vakanties tellen mee, zodat een lening die pas
      ná een vakantie is aangemaakt ongewijzigd blijft. Een lening vóór de
      vakantie loopt maximaal tot de dag vóór de vakantie.
    """
    if not due_date:
        return due_date
    d = due_date
    for _ in range(60):
        # zoek een vakantieperiode die de huidige datum raakt
        vac = None
        try:
            rows = sql_command(
                sql.SQL("SELECT vacation_type, start_date, end_date FROM {0} WHERE %s BETWEEN start_date AND end_date LIMIT 1").format(_vac(library)),
                (d,),
            )
            if rows:
                vac = rows[0]
        except Exception:
            break
        if not vac:
            # STOP: een datum op of ná de start van een (nog niet afgelopen)
            # STOP-vakantie schuift terug naar vóór die vakantie.
            stop_vac = None
            try:
                rows = sql_command(
                    sql.SQL("SELECT start_date FROM {0} WHERE vacation_type = 'stop' AND %s >= start_date AND end_date >= CURRENT_DATE ORDER BY start_date DESC LIMIT 1").format(_vac(library)),
                    (d,),
                )
                if rows:
                    stop_vac = rows[0]
            except Exception:
                break
            if stop_vac:
                d = stop_vac[0] - timedelta(days=1)
                continue
            break
        vtype, start, end = vac
        if vtype == "pause":
            d = end + timedelta(days=1)
        else:  # stop
            d = start - timedelta(days=1)
    return d


def _is_vacation(library, d):
    """Geeft True als datum d in een vakantieperiode valt."""
    try:
        rows = sql_command(
            sql.SQL("SELECT 1 FROM {0} WHERE %s BETWEEN start_date AND end_date LIMIT 1").format(_vac(library)),
            (d,),
        )
        return bool(rows)
    except Exception:
        return False


def _extend_due_date(library, due_date):
    return _adjust_due_date(library, due_date)


@csrf.exempt
@api_routes.route("/api/vacations", methods=["GET"])
@limiter.limit("30 per minute")
def list_vacations():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        rows = sql_command(
            sql.SQL("SELECT id, name, start_date, end_date, vacation_type, created_at FROM {0} ORDER BY start_date").format(_vac(library))
        )
        items = [{"id": r[0], "name": r[1], "start_date": r[2].isoformat() if r[2] else None,
                  "end_date": r[3].isoformat() if r[3] else None,
                  "vacation_type": r[4] or "pause",
                  "created_at": r[5].isoformat() if r[5] else None} for r in rows]
    except Exception:
        logger.exception("Database error bij list_vacations")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "vacations": items}), 200


@csrf.exempt
@api_routes.route("/api/vacations", methods=["POST"])
@limiter.limit("10 per minute")
def create_vacation():
    library = session.get("library")
    role = session.get("user_role")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    start = data.get("start_date")
    end = data.get("end_date")
    vtype = (data.get("vacation_type") or "pause").strip().lower()
    if vtype not in ("pause", "stop"):
        return jsonify({"status": "fail", "message": "Type moet 'pause' of 'stop' zijn"}), 400
    if not name or not start or not end:
        return jsonify({"status": "fail", "message": "Naam, start- en einddatum zijn verplicht"}), 400
    try:
        from datetime import date as _d
        s = _d.fromisoformat(start)
        e = _d.fromisoformat(end)
    except (ValueError, TypeError):
        return jsonify({"status": "fail", "message": "Ongeldige datum (YYYY-MM-DD)"}), 400
    if e < s:
        return jsonify({"status": "fail", "message": "Einddatum moet na startdatum liggen"}), 400

    try:
        sql_command(
            sql.SQL("INSERT INTO {0} (name, start_date, end_date, vacation_type, created_by) VALUES (%s, %s, %s, %s, %s)").format(_vac(library)),
            (name, s, e, vtype, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij create_vacation")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "message": "Vakantieperiode toegevoegd"}), 200


@csrf.exempt
@api_routes.route("/api/vacations/<int:vac_id>", methods=["DELETE"])
@limiter.limit("10 per minute")
def delete_vacation(vac_id):
    library = session.get("library")
    role = session.get("user_role")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE id = %s").format(_vac(library)),
            (vac_id,),
        )
    except Exception:
        logger.exception("Database error bij delete_vacation")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "message": "Vakantieperiode verwijderd"}), 200


def check_vacation_conflict(library, due_date):
    """Helper: geeft de aangepaste inleverdatum terug (schuift op bij vakantie)."""
    return _extend_due_date(library, due_date)
