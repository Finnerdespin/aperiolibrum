from flask.wrappers import Response
from datetime import datetime, timezone, timedelta
from flask import session, request
from psycopg import sql
import secrets as _secrets
from python.mail import send_email
from python.sql_utils import sql_execute, sql_command, find_table
import logging
import io
import csv
import json as _json
import psycopg
import re

logger = logging.getLogger(__name__)

# LOGIN VARS
LOGIN_CODE_LENGTH = 6
LOGIN_CODE_EXPIRY_MINUTES = 10

# MAIL VARS
FIRST_LOGIN_CODE_TEMPLATE_ID = "first-login-code"
FIRST_LOGIN_CODE_SENDER_EMAIL = "register@aperiolibrum.com"
FIRST_LOGIN_CODE_SENDER_NAME = "AperioLibrum | Eerste login"
SUPPORT_EMAIL = "mailto:contact@aperiolibrum.com"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# ROLE VARS
roles = {"super_owner": 5, "owner": 4, "co-owner": 3, "admin": 2, "leerkracht": 1, "user": 0}
ROLE_LABELS = {"super_owner": "Super-eigenaar", "owner": "Eigenaar", "co-owner": "Co-eigenaar", "admin": "Beheerder", "leerkracht": "Leerkracht", "user": "Lener"}

# SUBSCRIPTION VARS
SUBSCRIPTION_LEVELS = {"starter": 0, "pro": 1, "ultra": 2}


