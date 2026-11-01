"""Gedeelde startpagina ("Home") voor alle ingelogde rollen.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import render_template, redirect, url_for

from python.sql_commands import *
from python.sql_utils import *
from python.utils import *
from python.achievements import total_xp, get_level_progress

from ._shared import non_api_routes, logger


@non_api_routes.route("/start/")
def start_menu():
    """Persoonlijke startpagina: status van de gebruiker + snelle acties."""
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    user_uuid = session.get("user")

    open_loans = 0
    active_reservations = 0
    try:
        rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND returned_at IS NULL").format(
                find_table("loans", library)
            ),
            (user_uuid,),
        )
        open_loans = rows[0][0] if rows else 0
    except psycopg.Error:
        logger.exception("Database error bij telling open leningen")

    try:
        rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND status = 'active'").format(
                find_table("reservations", library)
            ),
            (user_uuid,),
        )
        active_reservations = rows[0][0] if rows else 0
    except psycopg.Error:
        logger.exception("Database error bij telling reserveringen")

    progress = get_level_progress(total_xp(library, user_uuid))

    return render_template(
        "start/main.html",
        open_loans=open_loans,
        active_reservations=active_reservations,
        progress=progress,
        active="home",
    )
