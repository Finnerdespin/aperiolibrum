"""Auth- en geheime-instellingenpagina's plus de bug-melder.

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


@non_api_routes.route("/secret_settings/")
def secret_settings():
    return render_template("secret_settings/main.html", mode="panel")

@non_api_routes.route("/secret_settings/<token>")
def secret_settings_verify(token):
    """Pagina voor iemand met een persoonlijke verificatielink."""
    state = {"status": "invalid", "name": None, "library": None}
    try:
        rows = sql_command(
            "SELECT library, user_uuid, used_at, expires_at FROM public.verify_links WHERE token = %s",
            (token,),
        )
        if rows:
            library, user_uuid, used_at, expires_at = rows[0]
            now = datetime.now(timezone.utc)
            if used_at is not None:
                state["status"] = "used"
            else:
                exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
                state["status"] = "valid" if now <= exp else "expired"
            if state["status"] == "valid":
                set_current_library(library)
                nrows = sql_command(
                    sql.SQL("SELECT {0} FROM {1} WHERE uuid = %s").format(
                        full_name_sql(), find_table("db_users", library)
                    ),
                    (user_uuid,),
                )
                if not nrows:
                    state["status"] = "invalid"
                else:
                    state["name"] = nrows[0][0]
                    state["library"] = library
    except psycopg.Error:
        logger.exception("Fout bij het openen van een verificatielink")

    return render_template("secret_settings/main.html", mode="verify", token=token, **state)

@non_api_routes.route("/login/")
def login_route():
    return render_template("login/main.html")

@non_api_routes.route("/register/")
def register_route():
    return render_template("register/main.html")

@non_api_routes.route("/forgot-password/")
def forgot_password_route():
    return render_template("login/forgot_password.html")

@non_api_routes.route("/reset-password/<token>")
def reset_password_route(token):
    return render_template("login/reset_password.html", token=token)

@non_api_routes.route("/report-bug")
def report_bug():
    state = {"logged_in": False, "can_report": False}
    if logged_in():
        state["logged_in"] = True
        can_report = bool(session.get("can_report"))
        # Ververs can_report altijd rechtstreeks uit de database, zodat ook
        # bestaande sessies (die nog geen can_report bevatten) de juiste
        # toestemming tonen zonder eerst opnieuw te hoeven inloggen.
        try:
            rows = sql_command(
                sql.SQL("SELECT can_report FROM {0} WHERE uuid = %s").format(find_table("db_users", session["library"])),
                (session["user"],),
            )
            if rows:
                can_report = bool(rows[0][0])
        except Exception:
            logger.exception("Database fout bij het ophalen van can_report")
        session["can_report"] = can_report
        state["can_report"] = can_report
    return render_template(
        "report_bug/main.html",
        state=state,
        bug_labels=load_allowed_labels(),
        bug_components=BUG_COMPONENTS,
    )

@non_api_routes.route("/logout/")
def logout():
    session.clear()
    return redirect(url_for("non_api_routes.home"))
