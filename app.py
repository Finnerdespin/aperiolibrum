from flask import Flask, render_template, request, jsonify
from psycopg import sql
import dotenv
import os
import bcrypt
import psycopg

app = Flask(__name__)
dotenv.load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


def sql_command(sql_query, params=()):
    """Voert een SQL query veilig uit met parameters."""
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_query, params)
            return cur.fetchall()


def users_table(library):
    """Geeft een veilig gequote identifier voor db_users.<library>."""
    return sql.Identifier("db_users", library)


def full_name_sql():
    """SQL expressie die de volledige naam van een gebruiker opbouwt."""
    return sql.SQL("trim(concat_ws(' ', first_name, middle_name, last_name))")


@app.route("/")
def home():
    return render_template("main.html")


@app.route("/login/")
def login_route():
    return render_template("login/main.html")

@app.route("/home/")
def home_menu():
    return "Hello!"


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

    return jsonify({"status": "success", "library": name_db}), 200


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

    if not library or not name:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM {1} WHERE {0} = %s LIMIT 1").format(
                full_name_sql(),
                users_table(library),
            ),
            (name,),
        )
    except psycopg.Error:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401

    if not rows:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401

    return jsonify({"status": "success", "user": rows[0][0]}), 200


app.run(debug=True)