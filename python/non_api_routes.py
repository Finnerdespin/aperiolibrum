from datetime import date, datetime, timezone
from flask import render_template, redirect, url_for, Blueprint, send_from_directory, current_app
from python.sql_commands import *
from python.sql_utils import *
from python.utils import *
from flask_wtf import CSRFProtect
from python.achievements import get_achievements, get_user_badges, badges_for_users, total_xp, get_level_progress, get_active_boost
from python.bug_reports import load_allowed_labels

import logging
logger = logging.getLogger(__name__)

non_api_routes = Blueprint("non_api_routes", __name__)
RESERVATION_MAX_ACTIVE = 5
RESERVATION_MAX_MISSED = 5
RESERVATION_HOLD_DAYS = 7
csrf = CSRFProtect()

# Onderdelen waar een melder kan aangeven waar het misging (bug-melder).
BUG_COMPONENTS = [
    "Dashboard",
    "Boeken",
    "Leden",
    "Uitleningen",
    "Reserveringen",
    "Boek-aanvragen",
    "Statistieken",
    "Prestaties",
    "Instellingen",
    "Geheime instellingen",
    "Export (PDF)",
    "Import",
    "Inloggen",
    "Anders",
]


@non_api_routes.route("/")
def home():
    return render_template("main.html", pricing_plans=subscription_plans())


@non_api_routes.route("/ping")
def ping():
    return "pong"


@non_api_routes.route("/docs/")
def docs():
    return send_from_directory(current_app.static_folder, "docs.html")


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

@non_api_routes.route("/books/")
def books_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    book_code_system = "genre"
    try:
        rows = sql_command("SELECT book_code_system FROM all_dbs WHERE name_db = %s", (library,))
        if rows and rows[0][0]:
            book_code_system = rows[0][0]
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    return render_template(
        "books/main.html",
        active="books",
        reserve_allowed=True,
        book_code_system=book_code_system,
    )


