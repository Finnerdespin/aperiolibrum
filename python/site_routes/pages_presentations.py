"""Presentaties (alleen super_owner).

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import render_template, redirect, url_for

from python.sql_utils import *
from python.utils import *

from ._shared import non_api_routes, logger

PRESENTATIONS = [
    {"slug": "waarom", "title": "Waarom AperioLibrum?", "subtitle": "De redenen om te kiezen voor AperioLibrum", "slides": 18},
    {"slug": "vergelijking", "title": "Vergelijking met andere systemen", "subtitle": "AperioLibrum vs. Koha, commerciële systemen en Excel", "slides": 14},
    {"slug": "kosten", "title": "Kosten en ROI", "subtitle": "Wat kost het en wat levert het op?", "slides": 12},
    {"slug": "demo", "title": "Demo: van inloggen tot uitlenen", "subtitle": "Stap-voor-stap door de applicatie", "slides": 16},
    {"slug": "implementatie", "title": "Implementatie en onboarding", "subtitle": "Hoe gaan we van start?", "slides": 11},
]


@non_api_routes.route("/presentations/")
def presentations_index():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if session.get("user_role") != "super_owner":
        return redirect(url_for("non_api_routes.books_menu"))
    return render_template("presentations.html", active="presentations", presentations=PRESENTATIONS, mode="index")


@non_api_routes.route("/presentations/<slug>/")
def presentations_deck(slug):
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if session.get("user_role") != "super_owner":
        return redirect(url_for("non_api_routes.books_menu"))
    valid = [p for p in PRESENTATIONS if p["slug"] == slug]
    if not valid:
        return redirect(url_for("non_api_routes.presentations_index"))
    return render_template("presentations.html", active="presentations", presentations=PRESENTATIONS, mode="deck", deck=valid[0])
