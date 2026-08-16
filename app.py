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
import json
import urllib.request
from datetime import date
from werkzeug.exceptions import HTTPException

app = Flask(__name__)
dotenv.load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
app.secret_key = os.getenv("SECRET_KEY", "dev-insecure-key")
LOGIN_SIGNUP_MARKERS = ("/login", "/signup", "/sign-up", "/sign_up", "/register")
LIBRARY_SESSION_MAX_AGE_DAYS = 30
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "").strip()


def sql_command(sql_query, params=()):
    """Voert een SQL query veilig uit met parameters."""
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_query, params)
            return cur.fetchall()


def sql_execute(sql_query, params=()):
    """Voert een SQL query uit die de database wijzigt (INSERT/UPDATE/DELETE)."""
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_query, params)
            conn.commit()


def sql_transaction(queries):
    """Voert meerdere SQL queries uit in één transactie."""
    with psycopg.connect(DATABASE_URL) as conn:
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


def ensure_reservations_table(library):
    """Maakt de reservatietabel aan als die nog niet bestaat."""
    sql_execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS reservations"))
    sql_execute(
        sql.SQL("""CREATE TABLE IF NOT EXISTS {0} (
                       id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                       book_uuid uuid NOT NULL,
                       user_uuid uuid NOT NULL,
                       reserved_at timestamptz DEFAULT now()
                   )""").format(reservations_table(library))
    )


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
    with open(os.path.join(app.root_path, "templates", "discord_error"), encoding="utf-8") as f:
        payload = f.read()
    replacements = {
        "{TARGET IP}": str(ip or ""),
        "{IP}": str(ip or ""),
        "{STATUS_CODE}": str(status_code),
        "{TARGET_URL}": str(target_url or ""),
        "{FULL_REQUEST}": str(full_request or "")[:3900],
        "{FULL_RESPONSE}": str(full_response or "")[:3900],
    }
    for key, value in replacements.items():
        payload = payload.replace(key, json.dumps(str(value))[1:-1])
    return payload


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


def full_name_sql():
    """SQL expressie die de volledige naam van een gebruiker opbouwt."""
    return sql.SQL("trim(concat_ws(' ', first_name, middle_name, last_name))")


def logged_in():
    return bool(session.get("library") and session.get("user"))


