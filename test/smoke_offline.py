"""Offline rooktests: controleren de structuur zonder database of netwerk.

Deze tests vullen `test/smoke_test.py` aan: die draait echte requests (lokaal of
tegen Render), deze controleert de dingen die je met een request nooit ziet:

    * de app importeert en alle routes uit python/site_routes/ registreren;
    * elke routefunctie staat in de url_map (en andersom, geen spookroutes);
    * decoratorvolgorde `@csrf.exempt` -> `@*.route` -> `@limiter.limit`
      (de valkuil waardoor rate limits stil verdwijnen);
    * limiter-wrappers zijn echt geregistreerd;
    * statische assets: PRECACHE in sw.js, _stylesheets.html en manifest.json;
    * alle Jinja-templates parsen en elke url_for() wijst naar iets bestaands;
    * JS-syntax (alleen als py-mini-racer geïnstalleerd is);
    * de 500-regels-limiet voor route-modules en CSS-bestanden (waarschuwing:
      oudere branches kunnen die al overschrijden zonder de CI te blokkeren).

Gebruik:
    python test/smoke_offline.py

Draait ook in CI (.github/workflows/ci.yml), zonder echte secrets: de
DATABASE_URL hieronder is een dummy en wordt nooit gebruikt, omdat geen enkele
check een query uitvoert.

Afsluitcode: 0 = alles ok, 1 = minstens één controle gefaald.
"""
import ast
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Dummy-config vóór `import app`: dotenv overschrijft bestaande env-vars niet,
# dus de test raakt nooit de echte database of secrets aan.
os.environ.setdefault("SECRET_KEY", "offline-smoke-test")
os.environ.setdefault("DATABASE_URL", "postgresql://offline:offline@127.0.0.1:5432/offline")

MAX_LINES = 500
STATIC_URL_RE = re.compile(
    r"url_for\(\s*['\"]static['\"]\s*,\s*filename\s*=\s*['\"]([^'\"]+)['\"]"
)
ENDPOINT_URL_RE = re.compile(r"url_for\(\s*['\"]([^'\"]+)['\"]")
CSS_LINK_RE = re.compile(
    r"url_for\(\s*['\"]static['\"]\s*,\s*filename\s*=\s*['\"]css/([^'\"]+)['\"]"
)

FAILURES = []
WARNINGS = []


def check(label, condition, detail=""):
    status = "OK  " if condition else "FAAL"
    print(f"{status} {label}{(' -> ' + str(detail)) if detail else ''}")
    if not condition:
        FAILURES.append(label)


def warn(label, condition, detail=""):
    """Signaleert een stijlregel zonder de CI op oudere branches te blokkeren."""
    status = "OK  " if condition else "WAARS"
    print(f"{status} {label}{(' -> ' + str(detail)) if detail else ''}")
    if not condition:
        WARNINGS.append(label)


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def route_sources():
    """Leest alle routefuncties uit python/site_routes/ via AST.

    Geeft per functie de blueprint, de regel(s), de functienaam en de volgorde
    van de decorators terug. Zo kunnen we broncode en url_map vergelijken
    zonder de app te hoeven draaien.
    """
    sources = []
    for path in sorted((ROOT / "python" / "site_routes").glob("*.py")):
        if path.name.startswith(("_", "__")):
            continue

        tree = ast.parse(read(path.relative_to(ROOT)))
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue

            decorators = []
            rules = []
            blueprint = None
            for decorator in node.decorator_list:
                text = ast.unparse(decorator)
                if text.startswith("csrf.exempt"):
                    decorators.append("csrf")
                elif text.startswith(("api_routes.route(", "non_api_routes.route(")):
                    # De blueprint komt uit de decorator, niet uit de bestandsnaam:
                    # admin_*.py bevat zowel API- als pagina-routes.
                    blueprint = text.split(".", 1)[0]
                    decorators.append("route")
                    if isinstance(decorator, ast.Call) and decorator.args:
                        rule = decorator.args[0]
                        if isinstance(rule, ast.Constant) and isinstance(rule.value, str):
                            rules.append(rule.value)
                elif text.startswith("limiter.limit("):
                    decorators.append("limit")
                else:
                    decorators.append("overig")

            if "route" not in decorators or blueprint is None:
                continue
            sources.append({
                "module": path.name,
                "function": node.name,
                "endpoint": f"{blueprint}.{node.name}",
                "rules": rules,
                "decorators": decorators,
            })
    return sources


