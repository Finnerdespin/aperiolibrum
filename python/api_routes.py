import hmac
import bcrypt
import json
import secrets
from uuid import uuid4
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask import Blueprint, jsonify

import github
import dotenv

from python.sql_utils import *
from python.utils import *
from python.utils import _save_session_user
from python.mail import send_email
from python.non_api_routes import csrf
from python.sql_commands import update_reserved_books, expire_reservations, EXPIRE_THROTTLE_SECONDS
from python.loan_notifications import notify_available_reservations, notify_loaned_reservation
from python.bug_reports import build_issue_body, clean_text, resolve_labels
from python.achievements import (
    ACHIEVEMENT_BY_KEY,
    award_welcome,
    award_after_lending,
    award_after_reservation,
    award_after_return,
    sync_badge_achievement,
    award,
    revoke,
    add_xp_log,
    total_xp,
    get_level_progress,
    add_xp_boost,
    get_active_boost,
    roll_login_boost,
    award_loan_xp,
)

api_routes = Blueprint("api_routes", __name__)
logger = logging.getLogger(__name__)
limiter = Limiter(key_func=get_remote_address, default_limits=["120 per minute"], storage_uri="memory://")
dotenv.load_dotenv()

# LOGIN VARS
FAILED_LOGIN_MAX = 10
FAILED_LOGIN_LOCK_MINUTES = 5
LOGIN_CODE_LENGTH = 6
LOGIN_CODE_EXPIRY_MINUTES = 10

# RESERVATION VARS
RESERVATION_MAX_MISSED = 5
RESERVATION_MAX_ACTIVE = 5
RESERVATION_HOLD_DAYS = 7
LIBRARY_SESSION_MAX_AGE_DAYS = 30

# MAIL VARS
WELCOME_MAIL_TEMPLATE_ID = "welcome-email"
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
VERIFY_LINK_EXPIRY_DAYS = 7


# GITHUB VARS
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
g = github.Github(GITHUB_TOKEN)
REPO_NAME = "Finnerdespin/aperiolibrum"

@api_routes.route("/robots.txt")
def robot_rules():
    rules = "User-agent: *\nDisallow: /api/"
    return rules, 200, {"Content-Type": "text/plain"}


@csrf.exempt
@api_routes.route("/api/demo/books")
def demo_books():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"status": "success", "books": []})
    try:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = 'SELECT name, genre, state FROM public.demo_books WHERE name ILIKE %s ESCAPE \'\\\' ORDER BY name LIMIT 15'
        rows = sql_command(query, ("%" + escaped + "%",))
        books = [{"name": r[0], "genre": r[1], "state": r[2]} for r in rows]
    except Exception:
        logger.exception("Database error bij demo_books")
        books = []
    return jsonify({"status": "success", "books": books})


@csrf.exempt
@api_routes.route("/api/libraries", methods=["GET"])
def list_libraries():
    try:
        rows = sql_command("SELECT name_db FROM all_dbs WHERE COALESCE(hidden, FALSE) = FALSE ORDER BY name_db")
        return jsonify({"status": "success", "libraries": [r[0] for r in rows]}), 200
    except Exception:
        logger.exception("Database error bij list_libraries")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/settings/discord-webhook", methods=["POST"])
def save_discord_webhook():
    library = session.get("library")
    if not library or not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    webhook_url = (data.get("webhook_url") or "").strip()

    if webhook_url and not re.match(r"https://discord\.com/api/webhooks/\d+/.+", webhook_url):
        return jsonify({"status": "fail", "message": "This does not look like a valid Discord webhook URL"}), 400

    try:
        sql_execute(
            "UPDATE all_dbs SET discord_webhook = %s WHERE name_db = %s",
            (webhook_url or None, library),
        )
        return jsonify({"status": "success", "message": "Settings saved"}), 200
    except Exception:
        logger.exception("Database error bij save_discord_webhook")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/settings/book-code-system", methods=["POST"])
def save_book_code_system():
    library = session.get("library")
    if not library or not is_allowed_to("co-owner"):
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
        return jsonify({"status": "success", "message": "Codesysteem opgeslagen"}), 200
    except Exception:
        logger.exception("Database error bij save_book_code_system")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@api_routes.route("/api/settings/email-suffix", methods=["POST"])
def save_email_suffix():
    library = session.get("library")
    if not library or not is_allowed_to("co-owner"):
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
        return jsonify({"status": "success", "message": "E-mailsuffix opgeslagen"}), 200
    except Exception:
        logger.exception("Database error bij save_email_suffix")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/form-handlers/login/1", methods=["POST"])
@limiter.limit("10 per minute")
def login_form_handler_1():
    name_db = request.form.get("name_db")

    if not name_db:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command("SELECT 1 FROM all_dbs WHERE name_db = %s", (name_db,))
        if not rows:
            return jsonify({"status": "fail", "message": "Bibliotheek niet gevonden"}), 401

        token = str(uuid4())
        query = """
            WITH new_session AS (
                INSERT INTO library_sessions (token, name_db) VALUES (%s, %s)
            )
            DELETE FROM library_sessions 
            WHERE created_at < now() - (%s * INTERVAL '1 day');
        """
        sql_execute(query, (token, name_db, LIBRARY_SESSION_MAX_AGE_DAYS))

        session["library"] = name_db
        return jsonify({"status": "success", "library": name_db, "token": token}), 200

    except Exception:
        logger.exception("Database error bij login_form_handler_1")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/form-handlers/login/session", methods=["POST"])
def login_session():
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()

    if not token:
        return jsonify({"status": "fail", "message": "Geen sessie opgegeven"}), 400

    try:
        results = sql_transaction([
            ("DELETE FROM library_sessions WHERE created_at < now() - make_interval(days => %s)", (LIBRARY_SESSION_MAX_AGE_DAYS,)),
            ("SELECT name_db, user_name FROM library_sessions WHERE token = %s", (token,)),
        ])
        rows = results[1]

        if not rows:
            return jsonify({"status": "fail", "message": "Sessie verlopen of ongeldig"}), 401

        session["library"] = rows[0][0]
        result = {"status": "success", "library": rows[0][0]}
        if rows[0][1]:
            result["user_name"] = rows[0][1]
        return jsonify(result), 200

    except Exception:
        logger.exception("Database error bij login_session")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


def _find_super_owner_emails():
    """Zoekt in alle bibliotheken naar accounts met de rol super_owner."""
    emails = []
    try:
        libs = [r[0] for r in sql_command(sql.SQL("SELECT name_db FROM all_dbs ORDER BY name_db"))]
    except Exception:
        logger.exception("Kon bibliotheken niet ophalen")
        return emails

    for lib in libs:
        try:
            query = sql.SQL("SELECT email FROM {0} WHERE role = 'super_owner' AND email IS NOT NULL").format(
                find_table("db_users", lib)
            )
            rows = sql_command(query)
            emails.extend(r[0] for r in rows if r[0])
        except Exception:
            logger.exception("Kon super-owners van %s niet ophalen", lib)

    if not emails:
        emails = ["finn.rijnhout@gmail.com"]
    return emails


def _ensure_verify_links_table():
    """Maakt de tabel voor verificatielinks idempotent aan."""
    sql_execute(
        """
        CREATE TABLE IF NOT EXISTS public.verify_links (
            token TEXT PRIMARY KEY,
            library TEXT NOT NULL,
            user_uuid UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            used_at TIMESTAMPTZ,
            expires_at TIMESTAMPTZ NOT NULL
        )
        """
    )


def _notify_verification_success(person_name, library):
    """Mailt alle super-owners dat iemand succesvol heeft ingelogd via hun verificatielink."""
    now = datetime.now().strftime("%d-%m-%Y om %H:%M:%S")

    def _send():
        for email in _find_super_owner_emails():
            try:
                send_email("super-owner-mail", "Meldingen | AperioLibrum", "notifications@aperiolibrum.com", email, user=person_name, first_name="Super Owner", timestamp=now)
            except Exception:
                logger.exception("Kon verificatie-mail niet versturen")

    threading.Thread(target=_send, name="verification-alert", daemon=True).start()


