"""ISBN-lookup voor de barcode-bridge via Google Books.

De client krijgt behalve de boekgegevens een kort geldig, ondertekend
cover-token: alleen daarmee mag `create_book` de cover zelf server-side
ophalen. Onderdeel van `python.site_routes`; zie `__init__.py`.
"""
from flask import jsonify, request

from python.sql_utils import *
from python.utils import *

from ._shared import api_routes, limiter, logger
from ._constants import *


@api_routes.route("/api/isbn/lookup", methods=["GET"])
@limiter.limit("30 per minute")
def isbn_lookup():
    """Zoekt één boek op ISBN (met geldig controlecijfer)."""
    if not logged_in():
        return jsonify({"status": "fail", "message": "Geen toegang"}), 401
    library = session.get("library")
    if not library or session.get("user_role") not in BOOK_MANAGE_ROLES:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if not subscription_allows("barcode_bridge", library):
        return jsonify({"status": "fail", "message": "Add-on niet actief"}), 403

    from python.google_books import (
        GoogleBooksError,
        GoogleBooksRateLimit,
        search_by_isbn,
        sign_cover_url,
    )

    isbn = (request.args.get("isbn") or "").strip()
    try:
        book = search_by_isbn(isbn)
    except ValueError:
        return jsonify({"status": "fail", "message": "Ongeldig ISBN"}), 400
    except GoogleBooksRateLimit:
        return jsonify({"status": "fail", "message": "Google Books-quota is tijdelijk bereikt. Probeer het later opnieuw."}), 429
    except GoogleBooksError:
        return jsonify({"status": "fail", "message": "Google Books is nu niet bereikbaar. Probeer het straks opnieuw."}), 502

    if not book:
        return jsonify({"status": "fail", "message": "Geen boek gevonden voor dit ISBN"}), 404

    cover_token = None
    if book.get("cover"):
        try:
            cover_token = sign_cover_url(book["cover"], library=library)
        except Exception:
            logger.exception("Kon cover-token niet ondertekenen")

    return jsonify({
        "status": "success",
        "book": {
            "title": book.get("title", ""),
            "author": book.get("author", ""),
            "cover": book.get("cover", ""),
            "gid": book.get("gid", ""),
            "link": book.get("link", ""),
            "isbn": book.get("isbn", ""),
            "cover_token": cover_token,
        },
    }), 200
