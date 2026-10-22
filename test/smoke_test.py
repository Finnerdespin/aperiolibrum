"""Rooktests tegen de lokale app (test-client) of tegen de Render-deployment (HTTP).

Gebruik:
    python test/smoke_test.py                          # lokaal, via app.test_client()
    python test/smoke_test.py --remote                 # tegen BASE_URL uit .env (Render)
    python test/smoke_test.py --remote --wait          # na 10 minuten tegen BASE_URL
    python test/smoke_test.py --wait                   # na 10 minuten lokaal
    python test/smoke_test.py [bibliotheeknaam]        # lokale modus met specifieke bibliotheek

De controles lopen in blokken: publieke pagina's, statische shell/PWA,
API-contract, auth-gating en foutafhandeling. Daarna volgt loginstap 1; het
aangemaakte sessietoken wordt via de database weer verwijderd (de productie-DB
is vanaf deze machine bereikbaar). Let op: import app start de loan-notification-
schedulerthread; traceback-noise bij afsluiten is normaal.

Bewust foutieve requests (400/401/403/405) draaien alleen lokaal: in remote
modus zouden die de Discord-foutmeldingen van productie spammen. Lokaal zetten
we de Discord-webhook van de app uit om dezelfde reden.

Voor structuurchecks zonder database/netwerk: python test/smoke_offline.py.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Zet de repoboot vooraan zodat `import app` het echte app.py pakt en niet
# test/app.py (dat een eenmalig migratiescript is).
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

REMOTE = "--remote" in sys.argv
WAIT = "--wait" in sys.argv
# Alleen lokaal negatieve requests doen; remote zou Discord-alerts versturen.
NEGATIVE = not REMOTE
BASE = ""
client = None
if REMOTE:
    BASE = (os.getenv("BASE_URL") or "").rstrip("/")
    if BASE and not BASE.startswith(("http://", "https://")):
        BASE = "https://" + BASE
    if not BASE:
        print("BASE_URL staat niet in .env", file=sys.stderr)
        sys.exit(1)
else:
    from app import app

    client = app.test_client()

FAILURES = []
CHECKS = 0

# Pagina's die zonder sessie naar de landingspagina horen te redirecten.
# Bewust de kernroutes: deze bestaan op elke branch/deployment.
PROTECTED_PAGES = [
    "/home/",
    "/books/",
    "/genres/",
    "/users/",
    "/profile/",
    "/friends/",
    "/achievements/",
    "/loans/",
    "/history/",
    "/reservations/",
    "/book-requests/",
    "/owner_settings/",
]


class Resp:
    """Genormaliseerde response voor zowel test_client als urllib."""

    def __init__(self, status, text="", headers=None):
        self.status = status
        self.text = text or ""
        self.headers = headers or {}
        try:
            self.body = json.loads(self.text)
        except ValueError:  # HTML-pagina's zijn geen JSON
            self.body = {}

    @property
    def location(self):
        return self.headers.get("Location", "")

    @property
    def content_type(self):
        return self.headers.get("Content-Type", "")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Volgt geen redirects, zodat we de 302 van auth-gating kunnen testen."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check(label, condition, detail=""):
    global CHECKS
    CHECKS += 1
    status = "OK  " if condition else "FAAL"
    print(f"{status} {label}{(' -> ' + str(detail)) if detail else ''}")
    if not condition:
        FAILURES.append(label)


def section(title):
    print(f"\n--- {title} ---")


def request(method, path, data=None, json_body=None):
    """Doet één request en geeft altijd een Resp terug (ook bij 4xx/5xx)."""
    if REMOTE:
        body = None
        headers = {
            # Sommige randbeveiliging blokkeert "Python-urllib"; doe als een gewone client.
            "User-Agent": "Mozilla/5.0 (smoke-test; aperiolibrum)",
        }
        if json_body is not None:
            body = json.dumps(json_body).encode()
            headers["Content-Type"] = "application/json"
        elif data:
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"

        req = urllib.request.Request(BASE + path, data=body, method=method, headers=headers)
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(req, timeout=60) as resp:  # Render free tier: koude start kan traag zijn
                return Resp(resp.status, resp.read().decode(errors="replace"), dict(resp.headers))
        except urllib.error.HTTPError as e:
            return Resp(e.code, e.read().decode(errors="replace"), dict(e.headers))
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"      (verzoek naar {path} mislukt: {e})")
            return Resp(None)

    r = client.open(path, method=method, data=data, json=json_body)
    return Resp(r.status_code, r.get_data().decode(errors="replace"), dict(r.headers))


def get(path):
    return request("GET", path)


def post(path, data=None, json_body=None):
    return request("POST", path, data=data, json_body=json_body)


def redirected_home(resp):
    """True als de response een redirect naar de landingspagina is."""
    return resp.status == 302 and urllib.parse.urlparse(resp.location).path == "/"


def check_public_pages():
    section("Publieke pagina's")

    resp = get("/")
    check("GET  /", resp.status == 200, resp.status)

    resp = get("/ping")
    check("GET  /ping", resp.status == 200 and resp.text.strip() == "pong",
          f"{resp.status} {resp.text[:20]!r}")

    resp = get("/login/")
    check("GET  /login/", resp.status == 200, resp.status)

    resp = get("/register/")
    check("GET  /register/", resp.status == 200, resp.status)

    resp = get("/forgot-password/")
    check("GET  /forgot-password/", resp.status == 200, resp.status)

    resp = get("/reset-password/smoke-test-token")
    check("GET  /reset-password/<token>", resp.status == 200, resp.status)

    resp = get("/docs/")
    check("GET  /docs/", resp.status == 200 and "AperioLibrum" in resp.text, resp.status)

    resp = get("/robots.txt")
    check("GET  /robots.txt", resp.status == 200 and "Disallow: /api/" in resp.text,
          f"{resp.status} {resp.text[:30]!r}")

    resp = get("/report-bug")
    check("GET  /report-bug", resp.status == 200, resp.status)


def check_static_shell():
    section("Statische shell en PWA")

    resp = get("/static/manifest.json")
    check("GET  /static/manifest.json",
          resp.status == 200 and resp.body.get("name") == "AperioLibrum"
          and bool(resp.body.get("start_url")),
          f"{resp.status} {resp.body.get('name')}")

    resp = get("/static/js/sw.js")
    check("GET  /static/js/sw.js",
          resp.status == 200 and "const CACHE" in resp.text and "PRECACHE" in resp.text,
          resp.status)

    resp = get("/static/css/01-base.css")
    check("GET  /static/css/01-base.css",
          resp.status == 200 and "text/css" in resp.content_type, resp.status)

    resp = get("/static/js/common.js")
    check("GET  /static/js/common.js",
          resp.status == 200 and "setButtonLoading" in resp.text, resp.status)

    resp = get("/static/images/favicon.ico")
    check("GET  /static/images/favicon.ico", resp.status == 200, resp.status)


def check_api_contract():
    section("API-contract")

    resp = get("/api/libraries")
    libraries = resp.body.get("libraries") or []
    check("GET  /api/libraries",
          resp.status == 200 and resp.body.get("status") == "success" and bool(libraries),
          f"{resp.status} {libraries[:3]}")
    check("API-responses zijn JSON", "application/json" in resp.content_type, resp.content_type)

    resp = get("/api/demo/books?q=test")
    check("GET  /api/demo/books?q=…",
          resp.status == 200 and resp.body.get("status") == "success", resp.status)

    resp = get("/api/demo/books")
    check("GET  /api/demo/books (zonder q)",
          resp.status == 200 and resp.body.get("books") == [], resp.status)

    if not NEGATIVE:
        print("OVER negatieve API-checks (remote modus)")
        return libraries

    resp = get("/api/books/all")
    check("GET  /api/books/all (niet ingelogd)",
          resp.status == 403 and resp.body.get("status") == "fail",
          f"{resp.status} {resp.body.get('status')}")

    resp = post("/api/genres", data={"name": "smoke-test"})
    check("POST /api/genres zonder CSRF-token",
          resp.status == 400 and "CSRF" in resp.text, resp.status)

    resp = post("/api/form-handlers/login/1", data={"name_db": ""})
    check("POST /api/form-handlers/login/1 zonder bibliotheek",
          resp.status == 400 and resp.body.get("status") == "fail", resp.status)

    resp = post("/api/form-handlers/login/1", data={"name_db": "BibliotheekBestaatNietZZZ"})
    check("POST /api/form-handlers/login/1 onbekende bibliotheek",
          resp.status == 401 and resp.body.get("status") == "fail", resp.status)

    resp = post("/api/form-handlers/login/session", json_body={"token": "bestaat-niet"})
    check("POST /api/form-handlers/login/session ongeldig token",
          resp.status == 401 and resp.body.get("status") == "fail", resp.status)
    return libraries


def check_auth_gating():
    section("Auth-gating en foutafhandeling")

    for path in PROTECTED_PAGES:
        resp = get(path)
        check(f"GET  {path} (niet ingelogd)", redirected_home(resp),
              f"{resp.status} -> {resp.location or '-'}")

    resp = get("/logout/")
    check("GET  /logout/", redirected_home(resp), f"{resp.status} -> {resp.location or '-'}")

    resp = get("/bestaat-niet-smoke-test")
    check("GET  onbekende pagina -> 404", resp.status == 404, resp.status)

    resp = get("/api/bestaat-niet-smoke-test")
    check("GET  onbekende API-route -> 404", resp.status == 404, resp.status)

    if NEGATIVE:
        resp = post("/ping")
        check("POST /ping -> 405", resp.status == 405, resp.status)


def check_login(library):
    section("Inloggen (stap 1)")

    if not library:
        print("GEEN bibliotheek gevonden; loginstap 1 is overgeslagen.")
        FAILURES.append("bibliotheek aanwezig")
        return None

    resp = post("/api/form-handlers/login/1", data={"name_db": library})
    token = resp.body.get("token")
    check(f"POST /api/form-handlers/login/1 ({library})",
          resp.status == 200 and resp.body.get("status") == "success" and token,
          f"{resp.status} {resp.body.get('status')}")

    if token:
        resp = post("/api/form-handlers/login/session", json_body={"token": token})
        check("POST /api/form-handlers/login/session (geldig token)",
              resp.status == 200 and resp.body.get("status") == "success",
              f"{resp.status} {resp.body.get('status')}")
    return token


def run_checks():
    check_public_pages()
    check_static_shell()

    libraries = check_api_contract()
    requested = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    library = requested[0] if requested else (libraries[0] if libraries else None)

    check_auth_gating()
    return check_login(library)


def _disable_error_alerts():
    """Zet de Discord-webhook uit; de negatieve tests wekken anders echte alerts."""
    try:
        import python.discord as discord_module

        discord_module.DISCORD_WEBHOOK_URL = None
        print("(Discord-foutmeldingen uitgeschakeld voor deze lokale run)")
    except Exception as exc:  # nooit de tests laten stuklopen hierop
        print(f"(Kon Discord-foutmeldingen niet uitschakelen: {exc})")


def _cleanup_session_token(token):
    """Verwijdert het door de test aangemaakte sessietoken."""
    try:
        from python.sql_utils import sql_execute, get_pool

        sql_execute("DELETE FROM library_sessions WHERE token = %s", (token,))
        get_pool().close()
        print("OK   sessietoken van de test opgeruimd")
    except Exception as exc:
        print(f"FAAL sessietoken opruimen -> {exc}")
        FAILURES.append("sessietoken opruimen")


def main():
    if REMOTE:
        print(f"Doel: {BASE}")
    else:
        _disable_error_alerts()

    if WAIT:
        print("Nog 10 minuten...")
        time.sleep(60)
        print("Nog 9 minuten...")
        time.sleep(60)
        print("Nog 8 minuten...")
        time.sleep(60)
        print("Nog 7 minuten...")
        time.sleep(60)
        print("Nog 6 minuten...")
        time.sleep(60)
        print("Nog 5 minuten...")
        time.sleep(60)
        print("Nog 4 minuten...")
        time.sleep(60)
        print("Nog 3 minuten...")
        time.sleep(60)
        print("Nog 2 minuten...")
        time.sleep(60)
        print("Nog 1 minuten...")
        time.sleep(60)
        print("We zijn begonnen!")

    token = run_checks()

    if token:
        _cleanup_session_token(token)

    print()
    if FAILURES:
        print(f"Gefaald ({len(FAILURES)} van {CHECKS}): {', '.join(FAILURES)}")
        return 1
    print(f"Alle rooktests geslaagd ({CHECKS} controles).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
