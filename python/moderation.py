import json
import os
from typing import Any, Dict, Optional
from urllib import error, request


MODERATOR_URL = (os.getenv("MODERATOR_URL") or "").rstrip("/")
MODERATOR_SECRET = os.getenv("MODERATOR_SECRET", "")


def moderate_text(text: str) -> Optional[Dict[str, Any]]:
    """
    Roept de moderation_ai-service aan voor tekstmoderatie.

    Returns:
        Dict met keys: action, category, severity, reason, toxicity (optioneel)
        of None bij ernstige configuratiefout (maar we vallen terug op queue).
    """
    if not MODERATOR_URL:
        return {
            "action": "queue",
            "category": "no_moderator",
            "severity": 1,
            "reason": "Moderator URL niet ingesteld",
            "toxicity": None,
        }

    payload = json.dumps({"text": text or ""}).encode("utf-8")
    try:
        req = request.Request(
            f"{MODERATOR_URL}/moderate",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "X-Mod-Secret": MODERATOR_SECRET,
            },
            method="POST",
        )
        with request.urlopen(req, timeout=3.5) as resp:
            body = resp.read().decode("utf-8")
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            return {
                "action": "queue",
                "category": "moderator_bad_response",
                "severity": 1,
                "reason": "Moderator gaf ongeldig antwoord",
                "toxicity": None,
            }
        if data.get("status") != "success":
            return {
                "action": "queue",
                "category": "moderator_error",
                "severity": 1,
                "reason": data.get("message") or "Moderatorfout",
                "toxicity": data.get("toxicity"),
            }
        res = {
            "action": data.get("action"),
            "category": data.get("category"),
            "severity": data.get("severity"),
            "reason": data.get("reason"),
            "toxicity": data.get("toxicity"),
        }
        if res["action"] not in ("allow", "block", "queue", "escalate"):
            res["action"] = "queue"
        return res
    except (error.URLError, OSError, Exception):
        return {
            "action": "queue",
            "category": "moderator_error",
            "severity": 1,
            "reason": "Moderator onbereikbaar",
            "toxicity": None,
        }
