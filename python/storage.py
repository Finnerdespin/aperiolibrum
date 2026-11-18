import json
import logging
import os
import threading
import urllib.error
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