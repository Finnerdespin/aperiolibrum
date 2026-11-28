"""Boeken, genres, leden, ledendetail, profiel en prestaties.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import os
import urllib.parse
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

    # Barcode-bridge: fail-closed als add-on of kolom ontbreken.
    try:
        barcode_bridge = subscription_allows("barcode_bridge", library)
        barcode_enter = bool(barcode_bridge and sql_command("SELECT barcode_enter FROM all_dbs WHERE name_db = %s", (library,))[0][0])
    except Exception:
        barcode_bridge, barcode_enter = False, False
    return render_template("books/main.html", active="books", reserve_allowed=True, book_code_system=book_code_system, barcode_bridge=barcode_bridge, barcode_enter=barcode_enter)

@non_api_routes.route("/books/search/")
def advanced_search_page():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    return render_template("books/advanced_search.html", active="books")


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
    reservation_max_active = int(library_setting(library, "reservation_max_active", 5))
    reservation_max_missed = int(library_setting(library, "reservation_max_missed", 5))
    status_timeline = []

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, name, state, genre, code, cover_url, isbn, collection_status FROM {0} WHERE uuid = %s").format(find_table("books", library)),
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
                "collection_status": rows[0][7] or "active",
            }

            try:
                wl = sql_command(
                    sql.SQL("SELECT 1 FROM {0} WHERE user_uuid = %s AND book_uuid = %s LIMIT 1").format(
                        sql.Identifier("books", library + "_wishlist")),
                    (user_uuid, book_uuid),
                )
                book["in_wishlist"] = bool(wl)
            except Exception:
                book["in_wishlist"] = False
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

    reserve_allowed = my_active < reservation_max_active and missed < reservation_max_missed

    if subscription_allows("status_tijdlijn", library):
        try:
            history_rows = sql_command(
                sql.SQL(
                    """SELECT h.old_status, h.new_status, h.changed_at, h.note, {0}, h.id
                       FROM {1} h
                       LEFT JOIN {2} u ON u.uuid = h.changed_by
                       WHERE h.book_uuid = %s
                       ORDER BY h.changed_at DESC, h.id DESC"""
                ).format(
                    full_name_sql(),
                    sql.Identifier("books", library + "_status_history"),
                    find_table("db_users", library),
                ),
                (book_uuid,),
            )
            status_labels = {
                "active": "Actief",
                "damaged": "Beschadigd",
                "lost": "Verloren",
                "withdrawn": "Afgeschreven",
            }
            for old_status, new_status, changed_at, note, changed_by_name, _history_id in history_rows:
                changed_at_label = "-"
                if changed_at:
                    try:
                        changed_at_label = changed_at.strftime("%d-%m-%Y %H:%M")
                    except Exception:
                        changed_at_label = str(changed_at)
                status_timeline.append(
                    {
                        "old_status": old_status or "active",
                        "new_status": new_status or "active",
                        "old_label": status_labels.get(old_status or "active", old_status or "active"),
                        "new_label": status_labels.get(new_status or "active", new_status or "active"),
                        "changed_at": changed_at_label,
                        "changed_by": changed_by_name or "Onbekend",
                        "note": (note or "").strip(),
                    }
                )
        except psycopg.Error:
            logger.exception("Database error bij ophalen status-tijdlijn")

    return render_template(
        "books/detail.html",
        book=book,
        copies=copies,
        reservers=reservers,
        reserved_by_me=reserved_by_me,
        reserve_allowed=reserve_allowed,
        my_active=my_active,
        missed=missed,
        reservation_max_active=reservation_max_active,
        reservation_max_missed=reservation_max_missed,
        status_timeline=status_timeline,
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
            sql.SQL("""SELECT uuid, {0}, role, code, email, avatar_url, email_notifications, created_at, bio, favorite_book,
                          theme, language, timezone, dashboard_period, notify_reminders, notify_overdue, profile_visibility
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
                "theme": mrows[0][10] or "light",
                "language": mrows[0][11] or "nl",
                "timezone": mrows[0][12] or "",
                "dashboard_period": mrows[0][13] or "365d",
                "notify_reminders": bool(mrows[0][14] if mrows[0][14] is not None else True),
                "notify_overdue": bool(mrows[0][15] if mrows[0][15] is not None else True),
                "profile_visibility": mrows[0][16] or "public",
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
    if not subscription_allows("prestaties"):
        return redirect(url_for("non_api_routes.books_menu"))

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


@non_api_routes.route("/books/<book_uuid>/qr/")
def book_qr_label(book_uuid):
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("SELECT name, code FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not rows:
            return redirect(url_for("non_api_routes.books_menu"))
        name, code = rows[0][0], rows[0][1]
    except psycopg.Error:
        logger.exception("Database error bij book_qr_label")
        return redirect(url_for("non_api_routes.books_menu"))

    base_url = os.environ.get("BASE_URL", "https://aperiolibrum.com")
    if not base_url.startswith("http"):
        base_url = "https://" + base_url
    target_url = "%s/loans/lend/?book=%s" % (base_url.rstrip("/"), book_uuid)
    qr_image_url = "https://api.qrserver.com/v1/create-qr-code/?size=300x300&data=%s" % urllib.parse.quote(target_url, safe="")

    return render_template(
        "books/qr_label.html",
        book_name=name,
        book_code=code,
        book_uuid=book_uuid,
        target_url=target_url,
        qr_image_url=qr_image_url,
        active="books",
    )
  
  
@non_api_routes.route("/wishlist/")
def wishlist_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    user_uuid = session.get("user")
    items = []
    try:
        rows = sql_command(
            sql.SQL("""SELECT w.id, w.book_uuid, b.name, b.code, b.cover_url, b.state, w.added_at
                       FROM {0} w JOIN {1} b ON b.uuid = w.book_uuid
                       WHERE w.user_uuid = %s ORDER BY w.added_at DESC""").format(
                sql.Identifier("books", library + "_wishlist"),
                find_table("books", library),
            ),
            (user_uuid,),
        )
        items = [
            {
                "id": r[0],
                "book_uuid": str(r[1]),
                "name": r[2],
                "code": r[3],
                "cover_url": r[4],
                "state": r[5],
                "added_at": r[6].date() if r[6] else None,
            }
            for r in rows
        ]
    except psycopg.Error as e:
        logger.exception("Database error bij wishlist_menu")

    return render_template("wishlist/main.html", items=items, active="wishlist")
