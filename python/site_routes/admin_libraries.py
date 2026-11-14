"""Beheer van bibliotheken (`public.all_dbs`) + nieuwe bibliotheek aanmaken."""
import json

from psycopg import sql

from flask import jsonify, request, session

from python.db import db_query, db_execute, db_execute_many
from python.library_manage import create_library, SCHEMAS
from python.audit import log_event
from python.utils import admin_required
from ._shared import api_routes, limiter, logger

ALLOWED_CODE_SYSTEMS = ("genre", "initials", "custom_prefix", "custom")
EDITABLE_FIELDS = {
    "hidden",
    "beta_always_on",
    "book_code_system",
    "book_code_custom_prefix",
    "email_suffix",
    "discord_webhook",
}


def _as_add_on_list(value):
    """Normaliseert `all_dbs.add_ons` (JSONB) naar een lijst strings.

    psycopg geeft jsonb normaal als Python-object terug, maar een oude/ruwe
    waarde kan ook een string zijn; beide worden hier afgehandeld.
    """
    if value is None:
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return []


@api_routes.route("/api/admin/libraries", methods=["GET"])
@admin_required
def admin_list_libraries():
    try:
        rows = db_query(
            "SELECT name_db, hidden, beta_always_on, book_code_system, "
            "book_code_custom_prefix, email_suffix, discord_webhook, add_ons "
            "FROM public.all_dbs ORDER BY name_db"
        )
        libs = [
            {
                "name_db": r[0],
                "hidden": bool(r[1]),
                "beta_always_on": bool(r[2]),
                "book_code_system": r[3],
                "book_code_custom_prefix": r[4],
                "email_suffix": r[5],
                "discord_webhook": r[6],
                "add_ons": _as_add_on_list(r[7]),
            }
            for r in rows
        ]
        return jsonify({"status": "success", "libraries": libs}), 200
    except Exception:
        logger.exception("Database error bij list_libraries")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/admin/libraries/create", methods=["POST"])
@limiter.limit("10 per hour")
@admin_required
def create_library_route():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()

    ok, err = create_library(name)
    if not ok:
        return jsonify({"status": "fail", "message": err}), 400

    log_event("library.create", target_library=name, detail="Nieuwe bibliotheek aangemaakt")
    return jsonify({"status": "success", "message": f"Bibliotheek '{name}' aangemaakt.", "library": name}), 200