def check_route_modules():
    """Route-modules blijven onder de 500 regels en zijn allemaal geïmporteerd."""
    modules = sorted(
        p.name for p in (ROOT / "python" / "site_routes").glob("*.py")
        if not p.name.startswith("_")
    )
    for name in modules:
        lines = len(read(Path("python/site_routes") / name).splitlines())
        warn(f"module <= {MAX_LINES} regels: {name}", lines <= MAX_LINES, lines)

    init = read("python/site_routes/__init__.py")
    imported = set(re.findall(r"^from \. import (\w+)$", init, re.M))
    check("__init__.py importeert elke route-module",
          imported == set(Path(m).stem for m in modules),
          f"ontbreekt: {sorted(set(Path(m).stem for m in modules) - imported)}")


def check_css_modules():
    """CSS-bestanden blijven onder de 500 regels (cascade = 15 bestanden)."""
    for path in sorted((ROOT / "static" / "css").glob("*.css")):
        lines = len(path.read_text(encoding="utf-8").splitlines())
        warn(f"css <= {MAX_LINES} regels: {path.name}", lines <= MAX_LINES, lines)

    linked = set(CSS_LINK_RE.findall(read("templates/_stylesheets.html")))
    on_disk = {p.name for p in (ROOT / "static" / "css").glob("*.css")}
    check("_stylesheets.html linkt elke css-file", linked == on_disk,
          f"mist: {sorted(on_disk - linked)} / onbekend: {sorted(linked - on_disk)}")


def check_url_map():
    """Broncode en url_map moeten exact dezelfde routes bevatten."""
    from app import app

    sources = route_sources()
    registered = {}
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        registered.setdefault(rule.endpoint, set()).add(rule.rule)

    missing = [s["endpoint"] for s in sources if s["endpoint"] not in app.view_functions]
    check("elke routefunctie is geregistreerd", not missing, missing)

    wrong_rule = [
        f"{s['endpoint']} {s['rules']}" for s in sources
        if s["endpoint"] in registered
        and not set(s["rules"]).issubset(registered[s["endpoint"]])
    ]
    check("route-paden komen overeen met de url_map", not wrong_rule, wrong_rule)

    source_endpoints = {s["endpoint"] for s in sources}
    spook = sorted(set(registered) - source_endpoints)
    check("geen routes buiten python/site_routes/ om", not spook, spook)

    duplicates = []
    seen = set()
    for rule in app.url_map.iter_rules():
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            key = (rule.rule, method)
            if key in seen:
                duplicates.append(f"{method} {rule.rule}")
            seen.add(key)
    check("geen dubbele rule+method", not duplicates, duplicates)

    return app, sources


def check_decorators(app, sources):
    """Decoratorvolgorde en echte limiter-registratie."""
    wrong_order = []
    not_wrapped = []
    for source in sources:
        order = source["decorators"]
        if "route" in order:
            if "csrf" in order and order.index("csrf") > order.index("route"):
                wrong_order.append(f"{source['endpoint']}: csrf staat onder route")
            if "limit" in order and order.index("limit") < order.index("route"):
                wrong_order.append(f"{source['endpoint']}: limiter staat boven route")
        if "limit" in order:
            view = app.view_functions.get(source["endpoint"])
            if not view or not hasattr(view, "__wrapped__"):
                not_wrapped.append(source["endpoint"])

    check("decoratorvolgorde csrf -> route -> limiter", not wrong_order, wrong_order)
    check("limiter-wrapper is geregistreerd", not not_wrapped, not_wrapped)


