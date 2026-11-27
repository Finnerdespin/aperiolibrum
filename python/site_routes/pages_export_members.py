"""Exporteren van leden (csv, json, pdf).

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


@non_api_routes.route("/export/members.csv")
def export_members():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    all_cols = ["code", "first_name", "middle_name", "last_name", "role", "email"]
    cols = request.args.getlist("columns") or all_cols
    cols = [c for c in cols if c in all_cols]
    if not cols:
        cols = all_cols

    role_filter = request.args.get("role", "").strip()

    conditions = []
    params = []
    if role_filter:
        conditions.append("role = %s")
        params.append(role_filter)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    col_select = ", ".join(cols)

    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1}{2} ORDER BY last_name, first_name").format(
                sql.SQL(col_select),
                find_table("db_users", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []
    return csv_response("leden.csv", cols, rows)

@non_api_routes.route("/export/members.json")
def export_members_json():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    all_cols = ["code", "first_name", "middle_name", "last_name", "role", "email"]
    cols = request.args.getlist("columns") or all_cols
    cols = [c for c in cols if c in all_cols]
    if not cols:
        cols = all_cols

    role_filter = request.args.get("role", "").strip()

    conditions = []
    params = []
    if role_filter:
        conditions.append("role = %s")
        params.append(role_filter)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    col_select = ", ".join(cols)

    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1}{2} ORDER BY last_name, first_name").format(
                sql.SQL(col_select),
                find_table("db_users", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []
    data = [dict(zip(cols, r)) for r in rows]
    return json_response("leden.json", data)

@non_api_routes.route("/export/members.pdf")
def export_members_pdf():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    all_cols = ["code", "first_name", "middle_name", "last_name", "role", "email"]
    cols = request.args.getlist("columns") or all_cols
    cols = [c for c in cols if c in all_cols]
    if not cols:
        cols = all_cols

    role_filter = request.args.get("role", "").strip()

    conditions = []
    params = []
    if role_filter:
        conditions.append("role = %s")
        params.append(role_filter)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    col_select = ", ".join(cols)

    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1}{2} ORDER BY last_name, first_name").format(
                sql.SQL(col_select),
                find_table("db_users", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []

    display_cols = {
        "code": "Code",
        "first_name": "Voornaam",
        "middle_name": "Tussenvoegsel",
        "last_name": "Achternaam",
        "role": "Rol",
        "email": "E-mailadres",
    }
    pdf_rows = [
        tuple(ROLE_LABELS.get(c, cell) if c == "role" else cell for c, cell in zip(cols, row))
        for row in rows
    ]
    return pdf_response(
        "leden.pdf",
        f"Ledenoverzicht - {library}",
        [display_cols[c] for c in cols],
        pdf_rows,
    )
