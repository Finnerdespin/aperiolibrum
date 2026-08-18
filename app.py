from flask import Flask, render_template, request, jsonify, session, redirect, url_for, Response
from psycopg import sql
from uuid import uuid4
import dotenv
import io
import csv
import os
import re
import bcrypt
import psycopg
from psycopg_pool import ConnectionPool
import json
import urllib.request
import hmac
import random
from datetime import date, datetime, timedelta, timezone
from werkzeug.exceptions import HTTPException
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)
dotenv.load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
app.secret_key = os.environ["SECRET_KEY"]
LIBRARY_SESSION_MAX_AGE_DAYS = 30
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
RESERVATION_MAX_ACTIVE = 5
RESERVATION_MAX_MISSED = 5
RESERVATION_HOLD_DAYS = 7

pool = ConnectionPool(DATABASE_URL, min_size=2, max_size=10)

csrf = CSRFProtect(app)

limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=["120 per minute"],
    storage_uri="memory://",
)


def sql_command(sql_query, params=()):
    """Voert een SQL query veilig uit met parameters."""
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_query, params)
            return cur.fetchall()


def sql_execute(sql_query, params=()):
    """Voert een SQL query uit die de database wijzigt (INSERT/UPDATE/DELETE)."""
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_query, params)
            conn.commit()


def sql_transaction(queries):
    """Voert meerdere SQL queries uit in één transactie."""
    with pool.connection() as conn:
        with conn.cursor() as cur:
            for query, params in queries:
                cur.execute(query, params)
        conn.commit()


def users_table(library):
    """Geeft een veilig gequote identifier voor db_users.<library>."""
    return sql.Identifier("db_users", library)


def books_table(library):
    """Geeft een veilig gequote identifier voor books.<library>."""
    return sql.Identifier("books", library)


def loans_table(library):
    """Geeft een veilig gequote identifier voor loans.<library>."""
    return sql.Identifier("loans", library)


def genres_table(library):
    """Geeft een veilig gequote identifier voor genres.<library>."""
    return sql.Identifier("genres", library)


def reservations_table(library):
    """Geeft een veilig gequote identifier voor reservations.<library>."""
    return sql.Identifier("reservations", library)


def first_alpha(s):
    """Geeft de eerste letter van een string terug, of 'X' als die er niet is."""
    for ch in (s or ""):
        if ch.isalpha():
            return ch.upper()
    return "X"


def initials_code(first_name, last_name):
    """Geeft een initiaalcode zoals 'FR' voor 'Finn Rijnhout'."""
    return first_alpha(first_name) + first_alpha(last_name)


def next_code(table_ident, prefix):
    """Geeft het volgende volgnummer voor een code met het gegeven voorvoegsel."""
    rows = sql_command(
        sql.SQL("SELECT COALESCE(MAX(SUBSTRING(code FROM '[0-9]+$')::int), 0) FROM {0} WHERE code ILIKE %s").format(
            table_ident
        ),
        (prefix + "%",),
    )
    return (rows[0][0] if rows and rows[0][0] else 0) + 1


def normalize_code(value):
    """Geeft een genormaliseerde code terug (hoofdletters, alleen alfanumeriek)."""
    code = re.sub(r"[^A-Za-z0-9]", "", (value or "")).upper()
    return code or None


def genre_code_prefix(library, genre_name):
    """Geeft het codevoorvoegsel voor een genre: de eigen code, of afgeleid van de naam."""
    if not genre_name:
        return None
    try:
        rows = sql_command(
            sql.SQL("SELECT code FROM {0} WHERE name = %s").format(genres_table(library)),
            (genre_name,),
        )
    except psycopg.Error:
        rows = []
    if rows and rows[0][0]:
        return rows[0][0]
    return normalize_code(genre_name)


_ensured_tables = set()


def ensure_reservations_table(library):
    """Maakt de reservatietabel aan als die nog niet bestaat."""
    key = ("reservations", library)
    if key in _ensured_tables:
        return
    sql_execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS reservations"))
    sql_execute(
        sql.SQL("""CREATE TABLE IF NOT EXISTS {0} (
                       id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                       book_uuid uuid NOT NULL,
                       user_uuid uuid NOT NULL,
                       status text NOT NULL DEFAULT 'active',
                       expires_at timestamptz,
                       reserved_at timestamptz DEFAULT now()
                   )""").format(reservations_table(library))
    )
    sql_execute(
        sql.SQL("ALTER TABLE {0} ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'active'").format(
            reservations_table(library)
        )
    )
    sql_execute(
        sql.SQL("ALTER TABLE {0} ADD COLUMN IF NOT EXISTS expires_at timestamptz").format(
            reservations_table(library)
        )
    )
    _ensured_tables.add(key)


def ensure_user_strike_column(library):
    """Zorgt dat db_users.<library> een teller voor gemiste reserveringen heeft."""
    key = ("strike", library)
    if key in _ensured_tables:
        return
    sql_execute(
        sql.SQL("ALTER TABLE {0} ADD COLUMN IF NOT EXISTS missed_reservations integer NOT NULL DEFAULT 0").format(
            users_table(library)
        )
    )
    _ensured_tables.add(key)


LOGIN_CODE_LENGTH = 6
LOGIN_CODE_EXPIRY_MINUTES = 10


