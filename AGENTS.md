# AGENTS.md

## What this is
Flask 3 multi-tenant library app ("AperioLibrum", Dutch UI). Entrypoint `app.py` → gunicorn `app:app --workers 2 --threads 8`. Deployed on Render from the **main** branch. Er is geen lint-, typecheck- of testconfig en geen `test/`-map meer; verificatie gebeurt handmatig (zie Verification).

## Never do
- Work happens on `dev` (remote branch formerly named `development`); `main` is the production branch (Render deploy target). Do not commit directly to `main` — deployen/mergen gebeurt buiten deze repo.
- Never build SQL table names by string interpolation. Multi-tenancy = per-library schemas (`db_users."Groenhout Kasteel"`, `books.…`, `genres.…`, `loans.…`). Always use `find_table("<schema>", library)` (psycopg `sql.SQL` composition).
- Never commit `.env` (DATABASE_URL, ADMIN_DATABASE_URL, SECRET_KEY, DISCORD_WEBHOOK_URL, BREVO_API_KEY, BASE_URL, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, OPENROUTER_KEY, GITHUB_TOKEN, GOOGLE_BOOKS_API_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GMAIL_USER, GMAIL_APP_PASSWORD).

## Werkmethode
- Gebruik bij meerstaps- en ops-taken (zoals de avatar/Storage-migratie) ALTIJD **subagents** (Task-tool) voor verkenning/uitvoering en een **TODO-lijst** (todowrite) om voortgang te tracken.
- **Vraag vóór elke taak** alle benodigde vragen én toestemmingen aan de gebruiker — ook voor systeemacties (commit, push, shutdown). Begin pas met uitvoeren nadat de gebruiker daarop akkoord heeft gegeven, tenzij de instructie de actie al expliciet goedkeurde.

## Routes (python/site_routes/)
- Alle Flask-routes staan in de package `python/site_routes/`, opgesplitst per onderwerp in modules (streven: **max. 500 regels**; `api_books.py`, `api_login.py` en `pages_catalog.py` zijn momenteel groter): `api_*.py` voor `/api/...` (Blueprint `api_routes`), `pages_*.py` voor de Jinja-pagina's en exports (Blueprint `non_api_routes`). `app.py` haalt ze met één regel: `from python.site_routes import non_api_routes, csrf, api_routes, limiter`.
- `__init__.py` importeert alle modules en exporteert alleen `api_routes`, `non_api_routes`, `csrf`, `limiter`. Een nieuwe functie hoort in het module met het bijbehorende onderwerp (bv. genre-CRUD in `api_genres.py`, exporten in `pages_export_*.py`); een nieuw bestand moet je in `__init__.py` opnemen. De oude monolieten `api_routes.py`/`non_api_routes.py` zijn weg — niet terugzetten.
- Gedeelde dingen staan in `_shared.py` (de twee blueprint-objecten, `csrf`, `limiter`, logger) en `_constants.py` (constanten uit de oude bestanden). Alle modules delen dezelfde preamble; wijzig gedeelde dingen daar, niet per module.
- De blueprints blijven **twee** objecten met hun eigen namen: endpointen heten `api_routes.<functie>` en `non_api_routes.<functie>`, en dat is wat alle `url_for()`, `fetch()`-calls en de documentatie gebruiken. Niet samenvoegen en niet hernoemen.
- `flask_wtf` kijkt naar `f"{view.__module__}.{view.__name__}"`, dus modulenaam + functienaam zijn samen de sleutel voor `@csrf.exempt`. Verplaats of hernoem een functie nooit zonder de hele keten na te lopen (exempt, limiter, JS).
- Verificatie na een routes-wijziging: url_map-diff tegen `HEAD` (regel + endpoint + methoden), aantal `@limiter.limit`-decorators gelijk, en smoke-test met `app.test_client()`.

