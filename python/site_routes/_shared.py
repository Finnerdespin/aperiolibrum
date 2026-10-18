"""Gedeelde bouwstenen voor alle route-modules in `python.site_routes`.

De blueprint-objecten, de CSRF-beveiliging en de rate limiter staan hier zodat
elk route-module dezelfde instantie gebruikt. Stonden eerder bovenaan
`api_routes.py` (blueprint + limiter) en `non_api_routes.py` (blueprint + csrf).
"""
import logging

import dotenv
from flask import Blueprint, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf import CSRFProtect

dotenv.load_dotenv()

logger = logging.getLogger(__name__)

api_routes = Blueprint("api_routes", __name__)
non_api_routes = Blueprint("non_api_routes", __name__)

limiter = Limiter(key_func=get_remote_address, default_limits=["120 per minute"], storage_uri="memory://")
csrf = CSRFProtect()


SESSION_IDENTITY_KEYS = ("user", "user_name", "user_role", "is_beta", "can_report", "pending_xp_boost")


def set_active_library(library):
    """Zet de actieve bibliotheek in de sessie (multi-tenancy-isolatie).

    Wijzigt de bibliotheek t.o.v. de huidige sessie, dan wordt elke bestaande
    login-identiteit gewist. Zo kan een al ingelogde sessie niet zonder opnieuw
    in te loggen 'meeliften' naar een andere bibliotheek en daar met de oude
    rol rechten uitoefenen.
    """
    if session.get("library") != library:
        for key in SESSION_IDENTITY_KEYS:
            session.pop(key, None)
    session["library"] = library