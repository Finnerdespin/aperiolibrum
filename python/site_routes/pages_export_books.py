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

BOOK_EXPORT_COLUMNS = ["code", "name", "genre", "state", "collection_status"]
BOOK_EXPORT_FILTERS = ("genre", "state", "collection_status")
COLLECTION_STATUS_LABELS = {
    "active": "Actief",
    "damaged": "Beschadigd",
    "lost": "Verloren",
    "withdrawn": "Afgeschreven",
}


def _has_collection_status(library):
    """Oude bibliotheken hebben de kolom collection_status misschien niet."""
    try:
        return bool(sql_command(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'books' AND table_name = %s AND column_name = 'collection_status'",
            (library,),
        ))
    except psycopg.Error:
        logger.exception("Database error bij controleren collection_status")
        return False


def _book_export_data():
    """Gedeelde kolomkeuze, filters en query voor de drie boekexporten."""
    library = session["library"]
    allowed = list(BOOK_EXPORT_COLUMNS)
    if not _has_collection_status(library):
        allowed.remove("collection_status")

    cols = [c for c in request.args.getlist("columns") if c in allowed] or allowed

    conditions = []
    params = []
    for name in BOOK_EXPORT_FILTERS:
        value = request.args.get(name, "").strip()
        if value and name in allowed:
            conditions.append(name + " = %s")
            params.append(value)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1}{2} ORDER BY name").format(
                sql.SQL(", ".join(cols)),
                find_table("books", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error:
        logger.exception("Database error")
        rows = []
    return cols, rows


@non_api_routes.route("/export/books.csv")
def export_books():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    cols, rows = _book_export_data()
    return csv_response("boeken.csv", cols, rows)

@non_api_routes.route("/export/books.json")
def export_books_json():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    cols, rows = _book_export_data()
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
    cols, rows = _book_export_data()

    display_cols = {
        "code": "Code",
        "name": "Titel",
        "genre": "Genre",
        "state": "Status",
        "collection_status": "Collectiestatus",
    }
    value_labels = {
        "state": {"available": "Beschikbaar", "reserved": "Gereserveerd", "loaned": "Uitgeleend"},
        "collection_status": COLLECTION_STATUS_LABELS,
    }
    pdf_rows = [
        tuple(value_labels.get(c, {}).get(cell, cell) for c, cell in zip(cols, row))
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
