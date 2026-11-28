"""Exporteren van te-laatboetes (csv, json, pdf).

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from datetime import date, datetime, timezone
from flask import render_template, redirect, url_for, send_from_directory, current_app

from python.sql_commands import *
from python.sql_utils import *
from python.utils import *
from python.achievements import get_achievements, get_user_badges, badges_for_users, total_xp, get_level_progress, get_active_boost
from python.bug_reports import load_allowed_labels

from ._shared import non_api_routes, logger
from ._constants import *

FINES_EXPORT_COLUMNS = ["id", "user_uuid", "loan_uuid", "amount", "reason", "created_at", "paid_at", "user_name"]
FINES_DISPLAY_COLUMNS = {
    "id": "ID",
    "user_uuid": "Lid (uuid)",
    "loan_uuid": "Lening (uuid)",
    "amount": "Bedrag (€)",
    "reason": "Reden",
    "created_at": "Aangemaakt op",
    "paid_at": "Betaald op",
    "user_name": "Lid",
}


def _fines_export_data():
    """Gedeelde query voor de drie boete-exporten."""
    library = session["library"]
    try:
        rows = sql_command(
            sql.SQL("""SELECT f.id, f.user_uuid, f.loan_uuid, f.amount, f.reason,
                              f.created_at, f.paid_at, {0}
                       FROM {1} f
                       LEFT JOIN {2} u ON u.uuid = f.user_uuid
                       ORDER BY f.created_at DESC""").format(
                full_name_sql(),
                sql.Identifier("books", library + "_fines"),
                find_table("db_users", library),
            )
        )
    except psycopg.Error:
        logger.exception("Database error")
        rows = []

    # uuid's en datums zijn niet serialiseerbaar voor JSON; CSV en JSON
    # krijgen daarom dezelfde omgezette waarden.
    data = [
        (r[0], str(r[1]) if r[1] else "", str(r[2]) if r[2] else "",
         float(r[3]) if r[3] is not None else None, r[4],
         r[5].isoformat() if r[5] else "", r[6].isoformat() if r[6] else "",
         (r[7] or str(r[1])) if r[1] else "")
        for r in (rows or [])
    ]
    return FINES_EXPORT_COLUMNS, data


@non_api_routes.route("/export/fines.csv")
def export_fines():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("boetes_export"):
        return redirect(url_for("non_api_routes.fines_page"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.fines_page"))

    cols, rows = _fines_export_data()
    return csv_response("boetes.csv", cols, rows)


@non_api_routes.route("/export/fines.json")
def export_fines_json():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("boetes_export"):
        return redirect(url_for("non_api_routes.fines_page"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.fines_page"))

    cols, rows = _fines_export_data()
    data = [dict(zip(cols, r)) for r in rows]
    return json_response("boetes.json", data)


@non_api_routes.route("/export/fines.pdf")
def export_fines_pdf():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("boetes_export"):
        return redirect(url_for("non_api_routes.fines_page"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.fines_page"))

    library = session["library"]
    cols, rows = _fines_export_data()
    return pdf_response(
        "boetes.pdf",
        f"Boetesoverzicht - {library}",
        [FINES_DISPLAY_COLUMNS[c] for c in cols],
        rows,
    )
