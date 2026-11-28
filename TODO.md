# TODO – Bug fixes (open GitHub issues)

Laatst bijgewerkt: 2026-10-17

## Friends-systeem (betaalde add-on `vrienden`) — UITGEVOERD 2026-10-17
- Nieuwe per-bibliotheek tabellen `friendships`, `friend_requests`, `book_recommendations` (RLS + FORCE, policy `library_isolation`, grants voor `app_role` + `backup_readonly`). Migratiescript `test/create_friends_tables.py` (gitignored, idempotent).
- Nieuwe kolom `all_dbs.add_ons` (JSONB, default `[]`) met de actieve add-on-sleutels per bibliotheek; `public.subscription_features` kreeg de rij `vrienden` (free=false, purchasable=true, 1.00/7.00, badge 'Nieuw').
- `subscription_allows()` (python/utils.py) is **niet langer fail-open**: echte gating via `all_dbs.add_ons`. `boek_aanvragen` blijft vrij via `in_development=true`.
- Nieuwe modules `python/site_routes/api_friends.py` + `pages_social.py`, `templates/friends/main.html`, `static/js/pages/friends.js`; nav-link in `base.html` (gegate).
- ⚠️ **Data-wijziging in de live DB** (in afwijking van de regel hieronder), expliciet goedgekeurd door de gebruiker. TESTBIB heeft de add-on; `Groenhout Kasteel` (nog) niet.

## Ideeën (nog niets mee gedaan)
- **pollinations.ai** — enkel een idee. Pollinations biedt gratis AI-beeldgeneratie; mogelijk bruikbaar voor bv. automatisch gegenereerde boekcovers of illustraties. Niet geïmplementeerd.

## Werkwijze / afspraken
- User-keuze: **geen data-wijzigingen in de live DB**. Alles over bekende data-fouten staat hieronder (TODO), niet zelf uitvoeren zonder uitdrukkelijke go.
- Deze fixes ook porten naar `main` en `v1.1` (gebruiker: "zowiezo op main"), commit+push alleen met toestemming.
- `AGENTS.md`: issues zonder Opencode-label niet aanraken tenzij de gebruiker het expliciet vraagt (dat is hier het geval).
- Branchheads: `dev` (voorheen `development`) = live-deploy, `main` = de948d3 (brevo-migratie), `v1.1` = ca0f744.

## Meest relevante bestanden (dev = werkboom)
- `python/sql_utils.py` — `next_code`, `next_code_counters`, `bump_code_counter`, `normalize_code`, `genre_code_prefix`
- `python/api_routes.py` — `create_genre` (1832), `rename_genre` (1858), `api_books_all` (1918), `create_book` (2129), `edit_book` (2200), `import_books` (2330)
- `python/non_api_routes.py` — `book_detail` (139)
- `static/js/pages/books.js` — lijst + zoekdropdown (geen groepering)
- `static/js/pages/book-detail.js` — reserve/annuleer-knoppen
- `static/js/pages/genres.js` + `templates/genres/main.html`
- `templates/books/main.html`, `templates/books/detail.html`

---

## (#60) Boek toevoegen: nummering neemt niet het laagst vrije getal
**Gemeld:** 2026-09-24. "Het zou het laagst vrije getal moeten pakken, i.p.v. het hoogst bezette getal +1. Zo gaat als je FVR4 verwijderd nooit een FVR4 terug in de plaats komen."

**Root cause:** `next_code(table_ident, prefix)` (sql_utils.py) doet
`SELECT COALESCE(MAX(SUBSTRING(code FROM '[0-9]+$')::int),0) ... ILIKE prefix%` → `MAX + 1`.
Na een delete blijft het gat voor altijd ongebruikt.

