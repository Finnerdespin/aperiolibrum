# Changelog

Alle noemenswaardige wijzigingen aan AperioLibrum (de `web_app` Flask-applicatie).
Het format is gebaseerd op [Keep a Changelog](https://keepachangelog.com/nl/1.1.0/),
versies volgen [semantische versie](https://semver.org/lang/nl/).

De bron voor deze lijst zijn de gemergde pull requests, de releases/tags en de
GitHub Actions-runs van het repository. PR's die een nieuwe versie uitrollen
hebben het label `version upgrade`. De ontwikkelbranch heette vroeger
`development` en heet nu `dev`; `main` is de productiebranch.

## Versie-upgrade-actions (historisch)

| Action | Bestand | Trigger | Wat het deed |
| --- | --- | --- | --- |
| Release v1.2 – main = v1.2 (inmiddels verwijderd) | `.github/workflows/release-v1.2.yml` (verwijderd) | `cron: '0 23 31 10 *'` + `workflow_dispatch` | Zou op **1 november 2026 00:00 NL-tijd** (= 31 oktober 23:00 UTC, want NL is dan op CET) controleren of de branch `v1.2` bestaat, die uitchecken en force-pushen naar `main` (`--force origin HEAD:main`), met `permissions: contents: write`. |
| Release v1.1 – main = v1.1 (inmiddels verwijderd) | `.github/workflows/release-v1.1.yml` (verwijderd) | `cron: '0 4 1 10 *'` + `workflow_dispatch` | Checkte de branch `v1.1` uit en force-pushte die naar `main` (`--force origin HEAD:main`), met `permissions: contents: write`. |
| Dagelijkse Supabase Backup (nog actief) | `.github/workflows/backup.yaml.yml` | `cron: '0 2 * * *'` + `workflow_dispatch` | Maakt een `pg_dump` van Supabase en commit die naar de `backups`-branch. Geen versie-upgrade. |

De eerdere release-action (v1.1, inmiddels verwijderd) draaide op
**1 oktober 2026** (run #1, resultaat `success`) en zette `main` daarmee gelijk aan
`v1.1`.

> **Let op (historisch):** de branch `v1.1` is na die run verwijderd. `release-v1.1.yml` is op
> 10 oktober 2026 verwijderd omdat de force-sync `main` wegveegde; de volgende geplande run
> van 1 oktober 2027 vindt dus niet plaats.
>
> De v1.2-variant had dezelfde opzet en zou falen met een duidelijke melding als
> de branch `v1.2` ontbrak. Ook `release-v1.2.yml` is **inmiddels verwijderd**: er vindt
> geen geplande run (31 oktober 23:00 UTC) en geen force-push naar `main` meer plaats.
>
> Destijds voerde GitHub Actions `schedule`-triggers alleen uit voor workflow-bestanden op
> de standaardbranch (`main`); op alleen `dev` werd een run nooit gepland.
>
> **Actueel:** er is geen automatische release- of versie-upgrade-workflow meer in deze
> repo. PR's en merges naar `main` worden buiten deze repo beheerd.

## [Unreleased]

Op `dev`, nog niet op `main` terechtgekomen — dus nog niet released.

### Toegevoegd
- Persoonlijk profiel: bio plus een favoriet boek, opgehaald via Google Books.
- Boek-aanvragen met stemmen (`book_request_votes`), met status
  open / gekocht / geweigerd. Gated op de feature `boek_aanvragen` (in ontwikkeling).
- PDF-export voor boeken, leden en uitleningen (`fpdf2`, A4, Nederlandse koppen).
- Bij het toevoegen van een boek kun je zelf de code kiezen, met uniekheidscheck (#62).
- Verbeterde bug-melder: stappen, ernst en labels, plus een fix op de rate limits.
- Gratis features `status_tijdlijn` (boekdetail) en `boetes_export` (CSV/JSON/PDF).

### Verwijderd
- De jaarlijkse release-workflow `.github/workflows/release-v1.2.yml`, die de branch `v1.2` naar `main` zou force-pushen. Er is geen automatische release-workflow meer; PR's en merges naar `main` worden buiten deze repo beheerd.

### Gewijzigd
- De bug-melden-pagina is vervangen door een Jira issue-collector.
  Deze wijziging is lokaal alweer teruggedraaid (`Revert "feat: Jira issuecollector"`),
  dus in feite nog niet beschikbaar.
- Laagst-vrije volgnummers in `sql_utils.next_code`, configureerbare
  reserveringslimieten, per-request thema-cache en duplicaten-groepering in de catalogus.

### Beveiliging
- XSS-fix in toasts, aangescherpte login-rate-limits, fail-soft login-reward en
  een limiter plus auditregistratie voor het betalen van boetes.

### Documentatie
- TODO-notitie met root causes en live-DB-bevindingen voor de bugfixes #58, #59, #60 en #61.

## [1.1.0] - 2026-10-01

Vastgesteld door de GitHub Action `Release v1.1 – main = v1.1` (inmiddels verwijderd),
die de branch `v1.1` force-pushte naar `main`. PR #57 synchroniseerde `development`
naar `v1.1`.

### Toegevoegd
- PWA-ondersteuning: `static/manifest.json`, `static/js/sw.js` (netwerk-first met
  caching van statische assets), `static/js/pwa.js` met installknop en
  platforminstructies, plus favicon- en icon-assets.
- GitHub Action voor de dagelijkse Supabase SQL-back-up (#35).
- GDPR-implementatie met security-hardening (#49, sluit #43, #44, #45 en #46):
  - Nieuw `python/audit.py` voor auditlogging.
  - Acht juridische documenten onder `static/documents/`: algemene voorwaarden,
    privacybeleid, verwerkersovereenkomst, sub-processors, security-checklist,
    data-leak-procedure, processing-register en supportvoorwaarden.
  - Uitbreiding van `static/docs.html` met de GDPR-documentatie.
- Privacy-instellingen in geheime instellingen (#33, #28): een super_owner kan
  per lid gegevens verwijderen of anonimiseren.
- Mobiele off-canvas sidebardrawer met hamburger en aangepaste icoon-/tekstspacing (#57).
- Nieuwe deploy-opties in het vroegere deploy-script: `--pr "<titel>"` en `--close 29,30` (#35).
- Nieuw pictogrambestand `static/images/brand-logo.png`.

### Gewijzigd
- Veel deploymentscripts: het vroegere deploy-script committe en pushte naar `dev`
  (destijds `development`), maakte een PR naar `main` en mergete die automatisch (#35).
- De back-up Action is stapsgewijs gerepareerd (#38, #39, #40, #41):
  - Installatie van `postgresql-client-17` uit het PGDG-archief, omdat de
    vooraf geïnstalleerde client (v16) weigert met "server version mismatch".
  - De PGDG-GPG-sleutel wordt gedeardored, anders faalt apt met `NO_PUBKEY`.
  - `pg_dump` wordt expliciet aangeroepen als `/usr/lib/postgresql/17/bin/pg_dump`,
    omdat de update-alternatives-link op de runner naar v16 blijft wijzen.
  - `permissions: contents: write` toegevoegd, zonder dit blokkeerde de push met
    "Write access to repository not granted" (403).
  - De Supabase-systeemschema's `auth`, `storage`, `realtime` en `vault` worden
    uitgesloten; anders faalde `pg_dump` met "permission denied for schema" (#51).
- De back-ups worden naar een eigen branch `backups` gepusht in plaats van naar
  `main` (#52). Vereist secret: `SUPABASE_DB_URL`.
- `requirements.txt`: `pillow` toegevoegd voor avatar-verwerking en
  `psycopg-binary` voor een werkende venv-build (#57).
- Documentatie §7 in `static/docs.html`: klas/vak hoort alleen bij uitleningen (#57).
- De sidebar is inklapbaar gemaakt, aanvankelijk alleen voor bèta-gebruikers (#33).

### Beveiliging
- Beveiligingsaudit (#47, sluit #42):
  - RLS ingeschakeld en geforceerd op alle per-library-tabellen, met een
    `library_isolation`-policy per bibliotheek.
  - Nieuwe rol `app_role` met beperkte rechten.
  - Rechten van `anon` en `authenticated` teruggebracht tot alleen `SELECT` op
    `all_dbs` en `demo_books`.
  - `sql_utils.py`: `SET ROLE` + `SET LOCAL` per transactie voor de RLS-context.
  - `app.py`: `before_request`/`after_request`-hooks voor het instellen van de library.
  - `loan_notifications.py` en `sql_commands.py`: RLS-context in
    achtergrondtaken en ruwe connecties.
- Fix van kritieke security issues (#48):
  - Secrets uit de code verwijderd.
  - Session fixation verholpen.
  - TOCTOU-races afgedekt.
  - X-Forwarded-For-spoofing niet meer vertrouwd.
  - Limieten op imports.
  - Exception-lek in API-responses dicht.
  - Out-of-bounds in `daily_emails`.

### Opgelost
- #30 — de bibliotheekzoeker in "wachtwoord vergeten" toonde geen bibliotheken (#34);
  autocomplete en de lend-flow (#34).
- PR-merge in het vroegere deploy-script gebruikte `POST` in plaats van `PUT` (#36).

## [1.0.3] - 2026-09-05

Rollout-PR #26 (3 september 2026, label `version upgrade`), gevolgd door #28
(5 september 2026, labels `documentation` + `version upgrade`).

### Toegevoegd
- Aanvullende authenticatie-eisen voor de bug-melder (#28, sluit #24):
  `can_report` als niet-via-UI te wijzigen vlag, instelbaar door de super_owner,
  met herekoppeling naar de database zodat verouderde sessies geen toegang krijgen.
- `static/js/secret-settings.js` met de bijbehorende geheime-instellingen-UI (#28).
- Login-verificatie op de pagina om een bug te melden (#28).

### Verwijderd
- De landingspagina en de bijbehorende countdown- en landingspagina-JS
  (`landing.html`, `landing.js`, `landing-countdown.js`) (#26).
- Emoji's in de navigatie zijn vervangen door pictogrammen (#23, #26);
  de pictogrammen staan nu in `templates/_icons.html`.

## [1.0.2] - 2026-08-31

Rollout-PR #23, label `version upgrade`. Sluit #11.

### Toegevoegd
- Bug-melder: een pagina waar bezoekers een issue kunnen insturen dat als GitHub-issue
  binnenkomt (`templates/report_bug/main.html`, `static/js/report-bug.js`,
  API-routes in `python/api_routes.py`, nu `python/site_routes/api_*.py`).
- Dark mode, met `static/js/theme.js` en een volledige stijlset in
  `static/home.css` en `static/style.css` (inmiddels vervangen door `static/css/`).
- Nieuwe pictogrammen: `bar-chart.svg`, `bug.svg`, `folder-open.svg`,
  `repeat.svg`, `setting-stripes.svg`.
- `requirements.txt` bijgewerkt.

### Gewijzigd
- Emoji's vervangen door pictogrammen in de navigatie.

## [1.0.1] - 2026-08-29

Rollout-PR #10, label `version upgrade`. Sluit #7.

### Opgelost
- "Wachtwoord vergeten" werkte niet: de bibliotheekzoeker toonde geen bibliotheken,
  waardoor je niet verder kon inloggen (#7).

### Toegevoegd
- `README.md` met de Nederlandse beschrijving van AperioLibrum: features,
  architectuur en technologie, projectstructuur, databasemodel, authenticatie,
  lokale setup, deployment en ontwikkelrichtlijnen (#8, #9, #10).

## [1.0.0] - 2026-08-28

Eerste release. Issue #3 "Launch V1.0!" is op deze datum gesloten.

### Toegevoegd
- `README.md` in de NL-versie (#9, sluit #8).
- Dagelijkse e-mails om niet meer in de spamfolder te belanden:
  `python/daily_emails.py` plus de bijbehorende route in `app.py` (#12, sluit #6).
- Dark mode (#15, gesloten op 30 augustus 2026; formeel meegeshipd in 1.0.2,
  zoals de body van rollout-PR #23 aangeeft).

## Legenda

- **Pull requests**: [#9](https://github.com/Finnerdespin/aperiolibrum/pull/9),
  [#10](https://github.com/Finnerdespin/aperiolibrum/pull/10),
  [#12](https://github.com/Finnerdespin/aperiolibrum/pull/12),
  [#14](https://github.com/Finnerdespin/aperiolibrum/pull/14),
  [#15](https://github.com/Finnerdespin/aperiolibrum/pull/15),
  [#23](https://github.com/Finnerdespin/aperiolibrum/pull/23),
  [#26](https://github.com/Finnerdespin/aperiolibrum/pull/26),
  [#28](https://github.com/Finnerdespin/aperiolibrum/pull/28),
  [#33](https://github.com/Finnerdespin/aperiolibrum/pull/33),
  [#34](https://github.com/Finnerdespin/aperiolibrum/pull/34),
  [#35](https://github.com/Finnerdespin/aperiolibrum/pull/35),
  [#36](https://github.com/Finnerdespin/aperiolibrum/pull/36),
  [#38](https://github.com/Finnerdespin/aperiolibrum/pull/38),
  [#39](https://github.com/Finnerdespin/aperiolibrum/pull/39),
  [#40](https://github.com/Finnerdespin/aperiolibrum/pull/40),
  [#41](https://github.com/Finnerdespin/aperiolibrum/pull/41),
  [#47](https://github.com/Finnerdespin/aperiolibrum/pull/47),
  [#48](https://github.com/Finnerdespin/aperiolibrum/pull/48),
  [#49](https://github.com/Finnerdespin/aperiolibrum/pull/49),
  [#51](https://github.com/Finnerdespin/aperiolibrum/pull/51),
  [#52](https://github.com/Finnerdespin/aperiolibrum/pull/52),
  [#57](https://github.com/Finnerdespin/aperiolibrum/pull/57).
- PR's zonder release-PR ertussen (1.0.3 → 1.1.0) zijn aan hun versie toegeschreven
  op basis van de mergedatum in het releasevenster.
- Release `V1` (met naam `V1.0.2`) is gepubliceerd op 2026-08-31. De tag `V1.0.3`
  is nooit aangemaakt; de versienamen lopen daarom achter op de main-branch.