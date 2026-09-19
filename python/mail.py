import os
import logging
from pathlib import Path

import jinja2

logger = logging.getLogger(__name__)

BREVO_API_KEY = os.environ.get("BREVO_API_KEY")
EMAIL_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "emails"

SUPPORT_EMAIL = "mailto:contact@aperiolibrum.com"

# Contactformulier (prijspagina)
CONTACT_SUBSCRIPTIONS_EMAIL = "subscriptions@aperiolibrum.com"
CONTACT_TEAM_SENDER_NAME = "AperioLibrum | Nieuwe aanvraag"
CONTACT_TEAM_SENDER_EMAIL = "notifications@aperiolibrum.com"
CONTACT_SENDER_NAME = "AperioLibrum | Abonnementen"

ALERT_SENDER_EMAIL = "register@aperiolibrum.com"
ALERT_SENDER_NAME = "AperioLibrum | Beveiliging"

_SUBJECT_TEMPLATES = {
    "welcome-email": "Welkom bij AperioLibrum{% if first_name %}, {{ first_name }}{% endif %}!",
    "password-forgotten": "Wachtwoord opnieuw instellen",
    "first-login-code": "Jouw logincode voor {{ library_name }}",
    "super-owner-mail": "Nieuwe login via verificatielink",
    "last-loan-day": 'Herinnering: \u201c{{ book }}\u201d moet binnenkort terug',
    "missed-loan": 'Te laat: \u201c{{ book }}\u201d moet terug',
    "reservation-available-book": 'Goed nieuws: \u201c{{ book }}\u201d is beschikbaar!',
    "reservation-loaned-book": 'Je staat op de wachtlijst voor \u201c{{ book }}\u201d',
    "contact-team": "Nieuwe abonnement-aanvraag: {{ plan }} ({{ period }})",
    "contact-confirmation": "We hebben je aanvraag voor {{ plan }} ontvangen",
}

_env = None
_subject_env = None
_client = None


def _get_env():
    """Jinja2-env voor de e-mailtemplates in templates/emails/."""
    global _env
    if _env is None:
        _env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(EMAIL_TEMPLATES_DIR)),
            autoescape=jinja2.select_autoescape(enabled_extensions=("html",)),
            auto_reload=False,
        )
    return _env


def _get_subject_env():
    """Jinja2-env zonder autoescape voor oneliner-onderwerpen."""
    global _subject_env
    if _subject_env is None:
        _subject_env = jinja2.Environment(autoescape=False)
    return _subject_env


def _render_subject(template_id, variables):
    subject_tpl = _SUBJECT_TEMPLATES.get(template_id)
    if subject_tpl is None:
        return "Bericht van AperioLibrum"
    return _get_subject_env().from_string(subject_tpl).render(**variables)


def _get_client():
    """Brevo-client, lazy geïnitialiseerd zodat import geen BREVO_API_KEY vereist."""
    global _client
    if _client is None:
        if not BREVO_API_KEY:
            raise ValueError("BREVO_API_KEY ontbreekt")
        from brevo import Brevo
        _client = Brevo(api_key=BREVO_API_KEY)
    return _client


def _send(sender_name, sender_email, recipient_email, subject, html, reply_to=None):
    from brevo.transactional_emails import (
        SendTransacEmailRequestReplyTo,
        SendTransacEmailRequestSender,
        SendTransacEmailRequestToItem,
    )

    payload = {
        "html_content": html,
        "sender": SendTransacEmailRequestSender(name=sender_name, email=sender_email),
        "subject": subject,
        "to": [SendTransacEmailRequestToItem(email=recipient_email)],
    }
    if reply_to:
        payload["reply_to"] = SendTransacEmailRequestReplyTo(email=reply_to)
    return _get_client().transactional_emails.send_transac_email(**payload)


def send_email(template_id, sender_name, sender_email, recipient_email, reply_to=None, **variables):
    """Stuurt een Brevo-e-mail op basis van een template in templates/emails/."""
    template = _get_env().get_template(f"{template_id}.html")
    html = template.render(**variables)
    subject = _render_subject(template_id, variables)
    return _send(sender_name, sender_email, recipient_email, subject, html, reply_to=reply_to)


def send_plain_email(subject, html_body, recipient_email):
    """Stuurt een gewone (niet-template) Brevo-e-mail."""
    return _send(ALERT_SENDER_NAME, ALERT_SENDER_EMAIL, recipient_email, subject, html_body)


def send_contact_message(name, email, library, plan, period, message=""):
    """Verstuurt een abonnement-aanvraag naar het team én een bevestiging naar de invuller."""
    send_email(
        "contact-team",
        CONTACT_TEAM_SENDER_NAME,
        CONTACT_TEAM_SENDER_EMAIL,
        CONTACT_SUBSCRIPTIONS_EMAIL,
        reply_to=email,
        name=name,
        email=email,
        library=library,
        plan=plan,
        period=period,
        message=message,
    )
    send_email(
        "contact-confirmation",
        CONTACT_SENDER_NAME,
        CONTACT_SUBSCRIPTIONS_EMAIL,
        email,
        reply_to=CONTACT_SUBSCRIPTIONS_EMAIL,
        name=name,
        library=library,
        plan=plan,
        period=period,
    )