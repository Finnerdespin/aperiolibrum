# Issue #89

Afgerond: collectiestatus voor beschadigde, verloren en afgeschreven boeken via `POST /api/books/<book_uuid>/collection-status`, met historiek in `books."<bibliotheek>_status_history"`. De route controleert de beheerdersrol en `subscription_allows("voorraadcontrole", library)`; de status-tijdlijn op de boekdetailpagina (`status_tijdlijn`, gratis) en de collectiestatus in de boekenexport zijn beschikbaar.
