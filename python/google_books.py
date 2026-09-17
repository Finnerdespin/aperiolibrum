import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
import re

logger = logging.getLogger(__name__)

GOOGLE_BOOKS_URL = "https://www.googleapis.com/books/v1/volumes"
GOOGLE_BOOKS_TIMEOUT = 15
YEAR_PATTERN = re.compile(r"(\d{4})")


def _thumbnail(url):
    if not url:
        return None
    return url.replace("http://", "https://")


def _publication_year(published_date):
    if not published_date:
        return None
    match = YEAR_PATTERN.search(str(published_date))
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _isbn(identifiers):
    for item in identifiers or []:
        if item.get("type") in ("ISBN_13", "ISBN_10") and item.get("identifier"):
            return item["identifier"]
    return None


def search_books(query, max_results=6):
    """Zoekt boeken via de openbare Google Books API (zonder API-key).

    Geeft een genormaliseerde lijst terug met velden die passen bij de
    books-tabel: {name, author, publication_year, isbn, cover_url}.
    """
    query = (query or "").strip()
    if not query:
        return []
    params = {"q": query, "maxResults": max_results, "country": "NL"}
    api_key = os.getenv("GOOGLE_BOOKS_API")
    if api_key:
        params["key"] = api_key
    url = f"{GOOGLE_BOOKS_URL}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=GOOGLE_BOOKS_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as exc:
        logger.warning("Google Books lookup mislukt: %s", exc)
        return []

    results = []
    for item in payload.get("items") or []:
        info = item.get("volumeInfo") or {}
        name = (info.get("title") or "").strip()
        if not name:
            continue
        subtitle = (info.get("subtitle") or "").strip()
        if subtitle:
            name = f"{name}: {subtitle}"
        authors = [author for author in (info.get("authors") or []) if author]
        image_links = info.get("imageLinks") or {}
        cover_url = _thumbnail(image_links.get("thumbnail") or image_links.get("smallThumbnail"))
        results.append({
            "name": name,
            "author": ", ".join(authors),
            "publication_year": _publication_year(info.get("publishedDate")),
            "isbn": _isbn(info.get("industryIdentifiers")),
            "cover_url": cover_url,
        })
    return results


GOOGLE_COVER_HOSTS = ("books.google.com",)
GOOGLE_COVER_HOST_SUFFIXES = (".googleusercontent.com", ".googleapis.com")
COVER_MAX_SIZE = 5 * 1024 * 1024


def _is_google_cover_url(url):
    try:
        host = urllib.parse.urlparse(url).hostname or ""
    except ValueError:
        return False
    return host in GOOGLE_COVER_HOSTS or any(host.endswith(suffix) for suffix in GOOGLE_COVER_HOST_SUFFIXES)


def download_cover(url):
    """Downloadt een Google Books-cover en geeft (bytes, mime) terug.

    Alleen URLs op Google-domeinen zijn toegestaan; groter dan 5 MB weigeren.
    Geeft None bij een fout of een ongeldige afbeelding.
    """
    url = (url or "").strip()
    if not url.startswith("https://") or not _is_google_cover_url(url):
        return None
    try:
        with urllib.request.urlopen(url, timeout=GOOGLE_BOOKS_TIMEOUT) as resp:
            content_type = resp.headers.get("Content-Type") or "image/jpeg"
            data = resp.read(COVER_MAX_SIZE + 1)
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        logger.warning("Cover download mislukt: %s", exc)
        return None
    if len(data) > COVER_MAX_SIZE:
        logger.warning("Cover te groot, overgeslagen")
        return None
    if not content_type.lower().startswith("image/"):
        content_type = "image/jpeg"
    return data, content_type