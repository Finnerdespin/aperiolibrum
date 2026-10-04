"""Bug-melder: label-allowlist en issue-opbouw voor de GitHub-issue-stroom.

De melder op /report-bug maakt een GitHub-issue aan via POST /webhook/create-issue.
Welke labels een melder mag kiezen staat in src/bug_reports/allowed_labels.json;
het bestand wordt bij elke request op mtime gecontroleerd, zodat wijzigingen
zonder herstart van Render doorwerken.
"""
import json
import logging
import os
import threading

logger = logging.getLogger(__name__)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED_LABELS_PATH = os.path.join(REPO_ROOT, "src", "bug_reports", "allowed_labels.json")

MAX_LABELS_PER_REPORT = 6
MAX_STEPS = 12

# Soort melding -> automatisch label. Alleen toegepast als het label in de
# allowlist staat, anders wordt het stilzwijgend overgeslagen.
KIND_LABELS = {
    "bug": "bug",
    "verbetering": "enhancement",
    "vraag": "question",
}

# Ernst -> automatisch label. Alleen een blokkerende bug is 'critical'; een
# gewone ergernis of suggestie krijgt geen extra label.
SEVERITY_LABELS = {
    "blokkerend": "critical",
}

_lock = threading.Lock()
_cache = {"mtime": None, "labels": []}


def _normalize_color(value):
    """Hex-kleur uit het JSON-bestand netjes maken: '#rrggbb' (leeg als onbruikbaar)."""
    color = str(value or "").strip().lstrip("#").lower()
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    if len(color) != 6 or any(c not in "0123456789abcdef" for c in color):
        return ""
    return f"#{color}"


def load_allowed_labels():
    """Lees de allowlist. Geeft [{'name', 'color', 'git_name'}, ...]; [] als het bestand ontbreekt."""
    try:
        mtime = os.path.getmtime(ALLOWED_LABELS_PATH)
    except OSError:
        logger.warning("allowed_labels.json ontbreekt op %s; meldingen krijgen geen labels", ALLOWED_LABELS_PATH)
        return []

    with _lock:
        if _cache["mtime"] == mtime:
            return list(_cache["labels"])

    labels = []
    try:
        with open(ALLOWED_LABELS_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        logger.exception("Kon %s niet lezen", ALLOWED_LABELS_PATH)
        with _lock:
            return list(_cache["labels"])

    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            logger.warning("Label-skip (geen object): %r", entry)
            continue
        name = str(entry.get("name") or "").strip()
        git_name = str(entry.get("git_name") or "").strip()
        if not name or not git_name:
            logger.warning("Label-skip (name of git_name ontbreekt): %r", entry)
            continue
        labels.append({"name": name, "color": _normalize_color(entry.get("color")), "git_name": git_name})

    with _lock:
        _cache["mtime"] = mtime
        _cache["labels"] = labels
    return list(labels)


def resolve_labels(payload):
    """GitHub-labels voor een melding: handmatig gekozen labels + automatische basislabels.

    Handmatige labels worden case-insensitief tegen de allowlist gecontroleerd,
    zodat een melder geen willekeurige labels op issues kan plakken.
    """
    allowed = load_allowed_labels()
    canonical_by_name = {label["git_name"].lower(): label["git_name"] for label in allowed}

    chosen = []
    requested = payload.get("labels")
    if isinstance(requested, str):
        requested = [requested]
    for item in requested or []:
        if not isinstance(item, str):
            continue
        git_name = canonical_by_name.get(item.strip().lower())
        if git_name is None:
            logger.warning("Label %r staat niet in allowed_labels.json; genegeerd", item)
            continue
        if git_name not in chosen:
            chosen.append(git_name)

    kind = str(payload.get("kind") or "").strip().lower()
    severity = str(payload.get("severity") or "").strip().lower()
    for automatic in (KIND_LABELS.get(kind), SEVERITY_LABELS.get(severity)):
        git_name = canonical_by_name.get(automatic.lower()) if automatic else None
        if git_name and git_name not in chosen:
            chosen.append(git_name)

    return chosen[:MAX_LABELS_PER_REPORT]


def clean_text(value, max_length=4000):
    """Tekst uit het formulier opschonen: alleen string, CR/LF genormaliseerd, afgekapt."""
    if not isinstance(value, str):
        return ""
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    return text[:max_length]


def _section(title, text):
    return f"## {title}\n\n{text}\n" if text else ""


def build_issue_body(payload, reporter):
    """Zet het formulier om naar de markdown-body van de GitHub-issue."""
    parts = [
        _section("Wat er gebeurde", clean_text(payload.get("actual"))),
        _section("Wat ik verwachtte", clean_text(payload.get("expected"))),
    ]

    steps = [clean_text(step, 500) for step in (payload.get("steps") or [])]
    steps = [step for step in steps[:MAX_STEPS] if step]
    if steps:
        numbered = "\n".join(f"{i}. {step}" for i, step in enumerate(steps, start=1))
        parts.append(f"## Stappen om te reproduceren\n\n{numbered}\n")

    context = []
    for label, key in (
        ("Soort melding", "kind"),
        ("Onderdeel", "component"),
        ("Ernst", "severity"),
    ):
        value = clean_text(payload.get(key), 120)
        if value:
            context.append(f"- **{label}**: {value}")

    browser = clean_text(payload.get("browser"), 400)
    if browser:
        context.append(f"- **Browser**: {browser}")

    if payload.get("contact_ok"):
        contact = clean_text(payload.get("contact"), 200)
        context.append(f"- **Contact**: mag teruggebeld worden{f' ({contact})' if contact else ''}")

    if context:
        parts.append("## Context\n\n" + "\n".join(context) + "\n")

    parts.append(f"---\n_Melding via de bug-melder van AperioLibrum. Gerapporteerd door: {reporter}_\n")
    return "".join(parts)