def is_privileged():
    return session.get("user_role") in ("owner", "admin")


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

    library = session["library"]
    q = (request.args.get("q") or "").strip()
    genre_filter = (request.args.get("genre") or "").strip() or None
    state_filter = (request.args.get("state") or "").strip() or None

    conditions = []
    params = []
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = "%" + escaped + "%"
        conditions.append(sql.SQL("(name ILIKE %s ESCAPE '\\' OR code ILIKE %s ESCAPE '\\')"))
        params += [like, like]
    if genre_filter:
        conditions.append(sql.SQL("genre = %s"))
        params.append(genre_filter)
    if state_filter:
        conditions.append(sql.SQL("state = %s"))
        params.append(state_filter)

    query = sql.SQL("SELECT uuid, name, state, genre, code FROM {}").format(books_table(library))
    if conditions:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions)
    query += sql.SQL(" ORDER BY name")

    try:
        rows = sql_command(query, tuple(params))
    except psycopg.Error:
        rows = []

    books = [{"uuid": str(r[0]), "name": r[1], "state": r[2], "genre": r[3], "code": r[4]} for r in rows]


    try:
        genre_rows = sql_command(
            sql.SQL("SELECT name FROM {0} ORDER BY name").format(genres_table(library))
        )
        genres = [r[0] for r in genre_rows]
    except psycopg.Error:
        genres = []

    my_uuid = str(session.get("user")) if session.get("user") else None
    reservations = {}
    if books:
        try:
            rrows = sql_command(
                sql.SQL("""SELECT r.book_uuid, r.user_uuid, {0}
                           FROM {1} r
                           JOIN {2} u ON u.uuid = r.user_uuid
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

    for book in books:
        book["reservers"] = reservations.get(book["uuid"], [])
        book["reserved_by_me"] = any(r["uuid"] == my_uuid for r in book["reservers"])

    return render_template(
        "books/main.html",
        books=books,
        genres=genres,
        active="books",
        q=q,
        selected_genre=genre_filter,
        selected_state=state_filter,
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
        mrows = sql_command(
            sql.SQL("SELECT uuid, {0}, role, use_password, hashed_password, code FROM {1} ORDER BY last_name, first_name").format(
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

        if role in ("owner", "admin"):
            book_rows = sql_command(
                sql.SQL("SELECT uuid, name FROM {} WHERE state = 'available' ORDER BY name").format(
                    books_table(library)
                )
            )
            available_books = [{"uuid": str(r[0]), "name": r[1]} for r in book_rows]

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


@app.route("/logout/")
def logout():
    session.clear()
    return redirect(url_for("home"))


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
            sql.SQL("""SELECT b.name, b.code, {0}, l.loaned_at, l.due_date, l.returned_at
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


@app.route("/api/form-handlers/login/1", methods=["POST"])
def login_form_handler_1():
    name_db = request.form.get("name_db")
    password_db = request.form.get("password_db")

    if not name_db or not password_db:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        # 1. Gebruik een parameterized query (%s) en correcte SQL syntax (=)
        rows = sql_command("SELECT password_db_hashed FROM all_dbs WHERE name_db = %s", (name_db,))
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    # 2. Controleer of de database/gebruiker überhaupt bestaat
    if not rows:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je gegevens."}), 401

    # fetchall() geeft [('hash',)] terug -> pak het eerste element van de eerste rij
    hashed_from_db = rows[0][0]

    # Zorg dat de waarden als bytes worden meegegeven aan bcrypt
    if isinstance(hashed_from_db, str):
        hashed_from_db = hashed_from_db.encode('utf-8')

    # 3. Wachtwoord controleren
    try:
        result = bcrypt.checkpw(password_db.encode('utf-8'), hashed_from_db)
    except ValueError:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je gegevens."}), 401

    if not result:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je gegevens."}), 401

    token = str(uuid4())
    try:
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


@app.route("/api/form-handlers/login/session", methods=["POST"])
def login_session():
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()

    if not token:
        return jsonify({"status": "fail", "message": "Geen sessie opgegeven"}), 400

    try:
        sql_execute(
            "DELETE FROM library_sessions WHERE created_at < now() - make_interval(days => %s)",
            (LIBRARY_SESSION_MAX_AGE_DAYS,),
        )
        rows = sql_command("SELECT name_db FROM library_sessions WHERE token = %s", (token,))
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Sessie verlopen of ongeldig"}), 401

    session["library"] = rows[0][0]
    return jsonify({"status": "success", "library": rows[0][0]}), 200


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


@app.route("/api/form-handlers/login/2", methods=["POST"])
def login_form_handler_2():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    name = (data.get("name") or "").strip()
    password = data.get("password") or ""

    if not library or not name:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, {0}, role, use_password, hashed_password FROM {1} WHERE {0} = %s LIMIT 1").format(
                full_name_sql(),
                users_table(library),
            ),
            (name,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401

    if not rows:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401

    user_uuid, full_name, role, use_password, hashed_password = rows[0]

    # Een wachtwoord is nodig als er een hash bestaat én (het gebruik expliciet is ingeschakeld
    # of het een bevoorrechte rol betreft)
    has_password = hashed_password is not None and hashed_password.strip() not in ("", "NULL")
    privileged = role in ("owner", "admin")
    password_required = has_password and (bool(use_password) or privileged)

    if password_required and not password:
        return jsonify({"status": "need_password", "user": full_name}), 200

    if password_required:
        if isinstance(hashed_password, str):
            hashed_password = hashed_password.encode("utf-8")
        try:
            valid = bcrypt.checkpw(password.encode("utf-8"), hashed_password)
        except ValueError:
            valid = False
        if not valid:
            return jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je wachtwoord."}), 401

    session["library"] = library
    session["user"] = str(user_uuid)
    session["user_name"] = full_name
    session["user_role"] = role
    return jsonify({"status": "success", "user": full_name}), 200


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
    password = data.get("password") or ""

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400
    if new_role not in ("user", "admin", "owner"):
        return jsonify({"status": "fail", "message": "Ongeldige rol"}), 400
    if password and len(password) < 8:
        return jsonify({"status": "fail", "message": "Wachtwoord moet minimaal 8 tekens bevatten"}), 400

    if password:
        hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        use_password = True
    else:
        hashed = "NULL"
        use_password = False

    prefix = initials_code(first_name, last_name)
    code = f"{prefix}{next_code(users_table(library), prefix)}"

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code) VALUES (%s, %s, %s, %s, %s, %s, %s)").format(
                users_table(library)
            ),
            (first_name, middle_name, last_name, new_role, use_password, hashed, code),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Lid toegevoegd"}), 200


