from flask.wrappers import Response
from datetime import datetime, timezone, timedelta
from flask import session, request, g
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


def current_avatar_url():
    """Publieke Storage-URL van de profielfoto van de ingelogde gebruiker.

    Leeg als de gebruiker geen foto heeft. Wordt één keer per sessie uit de
    database gehaald en daarna in de sessie bewaard, zodat elke pagina geen
    extra query hoeft te doen. `api_me.py` houdt de sessie bij na het
    uploaden of verwijderen van een foto. De cache is gekoppeld aan de
    user_uuid, zodat een volgende login nooit de foto van iemand anders
    toont.
    """
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return ""
    if session.get("avatar_url_user") == user_uuid:
        return session.get("avatar_url") or ""
    avatar = ""
    try:
        rows = sql_command(
            sql.SQL("SELECT avatar_url FROM {0} WHERE uuid = %s").format(find_table("db_users", library)),
            (user_uuid,),
        )
        avatar = (rows[0][0] if rows else "") or ""
    except Exception:
        logger.exception("Database error bij ophalen profielfoto")
        avatar = ""
    session["avatar_url"] = avatar
    session["avatar_url_user"] = user_uuid
    return avatar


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
    """Feature-gating voor gratis features en betaalde add-ons.

    Een feature is toegestaan als:
      * er geen rij voor bestaat in `public.subscription_features` (onbekende
        feature, fail-open zodat bestaande features niet stukgaan);
      * `free = true` staat (altijd inbegrepen);
      * `in_development = true` staat (nog niet in de verkoop);
      * `purchasable = false` staat (geen add-on);
      * de bibliotheek de add-on heeft aangeschaft via `all_dbs.add_ons`.

    `all_dbs.add_ons` is een JSONB-lijst met feature-sleutels: de add-on wordt
    per bibliotheek gekocht, niet per gebruiker. Feature-config en add-on-lijst
    worden per request gecached op `flask.g`.
    """
    library = library or session.get("library")
    if not library:
        return False

    cache = _subscription_cache()
    key = (library, feature)
    if key not in cache:
        cache[key] = _subscription_feature_allowed(feature, library)
    return cache[key]


def _subscription_cache():
    """Per-request cache voor `subscription_allows` (zonder app-context: lege dict)."""
    try:
        cache = getattr(g, "_subscription_cache", None)
        if cache is None:
            cache = {}
            g._subscription_cache = cache
        return cache
    except RuntimeError:
        return {}


def _subscription_feature_allowed(feature, library):
    """Lost de toelatingsregels op voor één feature."""
    try:
        rows = sql_command(
            "SELECT free, purchasable, in_development FROM public.subscription_features WHERE feature = %s",
            (feature,),
        )
    except Exception:
        logger.exception("Database error bij subscription_allows")
        return True

    if not rows:
        return True

    free, purchasable, in_development = (bool(rows[0][0]), bool(rows[0][1]), bool(rows[0][2]))
    if free or in_development or not purchasable:
        return True
    # check add_ons
    if feature in _library_add_ons(library):
        return True
    # check packages
    return feature in _library_package_features(library)


def _library_add_ons(library):
    """Geeft de set gekochte add-on-sleutels van een bibliotheek terug."""
    try:
        rows = sql_command("SELECT add_ons FROM all_dbs WHERE name_db = %s", (library,))
    except Exception:
        logger.exception("Database error bij _library_add_ons")
        return set()

    if not rows or rows[0][0] is None:
        return set()

    value = rows[0][0]
    if isinstance(value, str):
        try:
            value = _json.loads(value)
        except ValueError:
            logger.warning("Ongeldige add_ons-waarde voor bibliotheek %s", library)
            return set()
    if isinstance(value, (list, tuple, set)):
        return {str(item) for item in value}
    return set()


def _library_package_features(library):
    """Geeft de set features die via gekochte pakketten beschikbaar zijn."""
    try:
        rows = sql_command("SELECT packages FROM all_dbs WHERE name_db = %s", (library,))
    except Exception:
        logger.exception("Database error bij _library_package_features")
        return set()

    if not rows or rows[0][0] is None:
        return set()

    value = rows[0][0]
    if isinstance(value, str):
        try:
            value = _json.loads(value)
        except ValueError:
            return set()
    if not isinstance(value, (list, tuple, set)):
        return set()

    # fetch package features
    package_names = [str(p) for p in value]
    if not package_names:
        return set()
    try:
        rows = sql_command(
            "SELECT features FROM public.subscription_packages WHERE name = ANY(%s)",
            (package_names,),
        )
    except Exception:
        logger.exception("Database error bij ophalen package features")
        return set()

    result = set()
    for r in rows:
        v = r[0]
        if isinstance(v, str):
            try:
                v = _json.loads(v)
            except ValueError:
                continue
        if isinstance(v, (list, tuple, set)):
            result.update(str(f) for f in v)
    return result
# bevat per feature free (altijd inbegrepen), purchasable (betaalde add-on),
# monthly_pricing/yearly_pricing, badge, in_development (true = niet tonen) en
# icon. Welke add-ons een bibliotheek daadwerkelijk gekocht heeft, staat in de
# JSONB-lijst `all_dbs.add_ons`; `subscription_allows()` vergelijkt die twee.
# De prijs van het basispakket staat in de meta-rij `feature = 'tier'`.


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
        "packages": [],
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

    # Pakketten ophalen
    packages = []
    try:
        prows = sql_command(
            "SELECT name, display_name, monthly_pricing, yearly_pricing, features, badge, icon, in_development "
            "FROM public.subscription_packages ORDER BY monthly_pricing"
        )
        for name, display, monthly, yearly, feats, badge, icon, indev in prows:
            if indev:
                continue
            fval = feats
            if isinstance(fval, str):
                try:
                    fval = _json.loads(fval)
                except ValueError:
                    fval = []
            packages.append({
                "name": name,
                "label": display or name,
                "monthlyPrice": float(monthly or 0),
                "yearlyPrice": float(yearly or 0),
                "features": list(fval) if isinstance(fval, (list, tuple)) else [],
                "badge": badge or "",
                "icon": icon or "package",
            })
    except Exception:
        logger.exception("Database error bij ophalen packages")

    return {
        "base": base,
        "included": included,
        "addons": addons,
        "packages": packages,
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


def send_login_code(library, user_uuid, full_name, recipient_email):
    """Genereert een logincode, slaat die op en verstuurt hem per e-mail."""
    code = str(_secrets.randbelow(10**LOGIN_CODE_LENGTH)).zfill(LOGIN_CODE_LENGTH)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=LOGIN_CODE_EXPIRY_MINUTES)

    sql_execute(
        sql.SQL("UPDATE {0} SET login_code = %s, login_code_ip = NULL, login_code_expires_at = %s WHERE uuid = %s").format(
            find_table("db_users", library)
        ),
        (code, expires_at, user_uuid),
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