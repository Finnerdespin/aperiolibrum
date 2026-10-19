"""Wachtrij voor AI-gemodereerde én door gebruikers gemelde inhoud.

Alles komt in de globale tabel `public.moderation_queue`. De super_owner
beoordeelt de items in het administrator-portaal ("Moet worden gecontroleerd")
en kiest daar *toestaan* of *blokkeren*. De hoofdbapp schrijft alleen; het
portaal leest en beslist.

De gemodereerde inhoud blijft gewoon staan (en dus zichtbaar) totdat de
super_owner blokkeert; blokkeren verbergt/verwijdert de inhoud.

Onderdeel van de hoofdbapp (zie `python/site_routes/`).
"""
import logging

from python.sql_utils import sql_command, sql_execute
from python.moderation import moderate_text

logger = logging.getLogger(__name__)


def enqueue(*, library, entity_type, entity_id, message, author_uuid=None,
            reporter_uuid=None, source="ai", verdict=None, entity_label=None):
    """Zet één item in de moderatiewachtrij. Best-effort: faalt nooit hard."""
    verdict = verdict or {}
    try:
        sql_execute(
            "INSERT INTO public.moderation_queue "
            "(library, entity_type, entity_id, entity_label, author_uuid, reporter_uuid, "
            " source, message, ai_action, ai_category, ai_severity, ai_toxicity, ai_reason) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                library,
                entity_type,
                str(entity_id) if entity_id is not None else None,
                (entity_label or None),
                author_uuid,
                reporter_uuid,
                source,
                (message or None),
                verdict.get("action"),
                verdict.get("category"),
                verdict.get("severity"),
                verdict.get("toxicity"),
                verdict.get("reason"),
            ),
        )
    except Exception:
        logger.exception("Kon moderatiewachtrij-item niet opslaan (%s #%s)", entity_type, entity_id)


def moderate_and_queue(*, library, entity_type, entity_id, message, author_uuid=None,
                       entity_label=None):
    """Modereert `message` en zet een niet-`allow`-oordeel in de wachtrij.

    Geeft het oordeel terug. De inhoud zelf blijft staan tot de super_owner
    blokkeert.
    """
    message = (message or "").strip()
    if not message:
        return {"action": "allow", "category": "leeg", "severity": 0,
                "toxicity": None, "reason": "Geen tekst om te beoordelen."}

    verdict = moderate_text(message)
    if verdict.get("action") != "allow":
        enqueue(
            library=library,
            entity_type=entity_type,
            entity_id=entity_id,
            message=message,
            author_uuid=author_uuid,
            source="ai",
            verdict=verdict,
            entity_label=entity_label,
        )
    return verdict


def already_reported(entity_type, entity_id, reporter_uuid):
    """True als deze gebruiker dit item al gemeld heeft (voorkomt dubbelen)."""
    try:
        rows = sql_command(
            "SELECT 1 FROM public.moderation_queue "
            "WHERE entity_type = %s AND entity_id = %s AND reporter_uuid = %s LIMIT 1",
            (entity_type, str(entity_id), reporter_uuid),
        )
        return bool(rows)
    except Exception:
        logger.exception("Kon bestaande melding niet controleren")
        return False