def check_static_assets():
    """PRECACHE, manifest en _stylesheets.html moeten kloppen met static/."""
    sw = read("static/js/sw.js")
    check("sw.js heeft een CACHE-versie", re.search(r'const CACHE = "aperio-v\d+"', sw) is not None)

    match = re.search(r"const PRECACHE = \[(.*?)\];", sw, re.S)
    precache = re.findall(r"['\"](/static/[^'\"]+)['\"]", match.group(1) if match else "")
    check("PRECACHE is gevuld", bool(precache), len(precache))
    missing = [p for p in precache if not (ROOT / p.lstrip("/")).exists()]
    check("elke PRECACHE-entry bestaat", not missing, missing)
    check("PRECACHE bevat alle css-bestanden",
          {p for p in precache if p.startswith("/static/css/")}
          == {f"/static/css/{p.name}" for p in (ROOT / "static" / "css").glob("*.css")})

    manifest = json.loads(read("static/manifest.json"))
    check("manifest.json heeft name/start_url",
          bool(manifest.get("name")) and bool(manifest.get("start_url")))
    icon_missing = [
        icon.get("src") for icon in manifest.get("icons", [])
        if not (ROOT / str(icon.get("src", "")).lstrip("/")).exists()
    ]
    check("manifest-icons bestaan", not icon_missing, icon_missing)

    refs = set()
    for path in (ROOT / "templates").rglob("*.html"):
        refs.update(STATIC_URL_RE.findall(path.read_text(encoding="utf-8")))
    dangling = sorted(ref for ref in refs if not (ROOT / "static" / ref).exists())
    check("elke url_for('static') bestaat", not dangling, dangling)


def check_templates(app):
    """Templates parsen en url_for()-endpoints bestaan."""
    from jinja2 import Environment

    environment = Environment()
    broken = []
    endpoints = set()
    for path in sorted((ROOT / "templates").rglob("*.html")):
        source = path.read_text(encoding="utf-8")
        try:
            environment.parse(source)
        except Exception as exc:  # jinja2.TemplateSyntaxError
            broken.append(f"{path.relative_to(ROOT)}: {exc}")
        endpoints.update(ENDPOINT_URL_RE.findall(source))

    check("alle templates parsen", not broken, broken[:5])

    endpoints.discard("static")
    known = {rule.endpoint for rule in app.url_map.iter_rules()}
    unknown = sorted(endpoint for endpoint in endpoints if endpoint not in known)
    check("elke url_for()-endpoint bestaat", not unknown, unknown)


def check_javascript():
    """JS-syntax via py-mini-racer; overgeslagen als die niet geïnstalleerd is."""
    try:
        from py_mini_racer import MiniRacer
    except ImportError:
        print("OVER JS-syntax (py-mini-racer niet geïnstalleerd)")
        return

    ctx = MiniRacer()
    broken = []
    for path in sorted((ROOT / "static" / "js").glob("*.js")):
        try:
            ctx.eval("new Function(" + json.dumps(path.read_text(encoding="utf-8")) + ")")
        except Exception as exc:
            broken.append(f"{path.name}: {exc}")
    check("alle JS-bestanden parsen", not broken, broken[:5])


def main():
    app, sources = check_url_map()
    check_route_modules()
    check_css_modules()
    check_decorators(app, sources)
    check_static_assets()
    check_templates(app)
    check_javascript()

    print()
    if WARNINGS:
        print(f"Waarschuwingen ({len(WARNINGS)}): {', '.join(WARNINGS)}")
    if FAILURES:
        print(f"Gefaald ({len(FAILURES)}): {', '.join(FAILURES)}")
        return 1
    print(f"Alle offline rooktests geslaagd ({len(sources)} routes gecontroleerd).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
