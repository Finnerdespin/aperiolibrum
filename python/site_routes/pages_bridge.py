"""Barcode-bridge pagina: koppelcode op de desktop, koppelcode-invoer op de telefoon.

De HTML/JS voor beide modi staat in `templates/bridge/main.html` en
`static/js/pages/bridge.js`; deze route levert de server-side configuratie.
Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""
from flask import redirect, render_template, url_for

from python.sql_utils import *
from python.utils import *

from ._shared import non_api_routes, logger
from ._constants import *

PAIRINGS = sql.Identifier("public", "barcode_pairings")


def _active_pairing(library, user_uuid):
    """Geeft de actieve koppelcode (zonder token) terug, of None."""
    try:
        rows = sql_command(
            sql.SQL(
                "SELECT code, expires_at FROM {} "
                "WHERE library = %s AND user_uuid = %s AND revoked_at IS NULL AND expires_at > now() "
                "ORDER BY created_at DESC LIMIT 1"
            ).format(PAIRINGS),
            (library, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij bridge-pagina (pairing)")
        return None
    if not rows:
        return None
    return {
        "code": rows[0][0],
        "expires_at": rows[0][1].isoformat() if rows[0][1] else None,
    }


@non_api_routes.route("/bridge/")
def bridge_page():
    """Toont desktop-configuratie of, voor een niet-ingelogde telefoon, de invoermodus."""
    if not logged_in():
        return render_template("bridge/main.html", mode="phone")

    library = session.get("library")
    if (
        not library
        or session.get("user_role") not in BOOK_MANAGE_ROLES
        or not subscription_allows("barcode_bridge", library)
    ):
        return redirect(url_for("non_api_routes.start_menu"))

    barcode_enter = False
    try:
        rows = sql_command("SELECT barcode_enter FROM public.all_dbs WHERE name_db = %s", (library,))
        barcode_enter = bool(rows and rows[0][0])
    except Exception:
        logger.exception("Database error bij bridge-pagina (barcode_enter)")

    return render_template(
        "bridge/main.html",
        mode="desktop",
        pairing=_active_pairing(library, session.get("user")),
        barcode_enter=barcode_enter,
    )
