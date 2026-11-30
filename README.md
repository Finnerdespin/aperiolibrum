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
- 🚨 fouten naar Discord melden;
- 🏆 prestaties (achievements) belonen wat leden doen.

## 🏆 Prestaties

Leden verdienen automatisch een prestatie zodra ze een mijlpaal halen. Elke prestatie levert **XP** op, je krijgt ook **XP per uitlening** (+5) en een aantal prestaties levert ook een **badge** op die naast het profiel en in de ledenlijst wordt getoond. Op basis van je totale XP wordt je **level** bepaald met de formule `LVL = (xp / 70)^(5/6)`, gecapt op maximaal **level 50**.

**XP-boosts** vermenigvuldigen de XP die je automatisch verdient (uitleningen en nieuwe prestaties). Je krijgt er één door een **nieuwe prestatie** te halen, en bij **inloggen** is er 1/10 kans op een **x2**-boost of 1/30 kans op een **x3**-boost (max telt, samen 10%). Een boost duurt **3 dagen**; nieuwe boosts **stapelen** vermenigvuldigend, gekapt op **maximaal x10**, en resetten de timer. Eigenaar en super-eigenaar kunnen op een ledenpagina handmatig een boost geven. Handmatige XP-aanpassingen worden *niet* geboost; de bonus-XP staat als aparte `xp_log`-regel met reden `boost`.

| Prestatie          | Wat moet je doen?                                | Badge? | XP |
|--------------------|--------------------------------------------------|--------|----|
| Welkom             | Account aangemaakt (bij registratie of inloggen) | -      | 10 |
| Lener              | Eerste boek uitgeleend                           | ✔     | 20 |
| Teruggebracht      | Eerste boek teruggebracht                        | ✔     | 20 |
| Reserveerder       | Eerste boek gereserveerd                         | ✔     | 20 |
| Vlotte start       | 3 boeken uitgeleend                              | -      | 25 |
| Boekenworm         | 5 boeken uitgeleend                              | ✔     | 35 |
| Avid Reader        | 10 boeken uitgeleend                             | –      | 50 |
| Sterrenverzamelaar | 5 badges verdiend                                | ✔     | 40 |
| Boekenverslinder   | 25 boeken uitgeleend                             | ✔     | 75 |

Jouw prestaties, XP en level vind je op de pagina **Prestaties** (`/achievements/`) in het zijmenu. Eigenaar en super-eigenaar kunnen op een ledenpagina handmatig prestaties toekennen of intrekken én XP toevoegen of afnemen.

> XP-waarden, de vaste XP per uitlening (+5) en de boost-kansen staan in `python/achievements.py`. Bij intrekken van een prestatie vervalt ook de bijbehorende XP; handmatige XP-aanpassingen en lening-XP staan in de `xp_log`-tabel.

## 🏗️ Technologie

| Onderdeel | Technologie |
|---|---|
| Backend | Python + Flask 3 |
| Database | PostgreSQL via Supabase |
| Database-driver | psycopg 3 |
| Profielfoto-opslag | Supabase Storage (bucket `profile_pictures`, objectnaam = `user_uuid`) |
| Frontend | Jinja2 + HTML/CSS + vanilla JavaScript |
| E-mail | Brevo |
| Foutmeldingen | Discord webhook |
| Hosting | Render + gunicorn |

Er is geen Node/npm-buildproces: de frontend gebruikt gewone JavaScript.

## 📁 Projectstructuur

```text
app.py                     Flask-entrypoint
python/
  site_routes/              Routes per onderwerp (api_*.py en pages_*.py, max. 500 regels)
    _shared.py              Blueprint-objecten, csrf, limiter
    _constants.py           Gedeelde constanten
  utils.py                 Sessies, rollen en algemene helpers
  sql_utils.py             PostgreSQL-verbindingspool en queryhelpers
  sql_commands.py          Gedeelde database-operaties
  loan_notifications.py    Automatische leenherinneringen
  mail.py                  Brevo-integratie (templates uit templates/emails/)
  discord.py               Discord-foutmeldingen
static/
  css/                      16 CSS-bestanden (max. 500 regels): 00 tokens, 01-11 app, 12-14 landingpagina, 15 zijbalk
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

Profielfoto's worden **niet** in de database opgeslagen: ze staan in Supabase Storage (bucket `profile_pictures`, objectnaam = `user_uuid`) en `db_users.<library>.avatar_url` bevat alleen de publieke Storage-URL. Uploads/verwijderingen gaan altijd serverside via `python/storage.py` met de service role.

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
BREVO_API_KEY
DISCORD_WEBHOOK_URL
BASE_URL
SUPABASE_URL
SUPABASE_SERVICE_ROLE_KEY
```

Voor lokale rooktests zet je `DISABLE_DISCORD_ALERTS=1` (of `app.config["TESTING"] = True`); dan worden geen echte Discord-alerts verstuurd. Op Render staat die variabele niet, dus productiefouten blijven gemeld.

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

De applicatie wordt op Render gedeployed. De actieve ontwikkelomgeving gebruikt de `dev`-branch (voorheen `development`). De database draait bij Supabase.

De `main`-branch is niet de ontwikkelbranch; wijzigingen horen eerst op een feature/fix-branch vanaf `dev` te gebeuren en via een pull request terug naar `dev` te gaan. Render deployt vanaf `main`; rechtstreeks naar `main` committeren mag niet.

Er is geen automatische release-workflow meer die `main` force-pusht; PR's en merges naar `main` worden buiten deze repo beheerd.

## 🧑‍💻 Ontwikkelen

Lees eerst [`AGENTS.md`](AGENTS.md) voordat je wijzigingen maakt. Daar staan belangrijke regels over databaseveiligheid, authenticatie, API-decorators, frontend-testing en deployment.

Voor frontend-JavaScript kan de syntax worden gecontroleerd zonder Node/npm. Templates kunnen met Jinja2 worden geparsed en routes kunnen handmatig met Flask's test client worden nagegaan.

## 📚 Uitgebreide documentatie

De applicatie bevat daarnaast een uitgebreide levende documentatiepagina op `/docs/`. Deze beschrijft de architectuur, database, API, frontend en deployment in meer detail.

## 📄 Licentie

Er is momenteel geen afzonderlijk open-source licentiebestand in deze repository opgenomen.
