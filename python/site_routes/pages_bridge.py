"""Barcode-bridge pagina: toestelkeuze, koppelcode op de computer, code-invoer op de telefoon.

De HTML/JS voor de modi staat in `templates/bridge/main.html` en
`static/js/pages/bridge.js`; deze route levert de server-side configuratie.
Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""
from flask import render_template, request

from python.sql_utils import *
from python.utils import *

from ._shared import non_api_routes, logger
from ._constants import *

PAIRINGS = sql.Identifier("public", "barcode_pairings")
BRIDGE_MODES = ("phone", "desktop")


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


def _barcode_enter(library):
    """Leest de instelling 'Enter na scan' voor de bibliotheek."""
    try:
        rows = sql_command("SELECT barcode_enter FROM public.all_dbs WHERE name_db = %s", (library,))
        return bool(rows and rows[0][0])
    except Exception:
        logger.exception("Database error bij bridge-pagina (barcode_enter)")
        return False


@non_api_routes.route("/bridge/")
def bridge_page():
    """Toont eerst de toestelkeuze en daarna de telefoon- of computermodus.

    `?mode=phone` en `?mode=desktop` forceren een modus; de gekozen modus wordt
    in de browser onthouden (localStorage) en bij een volgend bezoek hergebruikt.
    De computermodus (koppelcode maken) vereist een ingelogde beheerder met de
    add-on; de telefoonmodus is bewust openbaar, net als de koppel-API.
    """
    requested = (request.args.get("mode") or "").strip().lower()
    if requested not in BRIDGE_MODES:
        requested = ""

    if requested == "phone":
        return render_template("bridge/main.html", mode="phone")

    library = session.get("library")
    can_desktop = bool(
        logged_in()
        and library
        and session.get("user_role") in BOOK_MANAGE_ROLES
        and subscription_allows("barcode_bridge", library)
    )

    if requested == "desktop" and not can_desktop:
        return render_template("bridge/main.html", mode="desktop_login")

    if requested != "desktop":
        return render_template("bridge/main.html", mode="choose")

    return render_template(
        "bridge/main.html",
        mode="desktop",
        pairing=_active_pairing(library, session.get("user")),
        barcode_enter=_barcode_enter(library),
    )
