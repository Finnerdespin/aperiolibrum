"""Exporteren van boeken en genres (csv, json, pdf).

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


@non_api_routes.route("/export/books.csv")
def export_books():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    all_cols = ["code", "name", "genre", "state"]
    cols = request.args.getlist("columns") or all_cols
    cols = [c for c in cols if c in all_cols]
    if not cols:
        cols = all_cols

    genre_filter = request.args.get("genre", "").strip()
    state_filter = request.args.get("state", "").strip()

    conditions = []
    params = []
    if genre_filter:
        conditions.append("genre = %s")
        params.append(genre_filter)
    if state_filter:
        conditions.append("state = %s")
        params.append(state_filter)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    col_select = ", ".join(cols)

    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1}{2} ORDER BY name").format(
                sql.SQL(col_select),
                find_table("books", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []
    return csv_response("boeken.csv", cols, rows)

@non_api_routes.route("/export/books.json")
def export_books_json():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    all_cols = ["code", "name", "genre", "state"]
    cols = request.args.getlist("columns") or all_cols
    cols = [c for c in cols if c in all_cols]
    if not cols:
        cols = all_cols

    genre_filter = request.args.get("genre", "").strip()
    state_filter = request.args.get("state", "").strip()

    conditions = []
    params = []
    if genre_filter:
        conditions.append("genre = %s")
        params.append(genre_filter)
    if state_filter:
        conditions.append("state = %s")
        params.append(state_filter)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    col_select = ", ".join(cols)

    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1}{2} ORDER BY name").format(
                sql.SQL(col_select),
                find_table("books", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []
    data = [dict(zip(cols, r)) for r in rows]
    return json_response("boeken.json", data)

@non_api_routes.route("/export/books.pdf")
def export_books_pdf():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    all_cols = ["code", "name", "genre", "state"]
    cols = request.args.getlist("columns") or all_cols
    cols = [c for c in cols if c in all_cols]
    if not cols:
        cols = all_cols

    genre_filter = request.args.get("genre", "").strip()
    state_filter = request.args.get("state", "").strip()

    conditions = []
    params = []
    if genre_filter:
        conditions.append("genre = %s")
        params.append(genre_filter)
    if state_filter:
        conditions.append("state = %s")
        params.append(state_filter)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    col_select = ", ".join(cols)

    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1}{2} ORDER BY name").format(
                sql.SQL(col_select),
                find_table("books", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []

    display_cols = {
        "code": "Code",
        "name": "Titel",
        "genre": "Genre",
        "state": "Status",
    }
    state_labels = {"available": "Beschikbaar", "reserved": "Gereserveerd", "loaned": "Uitgeleend"}
    pdf_rows = [
        tuple(state_labels.get(c, cell) if c == "state" else cell for c, cell in zip(cols, row))
        for row in rows
    ]
    return pdf_response(
        "boeken.pdf",
        f"Boekenoverzicht - {library}",
        [display_cols[c] for c in cols],
        pdf_rows,
    )

def export_genres():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("SELECT name, code FROM {0} ORDER BY name").format(
                find_table("genres", library)
            )
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []
    return csv_response("genres.csv", ["name", "code"], rows)

@non_api_routes.route("/export/genres.json")
def export_genres_json():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("SELECT name, code FROM {0} ORDER BY name").format(
                find_table("genres", library)
            )
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []
    data = [{"name": r[0], "code": r[1] or ""} for r in rows]
    return json_response("genres.json", data)
