"""GitHub-webhook voor het aanmaken van issues.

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
from python.moderation import moderate_text
from python.moderation_queue import enqueue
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

# Decorator-volgorde: @limiter.limit moet onder @api_routes.route staan, anders
# wordt de limiter-wrapper genegeerd bij blueprint-routes en wordt de limit nooit
# afgedwongen. @csrf.exempt blijft bovenaan, zodat het kenmerk op de geregistreerde
# view terechtkomt.
@csrf.exempt
@api_routes.route("/webhook/create-issue", methods=["POST"])
@limiter.limit("5 per minute")
def handle_webhook():
    try:
        # Loginverificatie: alleen ingelogde gebruikers mogen bugs melden.
        if not logged_in():
            return jsonify({"status": "error", "message": "Je moet ingelogd zijn om een bug te melden."}), 401

        # can_report rechtstreeks uit de database, zodat ook bestaande sessies
        # (zonder can_report in de sessie) de juiste toestemming krijgen.
        can_report = bool(session.get("can_report"))
        try:
            rows = sql_command(
                sql.SQL("SELECT can_report FROM {0} WHERE uuid = %s").format(find_table("db_users", session["library"])),
                (session["user"],),
            )
            if rows:
                can_report = bool(rows[0][0])
        except Exception:
            logger.exception("Database fout bij het ophalen van can_report")
        if not can_report:
            return jsonify({"status": "error", "message": "Bug melden is uitgeschakeld voor jouw account."}), 403

        # Haal de JSON-data uit het binnenkomende verzoek
        payload = request.get_json(silent=True)

        # Controleer of er geldige JSON is meegestuurd
        if not isinstance(payload, dict):
            return jsonify({"status": "error", "message": "Ongeldige of ontbrekende JSON payload"}), 400

        title = clean_text(payload.get("title"), 200)
        actual = clean_text(payload.get("actual"))
        if not title:
            return jsonify({"status": "error", "message": "Een titel is verplicht."}), 400
        if not actual:
            return jsonify({"status": "error", "message": "Beschrijf wat er is gebeurd."}), 400

        # Labels: alleen die uit public.bug_report_labels, aangevuld met
        # de automatische basislabels uit soort melding + ernst.
        labels = resolve_labels(payload)

        # Contacteerbaar? Dan server-side het e-mailadras ophalen, zodat een melder
        # geen ander adres kan meesturen.
        if payload.get("contact_ok") and not clean_text(payload.get("contact")):
            try:
                contact_rows = sql_command(
                    sql.SQL("SELECT email FROM {0} WHERE uuid = %s").format(find_table("db_users", session["library"])),
                    (session["user"],),
                )
                if contact_rows:
                    payload["contact"] = contact_rows[0][0] or ""
            except Exception:
                logger.exception("Database fout bij het ophalen van het e-mailadres")

        reporter = "{} ({} in {})".format(session.get("user_name") or "onbekend", session.get("user_role") or "?", session.get("library") or "?")
        full_body = build_issue_body(payload, reporter)
        repo = g.get_repo(REPO_NAME)
        issue = repo.create_issue(title=title, body=full_body, labels=labels)

        # AI-moderatie van de meldingstekst; een verdachte melding komt in de
        # wachtrij voor de super_owner (het issue zelf is al aangemaakt).
        report_text = " | ".join(
            t for t in (title, actual, clean_text(payload.get("expected"))) if t
        )
        verdict = moderate_text(report_text)
        if verdict.get("action") != "allow":
            enqueue(
                library=session.get("library"),
                entity_type="bug_report",
                entity_id=str(issue.number),
                message=report_text,
                author_uuid=session.get("user"),
                source="ai",
                verdict=verdict,
                entity_label=title,
            )

        return jsonify({"status": "success", "issue_url": issue.html_url, "labels": labels}), 200

    except Exception as e:
        logger.exception("Webhook fout")
        return jsonify({"status": "error", "message": "Er is een fout opgetreden bij het aanmaken van het issue."}), 500