@app.route("/api/members/<user_uuid>/password", methods=["POST"])
def set_member_password(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role != "owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    password = data.get("password") or ""
    if len(password) < 8:
        return jsonify({"status": "fail", "message": "Wachtwoord moet minimaal 8 tekens bevatten"}), 400

    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET use_password = TRUE, hashed_password = %s WHERE uuid = %s").format(
                users_table(library)
            ),
            (hashed, user_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Wachtwoord ingesteld"}), 200


@app.route("/api/members/<user_uuid>/password", methods=["DELETE"])
def remove_member_password(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role != "owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET use_password = FALSE, hashed_password = 'NULL' WHERE uuid = %s").format(
                users_table(library)
            ),
            (user_uuid,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Wachtwoord verwijderd"}), 200


@app.route("/api/members/<user_uuid>/code", methods=["POST"])
def set_member_code(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role != "owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    code = normalize_code(data.get("code"))
    if not code:
        return jsonify({"status": "fail", "message": "Code is verplicht"}), 400

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET code = %s WHERE uuid = %s").format(users_table(library)),
            (code, user_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Code bijgewerkt"}), 200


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
        rows = sql_command(
            sql.SQL("SELECT state FROM {0} WHERE uuid = %s").format(books_table(library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        if rows[0][0] != "loaned":
            return jsonify({"status": "fail", "message": "Dit boek is beschikbaar, reserveren is niet nodig"}), 400

        existing = sql_command(
            sql.SQL("SELECT id FROM {0} WHERE book_uuid = %s AND user_uuid = %s").format(
                reservations_table(library)
            ),
            (book_uuid, user_uuid),
        )
        if existing:
            return jsonify({"status": "fail", "message": "Je hebt dit boek al gereserveerd"}), 400

        sql_execute(
            sql.SQL("INSERT INTO {0} (book_uuid, user_uuid) VALUES (%s, %s)").format(
                reservations_table(library)
            ),
            (book_uuid, user_uuid),
        )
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
            sql.SQL("DELETE FROM {0} WHERE book_uuid = %s AND user_uuid = %s").format(
                reservations_table(library)
            ),
            (book_uuid, user_uuid),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Reservering geannuleerd"}), 200


@app.route("/api/loans", methods=["POST"])
def create_loan():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    book_uuid = (data.get("book_uuid") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    due_date = (data.get("due_date") or "").strip() or None

    if not book_uuid or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        queries = [
            (sql.SQL("INSERT INTO {0} (book_uuid, user_uuid, due_date) VALUES (%s, %s, %s)").format(loans_table(library)), (book_uuid, user_uuid, due_date)),
            (sql.SQL("UPDATE {0} SET state = 'loaned' WHERE uuid = %s").format(books_table(library)), (book_uuid,)),
        ]
        try:
            ensure_reservations_table(library)
            queries.append(
                (sql.SQL("DELETE FROM {0} WHERE book_uuid = %s AND user_uuid = %s").format(reservations_table(library)), (book_uuid, user_uuid))
            )
        except psycopg.Error:
            pass
        sql_transaction(queries)
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek uitgeleend"}), 200


@app.route("/api/loans/<book_uuid>/return", methods=["POST"])
def return_loan(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_transaction(
            [
                (sql.SQL("UPDATE {0} SET returned_at = now() WHERE book_uuid = %s AND returned_at IS NULL").format(loans_table(library)), (book_uuid,)),
                (sql.SQL("UPDATE {0} SET state = 'available' WHERE uuid = %s").format(books_table(library)), (book_uuid,)),
            ]
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek teruggebracht"}), 200


@app.route("/api/loans/<book_uuid>/extend", methods=["POST"])
def extend_loan(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "admin"):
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
    app.run(debug=True)