def _check_credentials(library, email, password):
    """Authenticatieketen gedeeld door de login-endpoints."""
    try:
        query = sql.SQL("SELECT uuid, {0}, role, is_beta_tester, can_report, hashed_password, failed_login_attempts, locked_until FROM {1} WHERE LOWER(TRIM(email)) = %s LIMIT 1").format(
            full_name_sql(),
            find_table("db_users", library),
        )
        rows = sql_command(query, (email,))
    except Exception:
        logger.exception("Database error bij _check_credentials")
        return None, (jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401)

    if not rows:
        return None, (jsonify({"status": "fail", "message": "Inloggen mislukt. Check de inloggegevens."}), 401)

    user_uuid, full_name, role, is_beta_tester, can_report, hashed_password, failed_attempts, locked_until = rows[0]

    now = datetime.now(timezone.utc)
    if locked_until:
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if now < locked_until:
            remaining = int((locked_until - now).total_seconds() / 60) + 1
            return None, (jsonify({"status": "fail", "message": f"Account geblokkeerd. Probeer over {remaining} minuut(en) opnieuw."}), 429)

    has_password = hashed_password is not None and str(hashed_password).strip() not in ("", "NULL")
    if not has_password:
        return None, (jsonify({"status": "fail", "message": "Dit account heeft nog geen wachtwoord. Voltooi eerst je registratie."}), 401)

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
            update_q = sql.SQL("UPDATE {0} SET failed_login_attempts = %s, locked_until = %s WHERE uuid = %s").format(
                find_table("db_users", library)
            )
            sql_execute(update_q, (new_attempts, new_locked, user_uuid))
        except Exception:
            logger.exception("Database error bij het updaten van failed attempts")

        if new_locked:
            return None, (jsonify({"status": "fail", "message": f"Te veel mislukte pogingen. Account geblokkeerd voor {FAILED_LOGIN_LOCK_MINUTES} minuten."}), 429)
        return None, (jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je wachtwoord."}), 401)

    try:
        reset_q = sql.SQL("UPDATE {0} SET failed_login_attempts = 0, locked_until = NULL WHERE uuid = %s").format(
            find_table("db_users", library)
        )
        sql_execute(reset_q, (user_uuid,))
    except Exception:
        logger.exception("Database error bij resetten failed attempts")

    return rows[0], None


@csrf.exempt
@api_routes.route("/api/form-handlers/login/2", methods=["POST"])
@limiter.limit("10 per minute")
def login_form_handler_2():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    email = normalize_email(data.get("email"))
    password = data.get("password") or ""

    if not library or not email:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    user, fail = _check_credentials(library, email, password)
    if fail:
        response, status = fail
        return response, status

    user_uuid, full_name, role, is_beta_tester, can_report = user[0], user[1], user[2], bool(user[3]), bool(user[4])
    session.clear()
    session["library"] = library
    session["user"] = str(user_uuid)
    session["user_name"] = full_name
    session["user_role"] = role
    session["is_beta"] = is_beta_tester or library_beta_always_on(library)
    session["can_report"] = can_report

    award_welcome(library, user_uuid)
    granted = roll_login_boost(library, user_uuid)
    if granted:
        session["pending_xp_boost"] = granted

    return jsonify({"status": "success", "user": full_name, "role": role}), 200


@api_routes.route("/api/secret/members")
def secret_members():
    if session.get("user_role") != "super_owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    library = (request.args.get("library") or "").strip()
    if not library:
        return jsonify({"status": "fail", "message": "Geen bibliotheek opgegeven"}), 400

    try:
        query = sql.SQL("SELECT uuid, {0}, hashed_password, can_report FROM {1} ORDER BY last_name NULLS LAST, first_name").format(
            full_name_sql(),
            find_table("db_users", library),
        )
        rows = sql_command(query)
        members = [
            {
                "uuid": str(r[0]),
                "name": r[1],
                "has_password": bool(r[2] and str(r[2]).strip() not in ("", "NULL")),
                "can_report": bool(r[3]),
            }
            for r in rows
        ]
        return jsonify({"status": "success", "members": members})
    except Exception:
        logger.exception("Database error bij secret_members")
        return jsonify({"status": "fail", "message": "Onbekende bibliotheek"}), 400


@csrf.exempt
@api_routes.route("/api/secret/generate-link", methods=["POST"])
@limiter.limit("30 per minute")
def secret_generate_link():
    if session.get("user_role") != "super_owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        query = sql.SQL("SELECT uuid, hashed_password FROM {0} WHERE uuid = %s").format(find_table("db_users", library))
        rows = sql_command(query, (user_uuid,))

        if not rows:
            return jsonify({"status": "fail", "message": "Persoon niet gevonden"}), 404

        hp = rows[0][1]
        if not hp or str(hp).strip() in ("", "NULL"):
            return jsonify({"status": "fail", "message": "Dit account heeft geen wachtwoord en kan niet inloggen."}), 400

        _ensure_verify_links_table()
        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(days=VERIFY_LINK_EXPIRY_DAYS)

        sql_execute(
            "INSERT INTO public.verify_links (token, library, user_uuid, expires_at) VALUES (%s, %s, %s, %s)",
            (token, library, user_uuid, expires),
        )

        origin = request.host_url.rstrip("/")
        return jsonify({"status": "success", "url": f"{origin}/secret_settings/{token}", "expires_days": VERIFY_LINK_EXPIRY_DAYS})

    except Exception:
        logger.exception("Database error bij secret_generate_link")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/secret/can-report", methods=["POST"])
@limiter.limit("30 per minute")
def secret_can_report():
    """Laat de super_eigenaar per gebruiker van elke bibliotheek can_report wisselen."""
    if session.get("user_role") != "super_owner":
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    value = bool(data.get("value"))

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        query = sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("db_users", library))
        rows = sql_command(query, (user_uuid,))
        if not rows:
            return jsonify({"status": "fail", "message": "Persoon niet gevonden"}), 404

        update_q = sql.SQL("UPDATE {0} SET can_report = %s WHERE uuid = %s").format(find_table("db_users", library))
        sql_execute(update_q, (value, user_uuid))

        return jsonify({"status": "success", "can_report": value})
    except Exception:
        logger.exception("Database error bij secret_can_report")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/secret/verify-login", methods=["POST"])
@limiter.limit("10 per minute")
def secret_verify_login():
    data = request.get_json(silent=True) or {}
    token = (data.get("token") or "").strip()
    email = normalize_email(data.get("email"))
    password = data.get("password") or ""

    if not token or not email:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        trows = sql_command(
            "SELECT library, user_uuid, used_at, expires_at FROM public.verify_links WHERE token = %s",
            (token,),
        )
        if not trows:
            return jsonify({"status": "fail", "message": "Deze link bestaat niet (meer)."}), 404

        t_library, t_user_uuid, used_at, expires_at = trows[0]

        now = datetime.now(timezone.utc)
        if used_at is not None:
            return jsonify({"status": "fail", "message": "Deze link is al gebruikt."}), 410

        exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
        if now > exp:
            return jsonify({"status": "fail", "message": "Deze link is verlopen."}), 410

        user, fail = _check_credentials(t_library, email, password)
        if fail:
            response, status = fail
            return response, status

        user_uuid, full_name, role, is_beta_tester, can_report = user[0], user[1], user[2], bool(user[3]), bool(user[4])
        if str(user_uuid) != str(t_user_uuid):
            return jsonify({"status": "fail", "message": "Dit account hoort niet bij deze verificatielink."}), 403

        sql_execute("UPDATE public.verify_links SET used_at = now() WHERE token = %s", (token,))

        session.clear()
        session["library"] = t_library
        session["user"] = str(user_uuid)
        session["user_name"] = full_name
        session["user_role"] = role
        session["is_beta"] = is_beta_tester or library_beta_always_on(t_library)
        session["can_report"] = can_report
        _notify_verification_success(full_name, t_library)

        award_welcome(t_library, str(t_user_uuid))
        granted = roll_login_boost(t_library, str(t_user_uuid))
        if granted:
            session["pending_xp_boost"] = granted

        return jsonify({"status": "success", "user": full_name, "role": role}), 200

    except Exception:
        logger.exception("Database error bij secret_verify_login")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/register/start", methods=["POST"])
@limiter.limit("3 per 10 minutes")
def register_start():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    token = (data.get("token") or "").strip()
    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    email = normalize_email(data.get("email"))

    if not library or not first_name or not last_name or not email:
        return jsonify({"status": "fail", "message": "Vul je voornaam, achternaam en e-mailadres in."}), 400
    if len(first_name) > 60 or len(last_name) > 60:
        return jsonify({"status": "fail", "message": "De ingevulde naam is te lang."}), 400
    if not is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres."}), 400

    try:
        suffix = load_email_suffix(library)
        if not email_allowed(email, suffix):
            return jsonify({"status": "fail", "message": suffix_rejected_message(suffix)}), 403

        user_table = find_table("db_users", library)

        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(user_table, prefix)}"

        query = sql.SQL("""
            INSERT INTO {table} (first_name, last_name, role, use_password, hashed_password, code, email)
            VALUES (%s, %s, 'user', FALSE, 'NULL', %s, %s)
            RETURNING uuid, {name_sql};
        """).format(
            table=user_table,
            name_sql=full_name_sql()
        )

        rows = sql_command(query, (first_name, last_name, code, email))
        if not rows:
            return jsonify({"status": "fail", "message": "Kon het account niet aanmaken."}), 500

        user_uuid, full_name = rows[0]

        award_welcome(library, user_uuid)

        if token:
            _save_session_user(library, full_name, token)

        send_login_code(library, user_uuid, full_name, email)
        return jsonify({"status": "code_sent", "user_uuid": str(user_uuid), "name": full_name}), 200

    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres. Log in met je wachtwoord."}), 409
    except Exception:
        logger.exception("Database of systeemfout tijdens registratie")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/login/first-code", methods=["POST"])
@limiter.limit("3 per 10 minutes")
def login_first_code():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()

    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        query = sql.SQL("SELECT first_login_done, {0}, email FROM {1} WHERE uuid = %s").format(
            full_name_sql(), find_table("db_users", library)
        )
        rows = sql_command(query, (user_uuid,))

        if not rows:
            return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

        first_login_done, full_name, recipient_email = rows[0]

        if first_login_done:
            return jsonify({"status": "fail", "message": "Dit is niet de eerste keer"}), 403

        if not recipient_email:
            return jsonify({"status": "fail", "message": "Er is geen e-mailadres bekend voor dit account. Vraag de beheerder om dit toe te voegen."}), 400

        send_login_code(library, user_uuid, full_name, recipient_email)
        return jsonify({"status": "success"}), 200

    except Exception:
        logger.exception("Fout bij versturen van first-login-code")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/login/check-code", methods=["POST"])
@limiter.limit("5 per minute")
def login_check_code():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    code = (data.get("code") or "").strip()

    if not library or not user_uuid or not code:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    ip = client_ip()

    try:
        now = datetime.now(timezone.utc)
        expire_q = sql.SQL(
            "UPDATE {0} SET login_code = NULL, login_code_ip = NULL, login_code_expires_at = NULL "
            "WHERE uuid = %s AND login_code = %s AND login_code_expires_at > now() "
            "RETURNING role, is_beta_tester, can_report, login_code_ip"
        ).format(find_table("db_users", library))
        result = sql_command(expire_q, (user_uuid, code))

        if not result:
            existing = sql_command(
                sql.SQL("SELECT login_code, login_code_ip, login_code_expires_at FROM {0} WHERE uuid = %s").format(
                    find_table("db_users", library)
                ),
                (user_uuid,),
            )
            if not existing or not existing[0][0]:
                return jsonify({"status": "fail", "message": "Geen code aangevraagd"}), 400
            stored_code, stored_ip, expires_at = existing[0]
            if expires_at and expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at and now > expires_at:
                return jsonify({"status": "fail", "message": "Code verlopen"}), 401
            return jsonify({"status": "fail", "message": "Ongeldige code"}), 401

        role, is_beta_tester, can_report, stored_ip = result[0][0], result[0][1], result[0][2], result[0][3]

        if ip_network_prefix(stored_ip) != ip_network_prefix(ip):
            return jsonify({"status": "fail", "message": "Code is aangevraagd vanaf een ander netwerk. Vraag een nieuwe code."}), 401

        name_query = sql.SQL("SELECT {0} FROM {1} WHERE uuid = %s").format(
            full_name_sql(), find_table("db_users", library)
        )
        name_rows = sql_command(name_query, (user_uuid,))
        full_name = name_rows[0][0] if name_rows else ""

        session.clear()
        session["library"] = library
        session["user"] = user_uuid
        session["user_name"] = full_name
        session["user_role"] = role
        session["is_beta"] = bool(is_beta_tester) or library_beta_always_on(library)
        session["can_report"] = bool(can_report)

        hashed_q = sql.SQL("SELECT hashed_password FROM {0} WHERE uuid = %s").format(find_table("db_users", library))
        hp_rows = sql_command(hashed_q, (user_uuid,))
        hashed_password = hp_rows[0][0] if hp_rows else None
        has_password = hashed_password is not None and str(hashed_password).strip() not in ("", "NULL")

        award_welcome(library, user_uuid)
        granted = roll_login_boost(library, user_uuid)
        if granted:
            session["pending_xp_boost"] = granted

        return jsonify({"status": "success", "role": role, "has_password": has_password}), 200

    except Exception:
        logger.exception("Database error bij login_check_code")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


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
        update_q = sql.SQL("UPDATE {0} SET hashed_password = %s, use_password = TRUE, first_login_done = TRUE WHERE uuid = %s").format(
            find_table("db_users", library)
        )
        sql_execute(update_q, (hashed, user_uuid))

        try:
            query = sql.SQL("SELECT first_name, email FROM {0} WHERE uuid = %s").format(find_table("db_users", library))
            rows = sql_command(query, (user_uuid,))
            if rows and rows[0][1]:
                send_email(
                    WELCOME_MAIL_TEMPLATE_ID,
                    WELCOME_MAIL_SENDER_NAME,
                    WELCOME_MAIL_SENDER_EMAIL,
                    rows[0][1],
                    first_name=rows[0][0] or "",
                    library_name=library,
                    login_url=f"{base_url()}/login/",
                    support_mail=SUPPORT_EMAIL,
                )
        except Exception:
            logger.exception("Kon welcome-mail niet versturen")

        return jsonify({"status": "success", "message": "Wachtwoord ingesteld"}), 200

    except Exception:
        logger.exception("Database error bij login_set_password")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/session/notify-boost", methods=["POST"])