@non_api_routes.route("/books/<book_uuid>/")
def book_detail(book_uuid):
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    user_uuid = session.get("user")
    book = None
    reservers = []
    my_active = 0
    missed = 0

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, name, state, genre, code, cover_url, isbn FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if rows:
            book = {
                "uuid": str(rows[0][0]),
                "name": rows[0][1],
                "state": rows[0][2],
                "genre": rows[0][3],
                "code": rows[0][4],
                "cover_url": rows[0][5],
                "isbn": rows[0][6],
            }
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    if not book:
        return redirect(url_for("non_api_routes.books_menu"))

    try:
        genre_rows = sql_command(
            sql.SQL("SELECT name FROM {0} ORDER BY name").format(find_table("genres", library))
        )
        genres = [r[0] for r in genre_rows]
    except psycopg.Error as e:
        logger.exception("Database error")
        genres = []

    try:
        expire_reservations(library, throttle_seconds=EXPIRE_THROTTLE_SECONDS)
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    try:
        rrows = sql_command(
            sql.SQL("""SELECT r.user_uuid, {0}, r.reserved_at, r.expires_at, r.status
                       FROM {1} r
                       JOIN {2} u ON u.uuid = r.user_uuid
                       WHERE r.book_uuid = %s AND r.status = 'active'
                       ORDER BY r.reserved_at""").format(
                full_name_sql(),
                find_table("reservations", library),
                find_table("db_users", library),
            ),
            (book_uuid,),
        )
        reservers = [
            {"uuid": str(r[0]), "name": r[1], "reserved_at": r[2].date() if r[2] else None, "expires_at": r[3].date() if r[3] else None, "position": i + 1}
            for i, r in enumerate(rrows)
        ]
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    reserved_by_me = any(r["uuid"] == user_uuid for r in reservers)

    copies = []
    my_reserved = set()
    try:
        crow = sql_command(
            sql.SQL("""SELECT uuid, name, state, genre, code, cover_url, isbn
                       FROM {0}
                       WHERE LOWER(TRIM(name)) = LOWER(TRIM(%s))
                       ORDER BY (state = 'available') DESC, name""").format(find_table("books", library)),
            (book["name"],),
        )
        copies = [
            {
                "uuid": str(r[0]),
                "name": r[1],
                "state": r[2],
                "genre": r[3],
                "code": r[4],
                "cover_url": r[5],
                "isbn": r[6],
            }
            for r in crow
        ]
        mrows = sql_command(
            sql.SQL("SELECT book_uuid FROM {0} WHERE user_uuid = %s AND status = 'active'").format(find_table("reservations", library)),
            (user_uuid,),
        )
        my_reserved = {str(r[0]) for r in mrows}
    except psycopg.Error as e:
        logger.exception("Database error bij ophalen kopieën")

    for copy in copies:
        copy["reserved_by_me"] = copy["uuid"] in my_reserved

    try:
        count_rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND status = 'active'").format(
                find_table("reservations", library)
            ),
            (user_uuid,),
        )
        my_active = count_rows[0][0] if count_rows and count_rows[0][0] else 0
        strike_rows = sql_command(
            sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    reserve_allowed = my_active < RESERVATION_MAX_ACTIVE and missed < RESERVATION_MAX_MISSED

    return render_template(
        "books/detail.html",
        book=book,
        copies=copies,
        reservers=reservers,
        reserved_by_me=reserved_by_me,
        reserve_allowed=reserve_allowed,
        my_active=my_active,
        missed=missed,
        genres=genres,
        active="books",
    )


@non_api_routes.route("/genres/")
def genres_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("""SELECT g.name, g.code, COUNT(b.uuid)::int
                       FROM {0} g
                       LEFT JOIN {1} b ON b.genre = g.name
                       GROUP BY g.name, g.code
                       ORDER BY g.name""").format(
                find_table("genres", library),
                find_table("books", library),
            )
        )
        genres = [{"name": r[0], "code": r[1], "book_count": r[2]} for r in rows]
    except psycopg.Error as e:
        logger.exception("Database error")
        genres = []

    return render_template("genres/main.html", genres=genres, active="genres")


@non_api_routes.route("/users/")
def users_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    try:
        mrows = sql_command(
            sql.SQL("""SELECT uuid, {0}, role,
                              use_password::boolean,
                              (hashed_password IS NOT NULL AND btrim(hashed_password) NOT IN ('', 'NULL')),
                              code, missed_reservations, first_name, middle_name, last_name, email, avatar_url
                       FROM {1} ORDER BY last_name, first_name""").format(
                full_name_sql(),
                find_table("db_users", library),
            )
        )
        members = [
            {
                "uuid": str(r[0]),
                "name": r[1],
                "role": r[2],
                "use_password": bool(r[3]),
                "has_password": bool(r[4]),
                "code": r[5],
                "missed": r[6] if r[6] else 0,
                "first_name": r[7],
                "middle_name": r[8] or "",
                "last_name": r[9],
                "email": r[10] or "",
                "avatar": r[11] or "",
            }
            for r in mrows
        ]
    except psycopg.Error as e:
        logger.exception("Database error")
        members = []

    return render_template("users/main.html", members=members, active="users", user_uuid=session.get("user"), badges_by_user=badges_for_users(library, [m["uuid"] for m in members]))


