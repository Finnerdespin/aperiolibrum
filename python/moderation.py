"""AI-tekstmoderatie via OpenRouter.

Vervangt de vroegere `moderation_ai`-microservice. Voor elke beoordeling wordt
een willekeurig *gratis* OpenRouter-model gekozen (de lijst wordt een uur
gecachet); dat model levert een JSON-oordeel over de tekst.

Interface (gelijk aan de oude service):

    moderate_text(text) -> {
        "action":   "allow" | "queue" | "block",
        "category": str,
        "severity": int,
        "toxicity": float | None,
        "reason":   str,
    }

Bij een fout, ontbrekende configuratie of twijfel komt er altijd "queue" uit:
de tekst blijft dan staan, maar belandt in de moderatiewachtrij voor de
super_owner.

Onderdeel van de hoofdbapp.
"""

import json
import os
import random
import threading
import time
from typing import Any, Dict, List, Optional

import requests


OPENROUTER_BASE = "https://openrouter.ai/api/v1"
REQUEST_TIMEOUT = 12.0
MAX_ATTEMPTS = 3  # gratis modellen zijn vaak tijdelijk rate-limited; probeer er enkele
MODELS_TTL_SECONDS = 3600.0  # gratis-modellenlijst een uur cachen

_SYSTEM_PROMPT = (
    "Je bent een content-moderator voor een bibliotheek-app. Gebruikers kunnen "
    "vrije tekst plaatsen: profieltekst, notities bij boekaanbevelingen en "
    "bugmeldingen. Beoordeel de tekst op ongepastheid, zoals haatdragendheid, "
    "bedreigingen, seksuele inhoud (zeker met minderjarigen), intimidatie, "
    "doxxing, spam of extreme grofheid.\n"
    "Antwoord UITSLUITEND met één JSON-object en verder niets:\n"
    '{"action": "allow|queue|block", "category": "korte categorie", '
    '"severity": 0, "toxicity": 0.0, "reason": "korte reden in het Nederlands"}\n'
    "Regels: 'block' alleen bij duidelijk schadelijke inhoud, 'queue' bij twijfel "
    "of borderline gevallen, 'allow' als de tekst in orde is. severity is 0-3, "
    "toxicity is 0.0-1.0."
)

_lock = threading.Lock()
_free_models: List[str] = []
_free_models_at = 0.0


def _api_key() -> str:
    return (os.getenv("OPENROUTER_KEY") or "").strip()


def _headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {_api_key()}",
        "Content-Type": "application/json",
        "HTTP-Referer": (os.getenv("BASE_URL") or "https://aperiolibrum.nl").rstrip("/"),
        "X-Title": "AperioLibrum moderatie",
    }


def _fetch_free_models() -> List[str]:
    resp = requests.get(
        f"{OPENROUTER_BASE}/models",
        headers=_headers(),
        timeout=REQUEST_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json().get("data") or []
    return [
        m["id"]
        for m in data
        if str((m.get("pricing") or {}).get("prompt", "")) in ("0", "0.0")
    ]


def _pick_model(exclude=None) -> Optional[str]:
    """Kiest een willekeurig gratis model (lijst wordt gecachet/ververst)."""
    global _free_models, _free_models_at
    stale = (time.monotonic() - _free_models_at) > MODELS_TTL_SECONDS
    if not _free_models or stale:
        with _lock:
            if not _free_models or (time.monotonic() - _free_models_at) > MODELS_TTL_SECONDS:
                try:
                    _free_models = _fetch_free_models()
                    _free_models_at = time.monotonic()
                except Exception:
                    if not _free_models:
                        return None
    pool = [m for m in _free_models if m not in (exclude or set())]
    return random.choice(pool) if pool else None


def _extract_verdict(content: str) -> Optional[Dict[str, Any]]:
    """Haalt het JSON-object uit het antwoord (ook met ```-fences eromheen)."""
    if not content:
        return None
    text = content.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def _coerce(data: Dict[str, Any]) -> Dict[str, Any]:
    action = str(data.get("action") or "").strip().lower()
    if action not in ("allow", "block", "queue"):
        action = "queue"
    try:
        severity = int(data.get("severity"))
    except (TypeError, ValueError):
        severity = 1
    toxicity = data.get("toxicity")
    try:
        toxicity = float(toxicity) if toxicity is not None else None
    except (TypeError, ValueError):
        toxicity = None
    return {
        "action": action,
        "category": str(data.get("category") or "").strip()[:80] or "onbekend",
        "severity": severity,
        "toxicity": toxicity,
        "reason": str(data.get("reason") or "").strip()[:280],
    }


def _fallback(category: str, reason: str) -> Dict[str, Any]:
    return {
        "action": "queue",
        "category": category,
        "severity": 1,
        "toxicity": None,
        "reason": reason,
    }


def moderate_text(text: str) -> Dict[str, Any]:
    """Beoordeelt `text`; zie de module-docstring voor het resultaatformaat."""
    text = (text or "").strip()
    if not text:
        return {
            "action": "allow",
            "category": "leeg",
            "severity": 0,
            "toxicity": None,
            "reason": "Geen tekst om te beoordelen.",
        }

    if not _api_key():
        return _fallback("geen_sleutel", "OPENROUTER_KEY niet ingesteld")

    tried = set()
    last_bad_response = False
    for _ in range(MAX_ATTEMPTS):
        model = _pick_model(exclude=tried)
        if not model:
            break
        tried.add(model)
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": text[:4000]},
            ],
            "temperature": 0,
        }
        try:
            resp = requests.post(
                f"{OPENROUTER_BASE}/chat/completions",
                headers=_headers(),
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            content = (
                ((resp.json().get("choices") or [{}])[0].get("message") or {}).get("content")
            )
        except Exception:
            # Gratis model tijdelijk niet beschikbaar (vaak 429); probeer een ander.
            continue
        data = _extract_verdict(content)
        if data is None:
            last_bad_response = True
            continue
        return _coerce(data)

    if not tried:
        return _fallback("geen_model", "Geen gratis OpenRouter-model beschikbaar")
    if last_bad_response:
        return _fallback("moderator_bad_response", "Moderator gaf ongeldig antwoord")
    return _fallback("moderator_error", "Moderator onbereikbaar")
