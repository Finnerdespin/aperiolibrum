"""Kioskmodus: zelfbedieningsterminal voor uitlenen en terugbrengen.

Een ingesteld toestel in de bibliotheek draait dit scherm: de beheerder logt
eenmaal in, opent `/kiosk/` en zet het toestel volledig scherm. Leden scannen
eerst hun boeken (terugbrengen gebeurt meteen), daarna hun ledenpas om de
gegescande boeken in één keer op hun naam te zetten.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import render_template, redirect, url_for

from python.sql_utils import *
from python.utils import *

from ._shared import non_api_routes, logger
from ._constants import *
from python.settings import library_setting_str_list

@non_api_routes.route("/kiosk/")
def kiosk_screen():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if session.get("user_role") not in library_setting_str_list(session.get("library"), "kiosk_roles", ["super_owner","owner","co-owner","admin"]):
        return redirect(url_for("non_api_routes.books_menu"))
    if not subscription_allows("kiosk"):
        return redirect(url_for("non_api_routes.home"))

    # Zonder PIN kan het scherm niet veilig verlaten worden; toon dan alleen
    # de setup-melding. Faalt de DB, dan is de PIN er niet (fail-safe).
    pin_set = False
    try:
        rows = sql_command("SELECT kiosk_pin IS NOT NULL FROM all_dbs WHERE name_db = %s", (session["library"],))
        pin_set = bool(rows and rows[0][0])
    except Exception:
        logger.exception("Database error bij kiosk_screen (kiosk_pin)")

    # Barcode-bridge: de ontvanger alleen laden als de add-on actief is, en
    # 'Enter na scan' alleen doorgeven als die instelling gelezen kan worden.
    barcode_bridge = subscription_allows("barcode_bridge")
    barcode_enter = False
    if barcode_bridge:
        try:
            rows = sql_command("SELECT barcode_enter FROM all_dbs WHERE name_db = %s", (session["library"],))
            barcode_enter = bool(rows and rows[0][0])
        except Exception:
            logger.exception("Database error bij kiosk_screen (barcode_enter)")

    return render_template(
        "kiosk/main.html",
        pin_set=pin_set,
        active="kiosk",
        barcode_bridge=barcode_bridge,
        barcode_enter=barcode_enter,
    )