def ensure_login_code_columns(library):
    """Zorgt dat db_users.<library> de kolommen voor inlogcodes heeft."""
    key = ("login_code", library)
    if key in _ensured_tables:
        return
    for col, typedef in [
        ("login_code", "TEXT"),
        ("login_code_ip", "TEXT"),
        ("login_code_expires_at", "TIMESTAMPTZ"),
        ("first_login_done", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ]:
        sql_execute(
            sql.SQL("ALTER TABLE {0} ADD COLUMN IF NOT EXISTS {1} " + typedef).format(
                users_table(library), sql.Identifier(col)
            )
        )
    _ensured_tables.add(key)


def ensure_library_discord_column():
    """Zorgt dat all_dbs een kolom voor het Discord webhook van de bibliotheek heeft."""
    key = ("discord_webhook", "all_dbs")
    if key in _ensured_tables:
        return
    sql_execute("ALTER TABLE all_dbs ADD COLUMN IF NOT EXISTS discord_webhook TEXT")
    _ensured_tables.add(key)


def ensure_library_session_user_column():
    """Zorgt dat library_sessions een kolom voor de gebruikersnaam heeft."""
    key = ("user_name", "library_sessions")
    if key in _ensured_tables:
        return
    sql_execute("ALTER TABLE library_sessions ADD COLUMN IF NOT EXISTS user_name TEXT")
    _ensured_tables.add(key)


def ensure_login_protection_columns(library):
    """Zorgt dat db_users.<library> kolommen voor brute-force bescherming heeft."""
    key = ("login_protection", library)
    if key in _ensured_tables:
        return
    for col, typedef in [
        ("failed_login_attempts", "INTEGER NOT NULL DEFAULT 0"),
        ("locked_until", "TIMESTAMPTZ"),
    ]:
        sql_execute(
            sql.SQL("ALTER TABLE {0} ADD COLUMN IF NOT EXISTS {1} " + typedef).format(
                users_table(library), sql.Identifier(col)
            )
        )
    _ensured_tables.add(key)


FAILED_LOGIN_MAX = 10
FAILED_LOGIN_LOCK_MINUTES = 5


def update_reserved_books(library):
    """Houdt de reserveringswachtrij in sync met de boekstatussen (set-based, één transactie)."""
    ensure_reservations_table(library)
    queries = [
        (sql.SQL("""UPDATE {0} b SET state = 'available'
                    WHERE b.state = 'reserved'
                    AND NOT EXISTS (SELECT 1 FROM {1} r
                                    WHERE r.book_uuid = b.uuid AND r.status = 'active')""").format(
            books_table(library),
            reservations_table(library),
        ), ()),
        (sql.SQL("""UPDATE {0} b SET state = 'reserved'
                    WHERE b.state = 'available'
                    AND EXISTS (SELECT 1 FROM {1} r
                                WHERE r.book_uuid = b.uuid AND r.status = 'active')""").format(
            books_table(library),
            reservations_table(library),
        ), ()),
        (sql.SQL("""UPDATE {1} r SET expires_at = now() + make_interval(days => %s)
                    WHERE r.expires_at IS NULL
                    AND r.id IN (
                        SELECT s.id FROM (
                            SELECT DISTINCT ON (book_uuid) id, book_uuid
                            FROM {1}
                            WHERE status = 'active'
                            ORDER BY book_uuid, reserved_at
                        ) s
                        JOIN {0} b ON b.uuid = s.book_uuid
                        WHERE b.state = 'reserved'
                    )""").format(
            books_table(library),
            reservations_table(library),
        ), (RESERVATION_HOLD_DAYS,)),
    ]
    sql_transaction(queries)


def expire_reservations(library):
    """Verloopt reserveringen waarvan de uiterste datum verstreken is en telt dit als gemist."""
    ensure_reservations_table(library)
    ensure_user_strike_column(library)
    rows = sql_command(
        sql.SQL("""SELECT id, book_uuid, user_uuid FROM {0}
                   WHERE status = 'active' AND expires_at IS NOT NULL AND expires_at < now()""").format(
            reservations_table(library)
        )
    )
    if rows:
        queries = []
        for rid, _book_uuid, user_uuid in rows:
            queries.append(
                (sql.SQL("UPDATE {0} SET status = 'expired' WHERE id = %s").format(reservations_table(library)), (rid,))
            )
            queries.append(
                (sql.SQL("UPDATE {0} SET missed_reservations = missed_reservations + 1 WHERE uuid = %s").format(
                    users_table(library)
                ), (user_uuid,))
            )
        sql_transaction(queries)
    update_reserved_books(library)


def csv_response(filename, header, rows):
    """Geeft rijen terug als downloadbare CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    resp = Response(buf.getvalue(), mimetype="text/csv")
    resp.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return resp


def discord_error_payload(status_code, ip, target_url, full_request, full_response):
    """Bouwt het Discord webhook payload op uit het discord_error template."""
    embeds = [
        {
            "title": "Details",
            "description": f"**IP**: {ip}\n**STATUS CODE**: {status_code}\n**TARGET URL**: {target_url}",
            "color": 11608379,
            "image": {"url": f"https://http.cat/{status_code}"},
        }
    ]
    if status_code >= 500:
        embeds.append({
            "title": "PREVIEW OF REQUEST",
            "description": str(full_request or "")[:3900],
            "color": 11608379,
        })
        embeds.append({
            "title": "PREVIEW OF RESPONSE",
            "description": str(full_response or "")[:3900],
            "color": 11608379,
        })
    return json.dumps({"content": "# AN ERROR OCCURED ON APERIOLIBRUM.COM", "embeds": embeds, "attachments": []})


def build_full_request():
    """Bouwt een tekstuele weergave van het huidige verzoek."""
    lines = [f"{request.method} {request.url}"]
    lines += [f"{k}: {v}" for k, v in request.headers.items()]
    try:
        body = request.get_data(as_text=True)
    except Exception:
        body = ""
    if body:
        lines.append("")
        lines.append(body)
    return "\n".join(lines)


def build_full_response(response):
    """Bouwt een tekstuele weergave van de gegeven Flask response."""
    lines = [f"HTTP {response.status_code} {response.status}"]
    lines += [f"{k}: {v}" for k, v in response.headers.items()]
    if not response.direct_passthrough:
        try:
            body = response.get_data(as_text=True)
        except Exception:
            body = ""
        if body:
            lines.append("")
            lines.append(body)
    return "\n".join(lines)


def send_discord_error(status_code, ip, target_url, full_request, full_response):
    """Stuurt een foutmelding naar de Discord webhook."""
    if not DISCORD_WEBHOOK_URL:
        return
    try:
        body = discord_error_payload(
            status_code, ip, target_url, full_request, full_response
        ).encode("utf-8")
        req = urllib.request.Request(
            DISCORD_WEBHOOK_URL,
            data=body,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except Exception:
        app.logger.exception("Discord webhook send failed")


LIBRARY_ERROR_DESCRIPTIONS = {
    400: "Bad request",
    401: "Invalid or missing login credentials",
    403: "You do not have permission to access this page",
    405: "This action is not allowed",
}


def discord_library_payload(status_code, target_url):
    """Bouwt een simpel Discord webhook payload voor library-fouten."""
    description = LIBRARY_ERROR_DESCRIPTIONS.get(status_code, f"An error occurred (HTTP {status_code})")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return json.dumps({
        "content": "",
        "embeds": [{
            "title": "AperioLibrum Alert",
            "description": f"**What happened:** {description}\n**Page:** {target_url}\n**Time:** {timestamp}",
            "color": 16711680,
        }],
        "attachments": [],
    })


def send_library_discord_error(status_code, target_url, library):
    """Stuurt een foutmelding naar het Discord webhook van de bibliotheek."""
    try:
        ensure_library_discord_column()
        rows = sql_command("SELECT discord_webhook FROM all_dbs WHERE name_db = %s", (library,))
    except psycopg.Error:
        return
    if not rows or not rows[0][0]:
        return
    webhook_url = rows[0][0].strip()
    if not webhook_url:
        return
    try:
        body = discord_library_payload(status_code, target_url).encode("utf-8")
        req = urllib.request.Request(
            webhook_url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except Exception:
        app.logger.exception("Library Discord webhook send failed")


def full_name_sql():
    """SQL expressie die de volledige naam van een gebruiker opbouwt."""
    return sql.SQL("trim(concat_ws(' ', first_name, middle_name, last_name))")


def logged_in():
    return bool(session.get("library") and session.get("user"))


def is_privileged():
    return session.get("user_role") in ("owner", "co-owner", "admin")


def is_owner_level():
    """Owner of co-owner: mag wachtwoorden en rechten wijzigen."""
    return session.get("user_role") in ("owner", "co-owner")


@app.context_processor
def inject_session_context():
    return {
        "library": session.get("library"),
        "role": session.get("user_role"),
        "user_name": session.get("user_name"),
        "user_uuid": session.get("user"),
    }


@app.route("/")
def home():
    return render_template("main.html")


@csrf.exempt
@app.route("/api/demo/books")
def demo_books():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"status": "success", "books": []})
    try:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = sql_command(
            'SELECT name, genre, state FROM public.demo_books WHERE name ILIKE %s ESCAPE \'\\\' ORDER BY name LIMIT 15',
            ("%" + escaped + "%",),
        )
        books = [{"name": r[0], "genre": r[1], "state": r[2]} for r in rows]
    except psycopg.Error:
        books = []
    return jsonify({"status": "success", "books": books})


@app.route("/ping")
def ping():
    return "pong"


@app.route("/login/")
def login_route():
    return render_template("login/main.html")

@app.route("/books/")
def books_menu():
    if not logged_in():
        return redirect(url_for("home"))
    return render_template("books/main.html", active="books", reserve_allowed=True)


@app.route("/books/<book_uuid>/")
def book_detail(book_uuid):
    if not logged_in():
        return redirect(url_for("home"))

    library = session["library"]
    user_uuid = session.get("user")
    book = None
    reservers = []
    my_active = 0
    missed = 0
    reserve_allowed = False

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, name, state, genre, code FROM {0} WHERE uuid = %s").format(books_table(library)),
            (book_uuid,),
        )
        if rows:
            book = {"uuid": str(rows[0][0]), "name": rows[0][1], "state": rows[0][2], "genre": rows[0][3], "code": rows[0][4]}
    except psycopg.Error:
        pass

    if not book:
        return redirect(url_for("books_menu"))

    try:
        genre_rows = sql_command(
            sql.SQL("SELECT name FROM {0} ORDER BY name").format(genres_table(library))
        )
        genres = [r[0] for r in genre_rows]
    except psycopg.Error:
        genres = []

    try:
        ensure_reservations_table(library)
        ensure_user_strike_column(library)
        expire_reservations(library)
    except psycopg.Error:
        pass

    try:
        rrows = sql_command(
            sql.SQL("""SELECT r.user_uuid, {0}, r.reserved_at, r.expires_at, r.status
                       FROM {1} r
                       JOIN {2} u ON u.uuid = r.user_uuid
                       WHERE r.book_uuid = %s AND r.status = 'active'
                       ORDER BY r.reserved_at""").format(
                full_name_sql(),
                reservations_table(library),
                users_table(library),
            ),
            (book_uuid,),
        )
        reservers = [
            {"uuid": str(r[0]), "name": r[1], "reserved_at": r[2].date() if r[2] else None, "expires_at": r[3].date() if r[3] else None, "position": i + 1}
            for i, r in enumerate(rrows)
        ]
    except psycopg.Error:
        pass

    reserved_by_me = any(r["uuid"] == user_uuid for r in reservers)

    try:
        count_rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND status = 'active'").format(
                reservations_table(library)
            ),
            (user_uuid,),
        )
        my_active = count_rows[0][0] if count_rows and count_rows[0][0] else 0
        strike_rows = sql_command(
            sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
        missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
    except psycopg.Error:
        pass

    reserve_allowed = my_active < RESERVATION_MAX_ACTIVE and missed < RESERVATION_MAX_MISSED

    return render_template(
        "books/detail.html",
        book=book,
        reservers=reservers,
        reserved_by_me=reserved_by_me,
        reserve_allowed=reserve_allowed,
        my_active=my_active,
        missed=missed,
        genres=genres,
        active="books",
    )


@app.route("/genres/")
def genres_menu():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged():
        return redirect(url_for("books_menu"))

    library = session["library"]
    genres = []
    try:
        rows = sql_command(
            sql.SQL("""SELECT g.name, g.code, COUNT(b.uuid)::int
                       FROM {0} g
                       LEFT JOIN {1} b ON b.genre = g.name
                       GROUP BY g.name, g.code
                       ORDER BY g.name""").format(
                genres_table(library),
                books_table(library),
            )
        )
        genres = [{"name": r[0], "code": r[1], "book_count": r[2]} for r in rows]
    except psycopg.Error:
        genres = []

    return render_template("genres/main.html", genres=genres, active="genres")


@app.route("/users/")
def users_menu():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged():
        return redirect(url_for("books_menu"))

    library = session["library"]
    members = []
    try:
        ensure_user_strike_column(library)
        mrows = sql_command(
            sql.SQL("SELECT uuid, {0}, role, use_password, hashed_password, code, missed_reservations, first_name, middle_name, last_name FROM {1} ORDER BY last_name, first_name").format(
                full_name_sql(),
                users_table(library),
            )
        )
        members = [
            {
                "uuid": str(r[0]),
                "name": r[1],
                "role": r[2],
                "use_password": bool(r[3]),
                "has_password": r[4] is not None and r[4].strip() not in ("", "NULL"),
                "code": r[5],
                "missed": r[6] if r[6] else 0,
                "first_name": r[7],
                "middle_name": r[8] or "",
                "last_name": r[9],
            }
            for r in mrows
        ]
    except psycopg.Error:
        members = []

    return render_template("users/main.html", members=members, active="users")


@app.route("/members/<user_uuid>/")
def member_menu(user_uuid):
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged() and session.get("user") != user_uuid:
        return redirect(url_for("books_menu"))

    library = session["library"]
    member = None
    active_loans = []
    returned_loans = []

    try:
        mrows = sql_command(
            sql.SQL("SELECT uuid, {0}, role, code FROM {1} WHERE uuid = %s").format(
                full_name_sql(),
                users_table(library),
            ),
            (user_uuid,),
        )
        if mrows:
            member = {
                "uuid": str(mrows[0][0]),
                "name": mrows[0][1],
                "role": mrows[0][2],
                "code": mrows[0][3],
            }

        if member:
            loan_rows = sql_command(
                sql.SQL("""SELECT b.name, b.code, l.loaned_at, l.due_date, l.returned_at, l.book_uuid
                           FROM {0} l
                           JOIN {1} b ON b.uuid = l.book_uuid
                           WHERE l.user_uuid = %s
                           ORDER BY l.loaned_at DESC""").format(
                    loans_table(library),
                    books_table(library),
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
    except psycopg.Error:
        pass

    if not member:
        return redirect(url_for("users_menu"))

    return render_template(
        "members/main.html",
        member=member,
        active_loans=active_loans,
        returned_loans=returned_loans,
        active="members",
    )


@app.route("/home/")
def dashboard_menu():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged():
        return redirect(url_for("books_menu"))

    library = session["library"]
    stats = {"total_books": 0, "loaned_books": 0, "members": 0, "genres": 0, "overdue": 0}
    recent_loans = []
    genre_counts = []
    loans_per_month = []
    try:
        rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0}").format(books_table(library))
        )
        stats["total_books"] = rows[0][0]
        rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE state = 'loaned'").format(books_table(library))
        )
        stats["loaned_books"] = rows[0][0]
        rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0}").format(users_table(library))
        )
        stats["members"] = rows[0][0]
        rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0}").format(genres_table(library))
        )
        stats["genres"] = rows[0][0]
        rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE returned_at IS NULL AND due_date < CURRENT_DATE").format(
                loans_table(library)
            )
        )
        stats["overdue"] = rows[0][0]

        loan_rows = sql_command(
            sql.SQL("""SELECT b.name, {0}, l.due_date, l.loaned_at
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       WHERE l.returned_at IS NULL
                       ORDER BY l.loaned_at DESC
                       LIMIT 10""").format(
                full_name_sql(),
                loans_table(library),
                books_table(library),
                users_table(library),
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
                books_table(library)
            )
        )
        genre_counts = [{"label": r[0] or "Geen genre", "count": r[1]} for r in genre_rows]

        month_rows = sql_command(
            sql.SQL("""SELECT to_char(date_trunc('month', loaned_at), 'YYYY-MM'), COUNT(*)::int
                       FROM {0}
                       WHERE loaned_at >= date_trunc('month', now()) - interval '11 months'
                       GROUP BY 1 ORDER BY 1""").format(loans_table(library))
        )
        loans_per_month = [{"month": r[0], "count": r[1]} for r in month_rows]
    except psycopg.Error:
        pass

    return render_template(
        "home/main.html",
        stats=stats,
        recent_loans=recent_loans,
        genre_counts=genre_counts,
        loans_per_month=loans_per_month,
        active="dashboard",
    )


@app.route("/loans/")
def loans_menu():
    if not logged_in():
        return redirect(url_for("home"))

    library = session["library"]
    role = session.get("user_role")
    loans = []
    available_books = []
    users = []
    reservations_by_book = {}

    try:
        ensure_reservations_table(library)
        expire_reservations(library)
    except psycopg.Error:
        pass

    try:
        loan_rows = sql_command(
            sql.SQL("""SELECT b.name, {0}, l.loaned_at, l.due_date, l.book_uuid, l.user_uuid
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       WHERE l.returned_at IS NULL
                       ORDER BY l.loaned_at DESC""").format(
                full_name_sql(),
                loans_table(library),
                books_table(library),
                users_table(library),
            )
        )
        loans = [
            {
                "book": r[0],
                "user": r[1],
                "loaned_at": r[2].date() if r[2] else None,
                "due_date": r[3],
                "book_uuid": str(r[4]),
                "user_uuid": str(r[5]),
                "overdue": r[3] is not None and r[3] < date.today(),
            }
            for r in loan_rows
        ]

        if role in ("owner", "co-owner", "admin"):
            book_rows = sql_command(
                sql.SQL("""SELECT b.uuid, b.name,
                                   (SELECT {0} FROM {2} u
                                    JOIN {3} r ON r.user_uuid = u.uuid
                                    WHERE r.book_uuid = b.uuid AND r.status = 'active'
                                    ORDER BY r.reserved_at LIMIT 1)
                           FROM {1} b
                           WHERE b.state IN ('available', 'reserved')
                           ORDER BY b.name""").format(
                    full_name_sql(),
                    books_table(library),
                    users_table(library),
                    reservations_table(library),
                )
            )
            available_books = [
                {"uuid": str(r[0]), "name": r[1] + (f" - gereserveerd voor {r[2]}" if r[2] else "")}
                for r in book_rows
            ]

            user_rows = sql_command(
                sql.SQL("SELECT uuid, {0} FROM {1} ORDER BY last_name, first_name").format(
                    full_name_sql(),
                    users_table(library),
                )
            )
            users = [{"uuid": str(r[0]), "name": r[1]} for r in user_rows]

        rrows = sql_command(
            sql.SQL("""SELECT r.book_uuid, {0}
                       FROM {1} r
                       JOIN {2} u ON u.uuid = r.user_uuid
                       WHERE r.status = 'active'
                       ORDER BY r.reserved_at""").format(
                full_name_sql(),
                reservations_table(library),
                users_table(library),
            )
        )
        for ruuid, rname in rrows:
            reservations_by_book.setdefault(str(ruuid), []).append(rname)
    except psycopg.Error:
        pass

    return render_template(
        "loans/main.html",
        loans=loans,
        available_books=available_books,
        users=users,
        reservations_by_book=reservations_by_book,
        active="loans",
    )


@app.route("/reservations/")
def reservations_menu():
    if not logged_in():
        return redirect(url_for("home"))

    library = session["library"]
    user_uuid = session.get("user")
    reservations = []
    missed = 0
    try:
        ensure_reservations_table(library)
        ensure_user_strike_column(library)
        expire_reservations(library)

        rows = sql_command(
            sql.SQL("""SELECT b.name, b.code, b.state, r.status, r.expires_at, r.reserved_at, r.book_uuid
                       FROM {0} r
                       JOIN {1} b ON b.uuid = r.book_uuid
                       WHERE r.user_uuid = %s
                       ORDER BY r.reserved_at DESC""").format(
                reservations_table(library),
                books_table(library),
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
            sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
        missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
    except psycopg.Error:
        pass

    return render_template(
        "reservations/main.html",
        reservations=reservations,
        missed=missed,
        max_missed=RESERVATION_MAX_MISSED,
        max_active=RESERVATION_MAX_ACTIVE,
        active="reservations",
    )


@app.route("/logout/")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/owner_settings/")
def owner_settings_menu():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_owner_level():
        return redirect(url_for("books_menu"))

    library = session["library"]
    discord_webhook = ""
    try:
        ensure_library_discord_column()
        rows = sql_command("SELECT discord_webhook FROM all_dbs WHERE name_db = %s", (library,))
        if rows and rows[0][0]:
            discord_webhook = rows[0][0]
    except psycopg.Error:
        pass

    return render_template("settings/main.html", discord_webhook=discord_webhook, active="settings")


@app.route("/api/settings/discord-webhook", methods=["POST"])
def save_discord_webhook():
    library = session.get("library")
    if not library or not is_owner_level():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    webhook_url = (data.get("webhook_url") or "").strip()

    if webhook_url and not re.match(r"https://discord(?:\.app)?\.com/api/webhooks/\d+/.+", webhook_url):
        return jsonify({"status": "fail", "message": "This does not look like a valid Discord webhook URL"}), 400

    try:
        ensure_library_discord_column()
        sql_execute(
            "UPDATE all_dbs SET discord_webhook = %s WHERE name_db = %s",
            (webhook_url or None, library),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Settings saved"}), 200


@app.route("/history/")
def history_menu():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged():
        return redirect(url_for("books_menu"))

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
                loans_table(library),
                books_table(library),
                users_table(library),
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
    except psycopg.Error:
        pass

    return render_template("history/main.html", history=history, active="history")


@app.route("/export/books.csv")
def export_books():
    if not logged_in():
        return redirect(url_for("home"))

    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("SELECT code, name, genre, state FROM {0} ORDER BY name").format(
                books_table(library)
            )
        )
    except psycopg.Error:
        rows = []
    return csv_response("boeken.csv", ["Code", "Titel", "Genre", "Status"], rows)


@app.route("/export/members.csv")
def export_members():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged():
        return redirect(url_for("books_menu"))

    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("SELECT code, {0}, role FROM {1} ORDER BY last_name, first_name").format(
                full_name_sql(),
                users_table(library),
            )
        )
    except psycopg.Error:
        rows = []
    return csv_response("leden.csv", ["Code", "Naam", "Rol"], rows)


@app.route("/export/loans.csv")
def export_loans():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged():
        return redirect(url_for("books_menu"))

    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("""SELECT b.name, b.code, {0}, l.loaned_at, l.due_date, l.returned_at
                       FROM {1} l
                       JOIN {2} b ON b.uuid = l.book_uuid
                       JOIN {3} u ON u.uuid = l.user_uuid
                       ORDER BY l.loaned_at DESC""").format(
                full_name_sql(),
                loans_table(library),
                books_table(library),
                users_table(library),
            )
        )
    except psycopg.Error:
        rows = []
    return csv_response(
        "uitleningen.csv",
        ["Boek", "Code", "Lener", "Uitgeleend op", "Inleverdatum", "Teruggebracht op"],
        rows,
    )


@csrf.exempt
@limiter.limit("10 per minute")
@app.route("/api/form-handlers/login/1", methods=["POST"])
def login_form_handler_1():
    name_db = request.form.get("name_db")

    if not name_db:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command("SELECT 1 FROM all_dbs WHERE name_db = %s", (name_db,))
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Bibliotheek niet gevonden"}), 401

    token = str(uuid4())
    try:
        ensure_library_session_user_column()
        sql_execute(
            "INSERT INTO library_sessions (token, name_db) VALUES (%s, %s)",
            (token, name_db),
        )
        sql_execute(
            "DELETE FROM library_sessions WHERE created_at < now() - make_interval(days => %s)",
            (LIBRARY_SESSION_MAX_AGE_DAYS,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    session["library"] = name_db
    return jsonify({"status": "success", "library": name_db, "token": token}), 200


@csrf.exempt
@app.route("/api/form-handlers/login/session", methods=["POST"])
def login_session():
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()

    if not token:
        return jsonify({"status": "fail", "message": "Geen sessie opgegeven"}), 400

    try:
        ensure_library_session_user_column()
        sql_execute(
            "DELETE FROM library_sessions WHERE created_at < now() - make_interval(days => %s)",
            (LIBRARY_SESSION_MAX_AGE_DAYS,),
        )
        rows = sql_command("SELECT name_db, user_name FROM library_sessions WHERE token = %s", (token,))
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Sessie verlopen of ongeldig"}), 401

    session["library"] = rows[0][0]
    result = {"status": "success", "library": rows[0][0]}
    if rows[0][1]:
        result["user_name"] = rows[0][1]
    return jsonify(result), 200


@csrf.exempt
@app.route("/api/form-handlers/login/find-user", methods=["POST"])
def login_find_user():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    name = (data.get("name") or "").strip()
    token = (data.get("token") or "").strip()

    if not library or not name:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        full_name_col = full_name_sql()
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1} WHERE {0} = %s LIMIT 1").format(
                full_name_col, users_table(library),
            ),
            (name,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if rows:
        matched_name = rows[0][0]
        if token:
            _save_session_user(library, matched_name, token)
        return jsonify({"status": "exact", "name": matched_name}), 200

    try:
        escaped = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1} WHERE {0} ILIKE %s ESCAPE '\\' LIMIT 5").format(
                full_name_col, users_table(library),
            ),
            ("%" + escaped + "%",),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if rows:
        suggestions = [r[0] for r in rows]
        return jsonify({"status": "similar", "suggestions": suggestions}), 200

    return jsonify({"status": "not_found"}), 404


def _save_session_user(library, user_name, token):
    """Slaat de gebruikersnaam op in de library_sessions tabel."""
    try:
        ensure_library_session_user_column()
        sql_execute(
            "UPDATE library_sessions SET user_name = %s WHERE name_db = %s AND token = %s",
            (user_name, library, token),
        )
    except psycopg.Error:
        pass


@csrf.exempt
@app.route("/api/form-handlers/login/users", methods=["GET"])
def login_users():
    library = request.args.get("library", "").strip()
    query = request.args.get("q", "").strip()

    if not library:
        return jsonify({"status": "fail", "message": "Geen bibliotheek opgegeven"}), 400

    try:
        # Escape wildcards zodat de zoekopdracht alleen op tekst zoekt
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1} WHERE {0} ILIKE %s ESCAPE '\\' ORDER BY last_name, first_name LIMIT 20").format(
                full_name_sql(),
                users_table(library),
            ),
            ("%" + escaped + "%",),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Bibliotheek niet gevonden"}), 404

    return jsonify({"status": "success", "users": [row[0] for row in rows]}), 200


@csrf.exempt
@limiter.limit("10 per minute")
@app.route("/api/form-handlers/login/2", methods=["POST"])
def login_form_handler_2():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    name = (data.get("name") or "").strip()
    password = data.get("password") or ""

    if not library or not name:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        ensure_login_protection_columns(library)
        rows = sql_command(
            sql.SQL("SELECT uuid, {0}, role, use_password, hashed_password, failed_login_attempts, locked_until FROM {1} WHERE {0} = %s LIMIT 1").format(
                full_name_sql(),
                users_table(library),
            ),
            (name,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401

    if not rows:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401

    user_uuid, full_name, role, use_password, hashed_password, failed_attempts, locked_until = rows[0]

    now = datetime.now(timezone.utc)
    if locked_until:
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if now < locked_until:
            remaining = int((locked_until - now).total_seconds() / 60) + 1
            return jsonify({"status": "fail", "message": f"Account geblokkeerd. Probeer over {remaining} minuut(en) opnieuw."}), 429

    has_password = hashed_password is not None and hashed_password.strip() not in ("", "NULL")

    if has_password:
        if not password:
            return jsonify({"status": "need_password", "user": full_name, "role": role}), 200
        if isinstance(hashed_password, str):
            hashed_password = hashed_password.encode("utf-8")
        try:
            valid = bcrypt.checkpw(password.encode("utf-8"), hashed_password)
        except (ValueError, TypeError):
            valid = False
        if not valid:
            new_attempts = (failed_attempts or 0) + 1
            new_locked = None
            if new_attempts >= FAILED_LOGIN_MAX:
                new_locked = now + timedelta(minutes=FAILED_LOGIN_LOCK_MINUTES)
                new_attempts = 0
            try:
                sql_execute(
                    sql.SQL("UPDATE {0} SET failed_login_attempts = %s, locked_until = %s WHERE uuid = %s").format(
                        users_table(library)
                    ),
                    (new_attempts, new_locked, user_uuid),
                )
            except psycopg.Error:
                pass
            if new_locked:
                return jsonify({"status": "fail", "message": f"Te veel mislukte pogingen. Account geblokkeerd voor {FAILED_LOGIN_LOCK_MINUTES} minuten."}), 429
            return jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je wachtwoord."}), 401

        try:
            sql_execute(
                sql.SQL("UPDATE {0} SET failed_login_attempts = 0, locked_until = NULL WHERE uuid = %s").format(
                    users_table(library)
                ),
                (user_uuid,),
            )
        except psycopg.Error:
            pass

        session["library"] = library
        session["user"] = str(user_uuid)
        session["user_name"] = full_name
        session["user_role"] = role
        return jsonify({"status": "success", "user": full_name, "role": role}), 200

    return jsonify({"status": "need_code", "user": full_name, "user_uuid": str(user_uuid), "role": role}), 200


@csrf.exempt
@limiter.limit("3 per 10 minutes")
@app.route("/api/login/first-code", methods=["POST"])
def login_first_code():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")

    try:
        ensure_login_code_columns(library)
        rows = sql_command(
            sql.SQL("SELECT first_login_done FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

    if rows[0][0]:
        return jsonify({"status": "fail", "message": "Dit is niet de eerste keer"}), 403

    code = str(random.randint(10 ** (LOGIN_CODE_LENGTH - 1), 10**LOGIN_CODE_LENGTH - 1))
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=LOGIN_CODE_EXPIRY_MINUTES)

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET login_code = %s, login_code_ip = %s, login_code_expires_at = %s WHERE uuid = %s").format(
                users_table(library)
            ),
            (code, ip, expires_at, user_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "code": code}), 200


@csrf.exempt
@limiter.limit("5 per minute")
@app.route("/api/login/check-code", methods=["POST"])
def login_check_code():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    code = (data.get("code") or "").strip()

    if not library or not user_uuid or not code:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")

    try:
        ensure_login_code_columns(library)
        rows = sql_command(
            sql.SQL("SELECT login_code, login_code_ip, login_code_expires_at, role FROM {0} WHERE uuid = %s").format(
                users_table(library)
            ),
            (user_uuid,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

    stored_code, stored_ip, expires_at, role = rows[0]

    if not stored_code or not stored_ip or not expires_at:
        return jsonify({"status": "fail", "message": "Geen code aangevraagd"}), 400

    now = datetime.now(timezone.utc)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now > expires_at:
        return jsonify({"status": "fail", "message": "Code verlopen"}), 401

    if stored_ip != ip:
        return jsonify({"status": "fail", "message": "Ongeldig"}), 401

    if not hmac.compare_digest(str(stored_code), str(code)):
        return jsonify({"status": "fail", "message": "Ongeldige code"}), 401

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET login_code = NULL, login_code_ip = NULL, login_code_expires_at = NULL WHERE uuid = %s").format(
                users_table(library)
            ),
            (user_uuid,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    try:
        name_rows = sql_command(
            sql.SQL("SELECT {0} FROM {1} WHERE uuid = %s").format(full_name_sql(), users_table(library)),
            (user_uuid,),
        )
        full_name = name_rows[0][0] if name_rows else ""
    except psycopg.Error:
        full_name = ""

    session["library"] = library
    session["user"] = user_uuid
    session["user_name"] = full_name
    session["user_role"] = role
    return jsonify({"status": "success", "role": role}), 200


@csrf.exempt
@app.route("/api/login/set-password", methods=["POST"])
def login_set_password():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    password = data.get("password") or ""
    if len(password) < 8:
        return jsonify({"status": "fail", "message": "Wachtwoord moet minimaal 8 tekens bevatten"}), 400

    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    try:
        ensure_login_code_columns(library)
        sql_execute(
            sql.SQL("UPDATE {0} SET hashed_password = %s, use_password = TRUE, first_login_done = TRUE WHERE uuid = %s").format(
                users_table(library)
            ),
            (hashed, user_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Wachtwoord ingesteld"}), 200


@app.route("/api/members", methods=["POST"])
def create_member():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    first_name = (data.get("first_name") or "").strip()
    middle_name = (data.get("middle_name") or "").strip() or None
    last_name = (data.get("last_name") or "").strip()
    new_role = (data.get("role") or "user").strip()

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400
    if new_role not in ("user", "admin", "co-owner", "owner"):
        return jsonify({"status": "fail", "message": "Ongeldige rol"}), 400
    if new_role != "user" and not is_owner_level():
        return jsonify({"status": "fail", "message": "Alleen de eigenaar of co-eigenaar kan deze rol toekennen"}), 403

    prefix = initials_code(first_name, last_name)
    code = f"{prefix}{next_code(users_table(library), prefix)}"

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code) VALUES (%s, %s, %s, %s, FALSE, 'NULL', %s)").format(
                users_table(library)
            ),
            (first_name, middle_name, last_name, new_role, code),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Lid toegevoegd"}), 200


@app.route("/api/members/<user_uuid>/password/change", methods=["POST"])
def change_member_password(user_uuid):
    library = session.get("library")
    current_user = session.get("user")
    if not library or not current_user:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if current_user != user_uuid:
        return jsonify({"status": "fail", "message": "Je kunt alleen je eigen wachtwoord wijzigen"}), 403

    data = request.get_json(silent=True) or {}
    old_password = data.get("old_password") or ""
    new_password = data.get("new_password") or ""

    if not old_password or not new_password:
        return jsonify({"status": "fail", "message": "Beide wachtwoorden zijn verplicht"}), 400
    if len(new_password) < 8:
        return jsonify({"status": "fail", "message": "Wachtwoord moet minimaal 8 tekens bevatten"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT hashed_password FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

    hashed = rows[0][0]
    if not hashed or hashed.strip() in ("", "NULL"):
        return jsonify({"status": "fail", "message": "Je hebt nog geen wachtwoord ingesteld"}), 400

    if isinstance(hashed, str):
        hashed = hashed.encode("utf-8")
    try:
        valid = bcrypt.checkpw(old_password.encode("utf-8"), hashed)
    except (ValueError, TypeError):
        valid = False
    if not valid:
        return jsonify({"status": "fail", "message": "Huidig wachtwoord is onjuist"}), 401

    new_hashed = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET hashed_password = %s WHERE uuid = %s").format(users_table(library)),
            (new_hashed, user_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Wachtwoord gewijzigd"}), 200


@app.route("/api/members/<user_uuid>/info", methods=["POST"])
def update_member_info(user_uuid):
    """Wijzigt naam en/of code van een lid. Toegestaan voor owner, co-owner en admin."""
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    first_name = (data.get("first_name") or "").strip()
    middle_name = (data.get("middle_name") or "").strip() or None
    last_name = (data.get("last_name") or "").strip()
    code = normalize_code(data.get("code"))

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT code FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        if not code:
            code = rows[0][0]
        sql_execute(
            sql.SQL("UPDATE {0} SET first_name = %s, middle_name = %s, last_name = %s, code = %s WHERE uuid = %s").format(
                users_table(library)
            ),
            (first_name, middle_name, last_name, code, user_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Naam en code bijgewerkt"}), 200


@app.route("/api/members/<user_uuid>/role", methods=["POST"])
def update_member_role(user_uuid):
    """Wijzigt de rol van een lid. Alleen voor owner of co-owner."""
    library = session.get("library")
    if not library or not is_owner_level():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    new_role = (data.get("role") or "").strip()
    if new_role not in ("user", "admin", "co-owner", "owner"):
        return jsonify({"status": "fail", "message": "Ongeldige rol"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT role FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        current_role = rows[0][0]

        if str(session.get("user")) == user_uuid and new_role != current_role:
            return jsonify({"status": "fail", "message": "Je kunt je eigen rol niet wijzigen"}), 400
        if current_role == "owner" and session.get("user_role") == "co-owner":
            return jsonify({"status": "fail", "message": "Alleen de eigenaar kan de rol van een eigenaar wijzigen"}), 403

        sql_execute(
            sql.SQL("UPDATE {0} SET role = %s WHERE uuid = %s").format(users_table(library)),
            (new_role, user_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Rol bijgewerkt"}), 200


@app.route("/api/members/<user_uuid>/reservations/reset", methods=["POST"])
def reset_member_reservations(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role != "owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        ensure_user_strike_column(library)
        sql_execute(
            sql.SQL("UPDATE {0} SET missed_reservations = 0 WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Gemiste reserveringen gereset"}), 200


@app.route("/api/members/<user_uuid>", methods=["DELETE"])
def delete_member(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role != "owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if str(session.get("user")) == user_uuid:
        return jsonify({"status": "fail", "message": "Je kunt jezelf niet verwijderen"}), 400

    try:
        active = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND returned_at IS NULL").format(
                loans_table(library)
            ),
            (user_uuid,),
        )
        if active and active[0][0] > 0:
            return jsonify({"status": "fail", "message": "Deze gebruiker heeft nog openstaande uitleningen"}), 400

        queries = [
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(loans_table(library)), (user_uuid,)),
            (sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(users_table(library)), (user_uuid,)),
        ]
        try:
            ensure_reservations_table(library)
            queries.insert(1, (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(reservations_table(library)), (user_uuid,)))
        except psycopg.Error:
            pass
        sql_transaction(queries)
        update_reserved_books(library)
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Lid verwijderd"}), 200


@app.route("/api/books/<book_uuid>/reserve", methods=["POST"])
def reserve_book(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        ensure_reservations_table(library)
        ensure_user_strike_column(library)
        expire_reservations(library)

        strike_rows = sql_command(
            sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
        missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
        if missed >= RESERVATION_MAX_MISSED:
            return jsonify({"status": "fail", "message": "Je kunt niet meer reserveren door 5 gemiste reserveringen. Vraag de beheerder om dit te resetten."}), 403

        count_rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND status = 'active'").format(
                reservations_table(library)
            ),
            (user_uuid,),
        )
        active_count = count_rows[0][0] if count_rows and count_rows[0][0] else 0
        if active_count >= RESERVATION_MAX_ACTIVE:
            return jsonify({"status": "fail", "message": f"Maximaal {RESERVATION_MAX_ACTIVE} actieve reserveringen"}), 400

        rows = sql_command(
            sql.SQL("SELECT state FROM {0} WHERE uuid = %s").format(books_table(library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        state = rows[0][0]

        existing = sql_command(
            sql.SQL("""SELECT id FROM {0}
                       WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format(
                reservations_table(library)
            ),
            (book_uuid, user_uuid),
        )
        if existing:
            return jsonify({"status": "fail", "message": "Je hebt dit boek al gereserveerd"}), 400

        if state == "available":
            queries = [
                (sql.SQL("UPDATE {0} SET state = 'reserved' WHERE uuid = %s").format(books_table(library)), (book_uuid,)),
                (sql.SQL("""INSERT INTO {0} (book_uuid, user_uuid, status, expires_at)
                            VALUES (%s, %s, 'active', now() + make_interval(days => %s))""").format(reservations_table(library)), (book_uuid, user_uuid, RESERVATION_HOLD_DAYS)),
            ]
        else:
            queries = [
                (sql.SQL("""INSERT INTO {0} (book_uuid, user_uuid, status, expires_at)
                            VALUES (%s, %s, 'active', NULL)""").format(reservations_table(library)), (book_uuid, user_uuid)),
            ]
        sql_transaction(queries)
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek gereserveerd"}), 200


