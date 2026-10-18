"""Client voor de AperioLibrum Moderator-service (aparte Flask-app).

De moderator beoordeelt berichten (nu: de notitie bij een boekaanbeveling) en
geeft een oordeel terug: `allow`, `block`, `queue` of `escalate`. Zie
`web_apps/moderation_ai` voor de service zelf.

De service draait los (eigen Render-service, eigen repo); wij roepen haar aan
met een gedeelde geheim via `MODERATOR_SECRET`. Net als `python/storage.py`
lezen we de env-lazy zodat `import app` niet faalt zonder moderator-config.
"""
import json
import logging
import os
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

# Korte timeout: een haperende moderator mag een aanbeveling nooit blokkeren.
_TIMEOUT = 8


def _settings():
    url = os.getenv("MODERATOR_URL", "").rstrip("/")
    secret = os.getenv("MODERATOR_SECRET", "")
    return url, secret


def moderator_configured():
    """True als er een moderator-URL is ingesteld."""
    return bool(_settings()[0])


def moderate_text(text):
    """Geeft het oordeel van de moderator terug, of None als die onbereikbaar is.

    Bij onbereikbaarheid/storing返回 None — de aanroeper behandelt dat als
    `queue` (bericht wél versturen maar laten nakijken), zodat een storing nooit
    content blokkeert.
    """
    url, secret = _settings()
    if not url:
        return None

    body = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        f"{url}/moderate",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "X-Mod-Secret": secret},
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as exc:
        logger.warning("Moderator onbereikbaar: %s", exc)
        return None

    if payload.get("status") != "success":
        logger.warning("Moderator gaf onverwacht antwoord: %s", str(payload)[:200])
        return None
    return payload
