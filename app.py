import dotenv
dotenv.load_dotenv()


# IMPORTS
import threading

from flask import Flask, jsonify, request, render_template
from flask.sessions import SecureCookieSessionInterface
from werkzeug.exceptions import HTTPException
from python.discord import *
from python.discord import discord_alerts_disabled
from python.utils import *
from python.settings import cached_user_setting, library_setting
from python.sql_utils import set_current_library, clear_current_library, clear_code_reservations
from python.site_routes import non_api_routes, csrf, api_routes, limiter
from python.loan_notifications import start_scheduler


# Variablen
class ProxyAwareSessionInterface(SecureCookieSessionInterface):
    """Bepaalt Secure per request zonder gedeelde app-config te wijzigen."""
    def get_cookie_secure(self, app):
        forwarded = request.headers.get("X-Forwarded-Proto", "").lower().split(",")[0].strip()
        return bool(request.is_secure or forwarded == "https")


app = Flask(__name__)
app.session_interface = ProxyAwareSessionInterface()
app.secret_key = os.environ["SECRET_KEY"]
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
csrf.init_app(app)
limiter.init_app(app)
app.register_blueprint(non_api_routes)
app.register_blueprint(api_routes)


@app.context_processor
def inject_session_context():
    _lib = session.get("library")
    _uu = session.get("user")
    return {
        "library": _lib,
        "role": session.get("user_role"),
        "user_name": session.get("user_name"),
        "user_uuid": _uu,
        "avatar_url": current_avatar_url(),
        "subscription_allows": subscription_allows,
        "user_theme": cached_user_setting(_lib, _uu, "theme", "light"),
        "library_primary_color": library_setting(_lib, "primary_color", "") or "",
    }


@app.before_request
def set_rls_library():
    """Stelt de huidige bibliotheek in voor RLS policies."""
    lib = session.get("library")
    if lib:
        set_current_library(lib)


@app.after_request
def clear_rls_library(response):
    """Wist de RLS library setting en code-reserveringen na elke request."""
    clear_current_library()
    clear_code_reservations()
    return response



ERROR_DESCRIPTIONS = {
    400: "Het verzoek was ongeldig of incompleet.",
    401: "Je bent niet ingelogd of je sessie is verlopen.",
    403: "Je hebt geen toegang tot deze pagina.",
    404: "Deze pagina bestaat niet (meer). Controleer de link of ga terug naar de startpagina.",
    405: "Deze actie is niet toegestaan op deze pagina.",
    410: "Deze pagina is niet langer beschikbaar.",
    429: "Te veel verzoeken. Wacht even en probeer het opnieuw.",
}


@app.errorhandler(HTTPException)
def handle_http_exception(e):
    # API-requests en serverfouten blijven zoals ze zijn (JSON / standaardpagina);
    # clientfouten op gewone pagina's krijgen een eigen foutpagina met http.cat-foto.
    if request.path.startswith("/api/") or e.code is None or e.code >= 500:
        return e
    description = ERROR_DESCRIPTIONS.get(e.code) or e.description or "Er ging iets mis."
    return render_template("errors/main.html", code=e.code, name=e.name, description=description), e.code


@app.errorhandler(Exception)
def handle_unhandled_exception(e):
    if isinstance(e, HTTPException):
        return e
    app.logger.exception("Unhandled exception")
    resp = jsonify({"status": "error", "message": "Serverfout"})
    resp.status_code = 500
    return resp


@app.after_request
def notify_discord_on_error(response):
    if response.status_code >= 400 and not discord_alerts_disabled(app):
        try:
            ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
            library = session.get("library")
            if not library and request.is_json:
                library = (request.get_json(silent=True) or {}).get("library")
            url = request.url
            full_request = build_full_request()
            full_response = build_full_response(response)

            def _notify():
                try:
                    if library and response.status_code in (401, 403, 404):
                        send_library_discord_error(
                            response.status_code,
                            url,
                            library,
                            app
                        )
                    else:
                        send_discord_error(
                            response.status_code,
                            ip,
                            url,
                            full_request,
                            full_response,
                            app
                        )
                except Exception:
                    app.logger.exception("Failed to notify discord on error")

            threading.Thread(target=_notify, name="discord-notify", daemon=True).start()
        except Exception:
            app.logger.exception("Failed to notify discord on error")
    return response


if not app.debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
    start_scheduler()

@app.before_request
def maintenance_mode():
    # Statische bestanden en manifest/favicon moeten altijd bereikbaar blijven,
    # zodat de onderhoudspagina correct gestyled kan worden.
    if request.path.startswith("/static/") or request.path in ("/favicon.ico", "/manifest.json", "/robots.txt"):
        return None
    if os.getenv("MAINTENANCE", "").strip().lower() == "true":
        message = os.getenv("MAINTENANCE_MESSAGE", "").strip() or "This site is temporary closed."
        # API-requests krijgen een JSON-fout i.p.v. HTML, zodat clients niet
        # stilletjes een HTML-pagina met status 200 ontvangen.
        if request.path.startswith("/api/"):
            resp = jsonify({"status": "error", "message": message})
            resp.status_code = 503
            return resp
        return render_template("maintenance/main.html", message=message), 503

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", host="0.0.0.0")
