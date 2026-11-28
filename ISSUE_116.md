# Issue #116

Onderzoeksnotitie: de tabel `books."<bibliotheek>_reviews"` leek een losse, lege tabel, maar wordt wél gebruikt. `python/site_routes/api_reviews.py` bouwt de naam met `sql.Identifier("books", library + "_reviews")` en beheert daar de boekrecensies (lijsten, toevoegen/bijwerken en verwijderen). Niet droppen.
