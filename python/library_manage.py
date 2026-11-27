"""Aanmaken van een nieuwe bibliotheek: alle tabellen, sequences, RLS en grants.

Een "bibliotheek" is één tabel per vast schema (`books`, `db_users`, `genres`,
`loans`, `reservations`, `achievements`, `xp_log`, `xp_boosts`, `book_requests`,
`book_request_votes`, `friendships`, `friend_requests`,
`book_recommendations`), met de bibliotheeknaam als tabelnaam. Nieuwe
bibliotheken worden NIET via de Supabase-UI aangemaakt maar hier, in één
transactie.

Draait met de owner-rol (DDL mag niet als `app_role`; `python.db` doet
`RESET ROLE`).
"""
import logging
import hashlib

from psycopg import sql

from python.db import db_execute_many, db_query

logger = logging.getLogger(__name__)

SCHEMAS = [
    "books",
    "db_users",
    "genres",
    "loans",
    "reservations",
    "achievements",
    "xp_log",
    "xp_boosts",
    "book_requests",
    "book_request_votes",
    "friendships",
    "friend_requests",
    "book_recommendations",
]

MAX_IDENT_LENGTH = 63  # PostgreSQL kapt identifiers na 63 bytes af
# Kleinere bibliotheeknaam, zodat afgeleide namen zoals `<naam>_id_seq` (de
# door Postgres gegenereerde sequencenaam) binnen 63 bytes blijven.
MAX_NAME_LENGTH = 55


def _safe_ident(*parts):
    """Bouwt een identifier van max. 63 bytes.

    Te lange namen worden deterministisch ingekort met een hash-suffix, zodat
    twee verschillende bibliotheken nooit op dezelfde afgekapte naam botsen en
    de naam nooit stilzwijgend door PostgreSQL wordt afgekapt.
    """
    raw = "_".join(str(p) for p in parts if p)
    encoded = raw.encode("utf-8")
    if len(encoded) <= MAX_IDENT_LENGTH:
        return raw
    digest = hashlib.sha1(encoded).hexdigest()[:10]
    keep = encoded[: MAX_IDENT_LENGTH - len(digest) - 1]
    return keep.decode("utf-8", "ignore") + "_" + digest


def validate_name(name):
    """Geeft (naam, foutmelding) terug."""
    name = (name or "").strip()
    if not name:
        return None, "Naam is verplicht."
    if len(name.encode("utf-8")) > MAX_NAME_LENGTH:
        return None, f"Naam is te lang (max. {MAX_NAME_LENGTH} tekens)."
    if name.lower() == "public" or name.startswith("pg_"):
        return None, "Deze naam is gereserveerd."
    return name, None


def library_exists(name):
    rows = db_query("SELECT 1 FROM public.all_dbs WHERE name_db = %s", (name,))
    return bool(rows)


def _t(schema, name):
    return sql.Identifier(schema, name)


def _idx(*parts):
    """Indexnaam; indexen zijn nooit schema-gekwalificeerd in CREATE INDEX."""
    return sql.Identifier(_safe_ident(*parts))


