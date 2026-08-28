# AperioLibrum

AperioLibrum is een multi-tenant bibliotheekbeheersysteem. Meerdere bibliotheken gebruiken dezelfde Flask-applicatie en PostgreSQL-database, terwijl de gegevens per bibliotheek gescheiden worden opgeslagen.

## ✨ Wat is AperioLibrum?

Met AperioLibrum kunnen bibliotheken onder andere:

- 📚 boeken beheren en zoeken;
- 👥 leden en hun rollen beheren;
- 🔄 boeken uitlenen, terugbrengen en reserveren;
- 🏷️ genres en boekcodes gebruiken;
- 🔐 gebruikers laten inloggen met verschillende loginmethodes;
- 📧 verificatie-, herstel- en leenmails versturen;
- 🔔 automatische leenherinneringen versturen;
- 📊 gegevens exporteren;
- 🛡️ API-verzoeken beschermen met CSRF- en rate limiting;
- 🚨 fouten naar Discord melden.

## 🏗️ Technologie

| Onderdeel | Technologie |
|---|---|
| Backend | Python + Flask 3 |
| Database | PostgreSQL via Supabase |
| Database-driver | psycopg 3 |
| Frontend | Jinja2 + HTML/CSS + vanilla JavaScript |
| E-mail | Resend |
| Foutmeldingen | Discord webhook |
| Hosting | Render + gunicorn |

Er is geen Node/npm-buildproces: de frontend gebruikt gewone JavaScript.

## 📁 Projectstructuur

```text
app.py                     Flask-entrypoint
python/
  api_routes.py            JSON API-routes en rate limiting
  non_api_routes.py        Pagina- en export-routes
  utils.py                 Sessies, rollen en algemene helpers
  sql_utils.py             PostgreSQL-verbindingspool en queryhelpers
  sql_commands.py          Gedeelde database-operaties
  loan_notifications.py    Automatische leenherinneringen
  mail.py                  Resend-integratie
  discord.py               Discord-foutmeldingen
static/
  style.css                Globale styling
  js/                      Frontend-JavaScript
templates/                 Jinja2-paginatemplates
requirements.txt            Python-dependencies
AGENTS.md                   Ontwikkelaarsrichtlijnen
```

## 🗄️ Database

AperioLibrum is multi-tenant. De algemene bibliotheekinformatie staat in gedeelde tabellen, terwijl bibliotheekgegevens per bibliotheek in aparte PostgreSQL-tabellen/schemas worden opgeslagen.

Belangrijke gegevens zijn onder andere:

- `all_dbs` — register en instellingen van bibliotheken;
- `db_users.<library>` — leden, rollen en authenticatiegegevens;
- `books.<library>` — boeken;
- `loans.<library>` — uitleningen;
- `genres.<library>` — genres;
- `reservations.<library>` — reserveringen;
- `public.demo_books` — gegevens voor de publieke demo/zoekfunctie.

Bibliotheeknamen worden bij het opbouwen van SQL als identifiers behandeld. Bouw daarom nooit zelf SQL-tabelnamen met string-interpolatie.

## 🔐 Authenticatie

AperioLibrum ondersteunt meerdere loginflows, waaronder:

1. wachtwoordlogin;
2. login met een e-mailcode;
3. login via een geheime link.

Deze flows gebruiken gedeelde credential-checking. Wijzigingen aan authenticatie moeten daarom op alle loginflows afgestemd worden.

Rollen zijn gerangschikt van hoog naar laag:

```text
super_owner → owner → co-owner → admin → user
```

## ⚙️ Lokaal draaien

Gebruik Python en installeer de dependencies:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Stel vervolgens de vereiste environment variables in, waaronder:

```text
DATABASE_URL
SECRET_KEY
RESEND_API_KEY
DISCORD_WEBHOOK_URL
BASE_URL
```

Start voor lokale ontwikkeling:

```bash
python app.py
```

Voor productie wordt gunicorn gebruikt:

```bash
gunicorn app:app --workers 2 --threads 8
```

**Let op:** commit nooit `.env` of andere secrets naar Git.

## 🚀 Deployment

De applicatie wordt op Render gedeployed. De actieve ontwikkelomgeving gebruikt de `development`-branch. De database draait bij Supabase.

De `main`-branch is niet de ontwikkelbranch; wijzigingen horen eerst op een feature/fix-branch vanaf `development` te gebeuren en via een pull request terug naar `development` te gaan.

## 🧑‍💻 Ontwikkelen

Lees eerst [`AGENTS.md`](AGENTS.md) voordat je wijzigingen maakt. Daar staan belangrijke regels over databaseveiligheid, authenticatie, API-decorators, frontend-testing en deployment.

Voor frontend-JavaScript kan de syntax worden gecontroleerd zonder Node/npm. Templates kunnen met Jinja2 worden geparsed en Flask-routes kunnen met Flask's test client worden gesmoke-test.

## 📚 Uitgebreide documentatie

De applicatie bevat daarnaast een uitgebreide levende documentatiepagina op `/docs/`. Deze beschrijft de architectuur, database, API, frontend en deployment in meer detail.

## 📄 Licentie

Er is momenteel geen afzonderlijk open-source licentiebestand in deze repository opgenomen.
