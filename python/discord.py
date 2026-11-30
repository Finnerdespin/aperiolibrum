import json
import urllib.request
import os
import re
import psycopg
import logging
from datetime import datetime, timezone
from flask import request
from python.sql_utils import sql_command

logger = logging.getLogger(__name__)
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL")
_TRUE_FLAG_VALUES = {"1", "true", "yes", "on"}


def discord_alerts_disabled(app=None):
    """Test runs mogen geen echte Discord-alerts versturen."""
    if os.getenv("DISABLE_DISCORD_ALERTS", "").strip().lower() in _TRUE_FLAG_VALUES:
        return True
    if os.getenv("GITHUB_ACTIONS", "").strip().lower() == "true":
        return True
    return bool(app is not None and app.config.get("TESTING"))


LIBRARY_ERROR_DESCRIPTIONS = {
    400: "Bad request",
    401: "Invalid or missing login credentials",
    403: "You do not have permission to access this page",
    405: "This action is not allowed",
}

SENSITIVE_HEADER_NAMES = {
    "cookie", "set-cookie", "authorization", "proxy-authorization",
    "x-csrftoken", "x-api-key", "x-auth-token",
}
SENSITIVE_FIELD_FRAGMENTS = (
    "password", "passwd", "secret", "token", "apikey", "api_key",
    "authorization", "cookie", "credential",
)
# Paden met een token erin (eenmalige verificatie-/resetlinks).
URL_TOKEN_RE = re.compile(r"/(secret_settings|reset-password|reset_password|verify)/([^/?\s\"']+)")


def _is_sensitive_field(key):
    key = str(key).lower()
    return any(fragment in key for fragment in SENSITIVE_FIELD_FRAGMENTS)


def _mask_urls(text):
    """Vervangt tokens in URL-paden (bv. /secret_settings/<token>) door [redacted]."""
    return URL_TOKEN_RE.sub(r"/\1/[redacted]", text or "")