@api_routes.route("/api/admin/libraries/update", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def update_library():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    field = (data.get("field") or "").strip()
    value = data.get("value")

    if not name or field not in EDITABLE_FIELDS:
        return jsonify({"status": "fail", "message": "Ongeldige aanvraag."}), 400

    if not db_query("SELECT 1 FROM public.all_dbs WHERE name_db = %s", (name,)):
        return jsonify({"status": "fail", "message": "Bibliotheek niet gevonden."}), 404

    col = sql.Identifier(field)

    try:
        if field == "hidden" or field == "beta_always_on":
            db_execute(sql.SQL("UPDATE public.all_dbs SET {c} = %s WHERE name_db = %s").format(c=col), (bool(value), name))
        elif field == "book_code_system":
            if value not in ALLOWED_CODE_SYSTEMS:
                return jsonify({"status": "fail", "message": "Ongeldig codesysteem."}), 400
            db_execute(sql.SQL("UPDATE public.all_dbs SET {c} = %s WHERE name_db = %s").format(c=col), (value, name))
        elif field == "email_suffix":
            suffix = (value or "").strip().lower().lstrip("@")
            if suffix and (" " in suffix or "@" in suffix or "." not in suffix):
                return jsonify({"status": "fail", "message": "Ongeldige suffix (bv. so.antwerpen.be)."}), 400
            db_execute(sql.SQL("UPDATE public.all_dbs SET {c} = %s WHERE name_db = %s").format(c=col), (suffix or None, name))
        elif field == "discord_webhook":
            import re as _re
            url = (value or "").strip()
            if url and not _re.match(r"https://discord\.com/api/webhooks/\d+/.+", url):
                return jsonify({"status": "fail", "message": "Geen geldige Discord-webhook-URL."}), 400
            db_execute(sql.SQL("UPDATE public.all_dbs SET {c} = %s WHERE name_db = %s").format(c=col), (url or None, name))
        else:  # book_code_custom_prefix
            prefix = (value or "").strip() or None
            db_execute(sql.SQL("UPDATE public.all_dbs SET {c} = %s WHERE name_db = %s").format(c=col), (prefix, name))
    except Exception:
        logger.exception("Database error bij update_library")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("library.update", target_library=name, detail=f"{field} = {value!r}")
    return jsonify({"status": "success", "message": "Opgeslagen."}), 200


@api_routes.route("/api/admin/libraries/add-ons", methods=["POST"])
@limiter.limit("60 per minute")
@admin_required
def update_library_add_ons():
    """Zet de actieve add-ons van een bibliotheek (`all_dbs.add_ons`).

    Bepaalt welke betaalde features (`subscription_allows`) die bibliotheek mag
    gebruiken. De aangeleverde lijst vervangt de bestaande volledig.
    """
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    add_ons = data.get("add_ons")

    if not name or not isinstance(add_ons, list):
        return jsonify({"status": "fail", "message": "Ongeldige aanvraag."}), 400

    rows = db_query("SELECT add_ons FROM public.all_dbs WHERE name_db = %s", (name,))
    if not rows:
        return jsonify({"status": "fail", "message": "Bibliotheek niet gevonden."}), 404

    wanted = sorted({str(item).strip() for item in add_ons if str(item).strip()})

    # Toegestaan: alles wat als add-on verkocht wordt, plus wat de bibliotheek al
    # heeft (zodat een bestaande sleutel niet per ongeluk niet-opgeslagen raakt).
    allowed = {r[0] for r in db_query(
        "SELECT feature FROM public.subscription_features WHERE purchasable = true")}
    allowed |= set(_as_add_on_list(rows[0][0]))
    unknown = [item for item in wanted if item not in allowed]
    if unknown:
        return jsonify({"status": "fail", "message": "Onbekende add-on(s): " + ", ".join(unknown)}), 400

    try:
        db_execute("UPDATE public.all_dbs SET add_ons = %s::jsonb WHERE name_db = %s",
                   (json.dumps(wanted), name))
    except Exception:
        logger.exception("Database error bij update_library_add_ons")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    log_event("library.add_ons", target_library=name, detail=f"add_ons = {wanted}")
    return jsonify({"status": "success", "message": "Opgeslagen.", "add_ons": wanted}), 200


@api_routes.route("/api/admin/libraries/delete", methods=["POST"])
@limiter.limit("5 per hour")
@admin_required
def delete_library():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    confirm = (data.get("confirm") or "").strip()

    if not name:
        return jsonify({"status": "fail", "message": "Geen bibliotheek opgegeven."}), 400
    if confirm != name:
        return jsonify({"status": "fail", "message": "Bevestig door de exacte naam over te typen."}), 400
    if name == session.get("library"):
        return jsonify({"status": "fail", "message": "Je kunt de bibliotheek waarin je bent ingelogd niet verwijderen."}), 400
    if not db_query("SELECT 1 FROM public.all_dbs WHERE name_db = %s", (name,)):
        return jsonify({"status": "fail", "message": "Bibliotheek niet gevonden."}), 404

    statements = []
    for schema in SCHEMAS:
        statements.append(sql.SQL("DROP TABLE IF EXISTS {t} CASCADE").format(t=sql.Identifier(schema, name)))
    statements.append(sql.SQL("DELETE FROM public.all_dbs WHERE name_db = {n}").format(n=sql.Literal(name)))

    try:
        db_execute_many(statements)
    except Exception:
        logger.exception("Database error bij delete_library")
        return jsonify({"status": "fail", "message": "Verwijderen mislukt (zie serverlog)."}), 500

    log_event("library.delete", target_library=name, detail="Bibliotheek verwijderd")
    return jsonify({"status": "success", "message": f"Bibliotheek '{name}' verwijderd."}), 200
