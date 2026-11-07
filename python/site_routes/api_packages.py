"""Beheer van abonnementspakketten (super_owner).

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import json as _json
from flask import jsonify
from python.sql_utils import *
from python.utils import *
from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


def _is_super_owner():
    return session.get("user_role") == "super_owner"


@csrf.exempt
@api_routes.route("/api/packages", methods=["GET"])
@limiter.limit("30 per minute")
def list_packages():
    if not _is_super_owner():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        rows = sql_command(
            "SELECT name, display_name, monthly_pricing, yearly_pricing, features, badge, icon, in_development "
            "FROM public.subscription_packages ORDER BY monthly_pricing"
        )
        items = []
        for name, display, monthly, yearly, feats, badge, icon, indev in rows:
            fval = feats
            if isinstance(fval, str):
                try:
                    fval = _json.loads(fval)
                except ValueError:
                    fval = []
            items.append({
                "name": name,
                "display_name": display,
                "monthly_pricing": float(monthly or 0),
                "yearly_pricing": float(yearly or 0),
                "features": list(fval) if isinstance(fval, (list, tuple)) else [],
                "badge": badge,
                "icon": icon,
                "in_development": bool(indev),
            })
    except Exception:
        logger.exception("Database error bij list_packages")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "packages": items}), 200


@csrf.exempt
@api_routes.route("/api/packages", methods=["POST"])
@limiter.limit("10 per minute")
def create_package():
    if not _is_super_owner():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    display_name = (data.get("display_name") or "").strip()
    monthly = data.get("monthly_pricing", 0)
    yearly = data.get("yearly_pricing", 0)
    features = data.get("features") or []
    badge = (data.get("badge") or "").strip() or None
    icon = (data.get("icon") or "package").strip()
    in_dev = bool(data.get("in_development", False))

    if not name or not display_name:
        return jsonify({"status": "fail", "message": "Naam en weergavenaam zijn verplicht"}), 400
    if not isinstance(features, list):
        return jsonify({"status": "fail", "message": "Features moet een lijst zijn"}), 400

    try:
        sql_command(
            "INSERT INTO public.subscription_packages (name, display_name, monthly_pricing, yearly_pricing, features, badge, icon, in_development) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (name, display_name, monthly, yearly, _json.dumps(features), badge, icon, in_dev),
        )
    except Exception:
        logger.exception("Database error bij create_package")
        return jsonify({"status": "fail", "message": "Serverfout (naam mogelijk al in gebruik)"}), 500
    return jsonify({"status": "success", "message": "Pakket aangemaakt"}), 200


@csrf.exempt
@api_routes.route("/api/packages/<name>", methods=["PUT"])
@limiter.limit("10 per minute")
def update_package(name):
    if not _is_super_owner():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    fields = []
    params = []
    if "display_name" in data:
        fields.append("display_name = %s"); params.append(data["display_name"])
    if "monthly_pricing" in data:
        fields.append("monthly_pricing = %s"); params.append(data["monthly_pricing"])
    if "yearly_pricing" in data:
        fields.append("yearly_pricing = %s"); params.append(data["yearly_pricing"])
    if "features" in data:
        fields.append("features = %s"); params.append(_json.dumps(data["features"]))
    if "badge" in data:
        fields.append("badge = %s"); params.append(data["badge"] or None)
    if "icon" in data:
        fields.append("icon = %s"); params.append(data["icon"])
    if "in_development" in data:
        fields.append("in_development = %s"); params.append(bool(data["in_development"]))

    if not fields:
        return jsonify({"status": "fail", "message": "Geen velden om bij te werken"}), 400

    params.append(name)
    try:
        sql_execute(
            "UPDATE public.subscription_packages SET " + ", ".join(fields) + " WHERE name = %s",
            tuple(params),
        )
    except Exception:
        logger.exception("Database error bij update_package")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "message": "Pakket bijgewerkt"}), 200


@csrf.exempt
@api_routes.route("/api/packages/<name>", methods=["DELETE"])
@limiter.limit("10 per minute")
def delete_package(name):
    if not _is_super_owner():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        sql_execute("DELETE FROM public.subscription_packages WHERE name = %s", (name,))
    except Exception:
        logger.exception("Database error bij delete_package")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "message": "Pakket verwijderd"}), 200


@csrf.exempt
@api_routes.route("/api/packages/base", methods=["GET"])
@limiter.limit("30 per minute")
def get_base_package():
    if not _is_super_owner():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    try:
        rows = sql_command(
            "SELECT display_name, monthly_pricing, yearly_pricing FROM public.subscription_features WHERE feature = 'tier'"
        )
        if not rows:
            return jsonify({"status": "success", "base": {"label": "Abonnement", "monthly": 0, "yearly": 0}}), 200
        return jsonify({"status": "success", "base": {"label": rows[0][0] or "Abonnement", "monthly": float(rows[0][1] or 0), "yearly": float(rows[0][2] or 0)}}), 200
    except Exception:
        logger.exception("Database error bij get_base_package")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/packages/base", methods=["PUT"])
@limiter.limit("10 per minute")
def update_base_package():
    if not _is_super_owner():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    fields = []
    params = []
    if "label" in data:
        fields.append("display_name = %s"); params.append(data["label"])
    if "monthly_pricing" in data:
        fields.append("monthly_pricing = %s"); params.append(data["monthly_pricing"])
    if "yearly_pricing" in data:
        fields.append("yearly_pricing = %s"); params.append(data["yearly_pricing"])

    if not fields:
        return jsonify({"status": "fail", "message": "Geen velden om bij te werken"}), 400

    params.append("tier")
    try:
        sql_execute(
            "UPDATE public.subscription_features SET " + ", ".join(fields) + " WHERE feature = %s",
            tuple(params),
        )
    except Exception:
        logger.exception("Database error bij update_base_package")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "message": "Basispakket bijgewerkt"}), 200
