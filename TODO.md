# TODO – Bug fixes en opvolging

Laatst bijgewerkt: 2026-11-28 (status op `dev` na de commits `02134ee`, `4eeef01` en `08945ac`, plus de follow-up hieronder in de laatste commit op `dev`)

## Uitgevoerd op `dev`

### GitHub-issues
- **(#60) Boek toevoegen: nummering neemt niet het laagst vrije getal** — UITGEVOERD.
  - `python/sql_utils.py`: nieuwe `_lowest_free()`; `next_code()` geeft het laagste vrije positieve volgnummer in plaats van `MAX+1`.
  - `next_code_counters()` seedt nu ook op het laagste vrije nummer en houdt in de request al gereserveerde nummers bij via `_CodeCounters`/`bump_code_counter()`, zodat twee counter-rondes binnen één import elkaar niet overlappen. De oude dict-vorm blijft backward-compatible.
  - Openstaand detail: gelijktijdige `create_book`-requests kunnen nog steeds dezelfde code geven; een `SELECT … FOR UPDATE`- of retry-aanpak is niet toegepast.
- **(#59) Genre: "CNFGNONFICTIEGESCHIEDENIS" i.p.v. "NFG"** — UITGEVOERD.
  - `genre_code_part()` in `python/sql_utils.py` haalt `NFG` uit `NFG (Non Fictie Geschiedenis)`; `genre_code_prefix()` gebruikt die fallback.
  - `python/site_routes/api_import.py` bepaalt de prefix één keer per uniek genre via `genre_codes.get(genre) or genre_code_prefix(library, genre)` met een `prefix_cache`, en seedt `next_code_counters()` met exact dezelfde prefix-keys. Daarmee is ook de counter-key/bump-key-mismatch (bron van de dubbele `FFA18`) opgelost.
- **(#61) Genre toevoegen "werkt niet" / "dit genre bestaat al"** — UITGEVOERD ("harden" was al gekozen).
  - `create_genre()` en `rename_genre()` in `python/site_routes/api_genres.py` checken vooraf op `LOWER(TRIM(name)) = LOWER(TRIM(%s))` (bij rename met `name <> old_name`) en geven `409 "Dit genre bestaat al (<naam>)"`. De `UniqueViolation`-afhandeling blijft als backstop.
- **(#58) Duplicaten groeperen bij zoeken** — UITGEVOERD (FULL grouping).
  - `static/js/pages/books.js` groepeert op `LOWER(TRIM(name))`, toont één rij per titel met aantal kopieën en status-samenvatting; primaire kopie = eerste `available`, anders de eerste.
  - `python/site_routes/pages_catalog.py` (`book_detail`) haalt alle kopieën op plus de actieve reserveringen van de huidige gebruiker; `templates/books/detail.html` toont een "Kopieën"-sectie met een reserve-/annuleerknop per kopie.

### Overige verbeteringen op `dev`
- XSS-fix in de toast-weergave; inlog-rate-limits; `award_login_rewards()` in `python/achievements.py` als één fail-soft helper in alle drie de inlogflows; `pay_fine` met limiter en auditlog.
- Per-request user-setting cache via `cached_user_setting()` in `python/settings.py` (gebruikt door `app.py` voor `user_theme`); ongebruikte imports opgeschoond.
- Configureerbare reserveringslimieten via `library_setting(library, "reservation_max_active"|"reservation_max_missed")`, default 5/5.
- Inline styles van de boekdetailpagina verplaatst naar `static/css/08-boekdetail.css`; status-tijdlijn op boekdetail; boetes-export via `/export/fines.{csv,json,pdf}`.
- `status_tijdlijn` en `boetes_export` staan met `free=true`, `purchasable=false` in `public.subscription_features` en zijn dus gratis.
- `static/docs.html` bijgewerkt als living documentation; branchverwijzingen `development` → `dev` zijn aangepast in de documentatie. De bijbehorende deploy- en smoke-scripts zijn inmiddels verwijderd samen met de hele `test/`-map.

### Follow-up actualisatie (28 nov 2026)
- `.github/workflows/release-v1.2.yml` verwijderd: geen automatische release-workflow en geen force-push naar `main` meer. Historische CHANGELOG-regels zijn als zodanig gelabeld; `README.md`, `static/docs.html` en `.github/CONTRIBUTING.md` zijn actueel gemaakt.
- `logout()` (`python/site_routes/pages_auth.py`) redirect nu naar `/start/` (`non_api_routes.start_menu`), gelijk aan de drie inlogflows; `GET /logout/` geeft 302 naar `/start/`.
- `templates/presentations.html` laadt nu `{% include '_stylesheets.html' %}` in plaats van twee directe CSS-links; de inline `<style>` blijft ná de include staan en blijft dus leidend.
- `static/js/pricing.js` verwijderd: nergens geladen, de DOM-klassen kwamen niet meer voor, en `plan-builder.js` verzorgt de maand/jaar-toggle.
- `static/documents/privacybeleid.pdf` opnieuw gegenereerd uit `privacybeleid.html` (fpdf 2.9.0, 2 pagina’s, zichtbare datum november 2026). De HTML blijft leidend; links naar de PDF zijn al correct.
- Read-only DB-check: `pg_trgm` aanwezig in schema `extensions`, maar **geen** GIN/trigram-indexen in de productie-DB. Het vroegere `add_indexes.py` was gitignored en is niet uit de git-historie te reconstrueren. Geen DB-wijzigingen gedaan.

## Nog openstaand (geen actie zonder expliciete go)
- **Data-fix dubbele code `FFA18`** in de live DB: één van de twee boeken een vrije FFA-code geven. Nog niets gewijzigd.
- **Race-condition in `next_code()`** bij gelijktijdige boek-aanmaak (zie #60). Optioneel.
- **Port naar `main` en `v1.1`**: niet gedaan; de gebruiker koos expliciet "alleen `dev`". Gericht porten, geen volledige bestandsovernames: `dev` heeft o.a. isbn/cover-edit en `prepare_threshold` die daar niet mee mogen meeliften.
- **Issue #116 (`_reviews`-tabel)**: geen actie. De tabel wordt wél gebruikt door `python/site_routes/api_reviews.py` (`books."<bibliotheek>_reviews"`); niet droppen.
- **pollinations.ai**: idee voor gratis AI-afbeeldingen/boekcovers, niet geïmplementeerd.

## Werkwijze / afspraken
- Geen data-wijzigingen in de live DB zonder uitdrukkelijke toestemming. De enige uitzondering was de friends-add-on voor TESTBIB, expliciet goedgekeurd op 2026-10-17.
- Committen/pushen alleen met toestemming. `dev` is de werkbranch; `main` is productie (Render). Er is geen deploy-script meer in de repo. `v1.1` is een oude branchhead.
- Issues zonder `Opencode`-label niet aanraken tenzij de gebruiker het expliciet vraagt (hier wel het geval).
- Branchheads: `dev` (voorheen `development`) = live-deploy, `main` = productie, `v1.1` = historisch.
- Verificatie: geen lint-, typecheck- of testconfig en geen testscripts meer in de repo; smoke-checks ad hoc met `app.app.test_client()`.

## Meest relevante bestanden (dev)
- `python/sql_utils.py` — `_lowest_free`, `next_code`, `next_code_counters`, `bump_code_counter`, `genre_code_part`, `genre_code_prefix`.
- `python/site_routes/api_genres.py` — `create_genre`, `rename_genre`.
- `python/site_routes/api_import.py` — `import_books` (prefix-cache + counters).
- `python/site_routes/pages_catalog.py` — `book_detail` (kopieën, status-tijdlijn, reserveringslimieten).
- `static/js/pages/books.js` — lijstweergave met groepering.
- `templates/books/detail.html` — kopieën-overzicht + status-tijdlijn.
- `python/site_routes/pages_export_fines.py` — `/export/fines.{csv,json,pdf}`.
- `python/site_routes/api_fines.py` — `pay_fine` met limiter/audit.
- `python/achievements.py` + `python/site_routes/api_login.py`, `api_register.py`, `api_secret.py` — `award_login_rewards()`.
- `python/settings.py` + `app.py` — `cached_user_setting()` / `user_theme`.
- `static/docs.html` — living documentation.

## Live-DB-bevindingen (alleen informatief, geen actie zonder go)
- Live libs: `Groenhout Kasteel`, `TESTBIB`. Codesysteem `Groenhout Kasteel` = `genre`.
- Genrenaamformaat in DB: `"FRO (Fictie Roman)"` met kolom `code = "FRO"`; 14 genres, allemaal met code.
- Dubbele code `FFA18` op twee verschillende boeken: `Mort` (uuid `c5ee12c3-df86-48b8-a1fc-9843ff3f64de`) en `The Wee Free Men` (uuid `e12d3283-78cd-4585-9370-09a7a34a4782`), beide `available`. De import-collisiebron is in code opgelost; de bestaande data is nog niet gecorrigeerd.
- Dubbele titel: `harry potter en de relieken van de dood` x2. De UI groepeert dit nu; verwijderen is niet gewenst zonder go.
- Geen boeken zonder genresuffix, geen NULL-genres, geen losse `code` in `books` die er raar uitziet.
- `backups/backup-2026-09-12.sql` → genres-tabel: `UNIQUE (name)` (hoofdlettergevoelig), RLS `library_isolation` actief.
- Indexen (28 nov 2026, read-only): `pg_trgm` in schema `extensions`, maar geen trigram/GIN-indexen; `TESTBIB` mist ook de btree-indexen op boeknaam/genre en gebruikerscode/e-mail die `Groenhout Kasteel` wel heeft.

## Verificatie die al is gedaan
- `py_compile` op alle gewijzigde Python-bestanden; Jinja-parse op templates; JS-compile via `py-mini-racer` (geen Node).
- Offline route-check destijds: 205 routes, geen dubbele `rule+method` (script inmiddels verwijderd).
- URL-map-diff tegen `HEAD` bij de eerdere feature-commit: exact 3 nieuwe exportroutes. Het aantal `@limiter.limit`-decorators is nu 88 in de route-modules (gelijk aan `HEAD`; deze actualisatie wijzigde geen decorators).
- Minimale `app.test_client()`-smoke en gating-check met de echte DB.
- Waarschuwingen: 6 bestanden >500 regels zijn pre-existing: `python/achievements.py` (738), `python/site_routes/api_books.py` (616), `api_login.py` (586), `pages_catalog.py` (557), `static/css/01-base.css` (522) en `03-controls.css` (514).

## Volgorde bij eventuele verdere uitvoering
1. Data-fix `FFA18` alleen na expliciete go, met backup.
2. Eventueel race-condition `next_code()` aanpakken.
3. Port naar `main`/`v1.1` gericht en alleen op verzoek.
4. Verificatie herhalen; commit op `dev` + push alleen met toestemming.