@limiter.limit("60 per minute")
def notify_session_boost():
    """Haalt de login-boost-aankondiging uit de sessie zodat de banner maar één keer getoond wordt."""
    granted = session.pop("pending_xp_boost", None)
    return jsonify({"status": "success", "multiplier": granted}), 200


@api_routes.route("/api/members", methods=["POST"])
def create_member():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    first_name = (data.get("first_name") or "").strip()
    middle_name = (data.get("middle_name") or "").strip() or None
    last_name = (data.get("last_name") or "").strip()
    new_role = (data.get("role") or "user").strip()
    email = (data.get("email") or "").strip() or None

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400
    if email and not is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres"}), 400

    email = normalize_email(email)
    if new_role not in ("user", "leerkracht", "admin", "co-owner", "owner"):
        return jsonify({"status": "fail", "message": "Ongeldige rol"}), 400
    if new_role in ("admin", "co-owner", "owner") and not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Alleen de eigenaar of co-eigenaar kan deze rol toekennen"}), 403

    try:
        suffix = load_email_suffix(library)
        if email:
            if not email_allowed(email, suffix):
                return jsonify({"status": "fail", "message": suffix_rejected_message(suffix)}), 400
            if email_conflict(library, email):
                return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409

        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(find_table('db_users', library), prefix)}"

        query = sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email) VALUES (%s, %s, %s, %s, FALSE, 'NULL', %s, %s)").format(
            find_table("db_users", library)
        )
        sql_execute(query, (first_name, middle_name, last_name, new_role, code, email))

        return jsonify({"status": "success", "message": "Lid toegevoegd"}), 200

    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409
    except Exception:
        logger.exception("Database error bij create_member")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/members/<user_uuid>/achievements/<achievement_key>", methods=["POST", "DELETE"])
