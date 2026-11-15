import os
import logging
import secrets
from pathlib import Path

import jinja2

logger = logging.getLogger(__name__)

BREVO_API_KEY = os.environ.get("BREVO_API_KEY")
EMAIL_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "emails"

SUPPORT_EMAIL = "mailto:contact@aperiolibrum.com"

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


def _tracking_token(library, recipient_email, subject):
    token = secrets.token_urlsafe(24)
    try:
        from python.sql_utils import sql_execute
        sql_execute(
            "INSERT INTO public.email_tracking (token, library, recipient_email, subject) VALUES (%s, %s, %s, %s)",
            (token, library, recipient_email, subject),
        )
    except Exception:
        logger.exception("Kon mail-tracking niet registreren")
    return token


def _base_url():
    return (os.environ.get("BASE_URL") or "aperiolibrum.com").rstrip("/")


def _inject_pixel(html, token):
    base = _base_url()
    if not base.startswith("http"):
        base = "https://" + base
    pixel = f'<img src="{base}/api/email-track/{token}.png" width="1" height="1" style="display:none" alt="" />'
    if "</body>" in html:
        return html.replace("</body>", pixel + "</body>", 1)
    return html + pixel


def send_email(template_id, sender_name, sender_email, recipient_email, reply_to=None,
               track=False, library=None, **variables):
    """Stuurt een Brevo-e-mail op basis van een template in templates/emails/."""
    template = _get_env().get_template(f"{template_id}.html")
    html = template.render(**variables)
    subject = _render_subject(template_id, variables)
    if track:
        token = _tracking_token(library, recipient_email, subject)
        html = _inject_pixel(html, token)
    return _send(sender_name, sender_email, recipient_email, subject, html, reply_to=reply_to)


def send_plain_email(subject, html_body, recipient_email, track=False, library=None):
    """Stuurt een gewone (niet-template) Brevo-e-mail."""
    html = html_body
    if track:
        token = _tracking_token(library, recipient_email, subject)
        html = _inject_pixel(html, token)
    return _send(ALERT_SENDER_NAME, ALERT_SENDER_EMAIL, recipient_email, subject, html)