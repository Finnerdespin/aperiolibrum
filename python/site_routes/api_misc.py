"""Openbare en beheerafhankelijke endpoints: robots.txt, demoboeken,
bibliotheeklijst, bibliotheekinstellingen en de retentie-opruiming.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import hmac
import bcrypt
import json
import secrets
from uuid import uuid4
from flask import jsonify

from python.sql_utils import *
from python.utils import *
from python.utils import _save_session_user
from python.mail import send_email
from python.sql_commands import update_reserved_books, expire_reservations, EXPIRE_THROTTLE_SECONDS
from python.loan_notifications import notify_available_reservations, notify_loaned_reservation
from python.bug_reports import build_issue_body, clean_text, resolve_labels
from python.achievements import (
    ACHIEVEMENT_BY_KEY,
    award_welcome,
    award_after_lending,
    award_after_reservation,
    award_after_return,
    sync_badge_achievement,
    award,
    revoke,
    add_xp_log,
    total_xp,
    get_level_progress,
    add_xp_boost,
    get_active_boost,
    roll_login_boost,
    award_loan_xp,
)

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *
from python.settings import library_setting

@api_routes.route("/robots.txt")
def robot_rules():
    rules = "User-agent: *\nDisallow: /api/"
    return rules, 200, {"Content-Type": "text/plain"}

@csrf.exempt
@api_routes.route("/api/demo/books")
def demo_books():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"status": "success", "books": []})
    try:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = 'SELECT name, genre, state FROM public.demo_books WHERE name ILIKE %s ESCAPE \'\\\' ORDER BY name LIMIT 15'
        rows = sql_command(query, ("%" + escaped + "%",))
        books = [{"name": r[0], "genre": r[1], "state": r[2]} for r in rows]
    except Exception:
        logger.exception("Database error bij demo_books")
        books = []
    return jsonify({"status": "success", "books": books})

@csrf.exempt
@api_routes.route("/api/libraries", methods=["GET"])
def list_libraries():
    try:
        rows = sql_command("SELECT name_db FROM all_dbs WHERE COALESCE(hidden, FALSE) = FALSE ORDER BY name_db")
        return jsonify({"status": "success", "libraries": [r[0] for r in rows]}), 200
    except Exception:
        logger.exception("Database error bij list_libraries")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@api_routes.route("/api/settings/discord-webhook", methods=["POST"])
def save_discord_webhook():
    library = session.get("library")
    if not library or not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    webhook_url = (data.get("webhook_url") or "").strip()

    if webhook_url and not re.match(r"https://discord\.com/api/webhooks/\d+/.+", webhook_url):
        return jsonify({"status": "fail", "message": "This does not look like a valid Discord webhook URL"}), 400

    try:
        sql_execute(
            "UPDATE all_dbs SET discord_webhook = %s WHERE name_db = %s",
            (webhook_url or None, library),
        )
        return jsonify({"status": "success", "message": "Settings saved"}), 200
    except Exception:
        logger.exception("Database error bij save_discord_webhook")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@api_routes.route("/api/settings/book-code-system", methods=["POST"])
def save_book_code_system():
    library = session.get("library")
    if not library or not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    code_system = (data.get("code_system") or "genre").strip()
    custom_prefix = (data.get("custom_prefix") or "").strip() or None

    if code_system not in ("genre", "initials", "custom_prefix", "custom"):
        return jsonify({"status": "fail", "message": "Ongeldig codesysteem"}), 400

    try:
        sql_execute(
            "UPDATE all_dbs SET book_code_system = %s, book_code_custom_prefix = %s WHERE name_db = %s",
            (code_system, custom_prefix, library),
        )
        return jsonify({"status": "success", "message": "Codesysteem opgeslagen"}), 200
    except Exception:
        logger.exception("Database error bij save_book_code_system")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@api_routes.route("/api/settings/email-suffix", methods=["POST"])
def save_email_suffix():
    library = session.get("library")
    if not library or not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    suffix = (data.get("email_suffix") or "").strip().lower().lstrip("@")

    if suffix and (" " in suffix or "@" in suffix or "." not in suffix):
        return jsonify({"status": "fail", "message": "Ongeldige suffix. Gebruik bijv. so.antwerpen.be of laat leeg voor geen beperking."}), 400

    try:
        sql_execute(
            "UPDATE all_dbs SET email_suffix = %s WHERE name_db = %s",
            (suffix or None, library),
        )
        return jsonify({"status": "success", "message": "E-mailsuffix opgeslagen"}), 200
    except Exception:
        logger.exception("Database error bij save_email_suffix")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

@api_routes.route("/api/settings/fines", methods=["POST"])
@limiter.limit("10 per minute")
def save_fines():
    library = session.get("library")
    if not library or not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    try:
        per_day = float(data.get("fine_per_day"))
        escalation = float(data.get("fine_escalation"))
        fine_max = float(data.get("fine_max"))
    except (TypeError, ValueError):
        return jsonify({"status": "fail", "message": "Ongeldige waarden"}), 400
    if per_day < 0 or escalation < 0 or fine_max < 0:
        return jsonify({"status": "fail", "message": "Waarden mogen niet negatief zijn"}), 400

    try:
        sql_execute(
            "UPDATE all_dbs SET fine_per_day = %s, fine_escalation = %s, fine_max = %s WHERE name_db = %s",
            (per_day, escalation, fine_max, library),
        )
        return jsonify({"status": "success", "message": "Boete-instellingen opgeslagen"}), 200
    except Exception:
        logger.exception("Database error bij save_fines")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/settings/kiosk-pin", methods=["POST"])
@limiter.limit("10 per minute")
def save_kiosk_pin():
    """Stelt de kiosk-PIN in (of wist ze); alleen owner+.

    De PIN wordt gehasht opgeslagen: het portaal en de database tonen hem nooit
    terug, alleen `kiosk_pin IS NOT NULL` (of een lege waarde om te wissen).
    """
    library = session.get("library")
    if not library or not is_allowed_to("owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    pin = (data.get("pin") or "").strip()

    if not pin:
        try:
            sql_execute("UPDATE all_dbs SET kiosk_pin = NULL WHERE name_db = %s", (library,))
        except Exception:
            logger.exception("Database error bij save_kiosk_pin (wissen)")
            return jsonify({"status": "fail", "message": "Serverfout"}), 500
        return jsonify({"status": "success", "message": "Kiosk-PIN gewist"}), 200

    pattern = r"\d{%d,%d}" % (KIOSK_PIN_MIN_DIGITS, KIOSK_PIN_MAX_DIGITS)
    if not re.fullmatch(pattern, pin):
        return jsonify({
            "status": "fail",
            "message": f"De PIN bestaat uit {KIOSK_PIN_MIN_DIGITS} tot {KIOSK_PIN_MAX_DIGITS} cijfers.",
        }), 400

    hashed = bcrypt.hashpw(pin.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    try:
        sql_execute("UPDATE all_dbs SET kiosk_pin = %s WHERE name_db = %s", (hashed, library))
    except Exception:
        logger.exception("Database error bij save_kiosk_pin")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "message": "Kiosk-PIN opgeslagen"}), 200


@csrf.exempt
@api_routes.route("/api/settings/barcode-enter", methods=["POST"])
@limiter.limit("10 per minute")
def save_barcode_enter():
    """Zet of de bridge na een scan Enter mag 'indrukken' (alleen admin+)."""
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if not subscription_allows("barcode_bridge", library):
        return jsonify({"status": "fail", "message": "Add-on niet actief"}), 403

    data = request.get_json(silent=True) or {}
    value = data.get("barcode_enter")
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "ja", "yes", "on"):
            value = True
        elif lowered in ("false", "0", "nee", "no", "off"):
            value = False
        else:
            return jsonify({"status": "fail", "message": "Ongeldige waarde"}), 400
    if not isinstance(value, bool):
        return jsonify({"status": "fail", "message": "Ongeldige waarde"}), 400

    try:
        sql_execute("UPDATE public.all_dbs SET barcode_enter = %s WHERE name_db = %s", (value, library))
    except Exception:
        logger.exception("Database error bij save_barcode_enter")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "barcode_enter": value}), 200


@api_routes.route("/api/settings/library", methods=["POST"])
def save_library_settings():
    """Slaat meerdere bibliotheekinstellingen in één keer op (owner/co-owner)."""
    library = session.get("library")
    if not library or not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    allowed = {
        "default_loan_days": int,
        "reservation_hold_days": int,
        "reservation_max_active": int,
        "reservation_max_missed": int,
        "retention_loans_days": int,
        "retention_reservations_days": int,
        "loan_reminder_days": str,
        "notify_hour": int,
        "email_notifications_default": bool,
        "kiosk_roles": str,
        "fine_grace_days": int,
    }
    updates = {}
    for key, typ in allowed.items():
        if key in data:
            val = data.get(key)
            try:
                if typ is int:
                    val = int(val)
                    if val < 0:
                        raise ValueError
                elif typ is bool:
                    val = bool(val)
                elif typ is str:
                    val = str(val).strip()
            except (TypeError, ValueError):
                return jsonify({"status": "fail", "message": f"Ongeldige waarde voor {key}"}), 400
            updates[key] = val

    if not updates:
        return jsonify({"status": "fail", "message": "Geen instellingen opgegeven"}), 400

    # kiosk_roles: comma string
    if "kiosk_roles" in updates:
        updates["kiosk_roles"] = ",".join(
            x.strip() for x in str(updates["kiosk_roles"]).replace(" ", "").split(",") if x.strip()
        )
    # loan_reminder_days: comma string of ints
    if "loan_reminder_days" in updates:
        try:
            days = [int(x.strip()) for x in str(updates["loan_reminder_days"]).split(",") if x.strip()]
            updates["loan_reminder_days"] = ",".join(str(d) for d in days)
        except ValueError:
            return jsonify({"status": "fail", "message": "Ongeldige reminder-dagen"}), 400

    try:
        from python.settings import set_library_setting
        for key, val in updates.items():
            set_library_setting(library, key, val)
    except Exception:
        logger.exception("Database error bij save_library_settings")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Instellingen opgeslagen."}), 200

@api_routes.route("/api/admin/retention", methods=["POST"])
def run_retention_cleanup():
    """Verwijder verlopen leningen en reservaties ouder dan de bewaartermijn.
    Alleen voor owners/super_owners."""
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "super_owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        old_loans = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE returned_at IS NOT NULL AND returned_at < now() - make_interval(days => %s)").format(
                find_table("loans", library)
            ),
            (int(library_setting(library, "retention_loans_days", 730)),),
        )
        loan_count = old_loans[0][0] if old_loans and old_loans[0][0] else 0
        if loan_count > 0:
            sql_execute(
                sql.SQL("DELETE FROM {0} WHERE returned_at IS NOT NULL AND returned_at < now() - make_interval(days => %s)").format(
                    find_table("loans", library)
                ),
                (int(library_setting(library, "retention_loans_days", 730)),),
            )

        old_res = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE status IN ('expired','cancelled','fulfilled') AND reserved_at < now() - make_interval(days => %s)").format(
                find_table("reservations", library)
            ),
            (int(library_setting(library, "retention_reservations_days", 365)),),
        )
        res_count = old_res[0][0] if old_res and old_res[0][0] else 0
        if res_count > 0:
            sql_execute(
                sql.SQL("DELETE FROM {0} WHERE status IN ('expired','cancelled','fulfilled') AND reserved_at < now() - make_interval(days => %s)").format(
                    find_table("reservations", library)
                ),
                (int(library_setting(library, "retention_reservations_days", 365)),),
            )
    except Exception:
        logger.exception("Retentie-opruiming fout")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("retention_cleanup", library=library, user_uuid=session.get("user"),
              user_name=session.get("user_name"),
              detail=f"loans={loan_count}, reservations={res_count}")

    return jsonify({
        "status": "success",
        "message": f"{loan_count} leningen en {res_count} reservaties opgeruimd.",
        "loans_deleted": loan_count,
        "reservations_deleted": res_count,
    }), 200
