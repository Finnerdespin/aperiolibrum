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


class VacationLookupError(Exception):
    """Vakantie-intervallen konden niet worden opgehaald (DB-fout)."""


def _load_vacation_intervals(library):
    """Haal alle nog niet afgelopen vakantie-intervallen op (end_date >= vandaag).

    Faalt luidruchtig: een DB-fout wordt gelogd en als `VacationLookupError`
    doorgegeven, zodat aanroepers een mislukte lookup niet stilzwijgend als
    een lege vakantiekalender kunnen behandelen (issue #144).
    """
    try:
        rows = sql_command(
            sql.SQL("SELECT vacation_type, start_date, end_date FROM {0} WHERE end_date >= CURRENT_DATE ORDER BY start_date, end_date").format(_vac(library))
        )
        return [(r[0] or "pause", r[1], r[2]) for r in (rows or [])]
    except Exception as exc:
        logger.exception("Kon vakantie-intervallen niet laden voor %s", library)
        raise VacationLookupError(str(exc)) from exc


def _merge_intervals(intervals):
    """Voeg overlappende of aansluitende intervallen samen tot disjuncte componenten."""
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda iv: (iv[1], iv[2]))
    components = []
    cur_start, cur_end = ordered[0][1], ordered[0][2]
    has_pause = ordered[0][0] == "pause"
    for vtype, s, e in ordered[1:]:
        if s <= cur_end + timedelta(days=1):
            cur_end = max(cur_end, e)
            if vtype == "pause":
                has_pause = True
        else:
            components.append((cur_start, cur_end, has_pause))
            cur_start, cur_end = s, e
            has_pause = vtype == "pause"
    components.append((cur_start, cur_end, has_pause))
    return components


def _adjust_due_date(library, due_date):
    """Past een inleverdatum aan op basis van vakantieperiodes.

    Haalt alle nog niet afgelopen intervallen in één query op, voegt
    overlappende/aansluitende intervallen samen tot disjuncte componenten
    (deterministisch) en schuift de datum tot hij buiten elk interval ligt.
    Geeft None terug als binnen de limiet geen geldige datum gevonden wordt.
    """
    if not due_date:
        return due_date
    d = due_date
    intervals = _load_vacation_intervals(library)
    components = _merge_intervals(intervals)
    visited = set()
    for _ in range(60):
        comp = None
        for cs, ce, has_pause in components:
            if cs <= d <= ce:
                comp = (cs, ce, has_pause)
                break
        if comp is None:
            return d
        if d in visited:
            return None
        visited.add(d)
        cs, ce, has_pause = comp
        if has_pause:
            d = ce + timedelta(days=1)
        else:
            d = cs - timedelta(days=1)
    return None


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


def _require_vacations_admin():
    library = session.get("library")
    if not library or session.get("user_role") not in BOOK_MANAGE_ROLES:
        return None, (jsonify({"status": "fail", "message": "Geen toegang"}), 403)
    if not subscription_allows("vakanties", library):
        return None, (jsonify({"status": "fail", "message": "Add-on niet actief"}), 403)
    return library, None


@api_routes.route("/api/vacations", methods=["GET"])
@limiter.limit("30 per minute")
def list_vacations():
    library, err = _require_vacations_admin()
    if err:
        return err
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
    library, err = _require_vacations_admin()
    if err:
        return err
    user_uuid = session.get("user")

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
    library, err = _require_vacations_admin()
    if err:
        return err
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
