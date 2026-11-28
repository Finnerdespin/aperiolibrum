# Bijdragen aan AperioLibrum

Bedankt dat je wilt bijdragen! AperioLibrum is de bibliotheekapp die draait op <https://aperiolibrum.com>. Hieronder lees je hoe je het beste kunt bijdragen.

## Issues

- Maak gebruik van de [issue templates](https://github.com/Finnerdespin/aperiolibrum/issues/new/choose) (bug melden of feature-aanvraag).
- Controleer eerst of jouw issue niet al bestaat.
- Beveiligingsproblemen meld je **niet** in een publiek issue — kijk in [SECURITY.md](SECURITY.md).

## Development

- Werk altijd op de `dev`-branch (voorheen `development`). `main` is de productiebranch waar Render vanaf deployt; werk nooit direct op `main`.
- Er is geen automatische release-workflow meer die `main` force-pusht; PR's en merges naar `main` worden buiten deze repo beheerd.
- Maak een feature-branch vanaf `dev` (`git checkout -b feature/...`), of werk direct op `dev` als het een kleine wijziging is.
- Voeg voor een issue het label `Opencode` toe (voor beheerders) zodat werk aan issues herkenbaar is.

## Code-stijl

- Python: Flask-app met per-bibliotheek schemas. SQL-identifiers bouw je met `find_table(<schema>, library)` — nooit string-interpolatie van tabelnamen.
- Nederlandse UI-teksten, foutmeldingen en berichten.
- Geen onnodige afhankelijkheden toevoegen.

## Verifiëren (lokaal, zonder testframework)

- Python-syntax: `python -m compileall -q app.py python` (ook `python/site_routes/`)
- Templates: parse met Jinja2 (`python -m compileall` dekt dit niet).
- Routes: handmatig nalopen via de Flask test client of op de dev-omgeving.

## Pull requests

- Beschrijf kort wat en waarom je wijzigt.
- Verwijs naar het issue met `Closes #<nummer>` in de omschrijving.
- Zorg dat de wijziging lokaal klopt en vermeld hoe je dat hebt getest.
- Commit-berichten in het Engels/ASCII, met een duidelijke `feat:`/`fix:`-prefix.

## Nooit

- `.env`, sleutels of tokens committen.
- Direct naar `main` pushen (`dev` is de werkbranch).
- Geheimen in logs of error-meldingen tonen.