@limiter.limit("20 per minute")
def manage_member_achievement(user_uuid, achievement_key):
    """Laat de eigenaar of super-eigenaar prestaties toekennen of intrekken."""
    library = session.get("library")
    if not library or not is_allowed_to("owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    if achievement_key not in ACHIEVEMENT_BY_KEY:
        return jsonify({"status": "fail", "message": "Onbekende prestatie"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404

        if request.method == "POST":
            award(library, user_uuid, [achievement_key])
            sync_badge_achievement(library, user_uuid)
            return jsonify({"status": "success", "message": "Prestatie toegekend"}), 200

        revoke(library, user_uuid, [achievement_key])
        return jsonify({"status": "success", "message": "Prestatie ingetrokken"}), 200
    except Exception:
        logger.exception("Database error bij manage_member_achievement")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/members/<user_uuid>/xp", methods=["POST"])
@limiter.limit("20 per minute")
def manage_member_xp(user_uuid):
    """Laat de eigenaar of super-eigenaar XP toevoegen of afnemen."""
    library = session.get("library")
    if not library or not is_allowed_to("owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    try:
        amount = int(data.get("amount"))
    except (TypeError, ValueError):
        return jsonify({"status": "fail", "message": "Ongeldig XP-bedrag"}), 400
    if amount == 0 or not (-1000 <= amount <= 1000):
        return jsonify({"status": "fail", "message": "Bedrag moet niet-nul zijn en tussen -1000 en 1000 liggen."}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404

        add_xp_log(library, user_uuid, amount, "handmatig")
        progress = get_level_progress(total_xp(library, user_uuid))
        return jsonify({
            "status": "success",
            "message": "XP toegevoegd" if amount > 0 else "XP ingetrokken",
            "progress": progress,
        }), 200
    except Exception:
        logger.exception("Database error bij manage_member_xp")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/members/<user_uuid>/xp-boost", methods=["POST"])
@limiter.limit("20 per minute")
def manage_member_xp_boost(user_uuid):
    """Laat de eigenaar of super-eigenaar een XP-boost aan een lid geven."""
    library = session.get("library")
    if not library or not is_allowed_to("owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    try:
        multiplier = int(data.get("multiplier"))
    except (TypeError, ValueError):
        return jsonify({"status": "fail", "message": "Ongeldige multiplier"}), 400
    if not (2 <= multiplier <= 10):
        return jsonify({"status": "fail", "message": "Multiplier moet tussen 2 en 10 liggen."}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404

        new_mult = add_xp_boost(library, user_uuid, multiplier, "handmatig")
        active = get_active_boost(library, user_uuid)
        progress = get_level_progress(total_xp(library, user_uuid))
        return jsonify({
            "status": "success",
            "message": "XP-boost toegekend",
            "multiplier": new_mult,
            "expires_at": active["expires_at"].isoformat() if active else None,
            "progress": progress,
        }), 200
    except Exception:
        logger.exception("Database error bij manage_member_xp_boost")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500



@csrf.exempt
@api_routes.route("/api/members/<user_uuid>/password/change", methods=["POST"])
@limiter.limit("5 per 10 minutes")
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
            sql.SQL("SELECT hashed_password FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
    except Exception:
        logger.exception("Database error bij change_member_password")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not rows:
        return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

    hashed = rows[0][0]
    if not hashed or str(hashed).strip() in ("", "NULL"):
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
            sql.SQL("UPDATE {0} SET hashed_password = %s WHERE uuid = %s").format(find_table("db_users", library)),
            (new_hashed, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij update hashed_password")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("password_changed", library=library, user_uuid=user_uuid,
              user_name=session.get("user_name"))

    return jsonify({"status": "success", "message": "Wachtwoord gewijzigd"}), 200


@api_routes.route("/api/members/<user_uuid>/info", methods=["POST"])
def update_member_info(user_uuid):
    """Wijzigt naam en/of code van een lid. Toegestaan voor owner, co-owner en admin."""
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    first_name = (data.get("first_name") or "").strip()
    middle_name = (data.get("middle_name") or "").strip() or None
    last_name = (data.get("last_name") or "").strip()
    code = normalize_code(data.get("code"))
    email = (data.get("email") or "").strip() or None

    if not first_name or not last_name:
        return jsonify({"status": "fail", "message": "Voor- en achternaam zijn verplicht"}), 400
    if email and not is_valid_email(email):
        return jsonify({"status": "fail", "message": "Ongeldig e-mailadres"}), 400
    email = normalize_email(email)

    try:
        suffix = load_email_suffix(library)
        if email:
            if not email_allowed(email, suffix):
                return jsonify({"status": "fail", "message": suffix_rejected_message(suffix)}), 400
            if email_conflict(library, email, exclude_uuid=user_uuid):
                return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409

        rows = sql_command(
            sql.SQL("SELECT code FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        if not code:
            code = rows[0][0]

        sql_execute(
            sql.SQL("UPDATE {0} SET first_name = %s, middle_name = %s, last_name = %s, code = %s, email = %s WHERE uuid = %s").format(
                find_table("db_users", library)
            ),
            (first_name, middle_name, last_name, code, email, user_uuid),
        )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Er bestaat al een account met dit e-mailadres."}), 409
    except Exception:
        logger.exception("Database error bij update_member_info")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Naam en code bijgewerkt"}), 200


@api_routes.route("/api/members/<user_uuid>/role", methods=["POST"])
def update_member_role(user_uuid):
    """Wijzigt de rol van een lid."""
    library = session.get("library")
    if not library or not (is_allowed_to("co-owner") or is_allowed_to("admin")):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    new_role = (data.get("role") or "").strip()
    if new_role not in ("user", "leerkracht", "admin", "co-owner", "owner"):
        return jsonify({"status": "fail", "message": "Ongeldige rol"}), 400
    if new_role in ("admin", "co-owner", "owner") and not is_allowed_to("co-owner"):
        return jsonify({"status": "fail", "message": "Alleen de eigenaar of co-eigenaar kan deze rol toekennen"}), 403

    try:
        rows = sql_command(
            sql.SQL("SELECT role FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        current_role = rows[0][0]

        if str(session.get("user")) == user_uuid and new_role != current_role:
            return jsonify({"status": "fail", "message": "Je kunt je eigen rol niet wijzigen"}), 400
        if current_role == "super_owner" and not is_allowed_to("super_owner"):
            return jsonify({"status": "fail", "message": "Alleen de super-eigenaar kan deze rol wijzigen"}), 403
        if current_role == "owner" and not is_allowed_to("owner"):
            return jsonify({"status": "fail", "message": "Alleen de eigenaar kan de rol van een eigenaar wijzigen"}), 403

        actor_rank = roles.get(str(session.get("user_role")), 0)
        target_rank = roles.get(str(current_role), 0)
        if actor_rank < target_rank:
            return jsonify({"status": "fail", "message": "Je kunt de rol van een lid met een hogere rol niet wijzigen"}), 403
        if actor_rank < roles.get(new_role, 0):
            return jsonify({"status": "fail", "message": "Je kunt deze rol niet toekennen"}), 403

        sql_execute(
            sql.SQL("UPDATE {0} SET role = %s WHERE uuid = %s").format(find_table("db_users", library)),
            (new_role, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij update_member_role")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("role_changed", library=library, user_uuid=session.get("user"),
              user_name=session.get("user_name"), target_uuid=user_uuid,
              detail=f"new_role={new_role}")

    return jsonify({"status": "success", "message": "Rol bijgewerkt"}), 200


@api_routes.route("/api/members/<user_uuid>/reservations/reset", methods=["POST"])
def reset_member_reservations(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "super_owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET missed_reservations = 0 WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
    except Exception:
        logger.exception("Database error bij reset_member_reservations")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Gemiste reserveringen gereset"}), 200


@api_routes.route("/api/members/<user_uuid>", methods=["DELETE"])
def delete_member(user_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "super_owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if str(session.get("user")) == user_uuid:
        return jsonify({"status": "fail", "message": "Je kunt jezelf niet verwijderen"}), 400

    try:
        target_role_rows = sql_command(
            sql.SQL("SELECT role FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not target_role_rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        if target_role_rows[0][0] == "super_owner" and role != "super_owner":
            return jsonify({"status": "fail", "message": "Alleen de super-eigenaar kan dit lid verwijderen"}), 403

        active = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND returned_at IS NULL").format(
                find_table("loans", library)
            ),
            (user_uuid,),
        )
        if active and active[0][0] > 0:
            return jsonify({"status": "fail", "message": "Deze gebruiker heeft nog openstaande uitleningen"}), 400

        queries = [
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(find_table("loans", library)), (user_uuid,)),
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(find_table("reservations", library)), (user_uuid,)),
            (sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(find_table("db_users", library)), (user_uuid,)),
        ]

        sql_transaction(queries)
        update_reserved_books(library)
    except Exception:
        logger.exception("Database error bij delete_member")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.storage import delete_avatar
    try:
        delete_avatar(user_uuid)
    except Exception:
        logger.exception("Storage delete mislukt bij lid verwijderen")

    from python.audit import log_event
    log_event("member_deleted", library=library, user_uuid=session.get("user"),
              user_name=session.get("user_name"), target_uuid=user_uuid)

    return jsonify({"status": "success", "message": "Lid verwijderd"}), 200


# ---------------------------------------------------------------------------
# GDPR – Gegevensexport (zelfbediening)
# ---------------------------------------------------------------------------

@api_routes.route("/api/me/export", methods=["GET"])
def gdpr_export_my_data():
    """Exporteer alle persoonsgegevens van de ingelogde gebruiker (GDPR-artikel 15)."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        user_rows = sql_command(
            sql.SQL("SELECT first_name, middle_name, last_name, role, email, code, created_at, bio, favorite_book FROM {0} WHERE uuid = %s").format(
                find_table("db_users", library)
            ),
            (user_uuid,),
        )
        if not user_rows:
            return jsonify({"status": "fail", "message": "Gebruiker niet gevonden"}), 404

        u = user_rows[0]
        from python.google_books import parse_stored_favorite
        user_data = {
            "uuid": user_uuid,
            "first_name": u[0], "middle_name": u[1], "last_name": u[2],
            "role": u[3], "email": u[4], "code": u[5],
            "created_at": str(u[6]) if u[6] else None,
            "bio": u[7],
            "favorite_book": parse_stored_favorite(u[8]),
        }

        loan_rows = sql_command(
            sql.SQL("SELECT book_uuid, due_date, returned_at, created_at FROM {0} WHERE user_uuid = %s ORDER BY created_at").format(
                find_table("loans", library)
            ),
            (user_uuid,),
        )
        loans = [{"book_uuid": str(r[0]), "due_date": str(r[1]) if r[1] else None,
                   "returned_at": str(r[2]) if r[2] else None, "created_at": str(r[3]) if r[3] else None}
                  for r in loan_rows]

        res_rows = sql_command(
            sql.SQL("SELECT book_uuid, status, reserved_at, expires_at FROM {0} WHERE user_uuid = %s ORDER BY reserved_at").format(
                find_table("reservations", library)
            ),
            (user_uuid,),
        )
        reservations = [{"book_uuid": str(r[0]), "status": r[1],
                          "reserved_at": str(r[2]) if r[2] else None,
                          "expires_at": str(r[3]) if r[3] else None}
                         for r in res_rows]

        from python.audit import log_event
        log_event("gdpr_export", library=library, user_uuid=user_uuid,
                  user_name=session.get("user_name"))

        return jsonify({"status": "success", "user": user_data, "loans": loans, "reservations": reservations}), 200
    except Exception:
        logger.exception("GDPR export fout")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


# ---------------------------------------------------------------------------
# GDPR – Gegevensverwijdering (zelfbediening, artikel 17)
# ---------------------------------------------------------------------------

@api_routes.route("/api/me/delete", methods=["POST"])
def gdpr_delete_my_data():
    """Verwijder alle persoonsgegevens van de ingelogde gebruiker (GDPR 'right to be forgotten').

    Actieve leningen moeten eerst teruggebracht worden. Daarna worden alle
    sporen geanonimiseerd: naam → 'Verwijderd', email → NULL, wachtwoord → NULL,
    inlogcodes → NULL.
    """
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        active = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND returned_at IS NULL").format(
                find_table("loans", library)
            ),
            (user_uuid,),
        )
        if active and active[0][0] > 0:
            return jsonify({"status": "fail", "message": "Je hebt nog openstaande uitleningen. Breng deze eerst terug."}), 400

        queries = [
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(find_table("loans", library)), (user_uuid,)),
            (sql.SQL("DELETE FROM {0} WHERE user_uuid = %s").format(find_table("reservations", library)), (user_uuid,)),
            (sql.SQL("""UPDATE {0} SET
                first_name = 'Verwijderd', middle_name = NULL, last_name = 'Gebruiker',
                email = NULL, code = NULL, hashed_password = NULL, use_password = FALSE,
                login_code = NULL, login_code_ip = NULL, login_code_expires_at = NULL,
                failed_login_attempts = NULL, locked_until = NULL,
                role = 'user', can_report = FALSE, is_beta_tester = FALSE, avatar_url = NULL,
                bio = NULL, favorite_book = NULL
                WHERE uuid = %s""").format(find_table("db_users", library)), (user_uuid,)),
        ]
        sql_transaction(queries)
        update_reserved_books(library)
    except Exception:
        logger.exception("GDPR delete fout")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.storage import delete_avatar
    try:
        delete_avatar(user_uuid)
    except Exception:
        logger.exception("Storage delete mislukt bij GDPR delete")

    from python.audit import log_event
    log_event("gdpr_delete", library=library, user_uuid=user_uuid,
              user_name=session.get("user_name"))

    session.clear()
    return jsonify({"status": "success", "message": "Je gegevens zijn verwijderd."}), 200


# ---------------------------------------------------------------------------
# Profiel – profielfoto (Supabase Storage, avatar_url = publieke URL) en voorkeuren
# ---------------------------------------------------------------------------

AVATAR_MAX_BASE64_LENGTH = 400_000  # ~300 KB binaire data
AVATAR_ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}
AVATAR_MAX_DIMENSION = 1024


def _validate_avatar_data_url(data_url):
    """Valideert een data-URL en geeft (mime_type, bytes) terug, of (None, None)."""
    if not data_url or not isinstance(data_url, str):
        return None, None
    try:
        header, _, b64 = data_url.partition(";base64,")
        if not header.startswith("data:image/") or not b64:
            return None, None
        mime = header[len("data:"):]
        if len(b64) > AVATAR_MAX_BASE64_LENGTH:
            return None, None
        import base64
        img_bytes = base64.b64decode(b64, validate=True)
    except Exception:
        return None, None
    if not img_bytes:
        return None, None
    try:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(img_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt not in AVATAR_ALLOWED_FORMATS:
                return None, None
            if img.width > AVATAR_MAX_DIMENSION or img.height > AVATAR_MAX_DIMENSION:
                return None, None
            img.verify()
    except Exception:
        return None, None
    return mime, img_bytes


@csrf.exempt
@api_routes.route("/api/me/avatar", methods=["POST"])
@limiter.limit("20 per minute")
def update_my_avatar():
    """Stelt de eigen profielfoto in (Supabase Storage, objectnaam = user_uuid) of wist deze met avatar=''."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    from python.storage import upload_avatar, delete_avatar, avatar_public_url

    data = request.get_json(silent=True) or {}
    avatar = (data.get("avatar") or "").strip()

    if not avatar:
        try:
            delete_avatar(user_uuid)
            sql_execute(
                sql.SQL("UPDATE {0} SET avatar_url = NULL WHERE uuid = %s").format(find_table("db_users", library)),
                (user_uuid,),
            )
        except ValueError as ve:
            logger.error("Storage niet geconfigureerd bij avatar wissen: %s", ve)
            return jsonify({"status": "fail", "message": "Opslag niet geconfigureerd"}), 500
        except Exception:
            logger.exception("Database error bij avatar wissen")
            return jsonify({"status": "fail", "message": "Serverfout"}), 500
        return jsonify({"status": "success", "message": "Profielfoto verwijderd.", "avatar_url": ""}), 200

    mime, img_bytes = _validate_avatar_data_url(avatar)
    if not img_bytes:
        return jsonify({"status": "fail", "message": "Ongeldige of te grote afbeelding."}), 400

    try:
        public_url = upload_avatar(user_uuid, img_bytes, mime)
        sql_execute(
            sql.SQL("UPDATE {0} SET avatar_url = %s WHERE uuid = %s").format(find_table("db_users", library)),
            (public_url, user_uuid),
        )
    except ValueError as ve:
        logger.error("Storage niet geconfigureerd bij avatar opslaan: %s", ve)
        return jsonify({"status": "fail", "message": "Opslag niet geconfigureerd"}), 500
    except Exception:
        logger.exception("Database error bij avatar opslaan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("avatar_changed", library=library, user_uuid=user_uuid,
              user_name=session.get("user_name"))
    return jsonify({"status": "success", "message": "Profielfoto opgeslagen.", "avatar_url": avatar_public_url(user_uuid)}), 200


@csrf.exempt
@api_routes.route("/api/me/settings", methods=["POST"])
@limiter.limit("20 per minute")
def update_my_settings():
    """Wijzigt per-gebruiker voorkeuren (momenteel email_notifications)."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    if "email_notifications" in data:
        value = bool(data.get("email_notifications"))
        try:
            sql_execute(
                sql.SQL("UPDATE {0} SET email_notifications = %s WHERE uuid = %s").format(find_table("db_users", library)),
                (value, user_uuid),
            )
        except Exception:
            logger.exception("Database error bij update_my_settings")
            return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Instellingen opgeslagen."}), 200


@api_routes.route("/api/books/search", methods=["GET"])
@limiter.limit("30 per minute")
def search_books_google():
    """Server-side zoekproxy naar Google Books, gebruikt voor het favoriete boek op het profiel."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    query = (request.args.get("q") or "").strip()
    if not query:
        return jsonify({"status": "fail", "message": "Geef een zoekterm op."}), 400
    if len(query) > 100:
        query = query[:100]

    from python.google_books import search_books, GoogleBooksError, GoogleBooksRateLimit
    try:
        items = search_books(query)
    except GoogleBooksRateLimit:
        return jsonify({"status": "fail", "message": "Google Books-quota is tijdelijk bereikt. Probeer het later opnieuw."}), 429
    except GoogleBooksError:
        return jsonify({"status": "fail", "message": "Google Books is nu niet bereikbaar. Probeer het straks opnieuw."}), 502
    return jsonify({"status": "success", "items": items}), 200


@csrf.exempt
@api_routes.route("/api/me/profile", methods=["POST"])
@limiter.limit("20 per minute")
def update_my_profile():
    """Slaat de persoonlijke profielgegevens op: bio en favoriete boek (via Google Books)."""
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    bio = (data.get("bio") or "").strip()
    if len(bio) > 600:
        return jsonify({"status": "fail", "message": "De bio mag maximaal 600 tekens bevatten."}), 400

    from python.google_books import serialize_favorite
    favorite = None
    if data.get("favorite_book"):
        favorite = serialize_favorite(data.get("favorite_book"))
        if favorite is None:
            return jsonify({"status": "fail", "message": "Ongeldige boekgegevens."}), 400
    favorite_json = json.dumps(favorite, ensure_ascii=False) if favorite else None

    try:
        sql_execute(
            sql.SQL("UPDATE {0} SET bio = %s, favorite_book = %s WHERE uuid = %s").format(find_table("db_users", library)),
            (bio or None, favorite_json, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij update_my_profile")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("profile_changed", library=library, user_uuid=user_uuid, user_name=session.get("user_name"))
    return jsonify({"status": "success", "message": "Profiel opgeslagen."}), 200


# ---------------------------------------------------------------------------
# GDPR – Anonymisatie (eigenaar beheert)
# ---------------------------------------------------------------------------

@api_routes.route("/api/members/<user_uuid>/anonymize", methods=["POST"])
def anonymize_member(user_uuid):
    """Anonimiseer een lid: velden worden gewist maar het record blijft bestaan (voor leninghistorie)."""
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "super_owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if str(session.get("user")) == user_uuid:
        return jsonify({"status": "fail", "message": "Je kunt jezelf niet anonimiseren"}), 400

    try:
        target_rows = sql_command(
            sql.SQL("SELECT role FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        if not target_rows:
            return jsonify({"status": "fail", "message": "Lid niet gevonden"}), 404
        if target_rows[0][0] == "super_owner" and role != "super_owner":
            return jsonify({"status": "fail", "message": "Alleen de super-eigenaar kan dit lid anonimiseren"}), 403

        queries = [
            (sql.SQL("""UPDATE {0} SET
                first_name = 'Anoniem', middle_name = NULL, last_name = 'Gebruiker',
                email = NULL, code = NULL, hashed_password = NULL, use_password = FALSE,
                login_code = NULL, login_code_ip = NULL, login_code_expires_at = NULL,
                failed_login_attempts = NULL, locked_until = NULL,
                role = 'user', can_report = FALSE, is_beta_tester = FALSE, missed_reservations = 0,
                avatar_url = NULL, bio = NULL, favorite_book = NULL
                WHERE uuid = %s""").format(find_table("db_users", library)), (user_uuid,)),
        ]
        sql_transaction(queries)
    except Exception:
        logger.exception("Anonymize fout")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.storage import delete_avatar
    try:
        delete_avatar(user_uuid)
    except Exception:
        logger.exception("Storage delete mislukt bij anonimiseren")

    from python.audit import log_event
    log_event("member_anonymized", library=library, user_uuid=session.get("user"),
              user_name=session.get("user_name"), target_uuid=user_uuid)

    return jsonify({"status": "success", "message": "Lid geanonimiseerd"}), 200


# ---------------------------------------------------------------------------
# Retentie – Opruimen verlopen lening-/reservatiehistorie
# ---------------------------------------------------------------------------

RETENTION_LOANS_DAYS = 730      # 2 jaar
RETENTION_RESERVATIONS_DAYS = 365  # 1 jaar

@api_routes.route("/api/admin/retention", methods=["POST"])
def run_retention_cleanup():
    """Verwijder verlopen leningen en reservaties ouder dan de bewaartermijn.
    Alleen voor owners/super_owners."""
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("owner", "super_owner"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        old_loans = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE returned_at IS NOT NULL AND returned_at < now() - make_interval(days => %s)").format(
                find_table("loans", library)
            ),
            (RETENTION_LOANS_DAYS,),
        )
        loan_count = old_loans[0][0] if old_loans and old_loans[0][0] else 0
        if loan_count > 0:
            sql_execute(
                sql.SQL("DELETE FROM {0} WHERE returned_at IS NOT NULL AND returned_at < now() - make_interval(days => %s)").format(
                    find_table("loans", library)
                ),
                (RETENTION_LOANS_DAYS,),
            )

        old_res = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE status IN ('expired','cancelled','fulfilled') AND reserved_at < now() - make_interval(days => %s)").format(
                find_table("reservations", library)
            ),
            (RETENTION_RESERVATIONS_DAYS,),
        )
        res_count = old_res[0][0] if old_res and old_res[0][0] else 0
        if res_count > 0:
            sql_execute(
                sql.SQL("DELETE FROM {0} WHERE status IN ('expired','cancelled','fulfilled') AND reserved_at < now() - make_interval(days => %s)").format(
                    find_table("reservations", library)
                ),
                (RETENTION_RESERVATIONS_DAYS,),
            )
    except Exception:
        logger.exception("Retentie-opruiming fout")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    from python.audit import log_event
    log_event("retention_cleanup", library=library, user_uuid=session.get("user"),
              user_name=session.get("user_name"),
              detail=f"loans={loan_count}, reservations={res_count}")

    return jsonify({
        "status": "success",
        "message": f"{loan_count} leningen en {res_count} reservaties opgeruimd.",
        "loans_deleted": loan_count,
        "reservations_deleted": res_count,
    }), 200


@api_routes.route("/api/books/<book_uuid>/reserve", methods=["POST"])
def reserve_book(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        expire_reservations(library)

        strike_rows = sql_command(
            sql.SQL("SELECT missed_reservations FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        missed = strike_rows[0][0] if strike_rows and strike_rows[0][0] else 0
        if missed >= RESERVATION_MAX_MISSED:
            return jsonify({"status": "fail", "message": f"Je kunt niet meer reserveren: je hebt {missed} van de maximaal {RESERVATION_MAX_MISSED} gemiste reserveringen bereikt. Vraag de beheerder om dit te resetten."}), 403

        count_rows = sql_command(
            sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s AND status = 'active'").format(
                find_table("reservations", library)
            ),
            (user_uuid,),
        )
        active_count = count_rows[0][0] if count_rows and count_rows[0][0] else 0
        if active_count >= RESERVATION_MAX_ACTIVE:
            return jsonify({"status": "fail", "message": f"Maximaal {RESERVATION_MAX_ACTIVE} actieve reserveringen"}), 400

        rows = sql_command(
            sql.SQL("SELECT state FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        state = rows[0][0]

        existing = sql_command(
            sql.SQL("""SELECT id FROM {0}
                       WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format(
                find_table("reservations", library)
            ),
            (book_uuid, user_uuid),
        )
        if existing:
            return jsonify({"status": "fail", "message": "Je hebt dit boek al gereserveerd"}), 400

        if state == "available":
            queries = [
                (sql.SQL("UPDATE {0} SET state = 'reserved' WHERE uuid = %s").format(find_table("books", library)), (book_uuid,)),
                (sql.SQL("""INSERT INTO {0} (book_uuid, user_uuid, status, expires_at)
                            VALUES (%s, %s, 'active', now() + make_interval(days => %s))""").format(find_table("reservations", library)), (book_uuid, user_uuid, RESERVATION_HOLD_DAYS)),
            ]
        else:
            queries = [
                (sql.SQL("""INSERT INTO {0} (book_uuid, user_uuid, status, expires_at)
                            VALUES (%s, %s, 'active', NULL)""").format(find_table("reservations", library)), (book_uuid, user_uuid)),
            ]
        sql_transaction(queries)
    except Exception:
        logger.exception("Database error bij reserve_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if state == "available":
        notify_available_reservations([(book_uuid, user_uuid)], library)
    elif state == "loaned":
        notify_loaned_reservation(library, book_uuid, user_uuid)

    award_after_reservation(library, user_uuid)
    sync_badge_achievement(library, user_uuid)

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
                find_table("reservations", library)
            ),
            (book_uuid, user_uuid),
        )
        update_reserved_books(library)
    except Exception:
        logger.exception("Database error bij cancel_reservation")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Reservering geannuleerd"}), 200


@api_routes.route("/api/users/quick-add", methods=["POST"])
def quick_add_user():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    parts = (data.get("name") or "").split()
    if len(parts) < 2:
        return jsonify({"status": "fail", "message": "Gebruik een voornaam en achternaam."}), 400

    first_name, last_name = parts[0], parts[-1]
    middle_name = " ".join(parts[1:-1]) or None
    if len(first_name) > 60 or len(last_name) > 60:
        return jsonify({"status": "fail", "message": "De ingevulde naam is te lang."}), 400

    full_name = " ".join(part for part in (first_name, middle_name, last_name) if part)

    try:
        existing = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE LOWER(TRIM({1})) = %s LIMIT 1").format(
                find_table("db_users", library),
                full_name_sql(),
            ),
            (full_name.lower(),),
        )
        if existing:
            return jsonify({"status": "fail", "message": "Deze gebruiker bestaat al."}), 409

        user_table = find_table("db_users", library)
        prefix = initials_code(first_name, last_name)
        code = f"{prefix}{next_code(user_table, prefix)}"

        rows = sql_command(
            sql.SQL("""INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email)
                       VALUES (%s, %s, %s, 'user', FALSE, 'NULL', %s, NULL) RETURNING uuid""").format(
                user_table
            ),
            (first_name, middle_name, last_name, code),
        )
        user_uuid = str(rows[0][0])
    except Exception:
        logger.exception("Database error bij quick_add_user")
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
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    book_uuid = (data.get("book_uuid") or "").strip()
    user_uuid = (data.get("user_uuid") or "").strip()
    due_date = (data.get("due_date") or "").strip() or None
    class_name = (data.get("class_name") or "").strip() or None
    subject = (data.get("subject") or "").strip() or None

    if not book_uuid or not user_uuid:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    if role == "leerkracht" and (not class_name or not subject):
        return jsonify({"status": "fail", "message": "Klas en vak zijn verplicht bij het uitlenen"}), 400

    my_uuid = session.get("user")
    if role == "leerkracht" and str(user_uuid) != str(my_uuid):
        return jsonify({"status": "fail", "message": "Een leerkracht kan alleen aan zichzelf uitlenen"}), 403

    try:
        expire_reservations(library)

        rows = sql_command(
            sql.SQL("SELECT state FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        state = rows[0][0]
        if state == "loaned":
            return jsonify({"status": "fail", "message": "Dit boek is al uitgeleend"}), 400

        queries = [
            (sql.SQL("INSERT INTO {0} (book_uuid, user_uuid, due_date, class_name, subject) VALUES (%s, %s, %s, %s, %s)").format(find_table("loans", library)), (book_uuid, user_uuid, due_date, class_name, subject)),
            (sql.SQL("UPDATE {0} SET state = 'loaned' WHERE uuid = %s").format(find_table("books", library)), (book_uuid,)),
        ]

        if state == "reserved":
            reserver = sql_command(
                sql.SQL("""SELECT user_uuid FROM {0}
                           WHERE book_uuid = %s AND status = 'active'
                           ORDER BY reserved_at LIMIT 1""").format(find_table("reservations", library)),
                (book_uuid,),
            )
            if not reserver:
                return jsonify({"status": "fail", "message": "Serverfout"}), 500
            if str(reserver[0][0]) != str(user_uuid):
                return jsonify({"status": "fail", "message": "Dit boek is gereserveerd voor iemand anders"}), 403
            queries.append(
                (sql.SQL("""UPDATE {0} SET status = 'fulfilled' WHERE book_uuid = %s AND user_uuid = %s AND status = 'active'""").format(
                    find_table("reservations", library)
                ), (book_uuid, user_uuid))
            )
        else:
            queries.append(
                (sql.SQL("""DELETE FROM {0} WHERE book_uuid = %s AND user_uuid = %s""").format(
                    find_table("reservations", library)
                ), (book_uuid, user_uuid))
            )
        sql_transaction(queries)
    except Exception:
        logger.exception("Database error bij create_loan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    award_after_lending(library, user_uuid)
    sync_badge_achievement(library, user_uuid)
    award_loan_xp(library, user_uuid)

    return jsonify({"status": "success", "message": "Boek uitgeleend"}), 200


@api_routes.route("/api/loans/<book_uuid>/return", methods=["POST"])
def return_loan(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        borrower_rows = sql_command(
            sql.SQL("SELECT user_uuid FROM {0} WHERE book_uuid = %s AND returned_at IS NULL LIMIT 1").format(
                find_table("loans", library)
            ),
            (book_uuid,),
        )
        borrower_uuid = str(borrower_rows[0][0]) if borrower_rows and borrower_rows[0][0] else None

        if role == "leerkracht" and borrower_uuid != str(session.get("user")):
            return jsonify({"status": "fail", "message": "Een leerkracht kan alleen eigen uitleningen terugbrengen"}), 403

        sql_transaction(
            [
                (sql.SQL("UPDATE {0} SET returned_at = now() WHERE book_uuid = %s AND returned_at IS NULL").format(find_table("loans", library)), (book_uuid,)),
                (sql.SQL("UPDATE {0} SET state = 'available' WHERE uuid = %s").format(find_table("books", library)), (book_uuid,)),
            ]
        )
        update_reserved_books(library)
    except Exception:
        logger.exception("Database error bij return_loan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if borrower_uuid:
        award_after_return(library, borrower_uuid)
        sync_badge_achievement(library, borrower_uuid)

    return jsonify({"status": "success", "message": "Boek teruggebracht"}), 200


@api_routes.route("/api/loans/<book_uuid>/extend", methods=["POST"])
def extend_loan(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    due_date = (data.get("due_date") or "").strip()
    if not due_date:
        return jsonify({"status": "fail", "message": "Nieuwe inleverdatum is verplicht"}), 400

    try:
        if role == "leerkracht":
            borrower_rows = sql_command(
                sql.SQL("SELECT user_uuid FROM {0} WHERE book_uuid = %s AND returned_at IS NULL LIMIT 1").format(
                    find_table("loans", library)
                ),
                (book_uuid,),
            )
            borrower_uuid = str(borrower_rows[0][0]) if borrower_rows and borrower_rows[0][0] else None
            if borrower_uuid != str(session.get("user")):
                return jsonify({"status": "fail", "message": "Een leerkracht kan alleen eigen uitleningen verlengen"}), 403

        sql_execute(
            sql.SQL("UPDATE {0} SET due_date = %s, overdue_notified_at = NULL WHERE book_uuid = %s AND returned_at IS NULL").format(find_table("loans", library)),
            (due_date, book_uuid),
        )
    except Exception:
        logger.exception("Database error bij extend_loan")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Inleverdatum verlengd"}), 200


@api_routes.route("/api/genres", methods=["POST"])
def create_genre():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    code = normalize_code(data.get("code"))
    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        existing = sql_command(
            sql.SQL("SELECT name FROM {0} WHERE LOWER(TRIM(name)) = LOWER(%s)").format(find_table("genres", library)),
            (name,),
        )
    except Exception:
        existing = []
    if existing:
        return jsonify({"status": "fail", "message": f"Dit genre bestaat al ({existing[0][0]})"}), 409

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (name, number_of_books, code) VALUES (%s, 0, %s)").format(find_table("genres", library)),
            (name, code),
        )
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Dit genre bestaat al"}), 409
    except Exception:
        logger.exception("Database error bij create_genre")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre toegevoegd"}), 200


@api_routes.route("/api/genres/rename", methods=["POST"])
def rename_genre():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    old_name = (data.get("old_name") or "").strip()
    new_name = (data.get("new_name") or "").strip()
    new_code = normalize_code(data.get("code"))
    if not old_name or not new_name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        existing = sql_command(
            sql.SQL("SELECT name FROM {0} WHERE LOWER(TRIM(name)) = LOWER(%s) AND name <> %s").format(find_table("genres", library)),
            (new_name, old_name),
        )
    except Exception:
        existing = []
    if existing:
        return jsonify({"status": "fail", "message": f"Dit genre bestaat al ({existing[0][0]})"}), 409

    try:
        queries = [
            (sql.SQL("UPDATE {0} SET name = %s, code = %s WHERE name = %s").format(find_table("genres", library)), (new_name, new_code, old_name)),
            (sql.SQL("UPDATE {0} SET genre = %s WHERE genre = %s").format(find_table("books", library)), (new_name, old_name)),
        ]
        if new_code:
            queries.append(
                (sql.SQL("UPDATE {0} SET code = {1} || SUBSTRING(code FROM '[0-9]+$') WHERE genre = %s AND code ~ '[0-9]+$'").format(
                    find_table("books", library),
                    sql.Literal(new_code),
                ), (new_name,))
            )
        sql_transaction(queries)
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "fail", "message": "Dit genre bestaat al"}), 409
    except Exception:
        logger.exception("Database error bij rename_genre")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre hernoemd"}), 200


@api_routes.route("/api/genres/delete", methods=["POST"])
def delete_genre():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"status": "fail", "message": "Naam is verplicht"}), 400

    try:
        sql_transaction(
            [
                (sql.SQL("DELETE FROM {0} WHERE name = %s").format(find_table("genres", library)), (name,)),
                (sql.SQL("UPDATE {0} SET genre = NULL WHERE genre = %s").format(find_table("books", library)), (name,)),
            ]
        )
    except Exception:
        logger.exception("Database error bij delete_genre")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Genre verwijderd"}), 200


@api_routes.route("/api/books/all")
def api_books_all():
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    role = session.get("user_role")
    include_code = role in ("super_owner", "owner", "co-owner", "admin", "leerkracht")

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, name, state, genre, code, cover_url, isbn FROM {} ORDER BY name").format(find_table("books", library))
        )
        books = [{
            "uuid": str(r[0]),
            "name": r[1],
            "state": r[2],
            "genre": r[3],
            "cover_url": r[5] or None,
            "isbn": r[6] or None,
            **({"code": r[4]} if include_code else {}),
        } for r in rows]
    except Exception:
        logger.exception("Database error bij api_books_all (books fetch)")
        books = []

    try:
        genre_rows = sql_command(
            sql.SQL("SELECT name FROM {0} ORDER BY name").format(find_table("genres", library))
        )
        genres = [r[0] for r in genre_rows]
    except Exception:
        logger.exception("Database error bij api_books_all (genres fetch)")
        genres = []

    reservations = {}
    my_active = 0
    missed = 0

    try:
        expire_reservations(library, throttle_seconds=EXPIRE_THROTTLE_SECONDS)
    except Exception:
        logger.exception("Error bij expire_reservations in api_books_all")

    if books:
        try:
            rrows = sql_command(
                sql.SQL("""SELECT r.book_uuid, r.user_uuid, {0}
                           FROM {1} r
                           JOIN {2} u ON u.uuid = r.user_uuid
                           WHERE r.status = 'active'
                           ORDER BY r.reserved_at""").format(
                    full_name_sql(),
                    find_table("reservations", library),
                    find_table("db_users", library),
                )
            )
            for ruuid, ru, rname in rrows:
                reservations.setdefault(str(ruuid), []).append({"uuid": str(ru), "name": rname})
        except Exception:
            logger.exception("Database error bij api_books_all (reservations fetch)")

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
        except Exception:
            logger.exception("Database error bij api_books_all (user status fetch)")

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


@csrf.exempt
@api_routes.route("/api/forgot-password", methods=["POST"])
@limiter.limit("3 per 10 minutes")
def forgot_password():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    email = normalize_email(data.get("email"))

    if not library or not email:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid, first_name FROM {0} WHERE LOWER(TRIM(email)) = %s LIMIT 1").format(
                find_table("db_users", library),
            ),
            (email,),
        )
    except Exception:
        logger.exception("Database error bij forgot_password")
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
            "DELETE FROM password_reset_tokens WHERE expires_at < NOW()",
        )
        sql_execute(
            "INSERT INTO password_reset_tokens (user_uuid, library, token, expires_at) VALUES (%s, %s, %s, %s)",
            (str(user_uuid), library, token, expires_at),
        )
    except Exception:
        logger.exception("Database error bij opslaan reset token")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if not recipient_email:
        logger.warning("Wachtwoordherstel aangevraagd voor gebruiker zonder e-mailadres (bibliotheek: %s)", library)
        return jsonify({"status": "success", "message": generic_message}), 200

    reset_url = f"{base_url()}/reset-password/{token}"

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
@api_routes.route("/api/reset-password", methods=["POST"])
@limiter.limit("5 per 10 minutes")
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
    except Exception:
        logger.exception("Database error bij reset_password")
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
        sql_transaction([
            (sql.SQL("UPDATE {0} SET hashed_password = %s, use_password = TRUE WHERE uuid = %s").format(
                find_table("db_users", library)
            ), (hashed, str(user_uuid))),
            ("DELETE FROM password_reset_tokens WHERE token = %s", (token,)),
        ])
    except Exception:
        logger.exception("Database error bij voltooien reset_password")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Wachtwoord succesvol gewijzigd. Je kunt nu inloggen."}), 200


def _book_code_exists(library, code, exclude_book_uuid=None):
    """Geeft True als een boekcode al voorkomt in de bibliotheek (optioneel eigen uuid uitsluiten)."""
    query = sql.SQL("SELECT 1 FROM {0} WHERE LOWER(code) = LOWER(%s)").format(find_table("books", library))
    params = [code]
    if exclude_book_uuid:
        query = query + sql.SQL(" AND uuid <> %s")
        params.append(exclude_book_uuid)
    return bool(sql_command(query, tuple(params)))


def _suggested_book_code(library, name, genre):
    """Berekent de automatisch voorgestelde boekcode volgens het ingestelde codesysteem."""
    code_system = "genre"
    custom_prefix = None
    try:
        rows = sql_command("SELECT book_code_system, book_code_custom_prefix FROM all_dbs WHERE name_db = %s", (library,))
        if rows and rows[0][0]:
            code_system = rows[0][0]
            custom_prefix = rows[0][1]
    except Exception:
        pass

    if code_system == "custom":
        return None
    if code_system == "custom_prefix" and custom_prefix:
        prefix = normalize_code(custom_prefix)
        if prefix:
            return f"{prefix}{next_code(find_table('books', library), prefix)}"
    if genre:
        if code_system == "initials":
            first = name.split()[0] if name else ""
            last = name.split()[-1] if name and len(name.split()) > 1 else first
            prefix = initials_code(first, last)
            if prefix:
                return f"{prefix}{next_code(find_table('books', library), prefix)}"
        else:
            prefix = genre_code_prefix(library, genre)
            if prefix:
                return f"{prefix}{next_code(find_table('books', library), prefix)}"
    return None


@api_routes.route("/api/books/suggest-code", methods=["GET"])
def suggest_book_code():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    name = (request.args.get("name") or "").strip()
    genre = (request.args.get("genre") or "").strip() or None
    code = _suggested_book_code(library, name, genre)
    return jsonify({"status": "success", "code": code}), 200


@api_routes.route("/api/books", methods=["POST"])
def create_book():
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or request.form
    name = (data.get("name") or "").strip()
    genre = (data.get("genre") or "").strip() or None
    code_override = (data.get("code") or "").strip() or None
    isbn = (data.get("isbn") or "").strip() or None
    cover_file = request.files.get("cover")
    if not name:
        return jsonify({"status": "fail", "message": "Titel is verplicht"}), 400

    code = None
    if code_override:
        code = normalize_code(code_override)
        if not code:
            return jsonify({"status": "fail", "message": "Ongeldige code"}), 400
        if _book_code_exists(library, code):
            return jsonify({"status": "fail", "message": f"Code '{code}' is al in gebruik in deze bibliotheek"}), 409
    else:
        code = _suggested_book_code(library, name, genre)

    book_uuid = str(uuid4())
    try:
        sql_transaction(
            [
                (sql.SQL("INSERT INTO {0} (uuid, name, genre, state, code, isbn) VALUES (%s, %s, %s, 'available', %s, %s)").format(find_table("books", library)), (book_uuid, name, genre, code, isbn)),
                (sql.SQL("UPDATE {0} SET number_of_books = number_of_books + 1 WHERE name = %s").format(find_table("genres", library)), (genre,)),
            ]
        )
    except Exception:
        logger.exception("Database error bij create_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if cover_file and cover_file.filename:
        try:
            from python.storage import upload_book_cover
            img_bytes = cover_file.read()
            mime = cover_file.mimetype or "image/jpeg"
            if img_bytes and (mime or "").lower().startswith("image/"):
                public_url = upload_book_cover(book_uuid, img_bytes, mime)
                sql_execute(
                    sql.SQL("UPDATE {0} SET cover_url = %s WHERE uuid = %s").format(find_table("books", library)),
                    (public_url, book_uuid),
                )
        except Exception:
            logger.exception("Cover verwerking mislukt voor %s", book_uuid)

    return jsonify({"status": "success", "message": "Boek toegevoegd"}), 200


@api_routes.route("/api/books/<book_uuid>", methods=["POST"])
def edit_book(book_uuid):
    library = session.get("library")
    role = session.get("user_role")
    if not library or role not in ("super_owner", "owner", "co-owner", "admin", "leerkracht"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or request.form or {}
    cover_file = request.files.get("cover")
    new_name = (data.get("name") or "").strip()
    new_genre = (data.get("genre") or "").strip() or None
    new_isbn = (data.get("isbn") or "").strip() or None
    code_override = (data.get("code") or "").strip() or None
    if not new_name:
        return jsonify({"status": "fail", "message": "Titel is verplicht"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT genre FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        old_genre = rows[0][0]

        queries = []
        new_code = None
        code_changed = old_genre != new_genre or bool(code_override)
        if code_override:
            new_code = normalize_code(code_override)
            if not new_code:
                return jsonify({"status": "fail", "message": "Ongeldige code"}), 400
        elif old_genre != new_genre:
            new_code = _suggested_book_code(library, new_name, new_genre)

        if code_changed and new_code and _book_code_exists(library, new_code, exclude_book_uuid=book_uuid):
            return jsonify({"status": "fail", "message": f"Code '{new_code}' is al in gebruik in deze bibliotheek"}), 409

        if old_genre != new_genre:
            if old_genre:
                queries.append((sql.SQL("UPDATE {0} SET number_of_books = number_of_books - 1 WHERE name = %s").format(find_table("genres", library)), (old_genre,)))
            if new_genre:
                queries.append((sql.SQL("UPDATE {0} SET number_of_books = number_of_books + 1 WHERE name = %s").format(find_table("genres", library)), (new_genre,)))

        if code_changed:
            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s, genre = %s, code = %s, isbn = %s WHERE uuid = %s").format(find_table("books", library)), (new_name, new_genre, new_code, new_isbn, book_uuid))
            )
        elif old_genre != new_genre:
            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s, genre = %s, isbn = %s WHERE uuid = %s").format(find_table("books", library)), (new_name, new_genre, new_isbn, book_uuid))
            )
        else:
            queries.append(
                (sql.SQL("UPDATE {0} SET name = %s, isbn = %s WHERE uuid = %s").format(find_table("books", library)), (new_name, new_isbn, book_uuid))
            )

        sql_transaction(queries)
    except Exception:
        logger.exception("Database error bij edit_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if cover_file and cover_file.filename:
        try:
            from python.storage import upload_book_cover
            img_bytes = cover_file.read()
            mime = cover_file.mimetype or "image/jpeg"
            if img_bytes and (mime or "").lower().startswith("image/"):
                public_url = upload_book_cover(book_uuid, img_bytes, mime)
                sql_execute(
                    sql.SQL("UPDATE {0} SET cover_url = %s WHERE uuid = %s").format(find_table("books", library)),
                    (public_url, book_uuid),
                )
        except Exception:
            logger.exception("Cover verwerking mislukt voor %s", book_uuid)

    return jsonify({"status": "success", "message": "Boek bewerkt"}), 200


@api_routes.route("/api/books/<book_uuid>", methods=["DELETE"])
def delete_book(book_uuid):
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        rows = sql_command(
            sql.SQL("SELECT genre FROM {0} WHERE uuid = %s").format(find_table("books", library)),
            (book_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Boek niet gevonden"}), 404
        genre = rows[0][0]

        queries = [
            (sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(find_table("books", library)), (book_uuid,)),
        ]
        if genre:
            queries.append(
                (sql.SQL("UPDATE {0} SET number_of_books = number_of_books - 1 WHERE name = %s").format(find_table("genres", library)), (genre,))
            )
        sql_transaction(queries)
    except Exception:
        logger.exception("Database error bij delete_book")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    try:
        from python.storage import delete_book_cover
        delete_book_cover(book_uuid)
    except Exception:
        logger.exception("Cover-opschoning mislukt bij delete_book")

    return jsonify({"status": "success", "message": "Boek verwijderd"}), 200


@csrf.exempt
@api_routes.route("/api/import/books", methods=["POST"])
def import_books():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400
    if len(items) > 5000:
        return jsonify({"status": "fail", "message": "Maximaal 5000 items per import"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT name, uuid FROM {0}").format(find_table("books", library))
        )
        existing_map = {r[0].lower(): r[1] for r in existing_rows}

        genre_rows = sql_command(
            sql.SQL("SELECT name, code FROM {0}").format(find_table("genres", library))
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

        prefix_cache = {}
        prepared = []
        for _n, genre in new_items:
            prefix = None
            if genre:
                prefix = genre_codes.get(genre)
                if not prefix:
                    if genre not in prefix_cache:
                        prefix_cache[genre] = genre_code_prefix(library, genre)
                    prefix = prefix_cache[genre]
            prepared.append(prefix)

        counters = next_code_counters(find_table("books", library), [p for p in prepared if p])

        inserts = []
        genre_increments = {}
        for (name, genre), prefix in zip(new_items, prepared):
            code = None
            if prefix:
                code = bump_code_counter(counters, prefix)
                genre_increments[genre] = genre_increments.get(genre, 0) + 1
            inserts.append((name, genre, code))

        steps = []
        if replace_updates:
            steps.append(
                (sql.SQL("UPDATE {0} SET genre = %s WHERE uuid = %s").format(find_table("books", library)), replace_updates)
            )
        if inserts:
            steps.append(
                (sql.SQL("INSERT INTO {0} (name, genre, state, code) VALUES (%s, %s, 'available', %s)").format(find_table("books", library)), inserts)
            )
        if genre_increments:
            steps.append(
                (
                    sql.SQL("UPDATE {0} SET number_of_books = number_of_books + %s WHERE name = %s").format(find_table("genres", library)),
                    [(count, name) for name, count in genre_increments.items()],
                )
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except Exception:
        logger.exception("Database error bij import_books")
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
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400
    if len(items) > 5000:
        return jsonify({"status": "fail", "message": "Maximaal 5000 items per import"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT {0}, uuid FROM {1}").format(full_name_sql(), find_table("db_users", library))
        )
        existing_map = {r[0].lower(): r[1] for r in existing_rows}

        email_rows = sql_command(
            sql.SQL("SELECT LOWER(TRIM(email)), uuid FROM {0} WHERE email IS NOT NULL AND TRIM(email) <> ''").format(find_table("db_users", library))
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
            email = normalize_email(item.get("email"))

            if not first_name or not last_name:
                continue

            if email and not is_valid_email(email):
                conflicts.append(f"{first_name} {last_name}")
                continue

            full = " ".join(part for part in (first_name, middle_name, last_name) if part).lower()
            if role not in ("user", "leerkracht", "admin", "co-owner", "owner"):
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
        counters = next_code_counters(find_table("db_users", library), prefixes)

        inserts = [
            (first, middle, last, role, bump_code_counter(counters, initials_code(first, last)), email)
            for first, middle, last, role, email in new_items
        ]

        steps = []
        if replace_updates:
            steps.append(
                (
                    sql.SQL("UPDATE {0} SET first_name = %s, middle_name = %s, last_name = %s, role = %s, email = COALESCE(%s, email) WHERE uuid = %s").format(find_table("db_users", library)),
                    replace_updates,
                )
            )
        if inserts:
            steps.append(
                (
                    sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email) VALUES (%s, %s, %s, %s, FALSE, 'NULL', %s, %s)").format(find_table("db_users", library)),
                    inserts,
                )
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except Exception as e:
        if "unique constraint" in str(e).lower() or "uniqueviolation" in type(e).__name__.lower():
            return jsonify({"status": "fail", "message": "Dubbel e-mailadres gevonden tijdens het importeren."}), 409
        logger.exception("Database error bij import_users")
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
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400
    if len(items) > 5000:
        return jsonify({"status": "fail", "message": "Maximaal 5000 items per import"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT name FROM {0}").format(find_table("genres", library))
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
                (sql.SQL("UPDATE {0} SET code = %s WHERE LOWER(name) = %s").format(find_table("genres", library)), replace_updates)
            )
        if inserts:
            steps.append(
                (sql.SQL("INSERT INTO {0} (name, number_of_books, code) VALUES (%s, 0, %s)").format(find_table("genres", library)), inserts)
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except Exception:
        logger.exception("Database error bij import_genres")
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
@api_routes.route("/api/book-requests", methods=["POST"])
@limiter.limit("10 per minute")
def create_book_request():
    if not logged_in():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 401
    library = session.get("library")
    if not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Boek aanvragen is niet beschikbaar voor dit abonnement"}), 403

    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip()
    author = (payload.get("author") or "").strip()
    if len(title) < 2:
        return jsonify({"status": "fail", "message": "Geef minimaal een titel mee"}), 400
    if len(title) > 200 or len(author) > 200:
        return jsonify({"status": "fail", "message": "Titel of auteur is te lang"}), 400

    try:
        sql_execute(
            sql.SQL("INSERT INTO {0} (title, author, requested_by) VALUES (%s, %s, %s)").format(
                find_table("book_requests", library)
            ),
            (title, author, session.get("user")),
        )
        return jsonify({"status": "success", "message": "Aanvraag toegevoegd"}), 200
    except Exception:
        logger.exception("Database error bij create_book_request")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/book-requests/<request_uuid>/vote", methods=["POST", "DELETE"])
@limiter.limit("20 per 10 minutes")
def toggle_book_request_vote(request_uuid):
    if not logged_in():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 401
    library = session.get("library")
    if not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Boek aanvragen is niet beschikbaar voor dit abonnement"}), 403

    user_uuid = session.get("user")
    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("book_requests", library)),
            (request_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Aanvraag niet gevonden"}), 404

        if request.method == "POST":
            sql_execute(
                sql.SQL("INSERT INTO {0} (request_uuid, user_uuid) VALUES (%s, %s) ON CONFLICT DO NOTHING").format(
                    find_table("book_request_votes", library)
                ),
                (request_uuid, user_uuid),
            )
            return jsonify({"status": "success", "message": "Gestemd"}), 200

        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE request_uuid = %s AND user_uuid = %s").format(
                find_table("book_request_votes", library)
            ),
            (request_uuid, user_uuid),
        )
        return jsonify({"status": "success", "message": "Stem ingetrokken"}), 200
    except Exception:
        logger.exception("Database error bij toggle_book_request_vote")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/book-requests/<request_uuid>/status", methods=["POST"])
@limiter.limit("30 per minute")
def update_book_request_status(request_uuid):
    if not logged_in() or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    library = session.get("library")
    if not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Boek aanvragen is niet beschikbaar voor dit abonnement"}), 403

    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("open", "gekocht", "geweigerd"):
        return jsonify({"status": "fail", "message": "Ongeldige status"}), 400

    try:
        rows = sql_command(
            sql.SQL("SELECT uuid FROM {0} WHERE uuid = %s").format(find_table("book_requests", library)),
            (request_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Aanvraag niet gevonden"}), 404

        sql_execute(
            sql.SQL("UPDATE {0} SET status = %s WHERE uuid = %s").format(find_table("book_requests", library)),
            (status, request_uuid),
        )
        return jsonify({"status": "success", "message": "Status bijgewerkt"}), 200
    except Exception:
        logger.exception("Database error bij update_book_request_status")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


@csrf.exempt
@api_routes.route("/api/book-requests/<request_uuid>", methods=["DELETE"])
@limiter.limit("30 per minute")
def delete_book_request(request_uuid):
    if not logged_in():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 401
    library = session.get("library")
    if not subscription_allows("boek_aanvragen"):
        return jsonify({"status": "fail", "message": "Boek aanvragen is niet beschikbaar voor dit abonnement"}), 403

    user_uuid = session.get("user")
    try:
        rows = sql_command(
            sql.SQL("SELECT requested_by FROM {0} WHERE uuid = %s").format(find_table("book_requests", library)),
            (request_uuid,),
        )
        if not rows:
            return jsonify({"status": "fail", "message": "Aanvraag niet gevonden"}), 404

        is_own = str(rows[0][0]) == user_uuid
        if not (is_own or is_allowed_to("admin")):
            return jsonify({"status": "fail", "message": "Je mag deze aanvraag niet verwijderen"}), 403

        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE request_uuid = %s").format(
                find_table("book_request_votes", library)
            ),
            (request_uuid,),
        )
        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE uuid = %s").format(
                find_table("book_requests", library)
            ),
            (request_uuid,),
        )
        return jsonify({"status": "success", "message": "Aanvraag verwijderd"}), 200
    except Exception:
        logger.exception("Database error bij delete_book_request")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500


# Decorator-volgorde: @limiter.limit moet onder @api_routes.route staan, anders
# wordt de limiter-wrapper genegeerd bij blueprint-routes en wordt de limit nooit
# afgedwongen. @csrf.exempt blijft bovenaan, zodat het kenmerk op de geregistreerde
# view terechtkomt.
@csrf.exempt
@api_routes.route("/webhook/create-issue", methods=["POST"])
@limiter.limit("5 per minute")
def handle_webhook():
    try:
        # Loginverificatie: alleen ingelogde gebruikers mogen bugs melden.
        if not logged_in():
            return jsonify({"status": "error", "message": "Je moet ingelogd zijn om een bug te melden."}), 401

        # can_report rechtstreeks uit de database, zodat ook bestaande sessies
        # (zonder can_report in de sessie) de juiste toestemming krijgen.
        can_report = bool(session.get("can_report"))
        try:
            rows = sql_command(
                sql.SQL("SELECT can_report FROM {0} WHERE uuid = %s").format(find_table("db_users", session["library"])),
                (session["user"],),
            )
            if rows:
                can_report = bool(rows[0][0])
        except Exception:
            logger.exception("Database fout bij het ophalen van can_report")
        if not can_report:
            return jsonify({"status": "error", "message": "Bug melden is uitgeschakeld voor jouw account."}), 403

        # Haal de JSON-data uit het binnenkomende verzoek
        payload = request.get_json(silent=True)

        # Controleer of er geldige JSON is meegestuurd
        if not isinstance(payload, dict):
            return jsonify({"status": "error", "message": "Ongeldige of ontbrekende JSON payload"}), 400

        title = clean_text(payload.get("title"), 200)
        actual = clean_text(payload.get("actual"))
        if not title:
            return jsonify({"status": "error", "message": "Een titel is verplicht."}), 400
        if not actual:
            return jsonify({"status": "error", "message": "Beschrijf wat er is gebeurd."}), 400

        # Labels: alleen die uit src/bug_reports/allowed_labels.json, aangevuld met
        # de automatische basislabels uit soort melding + ernst.
        labels = resolve_labels(payload)

        # Contacteerbaar? Dan server-side het e-mailadras ophalen, zodat een melder
        # geen ander adres kan meesturen.
        if payload.get("contact_ok") and not clean_text(payload.get("contact")):
            try:
                contact_rows = sql_command(
                    sql.SQL("SELECT email FROM {0} WHERE uuid = %s").format(find_table("db_users", session["library"])),
                    (session["user"],),
                )
                if contact_rows:
                    payload["contact"] = contact_rows[0][0] or ""
            except Exception:
                logger.exception("Database fout bij het ophalen van het e-mailadres")

        reporter = "{} ({} in {})".format(session.get("user_name") or "onbekend", session.get("user_role") or "?", session.get("library") or "?")
        full_body = build_issue_body(payload, reporter)
        repo = g.get_repo(REPO_NAME)
        issue = repo.create_issue(title=title, body=full_body, labels=labels)

        return jsonify({"status": "success", "issue_url": issue.html_url, "labels": labels}), 200

    except Exception as e:
        logger.exception("Webhook fout")
        return jsonify({"status": "error", "message": "Er is een fout opgetreden bij het aanmaken van het issue."}), 500