## Database (python/sql_utils.py)
- `sql_command(query, params)` does **fetchall** — SELECT only; INSERT through it raises ProgrammingError. Use `sql_execute()` for writes.
- `sql_utils` checks `DATABASE_URL` **at import time** and raises `ValueError` if unset. So in standalone scripts you MUST call `load_dotenv()` (or set `DATABASE_URL`) *before* `from python.sql_utils import ...` — otherwise the import dies.
- The production Supabase DB is directly reachable from this dev machine via `.env`. Test writes carefully and revert (e.g., promote/demote test rows).
- Multi-tenancy = per-library schemas: every table is `schema."<library>"` (e.g. `books."Groenhout Kasteel"`). Build identifiers with `find_table("<schema>", library)` → returns `sql.Identifier(schema, library)`. Never string-interpolate table names.
- New library tables are created manually in Supabase. De vroegere one-off migration/ops-scripts stonden in `test/`, maar die map is verwijderd; eenmalige DDL/ops doe je rechtstreeks in Supabase of met een tijdelijk script buiten de repo.
- Indexen (28 nov 2026, read-only gecheckt): `pg_trgm` is aanwezig in schema `extensions` (met `gin_trgm_ops`/`gist_trgm_ops`), maar er zijn **geen** GIN/trigram-indexen in de productie-DB. Het vroegere `add_indexes.py` was gitignored en is niet uit de historie te reconstrueren; veronderstel dus niet dat trigram-indexen bestaan. Nieuwe/ontbrekende indexen altijd expliciet afstemmen en vastleggen.
- **Grants bij elke nieuwe bibliotheek-tabel/schema:** geef bij ELKE nieuwe tabel in een bibliotheek-schema grants aan ZOWEL `app_role` (lezen/schrijven) ALS `backup_readonly` (alleen `SELECT` op de tabel én `USAGE, SELECT` op de sequence(s), plus `ALTER DEFAULT PRIVILEGES` voor beide rollen binnen dat schema). De nachtelijke GitHub-backup draait `pg_dump` met de rol `backup_readonly`; als die geen `USAGE, SELECT` op de SERIAL-sequences heeft, faalt de backup met `permission denied`.
- **RLS op tenant-tabellen:** de policy `library_isolation` (USING + WITH CHECK op `current_setting()`) staat op elke tenant-tabel. Schrijf de aanroep **altijd als scalar subquery** `(select current_setting('app.current_library'::text)) = '<lib>'::text` zodat de waarde per statement (InitPlan) en niet per rij wordt geëvalueerd (`auth_rls_initplan`-waarde bij Supabase). Nieuwe bibliotheken/tabellen volgen dit patroon; bestaande policies zijn op 5 nov 2026 allemaal omgezet (backup naar `/tmp/opencode/rls_backup_*.json`); het bijbehorende optimalisatiescript is met de `test/`-map verwijderd. Let op: `ALTER POLICY` vereist de tabel-eigenaar; de DATABASE_URL-sessie start als `app_role`, doe dus `RESET ROLE` vóór DDL.
- **RLS op globale `public`-tabellen:** net als per-bibliotheek tabellen hebben ook globale config/demo-tabellen (`public.all_dbs`, `public.demo_books`, `public.subscription_features`) RLS aan, met een permissieve policy `TO app_role` (`app_role` = de serverside Flask-rol). `anon`/`authenticated` krijgen NOOIT grants op deze tabellen. `postgres`, `service_role` en `backup_readonly` zijn `BYPASSRLS` en blijven dus werken (backups/dumps). Maak bij een nieuwe globale `public`-tabel dezelfde opzet: `ENABLE ROW LEVEL SECURITY` + policy `TO app_role` + grants `app_role` (nodige rechten) en `backup_readonly` (`SELECT`). Het vroegere idempotente opscript is met de `test/`-map verwijderd; pas dit nu rechtstreeks in Supabase toe.

## Supabase Storage (profielfoto's)
- Profielfoto's worden ALTIJD opgeslagen in Supabase Storage, bucket `profile_pictures`, objectnaam = `user_uuid`. Nooit base64-data in de DB: `db_users.<lib>.avatar_url` bevat alleen de publieke Storage-URL.
- Gebruik hiervoor altijd `python/storage.py` (`upload_avatar`, `delete_avatar`, `avatar_public_url`, `ensure_bucket`) — serverside met de service role, via de Storage REST API (`urllib`). Bucket is `public`; objectnamen zijn onvoorspelbare UUID's.
- Bij verwijderen/anonimiseren van een lid (delete_member, GDPR-delete, anonymize) MOET ook het Storage-object gewist worden (`delete_avatar(user_uuid)`).
- Vereiste env-vars: `SUPABASE_URL` (bv. `https://<projectref>.supabase.co`, ref volgt uit de `postgres.<ref>`-username van `DATABASE_URL`) en `SUPABASE_SERVICE_ROLE_KEY`. Beide in `.env` én op Render; `storage.py` leest ze pas bij gebruik (lazy) zodat `import app` niet faalt zonder Storage.
- Migratie van oude base64-waarden naar Storage is uitgevoerd; het bijbehorende script is met de `test/`-map verwijderd.