@non_api_routes.route("/members/<user_uuid>/")
def member_menu(user_uuid):
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin") and session.get("user") != user_uuid:
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    member = None
    active_loans = []
    returned_loans = []

    try:
        mrows = sql_command(
            sql.SQL("SELECT uuid, {0}, role, code, avatar_url, bio, favorite_book FROM {1} WHERE uuid = %s").format(
                full_name_sql(),
                find_table("db_users", library),
            ),
            (user_uuid,),
        )
        if mrows:
            from python.google_books import parse_stored_favorite
            member = {
                "uuid": str(mrows[0][0]),
                "name": mrows[0][1],
                "role": mrows[0][2],
                "code": mrows[0][3],
                "avatar": mrows[0][4] or "",
                "bio": (mrows[0][5] or "").strip(),
                "favorite_book": parse_stored_favorite(mrows[0][6]),
            }

        if member:
            loan_rows = sql_command(
                sql.SQL("""SELECT b.name, b.code, l.loaned_at, l.due_date, l.returned_at, l.book_uuid
                           FROM {0} l
                           JOIN {1} b ON b.uuid = l.book_uuid
                           WHERE l.user_uuid = %s
                           ORDER BY l.loaned_at DESC""").format(
                    find_table("loans", library),
                    find_table("books", library),
                ),
                (user_uuid,),
            )
            active_loans = [
                {
                    "book": r[0],
                    "book_code": r[1],
                    "loaned_at": r[2].date() if r[2] else None,
                    "due_date": r[3],
                    "book_uuid": str(r[5]),
                    "overdue": r[3] is not None and r[3] < date.today(),
                }
                for r in loan_rows
                if r[4] is None
            ]
            returned_loans = [
                {
                    "book": r[0],
                    "book_code": r[1],
                    "loaned_at": r[2].date() if r[2] else None,
                    "returned_at": r[4].date() if r[4] else None,
                }
                for r in loan_rows
                if r[4] is not None
            ]
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    if not member:
        return redirect(url_for("non_api_routes.users_menu"))

    session_role = session.get("user_role")
    member_progress = get_level_progress(total_xp(library, user_uuid))
    return render_template(
        "members/main.html",
        member=member,
        active_loans=active_loans,
        returned_loans=returned_loans,
        member_badges=get_user_badges(library, user_uuid),
        member_progress=member_progress,
        member_boost=get_active_boost(library, user_uuid),
        manage_achievements=get_achievements(library, user_uuid) if session_role in ("super_owner", "owner") else None,
        active="members",
    )


@non_api_routes.route("/profile/")
def profile_menu():
    """Persoonlijk profiel: eigen gegevens, profielfoto, wachtwoord, voorkeuren en GDPR."""
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    user_uuid = session.get("user")

    member = None
    try:
        mrows = sql_command(
            sql.SQL("""SELECT uuid, {0}, role, code, email, avatar_url, email_notifications, created_at, bio, favorite_book
                       FROM {1} WHERE uuid = %s""").format(
                full_name_sql(),
                find_table("db_users", library),
            ),
            (user_uuid,),
        )
        if mrows:
            from python.google_books import parse_stored_favorite
            member = {
                "uuid": str(mrows[0][0]),
                "name": mrows[0][1],
                "role": mrows[0][2],
                "code": mrows[0][3],
                "email": mrows[0][4] or "",
                "avatar": mrows[0][5] or "",
                "email_notifications": bool(mrows[0][6]),
                "created_at": mrows[0][7],
                "bio": (mrows[0][8] or "").strip(),
                "favorite_book": parse_stored_favorite(mrows[0][9]),
            }
    except psycopg.Error as e:
        logger.exception("Database error bij profile_menu")

    if not member:
        return redirect(url_for("non_api_routes.home"))

    return render_template(
        "profile/main.html",
        member=member,
        member_progress=get_level_progress(total_xp(library, user_uuid)),
        member_badges=get_user_badges(library, user_uuid),
        member_boost=get_active_boost(library, user_uuid),
        active="profile",
    )


@non_api_routes.route("/achievements/")
def achievements_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    user_uuid = session.get("user")
    achievements = get_achievements(library, user_uuid)
    earned = [a for a in achievements if a["earned"]]
    badges = [a for a in achievements if a["badge"] and a["earned"]]
    locked = [a for a in achievements if not a["earned"]]
    progress = get_level_progress(total_xp(library, user_uuid))

    return render_template(
        "achievements/main.html",
        achievements=earned,
        locked_achievements=locked,
        badges=badges,
        earned_count=len(earned),
        total_count=len(achievements),
        progress=progress,
        active_boost=get_active_boost(library, user_uuid),
        active="achievements",
    )


