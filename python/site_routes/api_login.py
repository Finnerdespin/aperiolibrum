"""Inloggen: stap 1 en 2, sessie-token, wachtwoord vergeten en resetten.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import hmac
import bcrypt
import json
import secrets
from uuid import uuid4
from flask import jsonify, redirect, request
import os
import psycopg
import requests
from urllib.parse import urlencode

from python.sql_utils import *
from python.utils import *
from python.utils import _save_session_user
from python.mail import send_email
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

from ._shared import api_routes, csrf, limiter, logger, set_active_library
from ._constants import *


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

        set_active_library(name_db)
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

        set_active_library(rows[0][0])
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
            set_current_library(lib)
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
    """Controleert of de tabel voor verificatielinks bestaat.

    De tabel wordt eenmalig handmatig in Supabase aangemaakt (zie AGENTS.md). De
    app draait sinds de RLS-hardening met de beperkte `app_role`, die geen DDL in
    schema `public` mag uitvoeren. Ontbreekt de tabel, dan loggen we dat; de
    daaropvolgende INSERT faalt dan met een duidelijke fout.
    """
    try:
        sql_command("SELECT 1 FROM public.verify_links LIMIT 1")
    except Exception:
        logger.exception(
            "public.verify_links ontbreekt of is niet leesbaar; maak deze handmatig aan in Supabase"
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
        return None, (jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je e-mailadres en wachtwoord."}), 401)

    if not rows:
        return None, (jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je e-mailadres en wachtwoord."}), 401)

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
        return None, (jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je e-mailadres en wachtwoord."}), 401)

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
        return None, (jsonify({"status": "fail", "message": "Inloggen mislukt. Controleer je e-mailadres en wachtwoord."}), 401)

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

    set_current_library(library)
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
    if subscription_allows("xp"):
        granted = roll_login_boost(library, user_uuid)
        if granted:
            session["pending_xp_boost"] = granted

    return jsonify({"status": "success", "user": full_name, "role": role}), 200

@csrf.exempt
@api_routes.route("/api/forgot-password", methods=["POST"])
@limiter.limit("3 per 10 minutes")
def forgot_password():
    data = request.get_json(silent=True) or {}
    library = (data.get("library") or "").strip()
    email = normalize_email(data.get("email"))

    if not library or not email:
        return jsonify({"status": "fail", "message": "Incomplete gegevens"}), 400

    set_current_library(library)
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

    hashed = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    def _consume_and_reset(cur):
        # Token atomair consumeren (GitHub #104): precies één geldig,
        # niet-verlopen token op DELETE ... RETURNING, in dezelfde transactie als de
        # wachtwoordwijziging. Twee gelijktijdige verzoeken kunnen nooit
        # allebei slaan: de DELETE van het tweede ziet het token niet meer.
        cur.execute(
            "DELETE FROM password_reset_tokens WHERE token = %s AND expires_at > NOW() "
            "RETURNING user_uuid, library",
            (token,),
        )
        if cur.rowcount != 1:
            return None
        user_uuid, library = cur.fetchone()

        # De bibliotheek volgt pas uit het token; zet de RLS-context alsnog
        # vóór de UPDATE op de tenant-tabel db_users.
        refresh_rls_context(cur, library)
        cur.execute(
            sql.SQL("UPDATE {0} SET hashed_password = %s, use_password = TRUE WHERE uuid = %s").format(
                find_table("db_users", library)
            ),
            (hashed, str(user_uuid)),
        )
        if cur.rowcount != 1:
            raise RuntimeError("Gebruiker bij reset-token niet gevonden (bibliotheek: %s)" % library)
        return library

    try:
        library = sql_transaction_fn(_consume_and_reset)
    except Exception:
        logger.exception("Database error bij voltooien reset_password")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    if library is None:
        return jsonify({"status": "fail", "message": "Ongeldige of verlopen herstelcode"}), 400

    return jsonify({"status": "success", "message": "Wachtwoord succesvol gewijzigd. Je kunt nu inloggen."}), 200


# ── Google login ──────────────────────────────────────────────────────────────

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def _google_credentials():
    return os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")


@csrf.exempt
@api_routes.route("/api/auth/google/start", methods=["GET"])
def google_login_start():
    library = (request.args.get("library") or "").strip()

    if not library:
        return redirect("/login/?google_error=Kies+eerst+een+bibliotheek.")

    try:
        rows = sql_command("SELECT 1 FROM all_dbs WHERE name_db = %s", (library,))
    except Exception:
        logger.exception("Database error bij google_login_start")
        return redirect("/login/?google_error=Serverfout.")
    if not rows:
        return redirect("/login/?google_error=Bibliotheek+niet+gevonden.")

    client_id, _ = _google_credentials()
    if not client_id:
        return redirect("/login/?google_error=Google+login+is+niet+geconfigureerd.")

    state = secrets.token_urlsafe(32)
    session["google_oauth_state"] = state
    session["google_oauth_library"] = library

    redirect_uri = base_url() + "/api/auth/google/callback"
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return redirect(GOOGLE_AUTH_URL + "?" + urlencode(params))


@csrf.exempt
@api_routes.route("/api/auth/google/callback", methods=["GET"])
def google_login_callback():
    state = (request.args.get("state") or "").strip()
    stored_state = session.get("google_oauth_state")
    library = session.get("google_oauth_library")

    if not state or not stored_state or not hmac.compare_digest(state, stored_state):
        return redirect("/login/?google_error=Ongeldige+OAuth+state.")

    session.pop("google_oauth_state", None)
    session.pop("google_oauth_library", None)

    code = (request.args.get("code") or "").strip()
    if not code:
        err = request.args.get("error") or "Geen+autorisatiecode+ontvangen."
        return redirect("/login/?google_error=" + err)

    if not library:
        return redirect("/login/?google_error=Bibliotheek+ontbreekt.")

    try:
        rows = sql_command("SELECT 1 FROM all_dbs WHERE name_db = %s", (library,))
    except Exception:
        logger.exception("Database error bij google_login_callback")
        return redirect("/login/?google_error=Serverfout.")
    if not rows:
        return redirect("/login/?google_error=Bibliotheek+niet+gevonden.")

    client_id, client_secret = _google_credentials()
    if not client_id or not client_secret:
        return redirect("/login/?google_error=Google+login+is+niet+geconfigureerd.")

    redirect_uri = base_url() + "/api/auth/google/callback"
    try:
        token_resp = requests.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
    except Exception:
        logger.exception("Netwerkfout bij Google token exchange")
        return redirect("/login/?google_error=Netwerkfout+bij+Google.")

    if not token_resp.ok:
        logger.warning("Google token exchange mislukt: %s", token_resp.text)
        return redirect("/login/?google_error=Google+inloggen+mislukt.")

    access_token = (token_resp.json() or {}).get("access_token")
    if not access_token:
        return redirect("/login/?google_error=Geen+access+token+van+Google.")

    try:
        info_resp = requests.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": "Bearer " + access_token},
            timeout=10,
        )
    except Exception:
        logger.exception("Netwerkfout bij ophalen Google profiel")
        return redirect("/login/?google_error=Netwerkfout+bij+Google.")

    if not info_resp.ok:
        return redirect("/login/?google_error=Kon+Google+profiel+niet+ophalen.")

    info = info_resp.json() or {}
    email = normalize_email(info.get("email"))
    if not email:
        return redirect("/login/?google_error=Geen+e-mailadres+van+Google.")
    if not info.get("email_verified", False):
        return redirect("/login/?google_error=E-mailadres+niet+geverifieerd+bij+Google.")

    set_current_library(library)
    try:
        suffix = load_email_suffix(library)
    except Exception:
        logger.exception("Fout bij laden email suffix")
        return redirect("/login/?google_error=E-maildomein+kon+niet+worden+geverifieerd.")
    if not email_allowed(email, suffix):
        return redirect("/login/?google_error=" + (suffix_rejected_message(suffix) or "E-mailadres+niet+toegestaan.").replace(" ", "+"))

    try:
        user_table = find_table("db_users", library)
        rows = sql_command(
            sql.SQL("SELECT uuid, {name_sql}, role, is_beta_tester, can_report FROM {table} WHERE LOWER(TRIM(email)) = %s LIMIT 1").format(
                name_sql=full_name_sql(), table=user_table
            ),
            (email,),
        )
    except Exception:
        logger.exception("Database error bij zoeken Google gebruiker")
        return redirect("/login/?google_error=Serverfout.")

    if rows:
        user_uuid, full_name, role, is_beta_tester, can_report = rows[0]
        user_uuid = str(user_uuid)
    else:
        first_name = (info.get("given_name") or "").strip()
        last_name = (info.get("family_name") or "").strip()
        if not first_name or not last_name:
            parts = (info.get("name") or email.split("@")[0]).split()
            first_name = (parts[0] if parts else "Google").strip()
            last_name = (" ".join(parts[1:]) if len(parts) > 1 else "Gebruiker").strip()
        if len(first_name) > 60:
            first_name = first_name[:60]
        if len(last_name) > 60:
            last_name = last_name[:60]

        try:
            prefix = initials_code(first_name, last_name)
            code = f"{prefix}{next_code(user_table, prefix)}"
            insert_rows = sql_command(
                sql.SQL("""
                    INSERT INTO {table} (first_name, last_name, role, use_password, hashed_password, code, email)
                    VALUES (%s, %s, 'user', FALSE, 'NULL', %s, %s)
                    RETURNING uuid, {name_sql};
                """).format(table=user_table, name_sql=full_name_sql()),
                (first_name, last_name, code, email),
            )
            if not insert_rows:
                return redirect("/login/?google_error=Kon+account+niet+aanmaken.")
            user_uuid, full_name = insert_rows[0]
            user_uuid = str(user_uuid)
            role = "user"
            is_beta_tester = False
            can_report = False
            award_welcome(library, user_uuid)
        except psycopg.errors.UniqueViolation:
            # Race: account werd inmiddels aangemaakt — haal het opnieuw op.
            rows = sql_command(
                sql.SQL("SELECT uuid, {name_sql}, role, is_beta_tester, can_report FROM {table} WHERE LOWER(TRIM(email)) = %s LIMIT 1").format(
                    name_sql=full_name_sql(), table=user_table
                ),
                (email,),
            )
            if not rows:
                return redirect("/login/?google_error=Kon+account+niet+aanmaken.")
            user_uuid, full_name, role, is_beta_tester, can_report = rows[0]
            user_uuid = str(user_uuid)
        except Exception:
            logger.exception("Database error bij aanmaken Google gebruiker")
            return redirect("/login/?google_error=Serverfout.")

    session.clear()
    session["library"] = library
    session["user"] = user_uuid
    session["user_name"] = full_name
    session["user_role"] = role
    session["is_beta"] = bool(is_beta_tester) or library_beta_always_on(library)
    session["can_report"] = bool(can_report)

    try:
        award_welcome(library, user_uuid)
        if subscription_allows("xp"):
            granted = roll_login_boost(library, user_uuid)
            if granted:
                session["pending_xp_boost"] = granted
    except Exception:
        logger.exception("Fout bij toekennen welcome/boost na Google login")

    return redirect("/start/")
