"""Publieke pagina's: landingspagina, ping en de living docs.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from datetime import date, datetime, timezone
from flask import render_template, redirect, url_for, send_from_directory, current_app

from python.sql_commands import *
from python.sql_utils import *
from python.utils import *
from python.achievements import get_achievements, get_user_badges, badges_for_users, total_xp, get_level_progress, get_active_boost
from python.bug_reports import load_allowed_labels

from ._shared import non_api_routes, logger
from ._constants import *


@non_api_routes.route("/")
def home():
    return render_template("main.html", comparison=subscription_comparison())

@non_api_routes.route("/ping")
def ping():
    return "pong"

@non_api_routes.route("/docs/")
def docs():
    return send_from_directory(current_app.static_folder, "docs.html")
