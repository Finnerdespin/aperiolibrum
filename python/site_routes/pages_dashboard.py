"""Dashboard, reserveringen, boek-aanvragen, bibliotheeksinstellingen
en historie.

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
from python.settings import library_setting, user_setting

@non_api_routes.route("/home/")
def dashboard_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not subscription_allows("statistieken"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]

    # Periode-filter (bv. ?period=30d of ?period=90d). Standaard 365 dagen.
    _default_period = user_setting(library, session.get("user"), "dashboard_period", "365d") if logged_in() else "365d"
    period_raw = request.args.get("period", _default_period).strip()
    period_days = 365
    if period_raw.endswith("d"):
        try:
            period_days = max(7, min(3650, int(period_raw[:-1])))
        except ValueError:
            period_days = 365
    elif period_raw == "all":
        period_days = 3650

    stats = {"total_books": 0, "loaned_books": 0, "available_books": 0, "members": 0, "genres": 0, "overdue": 0}
    recent_loans = []
    genre_counts = []
    loans_per_month = []
    loans_per_week = []
    popular_books = []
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
        stats["available_books"] = max(0, stats["total_books"] - stats["loaned_books"])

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
                       WHERE loaned_at >= (CURRENT_DATE - %s::int) AND loaned_at IS NOT NULL
                       GROUP BY 1 ORDER BY 1""").format(find_table("loans", library)),
            (period_days,),
        )
        loans_per_month = [{"month": r[0], "count": r[1]} for r in month_rows]

        week_rows = sql_command(
            sql.SQL("""SELECT to_char(date_trunc('week', loaned_at), 'IYYY-"W"IW'), COUNT(*)::int
                       FROM {0}
                       WHERE loaned_at >= (CURRENT_DATE - %s::int) AND loaned_at IS NOT NULL
                       GROUP BY 1 ORDER BY 1""").format(find_table("loans", library)),
            (period_days,),
        )
        loans_per_week = [{"week": r[0], "count": r[1]} for r in week_rows]

        pop_rows = sql_command(
            sql.SQL("""SELECT b.name, b.code, COUNT(*)::int
                       FROM {0} l
                       JOIN {1} b ON b.uuid = l.book_uuid
                       WHERE l.loaned_at >= (CURRENT_DATE - %s::int)
                       GROUP BY b.uuid, b.name, b.code
                       ORDER BY 3 DESC, b.name
                       LIMIT 10""").format(
                find_table("loans", library),
                find_table("books", library),
            ),
            (period_days,),
        )
        popular_books = [
            {"name": r[0], "code": r[1], "count": r[2]} for r in pop_rows
        ]
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    return render_template(
        "home/main.html",
        stats=stats,
        recent_loans=recent_loans,
        genre_counts=genre_counts,
        loans_per_month=loans_per_month,
        loans_per_week=loans_per_week,
        popular_books=popular_books,
        period=period_raw,
        period_days=period_days,
        active="dashboard",
    )

@non_api_routes.route("/reservations/")
def reservations_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("reserveringen"):
        return redirect(url_for("non_api_routes.books_menu"))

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
        max_missed=int(library_setting(library, "reservation_max_missed", 5)),
        max_active=int(library_setting(library, "reservation_max_active", 5)),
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
    kiosk_pin_set = False
    fine_per_day = 0.25
    fine_escalation = 0.10
    fine_max = 25.00
    from python.settings import library_setting
    default_loan_days = int(library_setting(library, "default_loan_days", 21))
    reservation_hold_days = int(library_setting(library, "reservation_hold_days", 7))
    reservation_max_active = int(library_setting(library, "reservation_max_active", 5))
    reservation_max_missed = int(library_setting(library, "reservation_max_missed", 5))
    retention_loans_days = int(library_setting(library, "retention_loans_days", 730))
    retention_reservations_days = int(library_setting(library, "retention_reservations_days", 365))
    loan_reminder_days = library_setting(library, "loan_reminder_days", "7,5,3,2,1")
    notify_hour = int(library_setting(library, "notify_hour", 8))
    email_notifications_default = bool(library_setting(library, "email_notifications_default", True))
    kiosk_roles = library_setting(library, "kiosk_roles", "super_owner,owner,co-owner,admin")
    fine_grace_days = int(library_setting(library, "fine_grace_days", 0))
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
    try:
        # Losse query zodat een ontbrekende kolom de overige instellingen niet omvertrekt.
        rows = sql_command("SELECT kiosk_pin IS NOT NULL FROM all_dbs WHERE name_db = %s", (library,))
        kiosk_pin_set = bool(rows and rows[0][0])
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    try:
        rows = sql_command("SELECT fine_per_day, fine_escalation, fine_max FROM all_dbs WHERE name_db = %s", (library,))
        if rows and rows[0][0] is not None:
            fine_per_day = float(rows[0][0])
            fine_escalation = float(rows[0][1]) if rows[0][1] is not None else 0.10
            fine_max = float(rows[0][2]) if rows[0][2] is not None else 25.00
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    # Barcode-bridge: losse query zodat een ontbrekende kolom de rest niet raakt.
    barcode_bridge = subscription_allows("barcode_bridge")
    barcode_enter = False
    if barcode_bridge:
        try:
            rows = sql_command("SELECT barcode_enter FROM all_dbs WHERE name_db = %s", (library,))
            barcode_enter = bool(rows and rows[0][0])
        except Exception:
            logger.exception("Database error bij owner_settings_menu (barcode_enter)")

    return render_template("settings/main.html", discord_webhook=discord_webhook, book_code_system=book_code_system, book_code_custom_prefix=book_code_custom_prefix, email_suffix=email_suffix, kiosk_pin_set=kiosk_pin_set, fine_per_day=fine_per_day, fine_escalation=fine_escalation, fine_max=fine_max, default_loan_days=default_loan_days, reservation_hold_days=reservation_hold_days, reservation_max_active=reservation_max_active, reservation_max_missed=reservation_max_missed, retention_loans_days=retention_loans_days, retention_reservations_days=retention_reservations_days, loan_reminder_days=loan_reminder_days, notify_hour=notify_hour, email_notifications_default=email_notifications_default, kiosk_roles=kiosk_roles, fine_grace_days=fine_grace_days, barcode_bridge=barcode_bridge, barcode_enter=barcode_enter, active="settings")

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


