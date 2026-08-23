import io
import csv
import json as _json
import psycopg
from flask.wrappers import Response
from flask import session
from psycopg import sql
from python.sql_utils import sql_execute

import logging
logger = logging.getLogger(__name__)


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


def full_name_sql():
    """SQL expressie die de volledige naam van een gebruiker opbouwt."""
    return sql.SQL("trim(concat_ws(' ', first_name, middle_name, last_name))")


def logged_in():
    return bool(session.get("library") and session.get("user"))


def is_privileged():
    return session.get("user_role") in ("owner", "co-owner", "admin")


def is_owner_level():
    """Owner of co-owner: mag wachtwoorden en rechten wijzigen."""
    return session.get("user_role") in ("owner", "co-owner")

def can_manage_books():
    """Eigenaar, co-eigenaar en beheerder: boeken en leningen beheren."""
    return session.get("user_role") in ("owner", "co-owner", "admin")

def can_manage_genres():
    """Eigenaar, co-eigenaar en beheerder: genres beheren."""
    return session.get("user_role") in ("owner", "co-owner", "admin")

def can_manage_members():
    """Eigenaar, co-eigenaar en beheerder: leden beheren."""
    return session.get("user_role") in ("owner", "co-owner", "admin")

def can_export():
    """Eigenaar, co-eigenaar en beheerder: data exporteren."""
    return session.get("user_role") in ("owner", "co-owner", "admin")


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
