import resend
import os

resend.api_key = os.environ.get('RESEND_API_KEY')


def send_email(template_id, sender_name, sender_email, recipient_email, **variables):
    """Stuurt een Resend mail"""
    resend.Emails.send({"from": f"{sender_name} <{sender_email}>", "to": recipient_email, "template": {"id": template_id, "variables": variables}}) # NOQA


ALERT_SENDER_EMAIL = "register@aperiolibrum.com"
ALERT_SENDER_NAME = "AperioLibrum | Beveiliging"


def send_plain_email(subject, html_body, recipient_email):
    """Stuurt een gewone (niet-template) Resend mail."""
    resend.Emails.send({
        "from": f"{ALERT_SENDER_NAME} <{ALERT_SENDER_EMAIL}>",
        "to": recipient_email,
        "subject": subject,
        "html": html_body,
    })

