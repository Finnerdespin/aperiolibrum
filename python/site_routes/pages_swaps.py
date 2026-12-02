"""Boekruilen-pagina (swaps) en -overzicht."""

from flask import render_template, redirect, url_for, session

from python.sql_utils import sql_command, find_table
from python.utils import logged_in

from ._shared import non_api_routes, logger
from ._constants import *
from python.site_routes.api_swaps import _get_my_swaps, _get_swap_candidates, _get_my_active_loans


@non_api_routes.route("/swaps/")
def swaps_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))

    library = session["library"]
    user_uuid = session.get("user")

    swaps = _get_my_swaps(library, user_uuid)
    candidates = _get_swap_candidates(library, user_uuid)
    my_loans = _get_my_active_loans(library, user_uuid)

    return render_template(
        "swaps/main.html",
        swaps=swaps,
        candidates=candidates,
        my_loans=my_loans,
        active="swaps",
    )