**Fix (nog niet uitgevoerd):**
- `next_code`: haal alle bestaande suffixen van het prefix op en geef het LOWEST FREE positieve getal terug (1..n, skips gebruikte).
  ```python
  rows = sql_command(
      sql.SQL("""SELECT SUBSTRING(code FROM '[0-9]+$')
                 FROM {0}
                 WHERE code ILIKE %s
                   AND SUBSTRING(code FROM '[0-9]+$') ~ '[0-9]+$'""").format(table_ident),
      (prefix + "%",),
  )
  used = {int(r[0]) for r in rows if r[0] is not None}
  n = 1
  while n in used:
      n += 1
  return n
  ```
- `next_code_counters`/`bump_code_counter` (bulk-import): bewust NIET aangepast (import blijft boven MAX nummeren). Verifieer of dat acceptabel is.
- Bijbehorend valideer-idee: `next_code` is ook racy bij twee gelijktijdige create_book-requests → kan nog steeds dubbele codes geven. Optioneel later: `SELECT … FOR UPDATE` of retry.

## (#59) Genre: "CNFGNONFICTIEGESCHIEDENIS" i.p.v. "NFG"
**Gemeld:** 2026-09-24. "Soms komt bij genre i.p.v NFG komt er NFGNONFICTIEGESCHIEDENIS."

**Root cause:** genrenamen in de DB zijn van het formaat `"NFG (Non Fictie Geschiedenis)"`.
- `genre_code_prefix(library, genre_name)` (sql_utils.py): als de exacte genre-row NIET gevonden wordt (of de code leeg is), fallback = `normalize_code(genre_name)` → `"NFGNONFICTIEGESCHIEDENIS"`.
- Zelfde fout in `import_books` (api_routes.py ~2378-2391):
  - `prefixes = {normalize_code(genre) ...}` (counter-seeding)
  - `prefix = genre_codes.get(genre) or normalize_code(genre)`
  - ⚠️ Bovendien: de counter-key (`normalize_code(genre)`) wijkt AF van de bump-key (`genre_codes.get(genre)`) → bij genre met eigen code start de teller op 0 → code-collisies (waarschijnlijke bron van de dubbele FFA18).

**Fix (nog niet uitgevoerd):**
- Nieuw helper in sql_utils.py:
  ```python
  def genre_code_part(genre_name):
      """'NFG (Non Fictie Geschiedenis)' -> 'NFG', anders None."""
      m = re.match(r"^([A-Za-z0-9]+)\s*\(", (genre_name or "").strip())
      return m.group(1) if m else None
  ```
- `genre_code_prefix`: fallback wordt `normalize_code(genre_code_part(genre_name) or genre_name)`.
- `import_books`: bepaal prefix één keer per item met `genre_codes.get(genre) or genre_code_prefix(library, genre)` (cachen per uniek genre om DB-queries te beperken), en seed `next_code_counters` met DIE zelfde prefix-keys (dus géén aparte `normalize_code(genre)`-set). Dit lost ook de collisie-bron op.
- Unchanged-fallbacks op andere plekken (initials/custom_prefix) blijven.

## (#61) Genre toevoegen "werkt niet" / "dit genre bestaat al"
**Gemeld:** 2026-09-24. "Ik probeerde FDR toe te voegen, agz dit niet toonde bij boeken, maar toen ik het wou toevoegen zegt hij dit genre bestaat al."

**Bevindingen live DB:** geen genre `FDR` (id), geen enkel boek met genre `FDR` (Groenhout Kasteel noch TESTBIB). Unieke constraint op genres-tabel = alleen `UNIQUE (name)` (hoofdlettergevoelig). Met huidige data niet reproduceerbaar; vermoedelijk een rij die later verwijderd/overzien is OF een case-variant.

**Fix (gekozen: harden, nog niet uitgevoerd):**
- `create_genre`: vóór INSERT check op `LOWER(TRIM(name)) = LOWER(TRIM(%s))`; als match: `409 "Dit genre bestaat al ({bestaande naam})"`. Zo wordt een case-variant (bv. `fdr`) onmogelijk én ziet de gebruiker wél welke naam al bestaat.
- `rename_genre`: zelfde check op `new_name` (met `name <> old_name`), anders wordt hernoemen een stille bijna-duplicaat.
- UniqueViolation-afhandeling blijft als backstop.
- Keuze al gemaakt door gebruiker ("Ja, harden").