## Auth conventions
- Three login flows exist (password `login_form_handler_2`, e-mail-code `login_check_code`, secret-link `secret_verify_login`). They share `_check_credentials()`. Any session/auth change must be applied to **all three**.
- `GET /logout/` (`non_api_routes.logout`, `python/site_routes/pages_auth.py`) wist de sessie en redirect naar `/start/` (`non_api_routes.start_menu`), net als de drie inlogflows; met een lege sessie stuurt `start_menu` zelf verder naar `/`.
- API POST routes need, in this order: `@csrf.exempt`, then `@api_routes.route(...)`, then `@limiter.limit("N per minute")` **under** the route. Two reasons, both learned the hard way: `@csrf.exempt` must sit above the route so the flag lands on the registered view (otherwise CSRF 400s, a real outage), and `@limiter.limit` must sit **below** the route because `Blueprint.route` registers the function as it is at that moment — with the limiter above it, the limiter-wrapper is thrown away and the rate limit is silently never enforced (found 4 Oct 2026: all 24 limits were dead, only the 120/min default applied).
- Roles are ranks: `{"super_owner": 5, "owner": 4, "co-owner": 3, "admin": 2, "leerkracht": 1, "user": 0}` in `python/utils.py`; check via `is_allowed_to("admin")`.
- `super_owner` and beta-tester status are **only assignable via Supabase SQL**, never via UI dropdowns. Beta flag: `db_users.<lib>.is_beta_tester BOOLEAN` → `session["is_beta"]` → `<body data-beta>`; gate features server-side (`session.get("is_beta")`), not just in JS.
- `logged_in()` (utils.py) is `bool(session.get("library") and session.get("user"))`. `role` is injected globally via a context_processor in `app.py`.
- Per-user auth flags (like `is_beta`) follow the same pattern: a boolean column on `db_users.<lib>` read into the session in **all three** login flows and gated server-side. Example: `can_report` (bug-melder) — set a non-`super_owner`-editable flag like this: `super_owner` toggles it in het administrator-portaal (aparte app/repo), and pages/endpoints re-check it from the DB so stale sessions can't bypass it.

## Subscriptions (gratis features + betaalde add-ons, geen tiers)
- Er zijn **geen abonnementstiers meer**. De oude config-tabel `public.subscriptions` (rijen starter/pro/ultra + feature-kolommen) is verwijderd; `all_dbs.subscription` bestaat nog maar wordt niet meer gebruikt.
- Enige bron is **`public.subscription_features`**: per feature een rij met `display_name`, `free` (true ⇒ altijd inbegrepen, verschijnt in "Altijd inbegrepen" op de landingspagina), `purchasable` (true ⇒ betaalde add-on), `monthly_pricing`/`yearly_pricing`, `badge` (optioneel label), `in_development` (true ⇒ niet tonen) en `icon`. RLS staat aan (policy `TO app_role`); grants: `app_role` + `backup_readonly` (SELECT). De meta-rij `feature = 'tier'` (`display_name` 'Abonnement') draagt de **basispakket-prijs** via `monthly_pricing`/`yearly_pricing` — aanpasbaar in Supabase zonder codewijziging.
- **Bij ELKE nieuwe functie vraag je de gebruiker of die gratis (altijd inbegrepen) of een betaalde add-on is**, en zet je daarna `free` resp. `purchasable` op de rij in `public.subscription_features` (het vroegere idempotente opscript is met de `test/`-map verwijderd; zet de rij rechtstreeks in Supabase). Server-side gating gebeurt met `subscription_allows("<feature>", library=None)` (python/utils.py): een feature is toegestaan als die `free=true`, `in_development=true` of `purchasable=false` is, óf als de bibliotheek de sleutel in haar `all_dbs.add_ons`-lijst heeft (JSONB, default `[]`; per-request gecached op `flask.g`; fail-closed bij DB-fout). `all_dbs.add_ons` is dus de "aankoopregistratie": zet daar de feature-sleutel (bv. `["vrienden"]`) om een add-on voor een bibliotheek te activeren. `subscription_allows` is ook als template-helper beschikbaar (context-processor in `app.py`).
- `subscription_catalog()` (python/utils.py) leest alles live uit `public.subscription_features` (geen tiers) en injecteert het als `window.SUBSCRIPTION_CATALOG` in `main.html`; `static/js/plan-builder.js` rendert de wizard (maand/jaar-toggle, add-ons). Alleen `purchasable=true` én `in_development=false` verschijnen als add-on; `free=true` features staan onder "Altijd inbegrepen".
- Boek-covers worden bij het aanmaken van een boek als **bestands-upload** toegevoegd; de cover wordt opgeslagen in Supabase Storage bucket `book_covers` (objectnaam = `book_uuid`), `books.<lib>.cover_url` bevat de publieke Storage-URL.
- De bijbehorende opscripts (`remove_subscription_tiers.py`, `add_subscription_feature_meta.py`, `create_subscriptions_one_table.py`, `add_subscription_labels.py`) stonden in `test/` en zijn met die map verwijderd; meta-rijen beheer je nu rechtstreeks in Supabase.