@non_api_routes.route("/home/")
def dashboard_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    stats = {"total_books": 0, "loaned_books": 0, "members": 0, "genres": 0, "overdue": 0}
    recent_loans = []
    genre_counts = []
    loans_per_month = []
    try:
        rows = sql_command(
            sql.SQL("""SELECT
                           (SELECT COUNT(*)::int FROM {0}),
                           (SELECT COUNT(*)::int FROM {0} WHERE state = 'loaned'),
                           (SELECT COUNT(*)::int FROM {1}),
                           (SELECT COUNT(*)::int FROM {2}),
                           (SELECT COUNT(*)::int FROM {3} WHERE returned_at IS NULL AND due_date < CURRENT_DATE)""").format(
                find_table("books", library),
                find_table("db_users", library),
                find_table("genres", library),
                find_table("loans", library),
            )
        )
        stats["total_books"], stats["loaned_books"], stats["members"], stats["genres"], stats["overdue"] = rows[0]

        loan_rows = sql_command(
            sql.SQL("""SELECT b.name, {0}, l.due_date, l.loaned_at
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       WHERE l.returned_at IS NULL
                       ORDER BY l.loaned_at DESC
                       LIMIT 10""").format(
                full_name_sql(),
                find_table("loans", library),
                find_table("books", library),
                find_table("db_users", library),
            )
        )
        recent_loans = [
            {
                "book": r[0],
                "user": r[1],
                "due_date": r[2],
                "loaned_at": r[3].date() if r[3] else None,
                "overdue": r[2] is not None and r[2] < date.today(),
            }
            for r in loan_rows
        ]

        genre_rows = sql_command(
            sql.SQL("SELECT genre, COUNT(*)::int FROM {0} GROUP BY genre ORDER BY 2 DESC, 1").format(
                find_table("books", library)
            )
        )
        genre_counts = [{"label": r[0] or "Geen genre", "count": r[1]} for r in genre_rows]

        month_rows = sql_command(
            sql.SQL("""SELECT to_char(date_trunc('month', loaned_at), 'YYYY-MM'), COUNT(*)::int
                       FROM {0}
                       WHERE loaned_at >= date_trunc('month', now()) - interval '11 months'
                       GROUP BY 1 ORDER BY 1""").format(find_table("loans", library))
        )
        loans_per_month = [{"month": r[0], "count": r[1]} for r in month_rows]
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    return render_template(
        "home/main.html",
        stats=stats,
        recent_loans=recent_loans,
        genre_counts=genre_counts,
        loans_per_month=loans_per_month,
        active="dashboard",
    )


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


