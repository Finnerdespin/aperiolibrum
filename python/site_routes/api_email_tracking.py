"""E-mail read tracking: tracking-pixel endpoint + admin dashboard-API."""

import base64
import os
import uuid

from flask import jsonify, request, Response, session

from python.db import db_query, db_execute
from python.utils import is_allowed_to
from ._shared import api_routes, non_api_routes, logger

_PIXEL = base64.b64decode(
    "R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
)


@non_api_routes.route("/api/email-track/<token>.png", methods=["GET"])
def track_email_open(token):
    """Publieke tracking pixel: registreert een open en geeft een 1x1 PNG terug."""
    try:
        db_execute(
            "UPDATE public.email_tracking SET opened_at = COALESCE(opened_at, now()), "
            "open_count = open_count + 1 WHERE token = %s",
            (token,),
        )
    except Exception:
        logger.exception("Kon mail-open niet registreren")
    resp = Response(_PIXEL, mimetype="image/png")
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    return resp


@api_routes.route("/api/admin/email-tracking", methods=["GET"])
def list_email_tracking():
    if not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    library = request.args.get("library") or session.get("library")
    recipient = (request.args.get("recipient") or "").strip()
    status = (request.args.get("status") or "").strip().lower()  # read | unread | all
    limit = request.args.get("limit", 50, type=int)
    try:
        q = ("SELECT token, recipient_email, subject, sent_at, opened_at, open_count, library "
             "FROM public.email_tracking WHERE 1=1")
        params = []
        if library:
            q += " AND (library = %s OR library IS NULL)"
            params.append(library)
        if recipient:
            q += " AND recipient_email ILIKE %s"
            params.append(f"%{recipient}%")
        if status == "read":
            q += " AND opened_at IS NOT NULL"
        elif status == "unread":
            q += " AND opened_at IS NULL"
        q += " ORDER BY sent_at DESC LIMIT %s"
        params.append(limit)
        rows = db_query(q, tuple(params))
    except Exception:
        logger.exception("Database error bij list_email_tracking")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    items = [
        {
            "token": r[0],
            "recipient_email": r[1],
            "subject": r[2],
            "sent_at": r[3].isoformat() if r[3] else None,
            "opened_at": r[4].isoformat() if r[4] else None,
            "open_count": r[5] or 0,
            "library": r[6],
            "read": bool(r[4]),
        }
        for r in (rows or [])
    ]
    return jsonify({"status": "success", "items": items}), 200


import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


@api_routes.route("/api/mail/send", methods=["POST"])
def send_tracked_mail():
    library = session.get("library")
    user_uuid = session.get("user")
    role = session.get("user_role")
    if not library or not user_uuid or role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    recipient = (data.get("recipient") or "").strip()
    subject = (data.get("subject") or "").strip()
    body_html = (data.get("body_html") or "").strip()
    if not recipient or not subject:
        return jsonify({"status": "fail", "message": "Ontvanger en onderwerp zijn verplicht"}), 400

    token, pixel_url = register_sent_mail(library, recipient, subject)

    pixel_tag = f'<img src="{pixel_url}" width="1" height="1" style="display:none;" alt="" />'
    if body_html:
        if "</body>" in body_html.lower():
            body_html = body_html.replace("</body>", pixel_tag + "</body>", 1)
        else:
            body_html = body_html + pixel_tag
    else:
        body_html = pixel_tag

    gmail_user = os.environ.get("GMAIL_USER")
    gmail_pass = os.environ.get("GMAIL_APP_PASSWORD")
    if not gmail_user or not gmail_pass:
        return jsonify({"status": "fail", "message": "Gmail SMTP niet geconfigureerd (GMAIL_USER/GMAIL_APP_PASSWORD)"}), 500

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = gmail_user
        msg["To"] = recipient
        msg.attach(MIMEText(body_html, "html"))
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(gmail_user, gmail_pass)
            server.sendmail(gmail_user, recipient, msg.as_string())
    except Exception:
        logger.exception("Fout bij verzenden mail via Gmail SMTP")
        return jsonify({"status": "fail", "message": "Verzenden mislukt"}), 500

    return jsonify({"status": "success", "token": token, "pixel_url": pixel_url}), 200


def register_sent_mail(library, recipient_email, subject):
    """Maakt een tracking-record aan en geeft (token, pixel_url) terug."""
    token = str(uuid.uuid4())
    try:
        db_execute(
            "INSERT INTO public.email_tracking (token, library, recipient_email, subject) VALUES (%s, %s, %s, %s)",
            (token, library, recipient_email, subject),
        )
    except Exception:
        logger.exception("Fout bij registreren sent mail")
    base = (os.environ.get("BASE_URL") or "aperiolibrum.com").rstrip("/")
    if not base.startswith("http"):
        base = "https://" + base
    pixel_url = f"{base}/api/email-track/{token}.png"
    return token, pixel_url


@api_routes.route("/api/mail/pixel", methods=["POST"])
def generate_tracking_pixel():
    library = session.get("library")
    user_uuid = session.get("user")
    role = session.get("user_role")
    if not library or not user_uuid or role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    recipient = (data.get("recipient") or "").strip()
    subject = (data.get("subject") or "").strip()
    if not recipient or not subject:
        return jsonify({"status": "fail", "message": "Ontvanger en onderwerp zijn verplicht"}), 400

    token, pixel_url = register_sent_mail(library, recipient, subject)
    html_snippet = f'<img src="{pixel_url}" width="1" height="1" style="display:none;" alt="" />'

    return jsonify({
        "status": "success",
        "token": token,
        "pixel_url": pixel_url,
        "html_snippet": html_snippet,
    }), 200
