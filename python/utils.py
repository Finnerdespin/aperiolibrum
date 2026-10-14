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


def subscription_allows(feature, library=None):
    """Server-side feature-gate.

    Een feature is toegestaan als die gratis is (`free = true` in
    `public.subscription_features`) of als de bibliotheek er een entitlement voor
    heeft (`public.library_features.enabled`). Zonder gratis- of gekochte feature
    is de uitkomst fail-closed: False. Ontbreekt `library`, dan valt die terug op
    de sessie. Zie test/add_library_features.py voor de tabel + grandfathering.
    """
    if library is None:
        library = session.get("library")
    try:
        rows = sql_command(
            "SELECT free FROM public.subscription_features WHERE feature = %s",
            (feature,),
        )
    except Exception:
        logger.exception("Database error bij subscription_allows")
        return False
    if not rows:
        return False
    if rows[0][0]:
        return True
    if not library:
        return False
    try:
        ent = sql_command(
            "SELECT enabled FROM public.library_features WHERE library = %s AND feature = %s",
            (library, feature),
        )
    except Exception:
        logger.exception("Database error bij subscription_allows (entitlement)")
        return False
    return bool(ent and ent[0][0])


# Alle abonnement-/add-on-config staat in de DB (public.subscription_features):
# free (altijd inbegrepen), purchasable (betaalde add-on), monthly_pricing/
# yearly_pricing, badge, in_development (true = niet tonen) en icon. De prijs van
# het basispakket staat in de meta-rij `feature = 'tier'` (display_name
# 'Abonnement'). Zie test/remove_subscription_tiers.py (free-kolom) en
# test/add_subscription_feature_meta.py (add-on-meta).


def subscription_catalog():
    """Bouwt de catalogus voor de "bouw je abonnement"-wizard op de landingspagina.

    Alles komt live uit `public.subscription_features`. Er zijn geen tiers meer:
    features met `free = true` zijn altijd inbegrepen, features met
    `purchasable = true` zijn betaalde add-ons. De basispakket-prijs komt uit de
    meta-rij `feature = 'tier'`. Vorm:
        {"base": {label, monthlyPrice, yearlyPrice},
         "included": [feature, ...],
         "addons": [feature, ...],
         "features": {feature: {label, free, purchasable, monthlyPrice,
                                yearlyPrice, badge, inDevelopment, icon}}}
    """
    empty = {
        "base": {"label": "Abonnement", "monthlyPrice": 0.0, "yearlyPrice": 0.0},
        "included": [],
        "addons": [],
        "features": {},
    }
    try:
        rows = sql_command(
            "SELECT feature, display_name, free, purchasable, monthly_pricing, "
            "yearly_pricing, badge, in_development, icon "
            "FROM public.subscription_features ORDER BY feature"
        )
    except Exception:
        logger.exception("Database error bij subscription-meta")
        return empty

    base = dict(empty["base"])
    included, addons, features = [], [], {}
    for feature, display_name, free, purchasable, monthly, yearly, badge, indev, icon in rows:
        label = display_name or feature.replace("_", " ")
        if feature == "tier":
            base = {
                "label": label,
                "monthlyPrice": float(monthly or 0),
                "yearlyPrice": float(yearly or 0),
            }
            continue
        meta = {
            "label": label,
            "free": bool(free),
            "purchasable": bool(purchasable),
            "monthlyPrice": float(monthly or 0),
            "yearlyPrice": float(yearly or 0),
            "badge": badge or "",
            "inDevelopment": bool(indev),
            "icon": icon or "sparkles",
        }
        features[feature] = meta
        if meta["inDevelopment"]:
            continue
        if meta["free"]:
            included.append(feature)
        elif meta["purchasable"]:
            addons.append(feature)

    return {
        "base": base,
        "included": included,
        "addons": addons,
        "features": features,
    }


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