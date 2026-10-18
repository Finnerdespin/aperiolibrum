"""Bug-melder: label-allowlist en issue-opbouw voor de GitHub-issue-stroom.

De melder op /report-bug maakt een GitHub-issue aan via POST /webhook/create-issue.
Welke labels een melder mag kiezen staat in de globale tabel
`public.bug_report_labels` (beheerd via het aparte administrator-portaal, dat
de tabel aanmaakt en seedt). wijzigingen werken direct door, zonder herstart.
"""
import logging

from python.sql_utils import sql_command

logger = logging.getLogger(__name__)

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


def _normalize_color(value):
    """Hex-kleur uit de database netjes maken: '#rrggbb' (leeg als onbruikbaar)."""
    color = str(value or "").strip().lstrip("#").lower()
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    if len(color) != 6 or any(c not in "0123456789abcdef" for c in color):
        return ""
    return f"#{color}"


def load_allowed_labels():
    """Lees de allowlist uit `public.bug_report_labels`: [{'name', 'color', 'git_name'}, ...].

    Geeft [] terug als de tabel ontbreekt of niet leesbaar is; meldingen krijgen
    dan geen labels in plaats van een fout.
    """
    try:
        rows = sql_command(
            "SELECT name, color, git_name FROM public.bug_report_labels "
            "ORDER BY sort_order NULLS LAST, name"
        )
    except Exception:
        logger.exception("Kon public.bug_report_labels niet lezen; meldingen krijgen geen labels")
        return []

    labels = []
    for name, color, git_name in rows:
        name = str(name or "").strip()
        git_name = str(git_name or "").strip()
        if not name or not git_name:
            logger.warning("Label-skip (name of git_name ontbreekt): %r / %r", name, git_name)
            continue
        labels.append({"name": name, "color": _normalize_color(color), "git_name": git_name})
    return labels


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
            logger.warning("Label %r staat niet in de allowlist; genegeerd", item)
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