## (#58) Duplicaten groeperen bij zoeken
**Gemeld:** 2026-09-24. "Niet perse zelfde codes, maar dat bij het zoeken je ze allebei vind, en dat je er maar een reserveert enzo."

**Gekozen aanpak door gebruiker: FULL grouping** (inclusief detailpagina met kopieën-overzicht + reserveer-kopie-logica). Nog NIET uitgevoerd.

**Ontwerp:**
1. `books.js` (`renderTable` + `renderSearchDropdown`): groepeer `allBooks` op `LOWER(TRIM(name))`. Per groep 1 rij: titel, aantal kopieën ("n kopieën"), samenvatting van statussen, primaire kopie = eerste `available` anders eerste. Klik → detail pagina van de primaire kopie. Bewerken/verwijderen werkt op de primaire kopie (rest via detailpagina).
2. `book_detail` (non_api_routes.py): extra query alle boeken met `LOWER(name) = LOWER(%s)` (kopieën), plus set van book_uuids waar huidige gebruiker een actieve reservering op heeft. Per kopie een `reserved_by_me`-vlag.
3. `templates/books/detail.html`: kopieën-sectie (alleen tonen als >1 kopie): kolommen Code / Status / Actie; actie = reserve-cancel-btn of reserve-btn per kopie (reuse bestaande `book-detail.js` bindings op `.reserve-btn`/`.reserve-cancel-btn`).

## Live-DB data-bevindingen (ALLES, geen actie zonder go)
- Live libs: `Groenhout Kasteel`, `TESTBIB`. Codesysteem `Groenhout Kasteel` = `genre`.
- Genrenaam-formaat in DB: `"FRO (Fictie Roman)"` met kolom `code` = `"FRO"` etc. (14 genres, allemaal met code).
- **Dubbele code `FFA18`** op twee VERSCHILLENDE boeken: `Mort` (uuid c5ee12c3-df86-48b8-a1fc-9843ff3f64de) en `The Wee Free Men` (uuid e12d3283-78cd-4585-9370-09a7a34a4782), beide `available`. Waarschijnlijke oorzaak: import-collisie door counter-key-mismatch (#59-gedeelte). → TODO: één boek een vrije FFA-code geven (bv. volgende vrij nummer) zodra go gegeven is.
- **Dubbele titel:** `harry potter en de relieken van de dood` x2 (groepering uit #58 moet dit UI-matig oplossen; verwijderen is NIET gewenst zonder go).
- Geen boeken zonder genresuffix, geen NULL-genres, geen losse `code` in books die er raar uitziet.
- `backups/backup-2026-09-12.sql` → genres-tabel: `UNIQUE (name)` (hoofdlettergevoelig), RLS `library_isolation` actief.

## Volgorde bij uitvoering
1. sql_utils.py: `next_code` + `genre_code_part` + `genre_code_prefix`.
2. api_routes.py: `create_genre`, `rename_genre`, `import_books`.
3. #58: `non_api_routes.py` + `books.js` + `detail.html` (evt. `book-detail.js`/CSS voor badge `badge-available` bestaat al).
4. Verificatie: `ast.parse` op gewijzigde .py; `jinja2.Environment().parse` op templates; `py-mini-racer` compile op JS (geen Node); `python test/smoke_test.py` (lokaal via `app.test_client()`), eventueel met `--remote`.
5. Commit op `dev` + push (ALTIJD eerst toestemming vragen).
6. Port naar `main` en `v1.1` (voor `python/api_routes.py` NIET hele file-checkouten doen; alleen gerichte aanpassingen, want dev heeft o.a. isbn/cover-edit + `prepare_threshold` waarmee main/v1.1 NIET mogen meeliften). `python/sql_utils.py` mag wél gericht geporteerd worden (2-regel-diff prepare_threshold/rowcount is dev-specifiek → alleen de functies meenemen).
7. Optioneel daarna: data-fix FFA18 via SQL (alleen na expliciete go).