"""Alle routes van AperioLibrum, opgesplitst per onderwerp.

Vervangt het oude `python/api_routes.py` (2954 regels) en
`python/non_api_routes.py` (1508 regels). `app.py` haalt zijn blueprints
hiervandaan:

    from python.site_routes import api_routes, non_api_routes, csrf, limiter

Structuur:
    _shared.py      blueprint-objecten, csrf, limiter en logger
    _constants.py   constanten uit de twee oude bestanden
    api_*.py        JSON-API, gerouteerd op het `api_routes`-blueprint
    pages_*.py      HTML-pagina's, gerouteerd op het `non_api_routes`-blueprint

Elk module is max. 500 regels en registreert zijn routes zelf; de imports
hieronder zijn dus alleen bedoeld om die registratie te triggeren. De volgorde
van de imports is de volgorde waarin de routes op de blueprint terechtkomen -
houd hem bij als je routes herverdeelt.

Bij het verhuizen van een functie: het blok gaat letterlijk mee (inclusief
decoratorvolgorde `@csrf.exempt` boven `@*.route` boven `@limiter.limit`), en
de module-importpreamble blijft hetzelfde voor alle modules in dezelfde helft.
"""

# Blueprint's en rate limiter; app.py initialiseert csrf en limiter hiermee.
from ._shared import api_routes, csrf, limiter, non_api_routes

# JSON-API
from . import api_misc
from . import api_login
from . import api_secret
from . import api_register
from . import api_achievements
from . import api_members
from . import api_me
from . import api_reservations
from . import api_swaps
from . import api_loans
from . import api_genres
from . import api_books
from . import api_barcode
from . import api_isbn
from . import api_vacations
from . import api_fines
from . import api_search
from . import api_reviews
from . import api_wishlist
from . import api_import
from . import api_book_requests
from . import api_friends
from . import api_webhooks
from . import api_reports
from . import api_kiosk
from . import api_sublibraries
from . import api_email_tracking
from . import admin_libraries
from . import admin_subscriptions
from . import admin_users
from . import admin_demo_books
from . import admin_verify_links
from . import admin_bug_labels
from . import admin_moderation
from . import admin_audit

# HTML-pagina's
from . import pages_home
from . import pages_public
from . import pages_presentations
from . import pages_auth
from . import pages_catalog
from . import pages_sublibraries
from . import admin_pages
from . import pages_social
from . import pages_dashboard
from . import pages_loans
from . import pages_export_books
from . import pages_export_members
from . import pages_export_loans
from . import pages_export_fines
from . import pages_kiosk
from . import pages_swaps
from . import pages_bridge

__all__ = ["api_routes", "non_api_routes", "csrf", "limiter"]