def _redact_object(obj):
    if isinstance(obj, dict):
        return {k: ("[redacted]" if _is_sensitive_field(k) else _redact_object(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_object(item) for item in obj]
    return obj


def _redact_form_line(line):
    """Vervangt `key=value`-paren met een gevoelige sleutel in één regel."""
    def repl(match):
        key = match.group(1)
        return match.group(0) if not _is_sensitive_field(key) else f"{key}=[redacted]"
    return re.sub(r"([A-Za-z0-9_\-\.]+)=([^&\r\n]*)", repl, line)


def _redact_raw_body(body):
    """Vervangt gevoelige waarden in een niet-JSON-body (urlencoded/multipart)."""
    lines = body.splitlines()
    out = []
    state = None  # None | "pending" (naam gezien) | "in" (waarde-blok)
    for line in lines:
        if state == "pending":
            if line.strip() == "":
                out.append(line)
                state = "in"
                continue
            state = None  # geen multipart-waarde; gewoon doorverwerken
        if state == "in":
            if line.startswith("--"):
                out.append(line)
                state = None
                continue
            out.append("[redacted]")
            continue
        match = re.search(r'name="([^"]+)"', line)
        if match and _is_sensitive_field(match.group(1)):
            out.append(line)
            state = "pending"
            continue
        out.append(_redact_form_line(line))
    return "\n".join(out)


def _redact_body(body):
    """Vervangt gevoelige velden in een request-/responsebody vóór logging."""
    if not body:
        return body
    try:
        parsed = json.loads(body)
    except (TypeError, ValueError):
        return _redact_raw_body(body)
    try:
        return json.dumps(_redact_object(parsed), ensure_ascii=False)
    except (TypeError, ValueError):
        return "[redacted]"


def discord_error_payload(status_code, ip, target_url, full_request, full_response):
    """Bouwt het Discord webhook payload op uit het discord_error template."""
    embeds = [
        {
            "title": "Details",
            "description": f"**IP**: {ip}\n**STATUS CODE**: {status_code}\n**TARGET URL**: {_mask_urls(target_url)}",
            "color": 11608379,
            "image": {"url": f"https://http.cat/{status_code}"},
        }
    ]
    if status_code >= 500:
        embeds.append({
            "title": "PREVIEW OF REQUEST",
            "description": str(full_request or "")[:3900],
            "color": 11608379,
        })
        embeds.append({
            "title": "PREVIEW OF RESPONSE",
            "description": str(full_response or "")[:3900],
            "color": 11608379,
        })
    return json.dumps({"content": "# AN ERROR OCCURED ON APERIOLIBRUM.COM", "embeds": embeds, "attachments": []})


def build_full_request():
    """Bouwt een tekstuele weergave van het huidige verzoek, zonder secrets.

    De preview gaat naar Discord; headers met cookies/tokens en wachtwoord-
    en tokenvelden in de body worden vervangen voordat ze gelogd worden.
    """
    lines = [f"{request.method} {_mask_urls(request.url)}"]
    lines += [
        f"{k}: {'[redacted]' if k.lower() in SENSITIVE_HEADER_NAMES else v}"
        for k, v in request.headers.items()
    ]
    try:
        body = request.get_data(as_text=True)
    except Exception:
        body = ""
    body = _redact_body(body)
    if body:
        lines.append("")
        lines.append(body)
    return "\n".join(lines)


def build_full_response(response):
    """Bouwt een tekstuele weergave van de gegeven Flask response, zonder secrets.

    Net als bij het request worden gevoelige headers (o.a. `Set-Cookie`, dat de
    sessie-cookie met tenant-/rolgegevens bevat) geredigeerd en wordt de body
    door `_redact_body` gehaald.
    """
    lines = [f"HTTP {response.status_code} {response.status}"]
    lines += [
        f"{k}: {'[redacted]' if k.lower() in SENSITIVE_HEADER_NAMES else v}"
        for k, v in response.headers.items()
    ]
    if not response.direct_passthrough:
        try:
            body = response.get_data(as_text=True)
        except Exception:
            body = ""
        body = _redact_body(body)
        if body:
            lines.append("")
            lines.append(body)
    return "\n".join(lines)


def send_discord_error(status_code, ip, target_url, full_request, full_response, app):
    """Stuurt een foutmelding naar de Discord webhook."""
    if discord_alerts_disabled(app):
        return
    if not DISCORD_WEBHOOK_URL:
        return
    if status_code == 404 or status_code == 405:
        return
    try:
        body = discord_error_payload(
            status_code, ip, target_url, full_request, full_response
        ).encode("utf-8")
        req = urllib.request.Request(
            DISCORD_WEBHOOK_URL,
            data=body,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except Exception:
        app.logger.exception("Discord webhook send failed")



def discord_library_payload(status_code, target_url):
    """Bouwt een simpel Discord webhook payload voor library-fouten."""
    description = LIBRARY_ERROR_DESCRIPTIONS.get(status_code, f"An error occurred (HTTP {status_code})")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return json.dumps({
        "content": "",
        "embeds": [{
            "title": "AperioLibrum Alert",
            "description": f"**What happened:** {description}\n**Page:** {_mask_urls(target_url)}\n**Time:** {timestamp}",
            "color": 16711680,
        }],
        "attachments": [],
    })


def send_library_discord_error(status_code, target_url, library, app):
    """Stuurt een foutmelding naar het Discord webhook van de bibliotheek."""
    if discord_alerts_disabled(app):
        return
    try:
        rows = sql_command("SELECT discord_webhook FROM all_dbs WHERE name_db = %s", (library,))
    except psycopg.Error as e:
        logger.exception("Database error")
        return
    if not rows or not rows[0][0]:
        return
    webhook_url = rows[0][0].strip()
    if not webhook_url:
        return
    try:
        body = discord_library_payload(status_code, target_url).encode("utf-8")
        req = urllib.request.Request(
            webhook_url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except Exception:
        app.logger.exception("Library Discord webhook send failed")