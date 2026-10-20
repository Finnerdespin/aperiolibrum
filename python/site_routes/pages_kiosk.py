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


@non_api_routes.route("/kiosk/")
def kiosk_screen():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if session.get("user_role") not in KIOSK_ROLES:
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

    return render_template("kiosk/main.html", pin_set=pin_set, active="kiosk")
