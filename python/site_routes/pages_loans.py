"""Uitlenen, terugbrengen en verlengen.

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
from python.settings import library_setting

@non_api_routes.route("/loans/")
def loans_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    loans = []
    reservations_by_book = {}
    role = session.get("user_role")
    my_uuid = session.get("user")

    try:
        expire_reservations(library, throttle_seconds=EXPIRE_THROTTLE_SECONDS)
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    try:
        if role in ("leerkracht", "user"):
            loan_query = sql.SQL("""SELECT b.name, {0}, l.loaned_at, l.due_date, l.book_uuid, l.user_uuid, l.class_name, l.subject
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       WHERE l.returned_at IS NULL AND l.user_uuid = %s
                       ORDER BY l.loaned_at DESC""").format(
                    full_name_sql(),
                    find_table("loans", library),
                    find_table("books", library),
                    find_table("db_users", library),
                )
            params = (my_uuid,)
        else:
            loan_query = sql.SQL("""SELECT b.name, {0}, l.loaned_at, l.due_date, l.book_uuid, l.user_uuid, l.class_name, l.subject
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       WHERE l.returned_at IS NULL
                       ORDER BY l.loaned_at DESC""").format(
                    full_name_sql(),
                    find_table("loans", library),
                    find_table("books", library),
                    find_table("db_users", library),
                )
            params = None
        loan_rows = sql_command(loan_query, params)
        loans = [
            {
                "book": r[0],
                "user": r[1],
                "loaned_at": r[2].date() if r[2] else None,
                "due_date": r[3],
                "book_uuid": str(r[4]),
                "user_uuid": str(r[5]),
                "class_name": r[6],
                "subject": r[7],
                "overdue": r[3] is not None and r[3] < date.today(),
            }
            for r in loan_rows
        ]

        rrows = sql_command(
            sql.SQL("""SELECT r.book_uuid, {0}
                       FROM {1} r
                       JOIN {2} u ON u.uuid = r.user_uuid
                       WHERE r.status = 'active'
                       ORDER BY r.reserved_at""").format(
                full_name_sql(),
                find_table("reservations", library),
                find_table("db_users", library),
            )
        )
        for ruuid, rname in rrows:
            reservations_by_book.setdefault(str(ruuid), []).append(rname)
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    return render_template(
        "loans/main.html",
        loans=loans,
        reservations_by_book=reservations_by_book,
        active="loans",
    )

def _loan_form_data(library):
    """Haalt data op voor uitlenen/terugbrengen/verlengen formulieren."""
    available_books = []
    users = []
    open_loans = []
    role = session.get("user_role")
    my_uuid = session.get("user")

    if role in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        book_rows = sql_command(
            sql.SQL("""SELECT b.uuid, b.name, b.code,
                               (SELECT {0} FROM {2} u
                                JOIN {3} r ON r.user_uuid = u.uuid
                                WHERE r.book_uuid = b.uuid AND r.status = 'active'
                                ORDER BY r.reserved_at LIMIT 1)
                       FROM {1} b
                       WHERE b.state IN ('available', 'reserved')
                       ORDER BY b.name""").format(
                full_name_sql(),
                find_table("books", library),
                find_table("db_users", library),
                find_table("reservations", library),
            )
        )
        available_books = [
            {"uuid": str(r[0]), "name": r[1] + (f" - gereserveerd voor {r[3]}" if r[3] else ""), "code": r[2] or ""}
            for r in book_rows
        ]

        if role == "leerkracht":
            user_rows = sql_command(
                sql.SQL("SELECT uuid, {0} FROM {1} WHERE uuid = %s").format(
                    full_name_sql(),
                    find_table("db_users", library),
                ),
                (my_uuid,),
            )
        else:
            user_rows = sql_command(
                sql.SQL("SELECT uuid, {0} FROM {1} ORDER BY last_name, first_name").format(
                    full_name_sql(),
                    find_table("db_users", library),
                )
            )
        users = [{"uuid": str(r[0]), "name": r[1]} for r in user_rows]

        if role == "leerkracht":
            loan_query = sql.SQL("""SELECT b.uuid, b.name, {0}, l.due_date
                           FROM {1} l
                           JOIN {2} b ON b.uuid = l.book_uuid
                           JOIN {3} u ON u.uuid = l.user_uuid
                           WHERE l.returned_at IS NULL AND l.user_uuid = %s
                           ORDER BY b.name""").format(
                    full_name_sql(),
                    find_table("loans", library),
                    find_table("books", library),
                    find_table("db_users", library),
                )
            loan_params = (my_uuid,)
        else:
            loan_query = sql.SQL("""SELECT b.uuid, b.name, {0}, l.due_date
                           FROM {1} l
                           JOIN {2} b ON b.uuid = l.book_uuid
                           JOIN {3} u ON u.uuid = l.user_uuid
                           WHERE l.returned_at IS NULL
                           ORDER BY b.name""").format(
                    full_name_sql(),
                    find_table("loans", library),
                    find_table("books", library),
                    find_table("db_users", library),
                )
            loan_params = None

        loan_rows = sql_command(loan_query, loan_params)
        open_loans = [
            {
                "book_uuid": str(r[0]),
                "book_name": r[1],
                "user_name": r[2],
                "due_date": r[3],
            }
            for r in loan_rows
        ]

    return available_books, users, open_loans

@non_api_routes.route("/loans/lend/")
def loans_lend():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not (is_allowed_to("admin") or session.get("user_role") == "leerkracht"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    available_books, users, _ = _loan_form_data(library)
    return render_template(
        "loans/lend.html",
        available_books=available_books,
        users=users,
        default_loan_days=int(library_setting(library, "default_loan_days", 21)),
        active="loans_lend",
    )

@non_api_routes.route("/loans/return/")
def loans_return():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not (is_allowed_to("admin") or session.get("user_role") == "leerkracht"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    _, _, open_loans = _loan_form_data(library)

    # Zet de data om naar een lijst van objecten met exact 'uuid' en 'name'
    return_data = []
    for l in open_loans:
        # Werkt zowel als 'l' een dictionary is of een object/namedtuple
        book_uuid = l.get("book_uuid") if isinstance(l, dict) else getattr(l, "book_uuid", "")
        book_name = l.get("book_name") if isinstance(l, dict) else getattr(l, "book_name", "")
        user_name = l.get("user_name") if isinstance(l, dict) else getattr(l, "user_name", "")

        return_data.append({
            "uuid": str(book_uuid),
            "name": f"{book_name} - {user_name}"
        })

    return render_template(
        "loans/return.html",
        return_data=return_data,
        active="loans_return",
    )

@non_api_routes.route("/fines/")
def fines_page():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    return render_template("fines/main.html", active="fines")


@non_api_routes.route("/loans/extend/")
def loans_extend():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not (is_allowed_to("admin") or session.get("user_role") == "leerkracht"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    _, _, open_loans = _loan_form_data(library)
    return render_template(
        "loans/extend.html",
        open_loans=open_loans,
        active="loans_extend",
    )
