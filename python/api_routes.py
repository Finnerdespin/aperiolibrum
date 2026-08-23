from datetime import datetime, timezone, timedelta
import bcrypt
from flask import Blueprint, jsonify, request
from uuid import uuid4
from python.sql_commands import update_reserved_books, expire_reservations, EXPIRE_THROTTLE_SECONDS
from python.loan_notifications import notify_available_reservations, notify_loaned_reservation
from python.utils import *
from python.utils import _save_session_user
from python.sql_utils import *
from python.non_api_routes import csrf
import re
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import random
import hmac
import secrets

from python.mail import send_email

import logging
logger = logging.getLogger(__name__)

api_routes = Blueprint("api_routes", __name__)
LIBRARY_SESSION_MAX_AGE_DAYS = 30
limiter = Limiter(key_func=get_remote_address, default_limits=["120 per minute"], storage_uri="memory://")
FAILED_LOGIN_MAX = 10
FAILED_LOGIN_LOCK_MINUTES = 5
LOGIN_CODE_LENGTH = 6
LOGIN_CODE_EXPIRY_MINUTES = 10
RESERVATION_MAX_MISSED = 5
RESERVATION_MAX_ACTIVE = 5
RESERVATION_HOLD_DAYS = 7

WELCOME_MAIL_TEMPLATE_ID = "welcome-mail"
WELCOME_MAIL_SENDER_EMAIL = "finn.rijnhout@aperiolibrum.com"
WELCOME_MAIL_SENDER_NAME = "Finn Rijnhout"
PASSWORD_FORGOTTEN_TEMPLATE_ID = "password-forgotten"
PASSWORD_FORGOTTEN_SENDER_EMAIL = "password_reset@aperiolibrum.com"
PASSWORD_FORGOTTEN_SENDER_NAME = "AperioLibrum | Wachtwoord vergeten"
FIRST_LOGIN_CODE_TEMPLATE_ID = "first-login-code"
FIRST_LOGIN_CODE_SENDER_EMAIL = "register@aperiolibrum.com"
FIRST_LOGIN_CODE_SENDER_NAME = "AperioLibrum | Eerste login"
SUPPORT_EMAIL = "mailto:contact@aperiolibrum.com"

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_valid_email(value):
    return bool(value) and EMAIL_PATTERN.match(value) is not None


def _normalize_email(value):
    email = (value or "").strip().lower()
    return email or None


def _load_email_suffix(library):
    """Geeft de ingestelde e-mailsuffix van een bibliotheek terug, of None als er geen is."""
    rows = sql_command("SELECT email_suffix FROM all_dbs WHERE name_db = %s", (library,))
    if not rows or not rows[0][0]:
        return None
    suffix = str(rows[0][0]).strip().lower().lstrip("@")
    return suffix or None


def _email_allowed(email, suffix):
    """Controleert of het e-mailadres eindigt op de suffix (hoofdletterongevoelig)."""
    if not suffix:
        return True
    return (email or "").strip().lower().endswith(suffix)


def _email_conflict(library, email, exclude_uuid=None):
    """Geeft True terug als er al een account bestaat met dit e-mailadres."""
    query = "SELECT 1 FROM {0} WHERE LOWER(TRIM(email)) = %s"
    params = [email]
    if exclude_uuid:
        query += " AND uuid != %s"
        params.append(exclude_uuid)
    rows = sql_command(sql.SQL(query + " LIMIT 1").format(users_table(library)), tuple(params))
    return bool(rows)


def _client_ip():
    """Geeft het publieke client-IP terug: eerste hop uit X-Forwarded-For, anders remote_addr."""
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",")[0].strip()
    return (request.remote_addr or "").strip()


def _ip_network_prefix(value):
    """Geeft een grof netwerkprefix terug zodat kleine IP-wissels (DHCP, mobiele wissel) geen probleem zijn."""
    ip = (value or "").split(",")[0].strip().split("%")[0]
    if ":" in ip:
        return ":".join(ip.split(":")[:4])
    parts = ip.split(".")
    return ".".join(parts[:3]) if len(parts) == 4 else ip


def _send_login_code(library, user_uuid, full_name, recipient_email):
    """Genereert een logincode, slaat die op en verstuurt hem per e-mail."""
    ip = _client_ip()
    code = str(random.randint(10 ** (LOGIN_CODE_LENGTH - 1), 10**LOGIN_CODE_LENGTH - 1))
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=LOGIN_CODE_EXPIRY_MINUTES)

    sql_execute(
        sql.SQL("UPDATE {0} SET login_code = %s, login_code_ip = %s, login_code_expires_at = %s WHERE uuid = %s").format(
            users_table(library)
        ),
        (code, ip, expires_at, user_uuid),
    )

    send_email(
        FIRST_LOGIN_CODE_TEMPLATE_ID,
        FIRST_LOGIN_CODE_SENDER_NAME,
        FIRST_LOGIN_CODE_SENDER_EMAIL,
        recipient_email,
        first_name=full_name,
        verification_code=int(code),
        library_name=str(library),
        support_email=SUPPORT_EMAIL,
    )


