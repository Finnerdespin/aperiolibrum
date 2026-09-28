"""Google Books API-integratie voor het persoonlijke profiel (bio + favoriete boek).

Server-side search-proxy: Google Books heeft geen API-key nodig voor de
openbare zoek-API, maar via een optionele GOOGLE_BOOKS_API_KEY uit de
omgeving wordt een quilted/gestroomlijnde 400-per-dag-limiet voorkomen.
Vgl. python/storage.py en python/discord.py voor de urllib-huisstijl.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

GOOGLE_BOOKS_SEARCH_URL = "https://www.googleapis.com/books/v1/volumes"


class GoogleBooksError(Exception):
    """Google Books is (tijdelijk) niet bereikbaar."""


class GoogleBooksRateLimit(GoogleBooksError):
    """Google Books quota overschreden (HTTP 429): wacht en probeer later opnieuw."""


# Grenzen waarbinnen een favoriet boek veilig wordt opgeslagen
MAX_TITLE_LEN = 200
MAX_AUTHOR_LEN = 200
MAX_GID_LEN = 40
MAX_COVER_LEN = 400
MAX_LINK_LEN = 250
VALID_GID = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"


def search_books(query, max_results=8):
    """Zoekt boeken in Google Books en retourneert genormaliseerde items.

    Geeft een lijst dicts terug met `gid`, `title`, `author`, `cover` en
    `link`. Bij een onbereikbare Google Books API wordt een
    `GoogleBooksError` of `GoogleBooksRateLimit` (HTTP 429) gegooid.
    """
    if not query or not query.strip():
        return []
    params = {
        "q": query.strip(),
        "maxResults": max_results,
        "printType": "books",
        "langRestrict": "nl",
    }
    api_key = os.getenv("GOOGLE_BOOKS_API_KEY")
    if api_key:
        params["key"] = api_key
    url = GOOGLE_BOOKS_SEARCH_URL + "?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AperioLibrum/1.1 (+https://aperiolibrum.com)"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise GoogleBooksRateLimit(str(e.code))
        raise GoogleBooksError(f"HTTP {e.code}")
    except Exception as e:
        raise GoogleBooksError(str(e))

    items = []
    for item in payload.get("items") or []:
        info = item.get("volumeInfo") or {}
        gid = str(item.get("id") or "").strip()
        title = _clean(info.get("title"))
        if not gid or not title or len(gid) > MAX_GID_LEN:
            continue
        authors = [a for a in info.get("authors") or [] if isinstance(a, str)]
        author = " & ".join([a.strip() for a in authors if a.strip()])
        cover = ""
        img = info.get("imageLinks") or {}
        raw_cover = img.get("thumbnail") or img.get("smallThumbnail") or ""
        if raw_cover:
            cover = raw_cover.replace("http://", "https://", 1) if raw_cover.startswith("http://") else raw_cover
        link = info.get("infoLink") or ""
        if link and link.startswith("http://"):
            link = link.replace("http://", "https://", 1)
        items.append({
            "gid": gid[:MAX_GID_LEN],
            "title": title[:MAX_TITLE_LEN],
            "author": author[:MAX_AUTHOR_LEN],
            "cover": _https_only(cover)[:MAX_COVER_LEN],
            "link": _https_only(link)[:MAX_LINK_LEN],
        })
    return items


def serialize_favorite(data):
    """Valideert en normaliseert een vanuit de client ingestuurde favoriet.

    data moet een dict zijn met `gid` (verplicht) en `title` (verplicht);
    `author`, `cover` en `link` zijn optioneel en worden op waarde
    gevalideerd. Geeft een dict terug of None bij een ongeldige waarde.
    """
    if not isinstance(data, dict):
        return None

    gid = _clean(data.get("gid"))
    title = _clean(data.get("title"))
    if not gid or not title:
        return None
    if len(gid) > MAX_GID_LEN or not all(c in VALID_GID for c in gid):
        return None
    if len(title) > MAX_TITLE_LEN:
        title = title[:MAX_TITLE_LEN]

    author = _clean(data.get("author"))
    author = author[:MAX_AUTHOR_LEN] if len(author) > MAX_AUTHOR_LEN else author

    cover = _clean(data.get("cover"))
    if cover and not cover.startswith(("http://", "https://")):
        return None  # geen willekeurige protocollen opslaan
    cover = _https_only(cover)[:MAX_COVER_LEN]

    link = _clean(data.get("link"))
    if link and not link.startswith(("http://", "https://")):
        return None
    link = _https_only(link)[:MAX_LINK_LEN]

    return {"gid": gid, "title": title, "author": author, "cover": cover, "link": link}


def parse_stored_favorite(raw):
    """Zet een in de DB opgeslagen JSON-string (TEXT-kolom) om naar een dict of None."""
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return serialize_favorite(data)


def _clean(value):
    return str(value or "").strip()


def _https_only(url):
    if not url:
        return ""
    return url.replace("http://", "https://", 1) if url.startswith("http://") else url