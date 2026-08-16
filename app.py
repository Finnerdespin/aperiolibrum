from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from psycopg import sql
from uuid import uuid4
import dotenv
import os
import bcrypt
import psycopg

app = Flask(__name__)
dotenv.load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
app.secret_key = os.getenv("SECRET_KEY", "dev-insecure-key")
SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL")
LOGIN_SIGNUP_MARKERS = ("/login", "/signup", "/sign-up", "/sign_up", "/register")
LIBRARY_SESSION_MAX_AGE_DAYS = 30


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

@app.route("/home/")
def home_menu():
    if not logged_in():
        return redirect(url_for("home"))

    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, name, state, genre FROM {} ORDER BY name").format(
                books_table(library)
            )
        )
    except psycopg.Error:
        rows = []

    books = [{"uuid": r[0], "name": r[1], "state": r[2], "genre": r[3]} for r in rows]

    genres = []
    if is_privileged():
        try:
            genre_rows = sql_command(
                sql.SQL("SELECT name FROM {0} ORDER BY name").format(genres_table(library))
            )
            genres = [r[0] for r in genre_rows]
        except psycopg.Error:
            genres = []

    return render_template("home/main.html", books=books, genres=genres, active="home")


@app.route("/genres/")
def genres_menu():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged():
        return redirect(url_for("home_menu"))

    library = session["library"]
    genres = []
    try:
        rows = sql_command(
            sql.SQL("""SELECT g.name, COUNT(b.uuid)::int
                       FROM {0} g
                       LEFT JOIN {1} b ON b.genre = g.name
                       GROUP BY g.name
                       ORDER BY g.name""").format(
                genres_table(library),
                books_table(library),
            )
        )
        genres = [{"name": r[0], "book_count": r[1]} for r in rows]
    except psycopg.Error:
        genres = []

    return render_template("genres/main.html", genres=genres, active="genres")


@app.route("/users/")
def users_menu():
    if not logged_in():
        return redirect(url_for("home"))
    if not is_privileged():
        return redirect(url_for("home_menu"))

    library = session["library"]
    members = []
    try:
        mrows = sql_command(
            sql.SQL("SELECT uuid, {0}, role, use_password, hashed_password FROM {1} ORDER BY last_name, first_name").format(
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
            }
            for r in mrows
        ]
    except psycopg.Error:
        members = []

    return render_template("users/main.html", members=members, active="users")


@app.route("/loans/")
def loans_menu():
    if not logged_in():
        return redirect(url_for("home"))

    library = session["library"]
    role = session.get("user_role")
    loans = []
    available_books = []
    users = []

    try:
        loan_rows = sql_command(
            sql.SQL("""SELECT b.name, {0}, l.loaned_at, l.due_date, l.book_uuid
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
        loans = [
            {
                "book": r[0],
                "user": r[1],
                "loaned_at": r[2].date() if r[2] else None,
                "due_date": r[3],
                "book_uuid": str(r[4]),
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
    except psycopg.Error:
        pass

    return render_template(
        "loans/main.html",
        loans=loans,
        available_books=available_books,
        users=users,
        active="loans",
    )


@app.route("/logout/")
def logout():
    session.clear()
    return redirect(url_for("home"))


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

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password) VALUES (%s, %s, %s, %s, %s, %s)").format(
                users_table(library)
            ),
            (first_name, middle_name, last_name, new_role, use_password, hashed),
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
        sql_transaction(
            [
                (sql.SQL("DELETE FROM {0} WHERE book_uuid = %s").format(loans_table(library)), (book_uuid,)),
                (sql.SQL("INSERT INTO {0} (book_uuid, user_uuid, due_date) VALUES (%s, %s, %s)").format(loans_table(library)), (book_uuid, user_uuid, due_date)),
                (sql.SQL("UPDATE {0} SET state = 'loaned' WHERE uuid = %s").format(books_table(library)), (book_uuid,)),
            ]
        )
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
                (sql.SQL("DELETE FROM {0} WHERE book_uuid = %s").format(loans_table(library)), (book_uuid,)),
                (sql.SQL("UPDATE {0} SET state = 'available' WHERE uuid = %s").format(books_table(library)), (book_uuid,)),
            ]
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek teruggebracht"}), 200


@app.route("/api/genres", methods=["POST"])
def create_genre():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (name, number_of_books) VALUES (%s, 0)").format(genres_table(library)),
            (name,),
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
    if not old_name or not new_name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        sql_transaction(
            [
                (sql.SQL("UPDATE {0} SET name = %s WHERE name = %s").format(genres_table(library)), (new_name, old_name)),
                (sql.SQL("UPDATE {0} SET genre = %s WHERE genre = %s").format(books_table(library)), (new_name, old_name)),
            ]
        )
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

    try:
        sql_transaction(
            [
                (sql.SQL("INSERT INTO {0} (name, genre, state) VALUES (%s, %s, 'available')").format(books_table(library)), (name, genre)),
                (sql.SQL("UPDATE {0} SET number_of_books = number_of_books + 1 WHERE name = %s").format(genres_table(library)), (genre,)),
            ]
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek toegevoegd"}), 200


if __name__ == "__main__":
    app.run(debug=True)