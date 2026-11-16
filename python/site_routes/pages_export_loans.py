"""Exporteren van uitleneningen (csv, pdf).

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


@non_api_routes.route("/export/loans.csv")
def export_loans():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    all_cols = ["book_name", "book_code", "user_name", "class_name", "subject", "loaned_at", "due_date", "returned_at"]
    cols = request.args.getlist("columns") or all_cols
    cols = [c for c in cols if c in all_cols]
    if not cols:
        cols = all_cols

    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()

    conditions = []
    params = []
    if date_from:
        conditions.append("l.loaned_at::date >= %s")
        params.append(date_from)
    if date_to:
        conditions.append("l.loaned_at::date <= %s")
        params.append(date_to)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    col_map = {
        "book_name": "b.name",
        "book_code": "b.code",
        "user_name": full_name_sql(),
        "class_name": "l.class_name",
        "subject": "l.subject",
        "loaned_at": "l.loaned_at",
        "due_date": "l.due_date",
        "returned_at": "l.returned_at",
    }
    col_parts = [sql.SQL(c) if isinstance(c, str) else c for c in (col_map[c] for c in cols)]
    col_select = sql.SQL(", ").join(col_parts)

    try:
        rows = sql_command(
            sql.SQL("""SELECT {0}
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       {4}
                       ORDER BY l.loaned_at DESC""").format(
                col_select,
                find_table("loans", library),
                find_table("books", library),
                find_table("db_users", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []

    display_cols = {
        "book_name": "Boek",
        "book_code": "Code",
        "user_name": "Lener",
        "class_name": "Klas",
        "subject": "Vak",
        "loaned_at": "Uitgeleend op",
        "due_date": "Inleverdatum",
        "returned_at": "Teruggebracht op",
    }
    return csv_response(
        "uitleningen.csv",
        [display_cols[c] for c in cols],
        rows,
    )

@non_api_routes.route("/export/loans.pdf")
def export_loans_pdf():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("exports"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    all_cols = ["book_name", "book_code", "user_name", "class_name", "subject", "loaned_at", "due_date", "returned_at"]
    cols = request.args.getlist("columns") or all_cols
    cols = [c for c in cols if c in all_cols]
    if not cols:
        cols = all_cols

    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()

    conditions = []
    params = []
    if date_from:
        conditions.append("l.loaned_at::date >= %s")
        params.append(date_from)
    if date_to:
        conditions.append("l.loaned_at::date <= %s")
        params.append(date_to)

    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

    col_map = {
        "book_name": "b.name",
        "book_code": "b.code",
        "user_name": full_name_sql(),
        "class_name": "l.class_name",
        "subject": "l.subject",
        "loaned_at": "l.loaned_at",
        "due_date": "l.due_date",
        "returned_at": "l.returned_at",
    }
    col_parts = [sql.SQL(c) if isinstance(c, str) else c for c in (col_map[c] for c in cols)]
    col_select = sql.SQL(", ").join(col_parts)

    try:
        rows = sql_command(
            sql.SQL("""SELECT {0}
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       {4}
                       ORDER BY l.loaned_at DESC""").format(
                col_select,
                find_table("loans", library),
                find_table("books", library),
                find_table("db_users", library),
                sql.SQL(where),
            ),
            tuple(params) if params else None,
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        rows = []

    display_cols = {
        "book_name": "Boek",
        "book_code": "Code",
        "user_name": "Lener",
        "class_name": "Klas",
        "subject": "Vak",
        "loaned_at": "Uitgeleend op",
        "due_date": "Inleverdatum",
        "returned_at": "Teruggebracht op",
    }
    return pdf_response(
        "uitleningen.pdf",
        f"Uitleningenoverzicht - {library}",
        [display_cols[c] for c in cols],
        rows,
    )