## Error handling contract (app.py)
- `HTTPException` handler renders an http.cat error page only for client errors (<500) on non-`/api/` paths; `/api/*` and ≥500 stay JSON/default. `after_request notify_discord_on_error` alerts Discord for any response ≥400 — don't break either. Test runs sturen geen alerts: `app.config["TESTING"]`, `DISABLE_DISCORD_ALERTS` of `GITHUB_ACTIONS` onderdrukt zowel de globale als de bibliotheek-webhook; zet die vlag nooit op Render.

## Deploy
- Render deployt vanaf `main`. Er is geen deploy-script en geen automatische release-workflow meer in de repo (geen force-push naar `main`); PR's en merges naar `main` worden buiten deze repo beheerd.

## Backups en publicatie
- Deze repo is sinds 29 nov 2026 **publiek**. De git-historie is gesaneerd: alle `.sql`/`.sql.gpg`-bestanden, de `backups`-branch, `backups/` en de oude backup-/secret-workflows zijn uit alle refs verwijderd en force-gepusht. Houd nieuwe commits vrij van dumps, `.env`, tokens en PII.
- Nachtelijke, GPG-versleutelde Supabase-dumps staan in de aparte **privé-repo** `Finnerdespin/aperiolibrum-db-backups`, niet hier. Workflow `.github/workflows/backup.yml` in die repo: `pg_dump` (exclusief `auth`, `storage`, `realtime`, `vault`) → `gpg --symmetric --cipher-algo AES256` → commit naar `main` van die repo; retentie 50 nieuwste + laatste van elke maand. Geen artifacts.
- Secrets van die repo: `SUPABASE_DB_URL` (session-pooler-URL, afgeleid van `DATABASE_URL`, niet los in `.env`) en `GPG_PASSPHRASE` (ook in `.env` en de lokale vault). Zet secretwaarden nooit in AGENTS.md, code, commits of logs.
- Terughalen: kloon de privébackuprepo, decrypt `YYYY/MM/DD.sql.gpg` met de passphrase uit `.env`/vault en restore met `pg_restore`/`psql`. De `backup_readonly`-grants blijven nodig.
- Branch protection: op `main` zijn `Python- en templatesyntax` en `Offline rooktests` required; op `dev` `Python- en templatesyntax`. Required checks zijn strict; houd ze groen.
- Ook issues, PR's, Actions-logs en releases zijn nu publiek; wees daar voorzichtig in.

## Verification (no test framework)
- Geen lint-, typecheck- of testconfig en geen testscripts in de repo. Smoke-checks doe je ad hoc met `app.app.test_client()` in een eenmalig Python-script buiten de repo; `--remote` kan daarbij de Render-URL uit `.env` gebruiken.
- Real verification is manual: syntax-check Python (`ast.parse`), templates (`jinja2.Environment().parse`), JS (`py-mini-racer`), then smoke-test routes with `app.app.test_client()` (see Environment gotchas).