@non_api_routes.route("/secret-links/")
def secret_links_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if session.get("user_role") != "super_owner":
        return redirect(url_for("non_api_routes.books_menu"))
    return render_template("secret_links/main.html", active="secret_links")
@non_api_routes.route("/xp-leaderboard/")
def xp_leaderboard_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    user_uuid = session.get("user")

    all_rows = []
    leaders = []
    try:
        all_rows = sql_command(
            sql.SQL("""SELECT u.uuid, {0}, COALESCE(a.xp_sum, 0) + COALESCE(x.xp_sum, 0) AS total_xp
                       FROM {1} u
                       LEFT JOIN (SELECT user_uuid, COALESCE(SUM(xp), 0)::int AS xp_sum FROM {2} GROUP BY user_uuid) a ON a.user_uuid = u.uuid
                       LEFT JOIN (SELECT user_uuid, COALESCE(SUM(amount), 0)::int AS xp_sum FROM {3} GROUP BY user_uuid) x ON x.user_uuid = u.uuid
                       ORDER BY total_xp DESC, u.first_name, u.last_name""").format(
                full_name_sql(),
                find_table("db_users", library),
                sql.Identifier("achievements", library),
                find_table("xp_log", library),
            )
        )
        for idx, r in enumerate(all_rows, start=1):
            xp = r[2] or 0
            leaders.append({
                "rank": idx,
                "uuid": str(r[0]),
                "name": r[1],
                "xp": xp,
                "level": _level_for_xp(xp),
                "is_me": str(r[0]) == str(user_uuid),
            })
    except psycopg.Error as e:
        logger.exception("Database error bij xp_leaderboard")

    my_rank = None
    my_xp = 0
    for idx, r in enumerate(all_rows, start=1):
        if str(r[0]) == str(user_uuid):
            my_rank = idx
            my_xp = r[2] or 0

    return render_template(
        "xp_leaderboard/main.html",
        leaders=leaders,
        my_rank=my_rank,
        my_xp=my_xp,
        active="xp_leaderboard",
    )


def _level_for_xp(xp):
    # zelfde formule als achievements.get_level_progress
    try:
        from python.achievements import get_level_progress
        return get_level_progress(xp).get("level", 1)
    except Exception:
        return 1
      
      
@non_api_routes.route("/vacations/")
def vacations_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))
    if not subscription_allows("vakanties"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    if not subscription_allows("vakanties", library):
        return redirect(url_for("non_api_routes.books_menu"))

    vacations = []
    try:
        rows = sql_command(
            sql.SQL("SELECT id, name, start_date, end_date, vacation_type FROM {0} ORDER BY start_date").format(
                sql.Identifier("books", library + "_vacations")
            )
        )
        vacations = [{"id": r[0], "name": r[1], "start_date": r[2], "end_date": r[3], "vacation_type": r[4] or "pause"} for r in rows]
    except psycopg.Error as e:
        logger.exception("Database error")

    return render_template("vacations/main.html", vacations=vacations, active="vacations")
