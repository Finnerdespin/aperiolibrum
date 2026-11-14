"""Beheerpagina voor deelbibs (afgeschermde selecties binnen een bibliotheek).

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
De pagina zelf is een shell: de lijst en het ledenbeheer komen uit
`/api/sublibraries` (zie `api_sublibraries.py`).
"""

from flask import render_template, redirect, url_for, session

from python.utils import logged_in, is_allowed_to
from python.sql_utils import *

from ._shared import non_api_routes


def sub_library_of_book(library, book_uuid):
    """Naam van de deelbib van een boek, of None.

    Tolerant: zolang de deelbib-tabellen niet bestaan (migratie nog niet
    toegepast) geeft dit None in plaats van een fout op de boekpagina.
    """
    try:
        rows = sql_command(
            sql.SQL("""SELECT sl.name FROM {0} b
                       JOIN {1} sl ON sl.id = b.sub_library_id
                       WHERE b.uuid = %s""").format(
                find_table("books", library),
                find_table("sub_libraries", library),
            ),
            (book_uuid,),
        )
        return rows[0][0] if rows else None
    except Exception:
        return None


@non_api_routes.route("/sublibraries/")
def sublibraries_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not is_allowed_to("admin"):
        return redirect(url_for("non_api_routes.books_menu"))

    return render_template("sublibraries/main.html", active="sublibraries", library=session.get("library"))
