import json
import logging
import os
import threading
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

AVATAR_BUCKET = "profile_pictures"
COVER_BUCKET = "book_covers"

_ensure_lock = threading.Lock()
_ensured_buckets = set()

_ERR_NO_ENV = (
    "Supabase Storage vereist SUPABASE_URL en SUPABASE_SERVICE_ROLE_KEY "
    "in de omgevingsvariabelen (.env + Render)."
)

# Server-side ophalen van Google Books-covers (barcode-bridge). De host is
# bewust een vaste lijst: geen willekeurige URL's of redirects volgen.
COVER_FETCH_TIMEOUT_SECONDS = 8
MAX_COVER_DOWNLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_COVER_HOSTS = frozenset({
    "books.google.com", "books.google.be", "books.google.nl", "books.google.de",
    "books.google.fr", "books.google.co.uk", "books.google.com.au",
    "books.googleusercontent.com",
    "lh1.googleusercontent.com", "lh2.googleusercontent.com", "lh3.googleusercontent.com",
    "lh4.googleusercontent.com", "lh5.googleusercontent.com", "lh6.googleusercontent.com",
})
_COVER_SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)


def _settings():
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    if not url or not key:
        raise ValueError(_ERR_NO_ENV)
    return url, key


def _request(method, path, content_type=None, body=None):
    url, key = _settings()
    headers = {"Authorization": f"Bearer {key}"}
    if body is not None:
        headers["Content-Type"] = content_type or "application/json"
    req = urllib.request.Request(f"{url}{path}", data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        logger.warning("Storage %s %s -> %s: %s", method, path, e.code, raw[:300])
        # Bewaar de body op de exception: sommige callers (ensure_bucket) hebben
        # de payload nodig om een ontbrekende bucket (400 met statusCode 404 in
        # de body) te onderscheiden van echte fouten.
        e.body = raw
        raise


def ensure_bucket(bucket_id=AVATAR_BUCKET):
    """Zorgt dat een bucket bestaat en public is (idempotent per bucket)."""
    global _ensured_buckets
    if bucket_id in _ensured_buckets:
        return
    with _ensure_lock:
        if bucket_id in _ensured_buckets:
            return
        try:
            _request("GET", f"/storage/v1/bucket/{bucket_id}")
        except urllib.error.HTTPError as e:
            missing = e.code in (400, 404)
            try:
                payload = json.loads(getattr(e, "body", "") or "{}")
                missing = missing and (
                    payload.get("statusCode") in (404, "404")
                    or payload.get("code") in ("NoSuchBucket", "Bucket not found")
                )
            except (ValueError, AttributeError):
                missing = e.code == 404
            if not missing:
                raise
            _request(
                "POST", "/storage/v1/bucket",
                body=json.dumps({
                    "id": bucket_id,
                    "name": bucket_id,
                    "public": True,
                    "file_size_limit": 5 * 1024 * 1024,
                    "allowed_mime_types": ["image/*"],
                }).encode("utf-8"),
            )
            # Het post-anmaken van buckets negeert de public-vlag soms; forceer public.
            _request(
                "PUT", f"/storage/v1/bucket/{bucket_id}",
                body=json.dumps({"public": True, "allowed_mime_types": ["image/*"]}).encode("utf-8"),
            )
        _ensured_buckets.add(bucket_id)
        logger.info("Supabase Storage bucket %s klaar (public)", bucket_id)


def avatar_public_url(user_uuid):
    url, _key = _settings()
    return f"{url}/storage/v1/object/public/{AVATAR_BUCKET}/{user_uuid}"


def upload_avatar(user_uuid, img_bytes, mime):
    """Uploadt de profielfoto (objectnaam = user_uuid) en geeft de publieke URL terug."""
    ensure_bucket()
    _request(
        "POST", f"/storage/v1/object/{AVATAR_BUCKET}/{user_uuid}?upsert=true",
        content_type=mime,
        body=img_bytes,
    )
    return avatar_public_url(user_uuid)


def delete_avatar(user_uuid):
    """Verwijdert het opslagobject van een profielfoto. Ontbrekend object = prima (400/404)."""
    try:
        _request("DELETE", f"/storage/v1/object/{AVATAR_BUCKET}/{user_uuid}")
    except urllib.error.HTTPError as e:
        if e.code not in (400, 404):
            logger.warning("Storage delete mislukt voor %s: %s", user_uuid, e.code)


def book_cover_public_url(book_uuid):
    url, _key = _settings()
    return f"{url}/storage/v1/object/public/{COVER_BUCKET}/{book_uuid}"


def upload_book_cover(book_uuid, img_bytes, mime):
    """Uploadt de cover (objectnaam = book_uuid) en geeft de publieke URL terug.

    Overschrijven van een bestaande objectnaam gebeurt via 409-afhandeling: de
    oude cover wordt eerst verwijderd en daarna opnieuw geplaatst.
    """
    ensure_bucket(COVER_BUCKET)
    try:
        _request(
            "POST", f"/storage/v1/object/{COVER_BUCKET}/{book_uuid}?upsert=true",
            content_type=mime,
            body=img_bytes,
        )
    except urllib.error.HTTPError as e:
        body = getattr(e, "body", "") or ""
        if e.code == 400 and "KeyAlreadyExists" in body:
            delete_book_cover(book_uuid)
            _request(
                "POST", f"/storage/v1/object/{COVER_BUCKET}/{book_uuid}?upsert=true",
                content_type=mime,
                body=img_bytes,
            )
        else:
            raise
    return book_cover_public_url(book_uuid)


def delete_book_cover(book_uuid):
    """Verwijdert het opslagobject van een cover. Ontbrekend object = prima (400/404)."""
    try:
        _request("DELETE", f"/storage/v1/object/{COVER_BUCKET}/{book_uuid}")
    except urllib.error.HTTPError as e:
        if e.code not in (400, 404):
            logger.warning("Storage delete mislukt voor cover %s: %s", book_uuid, e.code)


def _detect_image_mime(data):
    """Bepaalt het afbeeldingstype aan de hand van de magic bytes (of None).

    Zelfde logica als `_detect_image_mime` in api_books.py, hier gekopieerd
    om een circulaire import te vermijden.
    """
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    for signature, mime in _COVER_SIGNATURES:
        if data.startswith(signature):
            return mime
    return None


def _validate_cover_url(url):
    """Controleert HTTPS, host-allowlist en afwezigheid van inloggegevens/poort."""
    if not isinstance(url, str) or not url:
        raise ValueError("Ongeldige cover-URL")
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        raise ValueError("Ongeldige cover-URL") from None
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Alleen HTTPS-cover-URL's zijn toegestaan")
    host = parts.hostname.lower().rstrip(".")
    if host not in ALLOWED_COVER_HOSTS:
        raise ValueError("Cover-URL komt niet van een toegestane Google Books-host")
    if parts.username or parts.password:
        raise ValueError("Cover-URL mag geen inloggegevens bevatten")
    try:
        port = parts.port
    except ValueError:
        raise ValueError("Ongeldige poort in cover-URL") from None
    if port not in (None, 443):
        raise ValueError("Alleen poort 443 is toegestaan voor covers")
    return url


class _CoverRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Volgt alleen redirects naar een opnieuw toegestane HTTPS-host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_cover_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def upload_book_cover_from_url(book_uuid, url):
    """Haalt een Google Books-cover server-side op en uploadt die naar Storage.

    Alleen HTTPS en een vaste allowlist van Google Books-hosts; ook redirects
    worden op de allowlist gecontroleerd. Timeout van 8 seconden, maximaal
    5 MB en het MIME-type komt uit de magic bytes (niet uit de response-header).
    Geeft de publieke Storage-URL terug. Bij een ongeldige URL of niet-image
    wordt een ValueError met een duidelijke boodschap gegooid.
    """
    url = _validate_cover_url(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": "AperioLibrum/1.1 (+https://aperiolibrum.com)",
        "Accept": "image/webp,image/apng,image/*,*/*;q=0.8",
    })
    opener = urllib.request.build_opener(_CoverRedirectHandler())
    try:
        with opener.open(req, timeout=COVER_FETCH_TIMEOUT_SECONDS) as resp:
            _validate_cover_url(resp.geturl())
            img_bytes = resp.read(MAX_COVER_DOWNLOAD_BYTES + 1)
    except ValueError:
        raise
    except urllib.error.HTTPError as e:
        raise ValueError(f"Cover kon niet worden opgehaald (HTTP {e.code})") from None
    except Exception:
        raise ValueError("Cover kon niet worden opgehaald") from None
    if len(img_bytes) > MAX_COVER_DOWNLOAD_BYTES:
        raise ValueError("Cover is groter dan 5 MB")
    mime = _detect_image_mime(img_bytes)
    if not mime:
        raise ValueError("Cover is geen ondersteunde afbeelding")
    return upload_book_cover(book_uuid, img_bytes, mime)