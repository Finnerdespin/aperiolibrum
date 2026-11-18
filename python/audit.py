"""Audit-logmodule voor AperioLibrum.

Schrijft beveiligingsgevoelige acties naar het Python-logging-systeem en,
indien de tabel bestaat, naar `public.admin_audit` (best-effort, faalt nooit).
"""

import logging

from flask import session

logger = logging.getLogger("audit")


def _db_execute(sql, params):
    try:
        from python.sql_utils import sql_command, sql_execute
        sql_execute(sql, params)
    except Exception:
        logger.exception("Audit DB-write mislukt")


def log_event(event_type, *, library=None, user_uuid=None, user_name=None,
              target_uuid=None, target_name=None, detail=None,
              target_library=None, action=None):
    """Log een audit-event (logging + best-effort DB).

    Ondersteunt zowel de hoofdbapp-signatuur (event_type, library=, user_uuid=, ...)
    als de portaal-signatuur (log_event("action", target_library=..., detail=...)).
    """
    act = action or event_type
    lib = library if library is not None else target_library
    actor_lib = lib if lib is not None else session.get("library")
    actor_uuid = user_uuid if user_uuid is not None else session.get("user")
    actor_name = user_name if user_name is not None else session.get("user_name")
    tgt_lib = target_library if target_library is not None else (target_uuid and None) or None

    parts = [f"event={act}"]
    if actor_lib:
        parts.append(f"library={actor_lib!r}")
    if actor_uuid:
        parts.append(f"actor={actor_uuid}")
    if actor_name:
        parts.append(f"actor_name={actor_name!r}")
    if target_uuid:
        parts.append(f"target={target_uuid}")
    if target_name:
        parts.append(f"target_name={target_name!r}")
    if detail:
        parts.append(f"detail={detail!r}")
    logger.warning("AUDIT %s", " ".join(parts))

    # Best-effort DB-write naar public.admin_audit
    try:
        _db_execute(
            "INSERT INTO public.admin_audit "
            "(actor_library, actor_uuid, actor_name, action, target_library, detail) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                actor_lib,
                actor_uuid,
                actor_name,
                act,
                (target_library if target_library is not None else lib),
                detail,
            ),
        )
    except Exception:
        logger.exception("Kon audit-regel niet wegschrijven (%s)", act)