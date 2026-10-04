"""Gedeelde bouwstenen voor alle route-modules in `python.site_routes`.

De blueprint-objecten, de CSRF-beveiliging en de rate limiter staan hier zodat
elk route-module dezelfde instantie gebruikt. Stonden eerder bovenaan
`api_routes.py` (blueprint + limiter) en `non_api_routes.py` (blueprint + csrf).
"""
import logging

import dotenv
from flask import Blueprint
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf import CSRFProtect

dotenv.load_dotenv()

logger = logging.getLogger(__name__)

api_routes = Blueprint("api_routes", __name__)
non_api_routes = Blueprint("non_api_routes", __name__)

limiter = Limiter(key_func=get_remote_address, default_limits=["120 per minute"], storage_uri="memory://")
csrf = CSRFProtect()