def csv_response(filename, header, rows):
    """Geeft rijen terug als downloadbare CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    resp = Response(buf.getvalue(), mimetype="text/csv")
    resp.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return resp


def json_response(filename, data):
    """Geeft een lijst terug als downloadbare JSON."""
    resp = Response(_json.dumps(data, ensure_ascii=False, indent=2), mimetype="application/json")
    resp.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return resp


def pdf_response(filename, title, header, rows):
    """Geeft rijen terug als downloadbare PDF (A4 staand, tabel met NL-koppen)."""
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(4)

    safe_rows = [(tuple(str(c) if c is not None else "" for c in r)) for r in rows]
    widths = _pdf_column_widths(pdf, [str(h) for h in header], safe_rows)

    pdf.set_fill_color(220, 220, 220)
    _pdf_draw_row(pdf, widths, [str(h) for h in header], bold=True)
    pdf.ln(1)

    for row in safe_rows:
        _pdf_draw_row(pdf, widths, list(row))

    buf = io.BytesIO()
    pdf.output(buf)
    buf.seek(0)
    resp = Response(buf.getvalue(), mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return resp


def _pdf_draw_row(pdf, widths, cells, bold=False):
    """Tekent een tabelrij, regel voor regel, met paginabreuk voor lange rijen."""
    line_h = 5
    pdf.set_font("Helvetica", "B" if bold else "", 9)
    wrapped = [_pdf_wrap(pdf, w, c) for w, c in zip(widths, cells)]
    max_lines = max((len(lines) for lines in wrapped), default=1)
    y0 = pdf.get_y()
    if y0 + max_lines * line_h > pdf.page_break_trigger:
        pdf.add_page()
        y0 = pdf.get_y()
    for line_idx in range(max_lines):
        y = y0 + line_idx * line_h
        for i, w in enumerate(widths):
            text = wrapped[i][line_idx] if line_idx < len(wrapped[i]) else ""
            pdf.set_xy(int(sum(widths[:i])) + pdf.l_margin, y)
            pdf.cell(w, line_h, text, border=1, fill=bold, align="L")
    pdf.set_y(y0 + max_lines * line_h)


def _pdf_column_widths(pdf, header, rows):
    """Bepaalt kolombreedtes zodat koppen en celtekst passen (totaal = A4 breedte minus marges)."""
    page_width = pdf.w - pdf.l_margin - pdf.r_margin
    n = len(header)
    pdf.set_font("Helvetica", "B", 9)
    header_w = [pdf.get_string_width(h) + 6 for h in header]
    pdf.set_font("Helvetica", "", 9)
    data_w = []
    for row in rows:
        for i, cell in enumerate(row):
            width = pdf.get_string_width(cell) + 6
            if len(data_w) <= i:
                data_w.append(width)
            else:
                data_w[i] = max(data_w[i], width)
    widths = [max(header_w[i], data_w[i]) if i < len(data_w) else header_w[i] for i in range(n)]

    # Max 40% van de paginabreedte per kolom, rest wordt gewrapt.
    cap = page_width * 0.4
    widths = [min(w, cap) for w in widths]
    total = sum(widths)
    scale = min(1.0, page_width / total)
    widths = [w * scale for w in widths]
    total = sum(widths)
    widths[0] += page_width - total
    return widths


def _pdf_wrap(pdf, width, text):
    """Breekt een celtekst over meerdere regels op basis van de kolombreedte (actief font)."""
    words = str(text).split()
    lines = []
    current = ""
    for word in words:
        trial = (current + " " + word).strip()
        if pdf.get_string_width(trial) <= width - 3:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def full_name_sql():
    """SQL expressie die de volledige naam van een gebruiker opbouwt."""
    return sql.SQL("trim(concat_ws(' ', first_name, middle_name, last_name))")


def logged_in():
    """Checkt of er is ingelogd"""
    return bool(session.get("library") and session.get("user"))



def is_allowed_to(needed_permission):
    """Checkt of de rol hetzelfde of meer kan dan de gevraagde rol"""
    return roles.get(str(session.get("user_role")), 0) >= roles[needed_permission]


def _save_session_user(library, user_name, token):
    """Slaat de gebruikersnaam op in de library_sessions tabel."""
    try:
        sql_execute(
            "UPDATE library_sessions SET user_name = %s WHERE name_db = %s AND token = %s",
            (user_name, library, token),
        )
    except psycopg.Error as e:
        logger.exception("Database error")
        pass


def is_valid_email(value):
    """Checkt of de email geldig is"""
    return bool(value) and EMAIL_PATTERN.match(value) is not None


def normalize_email(value):
    """Geeft een lowercase gestripte email terug"""
    email = (value or "").strip().lower()
    return email or None


def load_email_suffix(library):
    """Geeft de ingestelde e-mailsuffix van een bibliotheek terug, of None als er geen is."""
    rows = sql_command("SELECT email_suffix FROM all_dbs WHERE name_db = %s", (library,))
    if not rows or not rows[0][0]:
        return None
    suffix = str(rows[0][0]).strip().lower().lstrip("@")
    return suffix or None


def library_beta_always_on(library):
    """Geeft True terug als een bibliotheek beta-functies altijd aan heeft (testbibliotheken)."""
    try:
        rows = sql_command("SELECT beta_always_on FROM all_dbs WHERE name_db = %s", (library,))
    except Exception:
        logger.exception("Database error bij library_beta_always_on")
        return False
    return bool(rows and rows[0][0])


def library_subscription(library):
    """Geeft het abonnement van een bibliotheek terug ('starter', 'pro' of 'ultra')."""
    try:
        rows = sql_command("SELECT subscription FROM all_dbs WHERE name_db = %s", (library,))
    except Exception:
        logger.exception("Database error bij library_subscription")
        return "starter"
    value = rows[0][0] if rows and rows[0][0] else "starter"
    return value if value in SUBSCRIPTION_LEVELS else "starter"


def subscription_allows(feature, library=None):
    """Zet een feature-functie aan/uit op basis van het abonnement van de bibliotheek.

    Elke feature heeft een BOOLEAN-kolom in `public.subscriptions` (één rij per tier:
    starter/pro/ultra). Bij een nieuw feature MOET die kolom toegevoegd worden; zonder
    kolom is het feature op geen enkel niveau beschikbaar (fail-closed).
    """
    library = library or session.get("library")
    if not library:
        return False
    tier = library_subscription(library)
    try:
        rows = sql_command(
            sql.SQL("SELECT {0} FROM public.subscriptions WHERE tier = %s").format(
                sql.Identifier(feature)
            ),
            (tier,),
        )
    except Exception:
        logger.exception("Database error bij subscription_allows")
        return False
    return bool(rows and rows[0] and rows[0][0])


def subscription_labels():
    """Geeft {feature: display_name} terug voor alle kolommen van public.subscriptions."""
    try:
        rows = sql_command(
            "SELECT feature, display_name FROM public.subscription_features ORDER BY feature"
        )
        return {r[0]: r[1] for r in rows}
    except Exception:
        logger.exception("Database error bij subscription_labels")
        return {}


# Feature-groepen voor de vergelijkings tabel op de landingspagina. De volgorde
# hier is de volgorde in de tabel. Een feature-kolom die hier niet bij staat komt
# in een 'Overig'-groep onderaan (met een warning in de log), zodat een nieuwe
# DB-kolom nooit stilletjes uit de tabel verdwijnt.
SUBSCRIPTION_FEATURE_GROUPS = (
    ("Boeken & leden", ("boeken", "uitleningen", "leden", "boek_aanvragen")),
    ("Reserveringen & overzichten", ("reserveringen", "statistieken", "exports")),
    ("Meldingen & prestaties", ("e-mail_meldingen", "discord", "prestaties")),
)

# Welke tier de uitgelichte kolom krijgt in de vergelijkingstabel.
SUBSCRIPTION_HIGHLIGHTED_TIER = "pro"

SUBSCRIPTION_TIER_ORDER = ("starter", "pro", "ultra")


def _subscription_matrix():
    """Leest de feature-matrix uit public.subscriptions.

    Geeft (feature_cols, matrix, pricing) terug: matrix[tier] is {feature: bool}
    en pricing[tier] is (monthly, yearly). Bij een databasefout lege waarden, zodat
    callers zelf beslissen wat ze tonen (de tabel wil niets tonen, de paywall wil
    fail-closed).
    """
    try:
        col_rows = sql_command(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'subscriptions' "
            "ORDER BY ordinal_position"
        )
        colnames = [r[0] for r in col_rows]
        rows = sql_command("SELECT * FROM public.subscriptions ORDER BY tier")
    except Exception:
        logger.exception("Database error bij subscription-matrix")
        return [], {}, {}

    meta = {"tier", "monthly_pricing", "yearly_pricing"}
    feature_cols = [c for c in colnames if c not in meta]
    matrix, pricing = {}, {}
    for row in rows:
        data = dict(zip(colnames, row))
        tier = data.get("tier")
        if not tier:
            continue
        matrix[tier] = {c: bool(data.get(c)) for c in feature_cols}
        pricing[tier] = (
            float(data.get("monthly_pricing") or 0),
            float(data.get("yearly_pricing") or 0),
        )
    return feature_cols, matrix, pricing


def subscription_plans():
    """Geeft alle abonnementsplannen terug, live gelezen uit public.subscriptions.

    Per tier een dict met: tier, display_name, monthly_pricing, yearly_pricing,
    features (alle features die op dit niveau aan staan, met display_name) en
    new_features (alleen de features die óp dit niveau nieuw zijn t.o.v. de
    lagere tier, voor een 'Alles van starter + ...'-presentatie).
    """
    feature_cols, matrix, pricing = _subscription_matrix()
    labels = subscription_labels()
    plans = {}
    for tier, features in matrix.items():
        plans[tier] = {
            "tier": tier,
            "display_name": labels.get(tier, (tier or "").capitalize()),
            "monthly_pricing": pricing[tier][0],
            "yearly_pricing": pricing[tier][1],
            "features": [
                labels.get(c, c.replace("_", " ")) for c in feature_cols if features.get(c)
            ],
        }

    ordered = [t for t in SUBSCRIPTION_TIER_ORDER if t in plans]
    for i, tier in enumerate(ordered):
        if i == 0:
            plans[tier]["new_features"] = list(plans[tier]["features"])
        else:
            prev = set(plans[ordered[i - 1]]["features"])
            plans[tier]["new_features"] = [f for f in plans[tier]["features"] if f not in prev]

    return [plans[t] for t in ordered]


def subscription_comparison():
    """Voor de vergelijkings tabel op de landingspagina; live uit de DB.

    Geeft {"groups": [...], "plans": [...]} terug. Elke groep is
    {"section": str, "features": [{"key", "label"}, ...]} in de volgorde van
    SUBSCRIPTION_FEATURE_GROUPS; elk plan heeft de prijzen, een "highlighted"-vlag
    en de volledige {feature: bool}-matrix, zodat de template per cel een vinkje of
    een kruis kan tonen in plaats van een afgeleide bulletlijst.
    """
    feature_cols, matrix, pricing = _subscription_matrix()
    labels = subscription_labels()

    grouped = {f for _, features in SUBSCRIPTION_FEATURE_GROUPS for f in features}
    unmapped = [c for c in feature_cols if c not in grouped]
    if unmapped:
        logger.warning(
            "Subscription-features zonder groep, in 'Overig' gezet: %s", unmapped
        )

    def as_feature(key):
        return {"key": key, "label": labels.get(key, key.replace("_", " "))}

    groups = [
        {
            "section": section,
            "features": [as_feature(f) for f in features if f in feature_cols],
        }
        for section, features in SUBSCRIPTION_FEATURE_GROUPS
    ]
    if unmapped:
        groups.append({"section": "Overig", "features": [as_feature(f) for f in unmapped]})

    plans = [
        {
            "tier": tier,
            "display_name": labels.get(tier, (tier or "").capitalize()),
            "monthly_pricing": pricing[tier][0],
            "yearly_pricing": pricing[tier][1],
            "highlighted": tier == SUBSCRIPTION_HIGHLIGHTED_TIER,
            "features": matrix[tier],
        }
        for tier in SUBSCRIPTION_TIER_ORDER
        if tier in matrix
    ]
    return {"groups": [g for g in groups if g["features"]], "plans": plans}


def email_allowed(email, suffix):
    """Controleert of het e-mailadres eindigt op de suffix (hoofdletterongevoelig)."""
    if not suffix:
        return True
    return (email or "").strip().lower().endswith(suffix)


def email_conflict(library, email, exclude_uuid=None):
    """Geeft True terug als er al een account bestaat met dit e-mailadres."""
    query = "SELECT 1 FROM {0} WHERE LOWER(TRIM(email)) = %s"
    params = [email]
    if exclude_uuid:
        query += " AND uuid != %s"
        params.append(exclude_uuid)
    rows = sql_command(sql.SQL(query + " LIMIT 1").format(find_table("db_users", library)), tuple(params))
    return bool(rows)


def client_ip():
    """Geeft het publieke client-IP terug via request.remote_addr (vertrouwd na reverse proxy)."""
    return (request.remote_addr or "").strip()


def ip_network_prefix(value):
    """Geeft een grof netwerkprefix terug zodat kleine IP-wissels (DHCP, mobiele wissel) geen probleem zijn."""
    ip = (value or "").split(",")[0].strip().split("%")[0]
    if ":" in ip:
        return ":".join(ip.split(":")[:4])
    parts = ip.split(".")
    return ".".join(parts[:3]) if len(parts) == 4 else ip


def send_login_code(library, user_uuid, full_name, recipient_email):
    """Genereert een logincode, slaat die op en verstuurt hem per e-mail."""
    ip = client_ip()
    code = str(_secrets.randbelow(10**LOGIN_CODE_LENGTH)).zfill(LOGIN_CODE_LENGTH)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=LOGIN_CODE_EXPIRY_MINUTES)

    sql_execute(
        sql.SQL("UPDATE {0} SET login_code = %s, login_code_ip = %s, login_code_expires_at = %s WHERE uuid = %s").format(
            find_table("db_users", library)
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


def suffix_rejected_message(suffix):
    """Geeft het bericht terug voor het suffix, indien geweigerd"""
    if suffix:
        return f"Dit e-mailadres is niet toegestaan voor deze bibliotheek. Gebruik een adres dat eindigt op {suffix}."
    return "Dit e-mailadres is niet toegestaan voor deze bibliotheek."


def base_url():
    """Geeft de BASE_URL terug"""
    root_url = request.url_root.rstrip("/")
    forwarded_proto = (request.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip()
    if forwarded_proto == "https" and root_url.startswith("http://"):
        root_url = "https://" + root_url[len("http://"):]
    return root_url