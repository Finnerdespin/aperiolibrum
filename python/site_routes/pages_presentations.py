"""Presentaties (alleen super_owner).

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import render_template, redirect, url_for

from python.sql_utils import *
from python.utils import *

from ._shared import non_api_routes, logger


@non_api_routes.route("/presentations/")
def presentations_page():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if session.get("user_role") != "super_owner":
        return redirect(url_for("non_api_routes.books_menu"))
    return render_template("presentations.html", active="presentations")