@non_api_routes.route("/reservations/")
def reservations_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    user_uuid = session.get("user")
    reservations = []
    missed = 0
    try:
        expire_reservations(library, throttle_seconds=EXPIRE_THROTTLE_SECONDS)

        rows = sql_command(
            sql.SQL("""SELECT b.name, b.code, b.state, r.status, r.expires_at, r.reserved_at, r.book_uuid
                       FROM {0} r
                       JOIN {1} b ON b.uuid = r.book_uuid
                       WHERE r.user_uuid = %s
                       ORDER BY r.reserved_at DESC""").format(
                find_table("reservations", library),
                find_table("books", library),
            ),
            (user_uuid,),
        )
        reservations = [
            {
                "book": r[0],
                "code": r[1],
                "book_state": r[2],
                "status": r[3],
                "expires_at": r[4].date() if r[4] else None,
                "reserved_at": r[5].date() if r[5] else None,
                "book_uuid": str(r[6]),
            }
            for r in rows
        ]

        strike_rows = sql_command(
            sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    return render_template(
        "reservations/main.html",
        reservations=reservations,
        missed=missed,
        max_missed=RESERVATION_MAX_MISSED,
        max_active=RESERVATION_MAX_ACTIVE,
        active="reservations",
    )


@non_api_routes.route("/book-requests/")
def book_requests_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("boek_aanvragen"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    user_uuid = session.get("user")
    requests = []
    try:
        rows = sql_command(
            sql.SQL("""SELECT r.uuid, r.title, r.author, r.status, r.created_at,
                               r.requested_by, COUNT(v.id), 
                               EXISTS(SELECT 1 FROM {1} mv WHERE mv.request_uuid = r.uuid AND mv.user_uuid = %s) AS voted
                        FROM {0} r
                        LEFT JOIN {1} v ON v.request_uuid = r.uuid
                        GROUP BY r.uuid, r.title, r.author, r.status, r.created_at, r.requested_by
                        ORDER BY (r.status = 'open') DESC, COUNT(v.id) DESC, r.created_at ASC""").format(
                find_table("book_requests", library),
                find_table("book_request_votes", library),
            ),
            (user_uuid,),
        )
        requests = [
            {
                "uuid": str(r[0]),
                "title": r[1],
                "author": r[2] or "",
                "status": r[3],
                "created_at": r[4].date() if r[4] else None,
                "created_by": str(r[5]),
                "votes": int(r[6] or 0),
                "voted": bool(r[7]),
            }
            for r in rows
        ]
    except psycopg.Error:
        logger.exception("Database error bij book_requests_menu")

    return render_template(
        "book_requests/main.html",
        requests=requests,
        is_admin=is_allowed_to("admin"),
        active="book_requests",
    )


@non_api_routes.route("/logout/")
def logout():
    session.clear()
    return redirect(url_for("non_api_routes.home"))


@non_api_routes.route("/owner_settings/")
def owner_settings_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    discord_webhook = ""
    book_code_system = "genre"
    book_code_custom_prefix = ""
    email_suffix = ""
    try:
        rows = sql_command("SELECT discord_webhook FROM all_dbs WHERE name_db = %s", (library,))
        if rows and rows[0][0]:
            discord_webhook = rows[0][0]
    except psycopg.Error as e:
        logger.exception("Database error")
        pass
    try:
        rows = sql_command("SELECT book_code_system, book_code_custom_prefix, email_suffix FROM all_dbs WHERE name_db = %s", (library,))
        if rows and rows[0][0]:
            book_code_system = rows[0][0]
            book_code_custom_prefix = rows[0][1] or ""
            email_suffix = (rows[0][2] or "").lstrip("@")
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    return render_template("settings/main.html", discord_webhook=discord_webhook, book_code_system=book_code_system, book_code_custom_prefix=book_code_custom_prefix, email_suffix=email_suffix, active="settings")

@non_api_routes.route("/history/")
def history_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    history = []
    try:
        rows = sql_command(
            sql.SQL("""SELECT b.name, b.code, {0}, l.loaned_at, l.due_date, l.returned_at, b.uuid
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       ORDER BY l.loaned_at DESC
                       LIMIT 200""").format(
                full_name_sql(),
                find_table("loans", library),
                find_table("books", library),
                find_table("db_users", library),
            )
        )
        history = [
            {
                "book": r[0],
                "code": r[1],
                "user": r[2],
                "loaned_at": r[3].date() if r[3] else None,
                "due_date": r[4],
                "returned_at": r[5].date() if r[5] else None,
                "book_uuid": str(r[6]),
            }
            for r in rows
        ]
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    return render_template("history/main.html", history=history, active="history")

@non_api_routes.route("/export/books.csv")
def export_books():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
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
def export_members():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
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
def export_genres():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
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


@non_api_routes.route("/export/loans.csv")
def export_loans():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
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