## Frontend
- No Node/npm. Syntax-check JS with `py-mini-racer` (already in venv): `ctx.eval("new Function(" + json.dumps(src) + ")")` compiles without executing.
- `static/js/common.js` provides the global fetch-counter + button-spinner system (`window.setButtonLoading`, capture-phase submit hook); don't add per-form disable logic that fights it.
- Styling staat in `static/css/` als **16 bestanden** (streven: max. 500 regels; `01-base.css` en `03-controls.css` zijn momenteel groter): `00-tokens.css` (design tokens), `01-` t/m `11-` de app, `12-landing.css`, `13-landing-prijzen.css` en `14-landing-abonnement.css` de landingpagina (14 is de gescopete `.plan-builder`-wizard; alle regels onder `.plan-builder`, met `--home-*`-tokens, laadt nooit globaal) en `15-sidebar.css` de zijbalk (kop met zoekveld, uitklapbare groepen, gebruikerskaart). `base.html` én alle pagina's die niet erven laden ze via `{% include '_stylesheets.html' %}`; die volgorde **is** de cascade, dus niet herschikken, en bij een hernoeming ook `_stylesheets.html` + de PRECACHE in `static/js/sw.js` meenemen. Nieuwe regels horen in het bestand met het bijbehorende onderwerp (bv. `.book-result*` in `03-controls.css`), niet in een nieuw bestand.
- Pagina's die niet van `base.html` erven dragen `<body class="standalone">`; hun eigen kleuren heten `--home-*` (niet `--primary`/`--accent` enz., want die zijn app-globaal). Styling die een selector uit het app-gedeelte raakt (`.demo-wrap input`, `.book-results`, `.book-result*`) schrijf je als `.standalone ...`, anders verandert de app. De margin-reset staat als `:where(.standalone) *` zodat de specificiteit gelijk blijft aan de oude `*`-reset.
- PWA: `static/manifest.json` + `static/js/sw.js` (netwerk-first, cache static) + `static/js/pwa.js` (installknop + per-platform instructies). `pwa.js` staat in `base.html` én alle standalone templates; de sw-registratie alleen in `base.html`, en alleen als `config['DEBUG']` niet waar is. Bij een wijziging in de PRECACHE-lijst de `CACHE`-const bumpen, anders blijft de oude cache bestaan.
- `static/docs.html` (served at `/docs/`) is living documentation — update it when behavior changes.

## Zijbalk (navigatie)
- `templates/base.html` rendert de zijbalk: kop (logo + zoekveld `#sidebarSearch`), een losse **Home**-link (`/start/`), vier uitklapbare groepen (**Bibliotheek**, **Uitlenen**, **Beheer**, **Instellingen**) en een footerkaart met profielfoto + naam (link naar `/profile/`). De groepen komen uit de macro `nav_group()` in `templates/_nav.html`; zichtbaarheid volgt rol (`is_admin`, `can_lend`) en add-ons (`subscription_allows()`).
- De rol van de **ingelogde gebruiker** wordt nergens in de app getoond (zijbalk, statusregel, profielpagina, eigen lidprofiel). In de ledenlijst (`/users/`) en op het profiel van een **ander** lid blijft de rol staan: dat is beheerdata.
- Profielfoto in de footerkaart komt uit `current_avatar_url()` (python/utils.py): de publieke Storage-URL wordt één keer per sessie geladen en in `session['avatar_url']` + `session['avatar_url_user']` bewaard (cache per user-uuid); `python/site_routes/api_me.py` houdt de sessie bij na uploaden/verwijderen. Zonder foto toont de kaart de initialen.
- **Accordion**: `static/js/sidebar.js` houdt maximaal één groep open (`aria-expanded` + klasse `.open`); de groep van de actieve pagina wordt server-side al open gerenderd en wint van de voorkeur in `localStorage['aperioSidebarGroup']`. Live zoekfilter op het item-label (`#sidebarSearch`, Escape wist).
- Inklappen (`#sidebarToggle`, `body.sidebar-collapsed`, `localStorage['aperioSidebar']`) is voor **alle** rollen (niet meer `is_beta`-gated) en staat in `static/js/base.js`; ingeklapt liggen de groepen plat als iconen.
- `GET /start/` (`non_api_routes.start_menu`, `python/site_routes/pages_home.py`) is de gedeelde startpagina voor alle rollen; na inloggen landt iedereen daar (wachtwoord-, e-mailcode- en secret-link-flow). Het admin-dashboard blijft `/home/`.

## Environment gotchas (Windows dev machine)
- Shell is PowerShell 5.1. Nested quotes inside `python -c "..."` get mangled — write temp `.py` scripts (e.g., under `%TEMP%\opencode`) instead of inline `-c` one-liners.
- Run Python via `& ".venv\Scripts\python.exe"` from the repo root.
- `import app` starts the loan-notification scheduler daemon thread; shutdown traceback noise is normal.
- Templates: verify with `jinja2.Environment().parse(...)`; smoke-test routes with `app.app.test_client()`.
- The user edits files concurrently — always re-read a file before editing.

## Language
UI text, comments, and error messages are Dutch. Match that in user-facing strings.