def _create_library_statements(name):
    """Bouwt alle DDL-statements voor een nieuwe bibliotheek (zonder uitvoeren)."""
    s = []
    tables = {}  # schema -> Identifier (voor de RLS/grants-loop)

    # Schema's bestaan mogelijk nog niet op een verse database.
    for schema in SCHEMAS:
        s.append(sql.SQL("CREATE SCHEMA IF NOT EXISTS {sch}").format(sch=sql.Identifier(schema)))

    def table(schema, columns, extra=sql.SQL("")):
        ident = _t(schema, name)
        tables[schema] = ident
        s.append(sql.SQL("CREATE TABLE {t} ({cols}{extra})").format(
            t=ident,
            cols=sql.SQL(columns),
            extra=extra,
        ))
        return ident

    def index(schema, index_name, target, cols):
        s.append(sql.SQL("CREATE INDEX {i} ON {t} ({cols})").format(
            i=_idx(index_name), t=target, cols=sql.SQL(cols)))

    # ---- books ----
    table("books", """
        uuid uuid NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
        name text NOT NULL,
        genre text,
        state text DEFAULT 'available',
        code text,
        created_at timestamptz DEFAULT now(),
        class_name text,
        subject text,
        cover_url text,
        isbn text
    """)
    index("books", _safe_ident("idx_books_genre", name), tables["books"], "genre")
    index("books", _safe_ident("idx_books_name", name), tables["books"], "name")

    # ---- db_users ----
    table("db_users", """
        uuid uuid NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
        first_name text NOT NULL,
        middle_name text,
        last_name text NOT NULL,
        code text,
        role text DEFAULT 'user',
        use_password boolean DEFAULT false,
        hashed_password text,
        first_login_done boolean DEFAULT false,
        first_login_code text,
        first_login_code_ip text,
        first_login_code_expires timestamptz,
        missed_reservations integer DEFAULT 0,
        created_at timestamptz DEFAULT now(),
        email text,
        is_beta_tester boolean DEFAULT false,
        login_code text,
        login_code_ip text,
        login_code_expires_at timestamptz,
        failed_login_attempts integer DEFAULT 0,
        locked_until timestamptz,
        can_report boolean DEFAULT true,
        avatar_url text,
        email_notifications boolean NOT NULL DEFAULT true,
        bio text,
        favorite_book text,
        theme text DEFAULT 'light',
        language text DEFAULT 'nl',
        timezone text,
        dashboard_period text DEFAULT '365d',
        notify_reminders boolean DEFAULT true,
        notify_overdue boolean DEFAULT true,
        profile_visibility text DEFAULT 'public'
    """)
    index("db_users", _safe_ident("idx_users_code", name), tables["db_users"], "code text_pattern_ops")
    index("db_users", _safe_ident("idx_users_email", name), tables["db_users"], "lower(trim(email))")
    s.append(sql.SQL(
        "CREATE UNIQUE INDEX {i} ON {t} (lower(trim(email))) "
        "WHERE email IS NOT NULL AND trim(email) <> ''"
    ).format(i=_idx("idx_users_email_uniq", name), t=tables["db_users"]))

    # ---- genres ----
    table("genres", """
        id serial PRIMARY KEY,
        name text NOT NULL UNIQUE,
        code text,
        number_of_books integer DEFAULT 0
    """)

    # ---- loans ----
    table("loans", """
        id serial PRIMARY KEY,
        book_uuid uuid NOT NULL,
        user_uuid uuid NOT NULL,
        loaned_at timestamptz DEFAULT now(),
        due_date date,
        returned_at timestamptz,
        created_at timestamptz DEFAULT now(),
        overdue_notified_at timestamp,
        class_name text,
        subject text
    """)
    index("loans", _safe_ident("idx_loans_book", name), tables["loans"], "book_uuid")
    index("loans", _safe_ident("idx_loans_user_returned", name), tables["loans"], "user_uuid, returned_at")
    # partiële index: alleen open leningen (voor de notificatie-scheduler)
    s.append(sql.SQL(
        "CREATE INDEX {i} ON {t} (due_date) WHERE returned_at IS NULL"
    ).format(i=_idx("idx_loans_open_due", name), t=tables["loans"]))

    # ---- reservations ----
    table("reservations", """
        id serial PRIMARY KEY,
        book_uuid uuid NOT NULL,
        user_uuid uuid NOT NULL,
        status text DEFAULT 'active',
        reserved_at timestamptz DEFAULT now(),
        expires_at timestamptz,
        class_name text,
        subject text
    """)
    s.append(sql.SQL("CREATE INDEX {i} ON {t} (expires_at) WHERE status = 'active'").format(
        i=_idx("idx_res_active_expires", name), t=tables["reservations"]))
    index("reservations", _safe_ident("idx_res_book_status", name), tables["reservations"], "book_uuid, status")
    index("reservations", _safe_ident("idx_res_user_status", name), tables["reservations"], "user_uuid, status")

    # ---- achievements ----
    table("achievements", """
        user_uuid uuid NOT NULL,
        achievement_key text NOT NULL,
        earned_at timestamptz DEFAULT now(),
        xp integer NOT NULL DEFAULT 0,
        PRIMARY KEY (user_uuid, achievement_key)
    """)

    # ---- xp_log ----
    table("xp_log", """
        id serial PRIMARY KEY,
        user_uuid uuid NOT NULL,
        amount integer NOT NULL,
        reason text,
        created_at timestamptz DEFAULT now()
    """)

    # ---- xp_boosts ----
    table("xp_boosts", """
        id serial PRIMARY KEY,
        user_uuid uuid NOT NULL UNIQUE,
        multiplier integer NOT NULL,
        source text,
        expires_at timestamptz NOT NULL,
        created_at timestamptz DEFAULT now(),
        updated_at timestamptz DEFAULT now()
    """)

    # ---- book_requests ----
    table("book_requests", """
        uuid uuid NOT NULL DEFAULT gen_random_uuid() PRIMARY KEY,
        title text NOT NULL,
        author text NOT NULL DEFAULT '',
        status text NOT NULL DEFAULT 'open',
        requested_by uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    """, extra=sql.SQL(", CONSTRAINT {c} CHECK (status IN ('open', 'gekocht', 'geweigerd'))").format(
        c=sql.Identifier(_safe_ident(name, "status_check"))))
    index("book_requests", _safe_ident(name, "status_idx"), tables["book_requests"], "status")
    index("book_requests", _safe_ident(name, "created_idx"), tables["book_requests"], "created_at DESC")

    # ---- book_request_votes ----
    table("book_request_votes", """
        id serial PRIMARY KEY,
        request_uuid uuid NOT NULL,
        user_uuid uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    """)
    s.append(sql.SQL("CREATE UNIQUE INDEX {i} ON {t} (request_uuid, user_uuid)").format(
        i=_idx(name, "one_vote_idx"), t=tables["book_request_votes"]))
    index("book_request_votes", _safe_ident(name, "request_idx"), tables["book_request_votes"], "request_uuid")

    # ---- friendships (add-on 'vrienden') ----
    # Eén rij per vriendschap; user_a < user_b legt de volgorde vast zodat
    # (A,B) en (B,A) niet als twee rijen kunnen bestaan. Zie api_friends.py.
    table("friendships", """
        id serial PRIMARY KEY,
        user_a uuid NOT NULL,
        user_b uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now()
    """, extra=sql.SQL(
        ", CONSTRAINT {no_self} CHECK (user_a <> user_b)"
        ", CONSTRAINT {ordered} CHECK (user_a < user_b)"
        ", CONSTRAINT {pair_uniq} UNIQUE (user_a, user_b)"
    ).format(
        no_self=sql.Identifier(_safe_ident(name, "friendships_no_self")),
        ordered=sql.Identifier(_safe_ident(name, "friendships_ordered")),
        pair_uniq=sql.Identifier(_safe_ident(name, "friendships_pair_uniq")),
    ))
    index("friendships", _safe_ident(name, "friendships_user_a_idx"), tables["friendships"], "user_a")
    index("friendships", _safe_ident(name, "friendships_user_b_idx"), tables["friendships"], "user_b")

    # ---- friend_requests ----
    table("friend_requests", """
        id serial PRIMARY KEY,
        sender_uuid uuid NOT NULL,
        receiver_uuid uuid NOT NULL,
        status text NOT NULL DEFAULT 'pending',
        created_at timestamptz NOT NULL DEFAULT now(),
        decided_at timestamptz
    """, extra=sql.SQL(
        ", CONSTRAINT {no_self} CHECK (sender_uuid <> receiver_uuid)"
        ", CONSTRAINT {status} CHECK (status IN ('pending', 'accepted', 'declined'))"
    ).format(
        no_self=sql.Identifier(_safe_ident(name, "friend_requests_no_self")),
        status=sql.Identifier(_safe_ident(name, "friend_requests_status")),
    ))
    # Uniek zodat er nooit twee open verzoeken van A naar B bestaan.
    s.append(sql.SQL(
        "CREATE UNIQUE INDEX {i} ON {t} (sender_uuid, receiver_uuid) WHERE status = 'pending'"
    ).format(i=_idx(name, "friend_requests_pending_uniq"), t=tables["friend_requests"]))
    index("friend_requests", _safe_ident(name, "friend_requests_receiver_idx"), tables["friend_requests"], "receiver_uuid, status")

    # ---- book_recommendations ----
    table("book_recommendations", """
        id serial PRIMARY KEY,
        sender_uuid uuid NOT NULL,
        receiver_uuid uuid NOT NULL,
        book_uuid uuid NOT NULL,
        note text,
        created_at timestamptz NOT NULL DEFAULT now(),
        read_at timestamptz
    """, extra=sql.SQL(", CONSTRAINT {no_self} CHECK (sender_uuid <> receiver_uuid)").format(
        no_self=sql.Identifier(_safe_ident(name, "book_recommendations_no_self"))))
    index("book_recommendations", _safe_ident(name, "book_recommendations_receiver_idx"), tables["book_recommendations"], "receiver_uuid, created_at DESC")
    index("book_recommendations", _safe_ident(name, "book_recommendations_sender_idx"), tables["book_recommendations"], "sender_uuid, created_at DESC")

    # ---- RLS + grants per tabel ----
    for schema in SCHEMAS:
        ident = tables[schema]
        s.append(sql.SQL("ALTER TABLE {t} ENABLE ROW LEVEL SECURITY").format(t=ident))
        s.append(sql.SQL("ALTER TABLE {t} FORCE ROW LEVEL SECURITY").format(t=ident))
        s.append(sql.SQL(
            "CREATE POLICY library_isolation ON {t} USING "
            "((select current_setting('app.current_library')) = {lib}) "
            "WITH CHECK ((select current_setting('app.current_library')) = {lib})"
        ).format(t=ident, lib=sql.Literal(name)))
        s.append(sql.SQL("GRANT USAGE ON SCHEMA {sch} TO app_role").format(sch=sql.Identifier(schema)))
        s.append(sql.SQL("GRANT USAGE ON SCHEMA {sch} TO backup_readonly").format(sch=sql.Identifier(schema)))
        s.append(sql.SQL("GRANT SELECT, INSERT, DELETE, UPDATE ON TABLE {t} TO app_role").format(t=ident))
        s.append(sql.SQL("GRANT SELECT ON TABLE {t} TO backup_readonly").format(t=ident))
        s.append(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA {sch} GRANT USAGE ON SEQUENCES TO app_role").format(sch=sql.Identifier(schema)))
        s.append(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA {sch} GRANT SELECT, USAGE ON SEQUENCES TO backup_readonly").format(sch=sql.Identifier(schema)))
        s.append(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA {sch} GRANT SELECT, INSERT, DELETE, UPDATE ON TABLES TO app_role").format(sch=sql.Identifier(schema)))
        s.append(sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA {sch} GRANT SELECT ON TABLES TO backup_readonly").format(sch=sql.Identifier(schema)))

    # Sequences van deze bibliotheek (serials) — de grants van hierboven dekken
    # tabellen, maar sequences moeten apart. Elke serial-tabel krijgt een
    # sequence genaamd "<naam>_id_seq" in zijn eigen schema.
    for schema in ("genres", "loans", "reservations", "xp_log", "xp_boosts", "book_request_votes",
                   "friendships", "friend_requests", "book_recommendations"):
        seq = sql.Identifier(schema, _safe_ident(name, "id_seq"))
        s.append(sql.SQL("GRANT USAGE ON SEQUENCE {seq} TO app_role").format(seq=seq))
        s.append(sql.SQL("GRANT SELECT, USAGE ON SEQUENCE {seq} TO backup_readonly").format(seq=seq))

    # ---- all_dbs-rij ----
    s.append(sql.SQL("INSERT INTO public.all_dbs (name_db) VALUES ({name})").format(name=sql.Literal(name)))

    return s


def create_library(name):
    """Maakt een nieuwe bibliotheek aan. Geeft (ok, foutmelding) terug."""
    clean, err = validate_name(name)
    if err:
        return False, err
    if library_exists(clean):
        return False, f"Bibliotheek '{clean}' bestaat al."

    statements = list(_create_library_statements(clean))
    try:
        db_execute_many(statements)
    except Exception:
        logger.exception("Aanmaken bibliotheek '%s' mislukt", clean)
        return False, "Aanmaken mislukt (zie serverlog). Er is niets gewijzigd."

    logger.info("Bibliotheek '%s' aangemaakt", clean)
    return True, None
