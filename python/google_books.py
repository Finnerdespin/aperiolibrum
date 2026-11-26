"""Google Books API-integratie (profiel, ISBN-lookup en cover-tokens).

Server-side search-proxy: Google Books heeft geen API-key nodig voor de
openbare zoek-API, maar via een optionele GOOGLE_BOOKS_API_KEY uit de
omgeving wordt een quilted/gestroomlijnde 400-per-dag-limiet voorkomen.
Vgl. python/storage.py en python/discord.py voor de urllib-huisstijl.

`search_by_isbn()` zoekt gericht op ISBN zonder `langRestrict` (voor de
barcode-bridge). `sign_cover_url()`/`verify_cover_token()` ondertekenen een
cover-URL kort met HMAC-SHA256 en SECRET_KEY, zodat `create_book` alleen een
door de server uitgegeven cover-URL hoeft op te halen. Geen extra dependency.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import time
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

# Cover-token voor de barcode-bridge: 10 minuten geldig, HMAC met SECRET_KEY.
COVER_TOKEN_TTL_SECONDS = 600
COVER_TOKEN_SALT = "barcode-bridge-cover-v1"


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


def normalize_isbn(value):
    """Geeft een gevalideerd ISBN-10/13 terug (zonder streepjes/spaties) of None.

    Zowel de ISBN-10- als de ISBN-13-controlecijfers worden gecontroleerd.
    """
    raw = re.sub(r"[\s-]", "", _clean(value)).upper()
    if not re.fullmatch(r"(?:\d{9}[\dX]|\d{13})", raw):
        return None
    if len(raw) == 10:
        total = sum((10 - i) * (10 if ch == "X" else int(ch)) for i, ch in enumerate(raw))
        return raw if total % 11 == 0 else None
    total = sum(int(ch) * (1 if i % 2 == 0 else 3) for i, ch in enumerate(raw))
    return raw if total % 10 == 0 else None


def search_by_isbn(isbn):
    """Zoekt één boek op ISBN via `q=isbn:<isbn>`, zonder `langRestrict`.

    Geeft een dict met `title`, `author`, `cover`, `gid`, `link` en `isbn`
    terug, of None als Google Books geen bruikbaar resultaat geeft. Bij een
    ongeldig ISBN (controlecijfer) wordt ValueError gegooid; bij een API-fout
    `GoogleBooksError` of `GoogleBooksRateLimit` (HTTP 429), net als
    `search_books`. Die functie blijft ongewijzigd.
    """
    normalized = normalize_isbn(isbn)
    if not normalized:
        raise ValueError("Ongeldig ISBN")
    params = {
        "q": "isbn:" + normalized,
        "maxResults": 5,
        "printType": "books",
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

    for item in payload.get("items") or []:
        info = item.get("volumeInfo") or {}
        gid = str(item.get("id") or "").strip()
        title = _clean(info.get("title"))
        if not gid or not title or len(gid) > MAX_GID_LEN:
            continue
        authors = [a for a in info.get("authors") or [] if isinstance(a, str)]
        author = " & ".join([a.strip() for a in authors if a.strip()])
        raw_cover = (info.get("imageLinks") or {}).get("thumbnail") or (info.get("imageLinks") or {}).get("smallThumbnail") or ""
        return {
            "title": title[:MAX_TITLE_LEN],
            "author": author[:MAX_AUTHOR_LEN],
            "cover": _https_only(_clean(raw_cover))[:MAX_COVER_LEN],
            "gid": gid[:MAX_GID_LEN],
            "link": _https_only(_clean(info.get("infoLink")))[:MAX_LINK_LEN],
            "isbn": normalized,
        }
    return None


def _cover_signature(payload_b64, secret):
    """HMAC-SHA256 over salt + payload, met SECRET_KEY als sleutel."""
    message = (COVER_TOKEN_SALT + "|" + payload_b64).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def sign_cover_url(url, library=None, ttl_seconds=COVER_TOKEN_TTL_SECONDS):
    """Ondertekent een door Google Books teruggegeven cover-URL.

    De client krijgt alleen deze kort geldige token terug; `create_book`
    verifieert hem en haalt de afbeelding zelf op. Daardoor kan een client
    geen willekeurige externe URL als `cover_url` opslaan. Optioneel wordt de
    bibliotheek in de payload gebonden. Geen extra dependency (hmac/hashlib).
    """
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError("Alleen HTTPS-cover-URL's kunnen ondertekend worden")
    secret = os.getenv("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY ontbreekt voor het cover-token")
    payload = {
        "url": url[:MAX_COVER_LEN],
        "lib": _clean(library),
        "exp": int(time.time()) + int(ttl_seconds),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    return b64 + "." + _cover_signature(b64, secret)


def verify_cover_token(token, library=None):
    """Geeft de ondertekende cover-URL terug, of None bij een ongeldige/verlopen token."""
    if not isinstance(token, str) or len(token) > 2048:
        return None
    secret = os.getenv("SECRET_KEY")
    if not secret:
        return None
    try:
        b64, signature = token.split(".", 1)
        if not hmac.compare_digest(signature, _cover_signature(b64, secret)):
            return None
        raw = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4))
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, TypeError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    exp = data.get("exp")
    if not isinstance(exp, (int, float)) or exp < time.time():
        return None
    token_library = _clean(data.get("lib"))
    if library and token_library and token_library != library:
        return None
    url = data.get("url")
    if not isinstance(url, str) or not url.startswith("https://") or len(url) > MAX_COVER_LEN:
        return None
    return url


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