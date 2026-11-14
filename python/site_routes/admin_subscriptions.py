"""Beheer van `public.subscription_features` (gratis features + betaalde add-ons
+ basispakket-prijs in de meta-rij `feature = 'tier'`)."""
from flask import jsonify, request

from python.db import db_query, db_execute
from python.audit import log_event
from python.utils import admin_required
from ._shared import api_routes, limiter, logger


def _to_float(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


@api_routes.route("/api/admin/subscriptions", methods=["GET"])
@admin_required
def list_subscriptions():
    try:
        rows = db_query(
            "SELECT feature, display_name, purchasable, monthly_pricing, yearly_pricing, "
            "badge, in_development, icon, free FROM public.subscription_features ORDER BY feature"
        )
        feats = [
            {
                "feature": r[0],
                "display_name": r[1],
                "purchasable": bool(r[2]),
                "monthly_pricing": float(r[3] or 0),
                "yearly_pricing": float(r[4] or 0),
                "badge": r[5] or "",
                "in_development": bool(r[6]),
                "icon": r[7] or "",
                "free": bool(r[8]),
            }
            for r in rows
        ]
        return jsonify({"status": "success", "features": feats}), 200
    except Exception:
        logger.exception("Database error bij list_subscriptions")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/admin/subscriptions/upsert", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def upsert_subscription():
    data = request.get_json(silent=True) or {}
    feature = (data.get("feature") or "").strip()
    if not feature:
        return jsonify({"status": "fail", "message": "Feature-sleutel is verplicht."}), 400

    display_name = (data.get("display_name") or "").strip() or feature.replace("_", " ")
    free = bool(data.get("free"))
    purchasable = bool(data.get("purchasable"))
    in_dev = bool(data.get("in_development"))
    badge = (data.get("badge") or "").strip() or None
    icon = (data.get("icon") or "").strip() or None
    monthly = _to_float(data.get("monthly_pricing"))
    yearly = _to_float(data.get("yearly_pricing"))

    try:
        db_execute(
            "INSERT INTO public.subscription_features "
            "(feature, display_name, free, purchasable, monthly_pricing, yearly_pricing, badge, in_development, icon) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (feature) DO UPDATE SET "
            "display_name = EXCLUDED.display_name, free = EXCLUDED.free, purchasable = EXCLUDED.purchasable, "
            "monthly_pricing = EXCLUDED.monthly_pricing, yearly_pricing = EXCLUDED.yearly_pricing, "
            "badge = EXCLUDED.badge, in_development = EXCLUDED.in_development, icon = EXCLUDED.icon",
            (feature, display_name, free, purchasable, monthly, yearly, badge, in_dev, icon),
        )
    except Exception:
        logger.exception("Database error bij upsert_subscription")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("subscription.upsert", detail=f"{feature}: free={free} purchasable={purchasable}")
    return jsonify({"status": "success", "message": "Opgeslagen."}), 200


@api_routes.route("/api/admin/subscriptions/delete", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def delete_subscription():
    data = request.get_json(silent=True) or {}
    feature = (data.get("feature") or "").strip()
    if not feature:
        return jsonify({"status": "fail", "message": "Feature-sleutel is verplicht."}), 400
    if feature == "tier":
        return jsonify({"status": "fail", "message": "De meta-rij 'tier' (basispakket) kan niet verwijderd worden."}), 400

    try:
        db_execute("DELETE FROM public.subscription_features WHERE feature = %s", (feature,))
    except Exception:
        logger.exception("Database error bij delete_subscription")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("subscription.delete", detail=feature)
    return jsonify({"status": "success", "message": "Verwijderd."}), 200