def _suffix_rejected_message(suffix):
    if suffix:
        return f"Dit e-mailadres is niet toegestaan voor deze bibliotheek. Gebruik een adres dat eindigt op @{suffix}."
    return "Dit e-mailadres is niet toegestaan voor deze bibliotheek."


def _base_url():
    root_url = request.url_root.rstrip("/")
    forwarded_proto = (request.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip()
    if forwarded_proto == "https" and root_url.startswith("http://"):
        root_url = "https://" + root_url[len("http://"):]
    return root_url


@api_routes.route("/robots.txt")
def robot_rules():
    rules = "User-agent: */nDisallow: /api/"
    return rules, 200, {"Content-Type": "text/plain"}



@csrf.exempt
@api_routes.route("/api/demo/books")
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
    except psycopg.Error as e:
        logger.exception("Database error")
        books = []
    return jsonify({"status": "success", "books": books})

@csrf.exempt
@api_routes.route("/api/libraries", methods=["GET"])
def list_libraries():
    try:
        rows = sql_command("SELECT name_db FROM all_dbs ORDER BY name_db")
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    return jsonify({"status": "success", "libraries": [r[0] for r in rows]}), 200


@api_routes.route("/api/settings/discord-webhook", methods=["POST"])
def save_discord_webhook():
    library = session.get("library")
    if not library or not is_owner_level():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    webhook_url = (data.get("webhook_url") or "").strip()

    if webhook_url and not re.match(r"https://discord(?:\.api_routes)?\.com/api/webhooks/\d+/.+", webhook_url):
        return jsonify({"status": "fail", "message": "This does not look like a valid Discord webhook URL"}), 400

    try:
        sql_execute(
            "UPDATE all_dbs SET discord_webhook = %s WHERE name_db = %s",
            (webhook_url or None, library),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Settings saved"}), 200


@api_routes.route("/api/settings/book-code-system", methods=["POST"])
def save_book_code_system():
    library = session.get("library")
    if not library or not is_owner_level():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    code_system = (data.get("code_system") or "genre").strip()
    custom_prefix = (data.get("custom_prefix") or "").strip() or None

    if code_system not in ("genre", "initials", "custom_prefix", "custom"):
        return jsonify({"status": "fail", "message": "Ongeldig codesysteem"}), 400

    try:
        sql_execute(
            "UPDATE all_dbs SET book_code_system = %s, book_code_custom_prefix = %s WHERE name_db = %s",
            (code_system, custom_prefix, library),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Codesysteem opgeslagen"}), 200


@api_routes.route("/api/settings/email-suffix", methods=["POST"])
def save_email_suffix():
    library = session.get("library")
    if not library or not is_owner_level():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    suffix = (data.get("email_suffix") or "").strip().lower().lstrip("@")

    if suffix and (" " in suffix or "@" in suffix or "." not in suffix):
        return jsonify({"status": "fail", "message": "Ongeldige suffix. Gebruik bijv. so.antwerpen.be of laat leeg voor geen beperking."}), 400

    try:
        sql_execute(
            "UPDATE all_dbs SET email_suffix = %s WHERE name_db = %s",
            (suffix or None, library),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "E-mailsuffix opgeslagen"}), 200


@csrf.exempt
@limiter.limit("10 per minute")
@api_routes.route("/api/form-handlers/login/1", methods=["POST"])
def login_form_handler_1():
    name_db = request.form.get("name_db")

    if not name_db:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command("SELECT 1 FROM all_dbs WHERE name_db = %s", (name_db,))
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Bibliotheek niet gevonden"}), 401

    token = str(uuid4())
    try:
        sql_transaction(
            [
                ("INSERT INTO library_sessions (token, name_db) VALUES (%s, %s)", (token, name_db)),
                ("DELETE FROM library_sessions WHERE created_at < now() - make_interval(days => %s)", (LIBRARY_SESSION_MAX_AGE_DAYS,)),
            ]
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    session["library"] = name_db
    return jsonify({"status": "success", "library": name_db, "token": token}), 200


@csrf.exempt
@api_routes.route("/api/form-handlers/login/session", methods=["POST"])
def login_session():
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()

    if not token:
        return jsonify({"status": "fail", "message": "Geen sessie opgegeven"}), 400

    try:
        results = sql_transaction(
            [
                ("DELETE FROM library_sessions WHERE created_at < now() - make_interval(days => %s)", (LIBRARY_SESSION_MAX_AGE_DAYS,)),
                ("SELECT name_db, user_name FROM library_sessions WHERE token = %s", (token,)),
            ]
        )
        rows = results[1]
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Sessie verlopen of ongeldig"}), 401

    session["library"] = rows[0][0]
    result = {"status": "success", "library": rows[0][0]}
    if rows[0][1]:
        result["user_name"] = rows[0][1]
    return jsonify(result), 200


@csrf.exempt
@limiter.limit("10 per minute")
@api_routes.route("/api/form-handlers/login/2", methods=["POST"])
def login_form_handler_2():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    email = _normalize_email(data.get("email"))
    password = data.get("password") or ""

    if not library or not email:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, {0}, role, hashed_password, failed_login_attempts, locked_until FROM {1} WHERE LOWER(TRIM(email)) = %s LIMIT 1").format(
                full_name_sql(),
                users_table(library),
            ),
            (email,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401

    if not rows:
        return jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401

    user_uuid, full_name, role, hashed_password, failed_attempts, locked_until = rows[0]

    now = datetime.now(timezone.utc)
    if locked_until:
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if now < locked_until:
            remaining = int((locked_until - now).total_seconds() / 60) + 1
            return jsonify({"status": "fail", "message": f"Account geblokkeerd. Probeer over {remaining} minuut(en) opnieuw."}), 429

    has_password = hashed_password is not None and str(hashed_password).strip() not in ("", "NULL")

    if not has_password:
        return jsonify({"status": "fail", "message": "Dit account heeft nog geen wachtwoord. Voltooi eerst je registratie."}), 401

    if isinstance(hashed_password, str):
        hashed_password = hashed_password.encode("utf-8")
    try:
        valid = bcrypt.checkpw(password.encode("utf-8"), hashed_password) # NOQA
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
        except psycopg.Error as e:
            logger.exception("Database error")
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
    except psycopg.Error as e:
        logger.exception("Database error")
        pass

    session["library"] = library
    session["user"] = str(user_uuid)
    session["user_name"] = full_name
    session["user_role"] = role
    return jsonify({"status": "success", "user": full_name, "role": role}), 200


@csrf.exempt
@limiter.limit("3 per 10 minutes")
@api_routes.route("/api/register/start", methods=["POST"])
def register_start():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    token = (data.get("token") or "").strip()
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    email = _normalize_email(data.get("email"))

    if not library or not first_name or not last_name or not email:
        return jsonify({"status": "fail", "message": "Vul je voornaam, achternaam en e-mailadres in."}), 400
    if len(first_name) > 60 or len(last_name) > 60:
        return jsonify({"status": "fail", "message": "De ingevulde naam is te lang."}), 400
    if not _is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres."}), 400

    try:
        suffix = _load_email_suffix(library)
        if not _email_allowed(email, suffix):
            return jsonify({"status": "fail", "message": _suffix_rejected_message(suffix)}), 403

        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE LOWER(TRIM(email)) = %s LIMIT 1").format(users_table(library)),
            (email,),
        )
        if rows:
            return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres. Log in met je wachtwoord."}), 409

        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(users_table(library), prefix)}"
        sql_execute(
            sql.SQL("INSERT INTO {0} (first_name, last_name, role, use_password, hashed_password, code, email) VALUES (%s, %s, 'user', FALSE, 'NULL', %s, %s)").format(
                users_table(library)
            ),
            (first_name, last_name, code, email),
        )
        rows = sql_command(
            sql.SQL("SELECT uuid, {0} FROM {1} WHERE LOWER(TRIM(email)) = %s LIMIT 1").format(
                full_name_sql(), users_table(library),
            ),
            (email,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Kon het account niet aanmaken. Probeer het later opnieuw."}), 500
        user_uuid, full_name = rows[0]

        if token:
            _save_session_user(library, full_name, token)

        _send_login_code(library, user_uuid, full_name, email)
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres. Log in met je wachtwoord."}), 409
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    except Exception:
        logger.exception("Kon verificatiecode niet versturen")
        return jsonify({"status": "fail", "message": "Kon de verificatiecode niet per e-mail versturen. Probeer het later opnieuw."}), 502

    return jsonify({"status": "code_sent", "user_uuid": str(user_uuid), "name": full_name}), 200


@csrf.exempt
@limiter.limit("3 per 10 minutes")
@api_routes.route("/api/login/first-code", methods=["POST"])
def login_first_code():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT first_login_done, {0}, email FROM {1} WHERE uuid = %s").format(
                full_name_sql(), users_table(library)
            ),
            (user_uuid,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

    first_login_done, full_name, recipient_email = rows[0]

    if first_login_done:
        return jsonify({"status": "fail", "message": "Dit is niet de eerste keer"}), 403

    if not recipient_email:
        return jsonify({"status": "fail", "message": "Er is geen e-mailadres bekend voor dit account. Vraag de beheerder om dit toe te voegen."}), 400

    try:
        _send_login_code(library, user_uuid, full_name, recipient_email)
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500
    except Exception:
        logger.exception("Kon first-login-code e-mail niet versturen")
        return jsonify({"status": "fail", "message": "Kon de verificatiecode niet per e-mail versturen. Probeer het later opnieuw."}), 502

    return jsonify({"status": "success"}), 200


@csrf.exempt
@limiter.limit("5 per minute")
@api_routes.route("/api/login/check-code", methods=["POST"])
def login_check_code():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    code = (data.get("code") or "").strip()

    if not library or not user_uuid or not code:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    ip = _client_ip()

    try:
        rows = sql_command(
            sql.SQL("SELECT login_code, login_code_ip, login_code_expires_at, role, hashed_password FROM {0} WHERE uuid = %s").format(
                users_table(library)
            ),
            (user_uuid,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

    stored_code, stored_ip, expires_at, role, hashed_password = rows[0]

    if not stored_code or not stored_ip or not expires_at:
        return jsonify({"status": "fail", "message": "Geen code aangevraagd"}), 400

    now = datetime.now(timezone.utc)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now > expires_at:
        return jsonify({"status": "fail", "message": "Code verlopen"}), 401

    if _ip_network_prefix(stored_ip) != _ip_network_prefix(ip):
        return jsonify({"status": "fail", "message": "Code is aangevraagd vanaf een ander netwerk. Vraag een nieuwe code."}), 401

    if not hmac.compare_digest(str(stored_code), str(code)):
        return jsonify({"status": "fail", "message": "Ongeldige code"}), 401

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET login_code = NULL, login_code_ip = NULL, login_code_expires_at = NULL WHERE uuid = %s").format(
                users_table(library)
            ),
            (user_uuid,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    try:
        name_rows = sql_command(
            sql.SQL("SELECT {0} FROM {1} WHERE uuid = %s").format(full_name_sql(), users_table(library)),
            (user_uuid,),
        )
        full_name = name_rows[0][0] if name_rows else ""
    except psycopg.Error as e:
        logger.exception("Database error")
        full_name = ""

    session["library"] = library
    session["user"] = user_uuid
    session["user_name"] = full_name
    session["user_role"] = role
    has_password = hashed_password is not None and str(hashed_password).strip() not in ("", "NULL")
    return jsonify({"status": "success", "role": role, "has_password": has_password}), 200


@csrf.exempt
@api_routes.route("/api/login/set-password", methods=["POST"])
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
        sql_execute(
            sql.SQL("UPDATE {0} SET hashed_password = %s, use_password = TRUE, first_login_done = TRUE WHERE uuid = %s").format(
                users_table(library)
            ),
            (hashed, user_uuid),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    try:
        rows = sql_command(
            sql.SQL("SELECT first_name, email FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
        if rows and rows[0][1]:
            send_email(
                WELCOME_MAIL_TEMPLATE_ID,
                WELCOME_MAIL_SENDER_NAME,
                WELCOME_MAIL_SENDER_EMAIL,
                rows[0][1],
                first_name=rows[0][0] or "",
                library_name=library,
                login_url=f"{_base_url()}/login/",
                support_mail=SUPPORT_EMAIL,
            )
    except Exception:
        logger.exception("Kon welcome-mail niet versturen")

    return jsonify({"status": "success", "message": "Wachtwoord ingesteld"}), 200


@api_routes.route("/api/members", methods=["POST"])
def create_member():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    first_name = (data.get("first_name") or "").strip()
    middle_name = (data.get("middle_name") or "").strip() or None
    last_name = (data.get("last_name") or "").strip()
    new_role = (data.get("role") or "user").strip()
    email = (data.get("email") or "").strip() or None

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400
    if email and not _is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres"}), 400
    email = _normalize_email(email)
    if new_role not in ("user", "admin", "co-owner", "owner"):
        return jsonify({"status": "fail", "message": "Ongeldige rol"}), 400
    if new_role != "user" and not is_owner_level():
        return jsonify({"status": "fail", "message": "Alleen de eigenaar of co-eigenaar kan deze rol toekennen"}), 403

    try:
        suffix = _load_email_suffix(library)
        if email:
            if not _email_allowed(email, suffix):
                return jsonify({"status": "fail", "message": _suffix_rejected_message(suffix)}), 400
            if _email_conflict(library, email):
                return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409

        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(users_table(library), prefix)}"

        sql_execute(
            sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email) VALUES (%s, %s, %s, %s, FALSE, 'NULL', %s, %s)").format(
                users_table(library)
            ),
            (first_name, middle_name, last_name, new_role, code, email),
        )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Lid toegevoegd"}), 200


@api_routes.route("/api/members/<user_uuid>/password/change", methods=["POST"])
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
    except psycopg.Error as e:
        logger.exception("Database error")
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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Wachtwoord gewijzigd"}), 200


@api_routes.route("/api/members/<user_uuid>/info", methods=["POST"])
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
    email = (data.get("email") or "").strip() or None

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400
    if email and not _is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres"}), 400
    email = _normalize_email(email)

    try:
        suffix = _load_email_suffix(library)
        if email:
            if not _email_allowed(email, suffix):
                return jsonify({"status": "fail", "message": _suffix_rejected_message(suffix)}), 400
            if _email_conflict(library, email, exclude_uuid=user_uuid):
                return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409

        rows = sql_command(
            sql.SQL("SELECT code FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        if not code:
            code = rows[0][0]
        sql_execute(
            sql.SQL("UPDATE {0} SET first_name = %s, middle_name = %s, last_name = %s, code = %s, email = %s WHERE uuid = %s").format(
                users_table(library)
            ),
            (first_name, middle_name, last_name, code, email, user_uuid),
        )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Naam en code bijgewerkt"}), 200


@api_routes.route("/api/members/<user_uuid>/role", methods=["POST"])
def update_member_role(user_uuid):
    """Wijzigt de rol van een lid."""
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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Rol bijgewerkt"}), 200


@api_routes.route("/api/members/<user_uuid>/reservations/reset", methods=["POST"])
def reset_member_reservations(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role != "owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET missed_reservations = 0 WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Gemiste reserveringen gereset"}), 200


@api_routes.route("/api/members/<user_uuid>", methods=["DELETE"])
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
            queries.insert(1, (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(reservations_table(library)), (user_uuid,)))
        except psycopg.Error as e:
            logger.exception("Database error")
            pass
        sql_transaction(queries)
        update_reserved_books(library)
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Lid verwijderd"}), 200


@api_routes.route("/api/books/<book_uuid>/reserve", methods=["POST"])
def reserve_book(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        expire_reservations(library)

        strike_rows = sql_command(
            sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(users_table(library)),
            (user_uuid,),
        )
        missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
        if missed >= RESERVATION_MAX_MISSED:
            return jsonify({"status": "fail", "message": f"Je kunt niet meer reserveren: je hebt {missed} van de maximaal {RESERVATION_MAX_MISSED} gemiste reserveringen bereikt. Vraag de beheerder om dit te resetten."}), 403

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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if state == "available":
        notify_available_reservations([(book_uuid, user_uuid)], library)
    elif state == "loaned":
        notify_loaned_reservation(library, book_uuid, user_uuid)

    return jsonify({"status": "success", "message": "Boek gereserveerd"}), 200


@api_routes.route("/api/books/<book_uuid>/reserve", methods=["DELETE"])
def cancel_reservation(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("""UPDATE {0} SET status = 'cancelled'
                       WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format(
                reservations_table(library)
            ),
            (book_uuid, user_uuid),
        )
        update_reserved_books(library)
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Reservering geannuleerd"}), 200


@api_routes.route("/api/users/quick-add", methods=["POST"])
def quick_add_user():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    parts = (data.get("name") or "").split()
    if len(parts) < 2:
        return jsonify({"status": "fail", "message": "Gebruik een voornaam en achternaam."}), 400

    first_name, last_name = parts[0], parts[-1]
    middle_name = " ".join(parts[1:-1]) or None
    if len(first_name) > 60 or len(last_name) > 60:
        return jsonify({"status": "fail", "message": "De ingevulde naam is te lang."}), 400

    full_name = f"{first_name} {middle_name or ''} {last_name}".strip()

    try:
        existing = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE LOWER(TRIM({1})) = %s LIMIT 1").format(
                users_table(library),
                full_name_sql(),
            ),
            (full_name.lower(),),
        )
        if existing:
            return jsonify({"status": "fail", "message": "Deze gebruiker bestaat al."}), 409

        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(users_table(library), prefix)}"
        rows = sql_command(
            sql.SQL("""INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email)
                       VALUES (%s, %s, %s, 'user', FALSE, 'NULL', %s, NULL) RETURNING uuid""").format(
                users_table(library)
            ),
            (first_name, middle_name, last_name, code),
        )
        user_uuid = str(rows[0][0])
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({
        "status": "success",
        "uuid": user_uuid,
        "name": full_name,
        "message": "Gebruiker toegevoegd",
    }), 201


@api_routes.route("/api/loans", methods=["POST"])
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
                (sql.SQL("""UPDATE {0} SET status = 'fulfilled' WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format( # NOQA
                    reservations_table(library) # NOQA
                ), (book_uuid, user_uuid)) # NOQA
            )
        else:
            queries.append(
                (sql.SQL("""DELETE FROM {0} WHERE book_uuid = %s AND user_uuid = %s""").format(  # NOQA
                    reservations_table(library) # NOQA
                ), (book_uuid, user_uuid)) # NOQA
            )
        sql_transaction(queries)
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek uitgeleend"}), 200


@api_routes.route("/api/loans/<book_uuid>/return", methods=["POST"])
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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek teruggebracht"}), 200


@api_routes.route("/api/loans/<book_uuid>/extend", methods=["POST"])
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
            sql.SQL("UPDATE {0} SET due_date = %s, overdue_notified_at = NULL WHERE book_uuid = %s AND returned_at IS NULL").format(loans_table(library)),
            (due_date, book_uuid),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Inleverdatum verlengd"}), 200


@api_routes.route("/api/genres", methods=["POST"])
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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre toegevoegd"}), 200


@api_routes.route("/api/genres/rename", methods=["POST"])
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
                (sql.SQL("UPDATE {0} SET code = {1} || SUBSTRING(code FROM '[0-9]+$') WHERE genre = %s AND code ~ '[0-9]+$'").format( # NOQA
                    books_table(library), # NOQA
                    sql.Literal(new_code), # NOQA
                ), (new_name,)) # NOQA
            )
        sql_transaction(queries)
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Dit genre bestaat al"}), 409
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre hernoemd"}), 200


@api_routes.route("/api/genres/delete", methods=["POST"])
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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre verwijderd"}), 200


@api_routes.route("/api/books/all")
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
    except psycopg.Error as e:
        logger.exception("Database error")
        books = []

    try:
        genre_rows = sql_command(
            sql.SQL("SELECT name FROM {0} ORDER BY name").format(genres_table(library))
        )
        genres = [r[0] for r in genre_rows]
    except psycopg.Error as e:
        logger.exception("Database error")
        genres = []

    reservations = {}
    my_active = 0
    missed = 0
    try:
        expire_reservations(library, throttle_seconds=EXPIRE_THROTTLE_SECONDS)
    except psycopg.Error as e:
        logger.exception("Database error")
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
        except psycopg.Error as e:
            logger.exception("Database error")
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
        except psycopg.Error as e:
            logger.exception("Database error")
            pass

    for book in books:
        book["reservers"] = reservations.get(book["uuid"], [])
        book["reserved_by_me"] = any(r["uuid"] == user_uuid for r in book["reservers"]) # NOQA

    reserve_allowed = my_active < RESERVATION_MAX_ACTIVE and missed < RESERVATION_MAX_MISSED

    return jsonify({
        "books": books,
        "genres": genres,
        "reserve_allowed": reserve_allowed,
        "my_active": my_active,
        "missed": missed,
    })


@csrf.exempt
@limiter.limit("3 per 10 minutes")
@api_routes.route("/api/forgot-password", methods=["POST"])
def forgot_password():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    email = _normalize_email(data.get("email"))

    if not library or not email:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, first_name FROM {0} WHERE LOWER(TRIM(email)) = %s LIMIT 1").format(
                users_table(library),
            ),
            (email,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    generic_message = "Als deze gebruiker bestaat en er een e-mailadres bekend is, is er een herstellink naar je e-mailadres verstuurd."

    if not rows:
        return jsonify({"status": "success", "message": generic_message}), 200

    user_uuid, first_name = rows[0]
    recipient_email = email
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=1)

    try:
        sql_execute(
            "INSERT INTO password_reset_tokens (user_uuid, library, token, expires_at) VALUES (%s, %s, %s, %s)",
            (str(user_uuid), library, token, expires_at),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not recipient_email:
        logger.warning("Wachtwoordherstel aangevraagd voor gebruiker zonder e-mailadres (bibliotheek: %s)", library)
        return jsonify({"status": "success", "message": generic_message}), 200

    reset_url = f"{_base_url()}/reset-password/{token}"

    try:
        send_email(
            PASSWORD_FORGOTTEN_TEMPLATE_ID,
            PASSWORD_FORGOTTEN_SENDER_NAME,
            PASSWORD_FORGOTTEN_SENDER_EMAIL,
            recipient_email,
            first_name=first_name,
            link=reset_url,
            support_email=SUPPORT_EMAIL,
        )
    except Exception:
        logger.exception("Kon password-forgotten e-mail niet versturen")
        return jsonify({"status": "fail", "message": "Kon de herstellink niet per e-mail versturen. Probeer het later opnieuw."}), 502

    return jsonify({"status": "success", "message": generic_message}), 200


@csrf.exempt
@limiter.limit("5 per 10 minutes")
@api_routes.route("/api/reset-password", methods=["POST"])
def reset_password():
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()
    new_password = data.get("password") or ""

    if not token or not new_password:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    if len(new_password) < 8:
        return jsonify({"status": "fail", "message": "Wachtwoord moet minimaal 8 tekens bevatten"}), 400

    try:
        rows = sql_command(
            "SELECT user_uuid, library, expires_at FROM password_reset_tokens WHERE token = %s",
            (token,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Ongeldige of verlopen herstelcode"}), 400

    user_uuid, library, expires_at = rows[0]

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expires_at:
        return jsonify({"status": "fail", "message": "Herstelcode is verlopen"}), 400

    hashed = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET hashed_password = %s, use_password = TRUE WHERE uuid = %s").format(
                users_table(library)
            ),
            (hashed, str(user_uuid)),
        )
        sql_execute(
            "DELETE FROM password_reset_tokens WHERE token = %s",
            (token,),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Wachtwoord succesvol gewijzigd. Je kunt nu inloggen."}), 200


@api_routes.route("/api/books", methods=["POST"])
def create_book():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    genre = (data.get("genre") or "").strip() or None
    code_override = (data.get("code") or "").strip() or None
    if not name:
        return jsonify({"status": "fail", "message": "Titel is verplicht"}), 400

    code = None
    code_system = "genre"
    custom_prefix = None
    try:
        rows = sql_command("SELECT book_code_system, book_code_custom_prefix FROM all_dbs WHERE name_db = %s", (library,))
        if rows and rows[0][0]:
            code_system = rows[0][0]
            custom_prefix = rows[0][1]
    except psycopg.Error:
        pass

    if code_system == "custom":
        code = code_override
    elif code_system == "custom_prefix" and custom_prefix:
        prefix = normalize_code(custom_prefix)
        if prefix:
            code = f"{prefix}{next_code(books_table(library), prefix)}"
    elif genre:
        if code_system == "initials":
            prefix = initials_code(name.split()[0] if name else "", name.split()[-1] if name and len(name.split()) > 1 else name.split()[0] if name else "")
            code = f"{prefix}{next_code(books_table(library), prefix)}"
        else:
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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek toegevoegd"}), 200


@api_routes.route("/api/books/<book_uuid>", methods=["POST"])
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

        code_system = "genre"
        custom_prefix = None
        try:
            rs = sql_command("SELECT book_code_system, book_code_custom_prefix FROM all_dbs WHERE name_db = %s", (library,))
            if rs and rs[0][0]:
                code_system = rs[0][0]
                custom_prefix = rs[0][1]
        except psycopg.Error:
            pass

        queries = []
        if old_genre != new_genre:
            if old_genre:
                queries.append((sql.SQL("UPDATE {0} SET number_of_books = number_of_books - 1 WHERE name = %s").format(genres_table(library)), (old_genre,)))
            if new_genre:
                queries.append((sql.SQL("UPDATE {0} SET number_of_books = number_of_books + 1 WHERE name = %s").format(genres_table(library)), (new_genre,)))

            code = code_override
            if not code:
                if code_system == "custom":
                    code = None
                elif code_system == "custom_prefix" and custom_prefix:
                    prefix = normalize_code(custom_prefix)
                    if prefix:
                        code = f"{prefix}{next_code(books_table(library), prefix)}"
                elif new_genre:
                    if code_system == "initials":
                        prefix = initials_code(new_name.split()[0] if new_name else "", new_name.split()[-1] if new_name and len(new_name.split()) > 1 else new_name.split()[0] if new_name else "")
                        code = f"{prefix}{next_code(books_table(library), prefix)}"
                    else:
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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek bewerkt"}), 200


@api_routes.route("/api/books/<book_uuid>", methods=["DELETE"])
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
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Boek verwijderd"}), 200


@csrf.exempt
@api_routes.route("/api/import/books", methods=["POST"])
def import_books():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT name, uuid FROM {0}").format(books_table(library))
        )
        existing_map = {r[0].lower(): r[1] for r in existing_rows}

        genre_rows = sql_command(
            sql.SQL("SELECT name, code FROM {0}").format(genres_table(library))
        )
        genre_codes = {r[0]: r[1] for r in genre_rows}

        replace_updates = []
        new_items = []
        for item in items:
            name = (item.get("name") or "").strip()
            genre = (item.get("genre") or "").strip() or None
            if not name:
                continue

            if name.lower() in existing_map:
                if mode == "replace":
                    replace_updates.append((genre, existing_map[name.lower()]))
                    updated += 1
                else:
                    conflicts.append(name)
                continue

            new_items.append((name, genre))
            existing_map[name.lower()] = None

        prefixes = {normalize_code(genre) for _n, genre in new_items if genre}
        prefixes.discard(None)
        counters = next_code_counters(books_table(library), prefixes)

        inserts = []
        genre_increments = {}
        for name, genre in new_items:
            code = None
            if genre:
                prefix = genre_codes.get(genre) or normalize_code(genre)
                if prefix:
                    code = bump_code_counter(counters, prefix)
                    genre_increments[genre] = genre_increments.get(genre, 0) + 1
            inserts.append((name, genre, code))

        steps = []
        if replace_updates:
            steps.append(
                (sql.SQL("UPDATE {0} SET genre = %s WHERE uuid = %s").format(books_table(library)), replace_updates)
            )
        if inserts:
            steps.append(
                (sql.SQL("INSERT INTO {0} (name, genre, state, code) VALUES (%s, %s, 'available', %s)").format(books_table(library)), inserts)
            )
        if genre_increments:
            steps.append(
                (
                    sql.SQL("UPDATE {0} SET number_of_books = number_of_books + %s WHERE name = %s").format(genres_table(library)),
                    [(count, name) for name, count in genre_increments.items()],
                )
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    parts = []
    if added: parts.append(f"{added} toegevoegd")
    if updated: parts.append(f"{updated} bijgewerkt")
    return jsonify({
        "status": "success",
        "message": ", ".join(parts) if parts else "Niets gewijzigd",
        "conflicts": conflicts,
        "added": added,
        "updated": updated,
    }), 200


@csrf.exempt
@api_routes.route("/api/import/users", methods=["POST"])
def import_users():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT {0}, uuid FROM {1}").format(full_name_sql(), users_table(library))
        )
        existing_map = {r[0].lower(): r[1] for r in existing_rows}

        email_rows = sql_command(
            sql.SQL("SELECT LOWER(TRIM(email)), uuid FROM {0} WHERE email IS NOT NULL AND TRIM(email) <> ''").format(users_table(library))
        )
        email_owner = {r[0]: r[1] for r in email_rows}
        seen_emails = set()

        replace_updates = []
        new_items = []
        for item in items:
            first_name = (item.get("first_name") or "").strip()
            middle_name = (item.get("middle_name") or "").strip() or None
            last_name = (item.get("last_name") or "").strip()
            role = (item.get("role") or "user").strip()
            email = _normalize_email(item.get("email"))

            if not first_name or not last_name:
                continue

            if email and not _is_valid_email(email):
                conflicts.append(f"{first_name} {last_name}")
                continue

            full = f"{first_name} {middle_name or ''} {last_name}".strip().lower()
            if role not in ("user", "admin", "co-owner", "owner"):
                role = "user"

            target_uuid = existing_map.get(full) if mode == "replace" else None
            email_blocked = False
            if email:
                owner_uuid = email_owner.get(email)
                if owner_uuid is not None and (target_uuid is None or str(owner_uuid) != str(target_uuid)):
                    email_blocked = True
                elif owner_uuid is None and email in seen_emails:
                    email_blocked = True
            if email_blocked:
                conflicts.append(f"{first_name} {last_name}")
                continue
            if email:
                seen_emails.add(email)

            if full in existing_map:
                if mode == "replace":
                    replace_updates.append((first_name, middle_name, last_name, role, email, existing_map[full]))
                    updated += 1
                else:
                    conflicts.append(f"{first_name} {last_name}")
                continue

            new_items.append((first_name, middle_name, last_name, role, email))
            existing_map[full] = None

        prefixes = {initials_code(first, last) for first, _m, last, _r, _e in new_items}
        counters = next_code_counters(users_table(library), prefixes)

        inserts = [
            (first, middle, last, role, bump_code_counter(counters, initials_code(first, last)), email)
            for first, middle, last, role, email in new_items
        ]

        steps = []
        if replace_updates:
            steps.append(
                (
                    sql.SQL("UPDATE {0} SET first_name = %s, middle_name = %s, last_name = %s, role = %s, email = COALESCE(%s, email) WHERE uuid = %s").format(users_table(library)),
                    replace_updates,
                )
            )
        if inserts:
            steps.append(
                (
                    sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email) VALUES (%s, %s, %s, %s, FALSE, 'NULL', %s, %s)").format(users_table(library)),
                    inserts,
                )
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Dubbel e-mailadres gevonden tijdens het importeren."}), 409
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    parts = []
    if added: parts.append(f"{added} toegevoegd")
    if updated: parts.append(f"{updated} bijgewerkt")
    return jsonify({
        "status": "success",
        "message": ", ".join(parts) if parts else "Niets gewijzigd",
        "conflicts": conflicts,
        "added": added,
        "updated": updated,
    }), 200


@csrf.exempt
@api_routes.route("/api/import/genres", methods=["POST"])
def import_genres():
    library = session.get("library")
    if not library or not is_privileged():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT name FROM {0}").format(genres_table(library))
        )
        existing_names = {r[0].lower() for r in existing_rows}

        replace_updates = []
        inserts = []
        for item in items:
            name = (item.get("name") or "").strip()
            code = normalize_code(item.get("code"))
            if not name:
                continue

            if name.lower() in existing_names:
                if mode == "replace":
                    replace_updates.append((code, name.lower()))
                    updated += 1
                else:
                    conflicts.append(name)
                continue

            inserts.append((name, code))
            existing_names.add(name.lower())

        steps = []
        if replace_updates:
            steps.append(
                (sql.SQL("UPDATE {0} SET code = %s WHERE LOWER(name) = %s").format(genres_table(library)), replace_updates)
            )
        if inserts:
            steps.append(
                (sql.SQL("INSERT INTO {0} (name, number_of_books, code) VALUES (%s, 0, %s)").format(genres_table(library)), inserts)
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except psycopg.Error as e:
        logger.exception("Database error")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    parts = []
    if added: parts.append(f"{added} toegevoegd")
    if updated: parts.append(f"{updated} bijgewerkt")
    return jsonify({
        "status": "success",
        "message": ", ".join(parts) if parts else "Niets gewijzigd",
        "conflicts": conflicts,
        "added": added,
        "updated": updated,
    }), 200
