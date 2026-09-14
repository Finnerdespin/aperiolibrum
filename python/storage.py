import json
import logging
import os
import threading
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

AVATAR_BUCKET = "profile_pictures"

_ensure_lock = threading.Lock()
_bucket_ready = False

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
        raise


def ensure_bucket():
    """Maakt de bucket aan als die nog niet bestaat en zorgt dat hij public is (idempotent)."""
    global _bucket_ready
    if _bucket_ready:
        return
    with _ensure_lock:
        if _bucket_ready:
            return
        try:
            _request("GET", f"/storage/v1/bucket/{AVATAR_BUCKET}")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            _request(
                "POST", "/storage/v1/bucket",
                body=json.dumps({
                    "id": AVATAR_BUCKET,
                    "name": AVATAR_BUCKET,
                    "public": True,
                    "file_size_limit": 5 * 1024 * 1024,
                    "allowed_mime_types": ["image/*"],
                }).encode("utf-8"),
            )
        # Het post-anmaken van buckets negeert de public-vlag soms; forceer public.
        _request(
            "PUT", f"/storage/v1/bucket/{AVATAR_BUCKET}",
            body=json.dumps({"public": True, "allowed_mime_types": ["image/*"]}).encode("utf-8"),
        )
        _bucket_ready = True
        logger.info("Supabase Storage bucket %s klaar (public)", AVATAR_BUCKET)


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