from flask import Flask, render_template, request, jsonify
import dotenv
import os
import bcrypt
import psycopg

app = Flask(__name__)
dotenv.load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


def sql_command(sql, params=()):
    """Voert een SQL query veilig uit met parameters."""
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()


@app.route("/")
def home():
    return render_template("main.html")


@app.route("/login/")
def login_route():
    return render_template("login/main.html")


@app.route("/api/form-handlers/login/1", methods=["POST"])
def login_form_handler_1():
    name_db = request.form.get("name_db")
    password_db = request.form.get("password_db")

    if not name_db or not password_db:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    # 1. Gebruik een parameterized query (%s) en correcte SQL syntax (=)
    rows = sql_command("SELECT password_db_hashed FROM all_dbs WHERE name_db = %s", (name_db,))

    # 2. Controleer of de database/gebruiker überhaupt bestaat
    if not rows:
        return jsonify({"status": "fail", "message": "Niet gevonden"}), 401

    # fetchall() geeft [('hash',)] terug -> pak het eerste element van de eerste rij
    hashed_from_db = rows[0][0]

    # Zorg dat de waarden als bytes worden meegegeven aan bcrypt
    if isinstance(hashed_from_db, str):
        hashed_from_db = hashed_from_db.encode('utf-8')

    # 3. Wachtwoord controleren
    result = bcrypt.checkpw(password_db.encode('utf-8'), hashed_from_db)

    return jsonify({"status": "success" if result else "fail"}), 200 if result else 401

