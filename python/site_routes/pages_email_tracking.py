"""E-mail read tracking: publieke tracking-pixel."""

import base64

from flask import Response

from python.sql_utils import sql_execute
from ._shared import non_api_routes, logger

_PIXEL = base64.b64decode(
    "R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
)


@non_api_routes.route("/api/email-track/<token>.png", methods=["GET"])
def track_email_open(token):
    """Publieke tracking pixel: registreert een open en geeft een 1x1 PNG terug."""
    try:
        sql_execute(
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
