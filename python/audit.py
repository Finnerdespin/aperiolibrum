"""Audit-logmodule voor AperioLibrum.

Schrijft beveiligingsgevoelige acties naar het Python-logging-systeem.
In de toekomst kan dit uitgebreid worden met een database-tabel.
"""
import logging

logger = logging.getLogger("audit")


def log_event(event_type, *, library=None, user_uuid=None, user_name=None, target_uuid=None, target_name=None, detail=None):
    """Log een audit-event.

    Args:
        event_type: Type actie, bv. 'member_deleted', 'role_changed', 'gdpr_anonymize'.
        library: Bibliotheeknaam (optioneel).
        user_uuid: UUID van de gebruiker die de actie uitvoert.
        user_name: Naam van de gebruiker die de actie uitvoert.
        target_uuid: UUID van het doel (bv. verwijderd lid).
        target_name: Naam van het doel.
        detail: Extra informatie (optioneel).
    """
    parts = [f"event={event_type}"]
    if library:
        parts.append(f"library={library!r}")
    if user_uuid:
        parts.append(f"actor={user_uuid}")
    if user_name:
        parts.append(f"actor_name={user_name!r}")
    if target_uuid:
        parts.append(f"target={target_uuid}")
    if target_name:
        parts.append(f"target_name={target_name!r}")
    if detail:
        parts.append(f"detail={detail!r}")
    logger.warning("AUDIT %s", " ".join(parts))
