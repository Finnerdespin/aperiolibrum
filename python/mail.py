import resend
import os

resend.api_key = os.environ.get('RESEND_API_KEY')


def send_email(template_id, sender_name, sender_email, recipient_email, **variables):
    """Stuurt een Resend mail"""
    resend.Emails.send({"from": f"{sender_name} <{sender_email}>", "to": recipient_email, "template": {"id": template_id, "variables": variables}}) # NOQA