@app.route("/api/books/<book_uuid>/reserve", methods=["DELETE"])
def cancel_reservation(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        ensure_reservations_table(library)
        sql_execute(
            sql.SQL("""UPDATE {0} SET status = 'cancelled'
                       WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format(
                reservations_table(library)
            ),
            (book_uuid, user_uuid),
        )
        update_reserved_books(library)
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Reservering geannuleerd"}), 200


@app.route("/api/loans", methods=["POST"])
def create_loan():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    book_uuid = (data.get("book_uuid") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    due_date = (data.get("due_date") or "").strip() or None

    if not book_uuid or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        ensure_reservations_table(library)
        expire_reservations(library)

        rows = sql_command(
            sql.SQL("SELECT state FROM {0} WHERE uuid = %s").format(books_table(library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        state = rows[0][0]
        if state == "loaned":
            return jsonify({"status": "fail", "message": "Dit boek is al uitgeleend"}), 400

        queries = [
            (sql.SQL("INSERT INTO {0} (book_uuid, user_uuid, due_date) VALUES (%s, %s, %s)").format(loans_table(library)), (book_uuid, user_uuid, due_date)),
            (sql.SQL("UPDATE {0} SET state = 'loaned' WHERE uuid = %s").format(books_table(library)), (book_uuid,)),
        ]

        if state == "reserved":
            reserver = sql_command(
                sql.SQL("""SELECT user_uuid FROM {0}
                           WHERE book_uuid = %s AND status = 'active'
                           ORDER BY reserved_at LIMIT 1""").format(reservations_table(library)),
                (book_uuid,),
            )
            if not reserver:
                return jsonify({"status": "fail", "message": "Serverfout"}), 500
            if str(reserver[0][0]) != str(user_uuid):
                return jsonify({"status": "fail", "message": "Dit boek is gereserveerd voor iemand anders"}), 403
            queries.append(
                (sql.SQL("""UPDATE {0} SET status = 'fulfilled'
                           WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format(
                    reservations_table(library)
                ), (book_uuid, user_uuid))
            )
        else:
            queries.append(
                (sql.SQL("""DELETE FROM {0} WHERE book_uuid = %s AND user_uuid = %s""").format(
                    reservations_table(library)
                ), (book_uuid, user_uuid))
            )
        sql_transaction(queries)
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek uitgeleend"}), 200


@app.route("/api/loans/<book_uuid>/return", methods=["POST"])
def return_loan(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_transaction(
            [
                (sql.SQL("UPDATE {0} SET returned_at = now() WHERE book_uuid = %s AND returned_at IS NULL").format(loans_table(library)), (book_uuid,)),
                (sql.SQL("UPDATE {0} SET state = 'available' WHERE uuid = %s").format(books_table(library)), (book_uuid,)),
            ]
        )
        update_reserved_books(library)
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek teruggebracht"}), 200


@app.route("/api/loans/<book_uuid>/extend", methods=["POST"])
def extend_loan(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    due_date = (data.get("due_date") or "").strip()
    if not due_date:
        return jsonify({"status": "fail", "message": "Nieuwe inleverdatum is verplicht"}), 400

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET due_date = %s WHERE book_uuid = %s AND returned_at IS NULL").format(loans_table(library)),
            (due_date, book_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Inleverdatum verlengd"}), 200


@app.route("/api/genres", methods=["POST"])
def create_genre():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    code = normalize_code(data.get("code"))
    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (name, number_of_books, code) VALUES (%s, 0, %s)").format(genres_table(library)),
            (name, code),
        )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Dit genre bestaat al"}), 409
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre toegevoegd"}), 200


@app.route("/api/genres/rename", methods=["POST"])
def rename_genre():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    old_name = (data.get("old_name") or "").strip()
    new_name = (data.get("new_name") or "").strip()
    new_code = normalize_code(data.get("code"))
    if not old_name or not new_name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        queries = [
            (sql.SQL("UPDATE {0} SET name = %s, code = %s WHERE name = %s").format(genres_table(library)), (new_name, new_code, old_name)),
            (sql.SQL("UPDATE {0} SET genre = %s WHERE genre = %s").format(books_table(library)), (new_name, old_name)),
        ]
        if new_code:
            queries.append(
                (sql.SQL("UPDATE {0} SET code = {1} || SUBSTRING(code FROM '[0-9]+$') WHERE genre = %s AND code ~ '[0-9]+$'").format(
                    books_table(library),
                    sql.Literal(new_code),
                ), (new_name,))
            )
        sql_transaction(queries)
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Dit genre bestaat al"}), 409
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre hernoemd"}), 200


@app.route("/api/genres/delete", methods=["POST"])
def delete_genre():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        sql_transaction(
            [
                (sql.SQL("DELETE FROM {0} WHERE name = %s").format(genres_table(library)), (name,)),
                (sql.SQL("UPDATE {0} SET genre = NULL WHERE genre = %s").format(books_table(library)), (name,)),
            ]
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre verwijderd"}), 200


@app.route("/api/books/all")
def api_books_all():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, name, state, genre, code FROM {} ORDER BY name").format(books_table(library))
        )
        books = [{"uuid": str(r[0]), "name": r[1], "state": r[2], "genre": r[3], "code": r[4]} for r in rows]
    except psycopg.Error:
        books = []

    try:
        genre_rows = sql_command(
            sql.SQL("SELECT name FROM {0} ORDER BY name").format(genres_table(library))
        )
        genres = [r[0] for r in genre_rows]
    except psycopg.Error:
        genres = []

    reservations = {}
    my_active = 0
    missed = 0
    try:
        ensure_reservations_table(library)
        ensure_user_strike_column(library)
        expire_reservations(library)
    except psycopg.Error:
        pass

    if books:
        try:
            rrows = sql_command(
                sql.SQL("""SELECT r.book_uuid, r.user_uuid, {0}
                           FROM {1} r
                           JOIN {2} u ON u.uuid = r.user_uuid
                           WHERE r.status = 'active'
                           ORDER BY r.reserved_at""").format(
                    full_name_sql(),
                    reservations_table(library),
                    users_table(library),
                )
            )
            for ruuid, ru, rname in rrows:
                reservations.setdefault(str(ruuid), []).append({"uuid": str(ru), "name": rname})
        except psycopg.Error:
            pass

        try:
            count_rows = sql_command(
                sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND status = 'active'").format(
                    reservations_table(library)
                ),
                (user_uuid,),
            )
            my_active = count_rows[0][0] if count_rows and count_rows[0][0] else 0
            strike_rows = sql_command(
                sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(users_table(library)),
                (user_uuid,),
            )
            missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
        except psycopg.Error:
            pass

    for book in books:
        book["reservers"] = reservations.get(book["uuid"], [])
        book["reserved_by_me"] = any(r["uuid"] == user_uuid for r in book["reservers"])

    reserve_allowed = my_active < RESERVATION_MAX_ACTIVE and missed < RESERVATION_MAX_MISSED

    return jsonify({
        "books": books,
        "genres": genres,
        "reserve_allowed": reserve_allowed,
        "my_active": my_active,
        "missed": missed,
    })


@app.route("/api/books", methods=["POST"])
def create_book():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    genre = (data.get("genre") or "").strip() or None
    if not name:
        return jsonify({"status": "fail", "message": "Titel is verplicht"}), 400

    code = None
    if genre:
        prefix = genre_code_prefix(library, genre)
        if prefix:
            code = f"{prefix}{next_code(books_table(library), prefix)}"

    try:
        sql_transaction(
            [
                (sql.SQL("INSERT INTO {0} (name, genre, state, code) VALUES (%s, %s, 'available', %s)").format(books_table(library)), (name, genre, code)),
                (sql.SQL("UPDATE {0} SET number_of_books = number_of_books + 1 WHERE name = %s").format(genres_table(library)), (genre,)),
            ]
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek toegevoegd"}), 200


@app.route("/api/books/<book_uuid>", methods=["POST"])
def edit_book(book_uuid):
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    new_name = (data.get("name") or "").strip()
    new_genre = (data.get("genre") or "").strip() or None
    code_override = (data.get("code") or "").strip() or None
    if not new_name:
        return jsonify({"status": "fail", "message": "Titel is verplicht"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT genre FROM {0} WHERE uuid = %s").format(books_table(library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        old_genre = rows[0][0]

        queries = []
        if old_genre != new_genre:
            if old_genre:
                queries.append((sql.SQL("UPDATE {0} SET number_of_books = number_of_books - 1 WHERE name = %s").format(genres_table(library)), (old_genre,)))
            if new_genre:
                queries.append((sql.SQL("UPDATE {0} SET number_of_books = number_of_books + 1 WHERE name = %s").format(genres_table(library)), (new_genre,)))

            code = code_override
            if not code and new_genre:
                prefix = genre_code_prefix(library, new_genre)
                if prefix:
                    code = f"{prefix}{next_code(books_table(library), prefix)}"

            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s, genre = %s, code = %s WHERE uuid = %s").format(books_table(library)), (new_name, new_genre, code, book_uuid))
            )
        elif code_override is not None:
            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s, code = %s WHERE uuid = %s").format(books_table(library)), (new_name, code_override, book_uuid))
            )
        else:
            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s WHERE uuid = %s").format(books_table(library)), (new_name, book_uuid))
            )

        sql_transaction(queries)
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek bewerkt"}), 200


@app.route("/api/books/<book_uuid>", methods=["DELETE"])
def delete_book(book_uuid):
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        rows = sql_command(
            sql.SQL("SELECT genre FROM {0} WHERE uuid = %s").format(books_table(library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        genre = rows[0][0]

        queries = [
            (sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(books_table(library)), (book_uuid,)),
        ]
        if genre:
            queries.append(
                (sql.SQL("UPDATE {0} SET number_of_books = number_of_books - 1 WHERE name = %s").format(genres_table(library)), (genre,))
            )
        sql_transaction(queries)
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek verwijderd"}), 200


@app.errorhandler(Exception)
def handle_unhandled_exception(e):
    if isinstance(e, HTTPException):
        return e
    app.logger.exception("Unhandled exception")
    resp = jsonify({"status": "error", "message": "Serverfout"})
    resp.status_code = 500
    return resp


@app.after_request
def notify_discord_on_error(response):
    if response.status_code >= 400:
        try:
            ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
            library = session.get("library")
            if not library and request.is_json:
                library = (request.get_json(silent=True) or {}).get("library")

            if library and response.status_code in (401, 403, 404):
                send_library_discord_error(
                    response.status_code,
                    request.url,
                    library,
                )
            else:
                send_discord_error(
                    response.status_code,
                    ip,
                    request.url,
                    build_full_request(),
                    build_full_response(response),
                )
        except Exception:
            app.logger.exception("Failed to notify discord on error")
    return response


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0")