--
-- PostgreSQL database dump
--

\restrict cgCSAeNqaIrGtnwlfVJPLS0UMekEAPnPcLEXgUB8rg8aJcTjUd9eF29RLsxmz3l

-- Dumped from database version 17.6
-- Dumped by pg_dump version 17.11 (Ubuntu 17.11-1.pgdg24.04+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: achievements; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA achievements;


ALTER SCHEMA achievements OWNER TO postgres;

--
-- Name: books; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA books;


ALTER SCHEMA books OWNER TO postgres;

--
-- Name: db_users; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA db_users;


ALTER SCHEMA db_users OWNER TO postgres;

--
-- Name: extensions; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA extensions;


ALTER SCHEMA extensions OWNER TO postgres;

--
-- Name: genres; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA genres;


ALTER SCHEMA genres OWNER TO postgres;

--
-- Name: graphql; Type: SCHEMA; Schema: -; Owner: supabase_admin
--

CREATE SCHEMA graphql;


ALTER SCHEMA graphql OWNER TO supabase_admin;

--
-- Name: graphql_public; Type: SCHEMA; Schema: -; Owner: supabase_admin
--

CREATE SCHEMA graphql_public;


ALTER SCHEMA graphql_public OWNER TO supabase_admin;

--
-- Name: loans; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA loans;


ALTER SCHEMA loans OWNER TO postgres;

--
-- Name: pgbouncer; Type: SCHEMA; Schema: -; Owner: pgbouncer
--

CREATE SCHEMA pgbouncer;


ALTER SCHEMA pgbouncer OWNER TO pgbouncer;

--
-- Name: reservations; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA reservations;


ALTER SCHEMA reservations OWNER TO postgres;

--
-- Name: pg_stat_statements; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pg_stat_statements WITH SCHEMA extensions;


--
-- Name: EXTENSION pg_stat_statements; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION pg_stat_statements IS 'track planning and execution statistics of all SQL statements executed';


--
-- Name: pg_trgm; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;


--
-- Name: EXTENSION pg_trgm; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION pg_trgm IS 'text similarity measurement and index searching based on trigrams';


--
-- Name: pgcrypto; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;


--
-- Name: EXTENSION pgcrypto; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION pgcrypto IS 'cryptographic functions';


--
-- Name: supabase_vault; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS supabase_vault WITH SCHEMA vault;


--
-- Name: EXTENSION supabase_vault; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION supabase_vault IS 'Supabase Vault Extension';


--
-- Name: uuid-ossp; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS "uuid-ossp" WITH SCHEMA extensions;


--
-- Name: EXTENSION "uuid-ossp"; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION "uuid-ossp" IS 'generate universally unique identifiers (UUIDs)';


--
-- Name: grant_pg_cron_access(); Type: FUNCTION; Schema: extensions; Owner: supabase_admin
--

CREATE FUNCTION extensions.grant_pg_cron_access() RETURNS event_trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
BEGIN
  IF EXISTS (
    SELECT
    FROM pg_event_trigger_ddl_commands() AS ev
    JOIN pg_extension AS ext
    ON ev.objid = ext.oid
    WHERE ext.extname = 'pg_cron'
  )
  THEN
    grant usage on schema cron to postgres with grant option;

    alter default privileges in schema cron grant all on tables to postgres with grant option;
    alter default privileges in schema cron grant all on functions to postgres with grant option;
    alter default privileges in schema cron grant all on sequences to postgres with grant option;

    alter default privileges for user supabase_admin in schema cron grant all
        on sequences to postgres with grant option;
    alter default privileges for user supabase_admin in schema cron grant all
        on tables to postgres with grant option;
    alter default privileges for user supabase_admin in schema cron grant all
        on functions to postgres with grant option;

    grant all privileges on all tables in schema cron to postgres with grant option;
    revoke all on table cron.job from postgres;
    grant select on table cron.job to postgres with grant option;
    revoke trigger on cron.job_run_details from postgres;
  END IF;
END;
$$;


ALTER FUNCTION extensions.grant_pg_cron_access() OWNER TO supabase_admin;

--
-- Name: FUNCTION grant_pg_cron_access(); Type: COMMENT; Schema: extensions; Owner: supabase_admin
--

COMMENT ON FUNCTION extensions.grant_pg_cron_access() IS 'Grants access to pg_cron';


--
-- Name: grant_pg_graphql_access(); Type: FUNCTION; Schema: extensions; Owner: supabase_admin
--

CREATE FUNCTION extensions.grant_pg_graphql_access() RETURNS event_trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $_$
begin
    if not exists (
        select 1
        from pg_catalog.pg_event_trigger_ddl_commands() ev
        join pg_catalog.pg_extension e on ev.objid = e.oid
        where e.extname = 'pg_graphql'
    ) then
        return;
    end if;

    drop function if exists graphql_public.graphql;
    create or replace function graphql_public.graphql(
        "operationName" text default null,
        query text default null,
        variables jsonb default null,
        extensions jsonb default null
    )
        returns jsonb
        language sql
    as $$
        select graphql.resolve(
            query := query,
            variables := coalesce(variables, '{}'),
            "operationName" := "operationName",
            extensions := extensions
        );
    $$;

    -- Attach the wrapper to the extension so DROP EXTENSION cascades to it,
    -- which in turn triggers set_graphql_placeholder to reinstall the "not enabled" stub.
    alter extension pg_graphql add function graphql_public.graphql(text, text, jsonb, jsonb);

    grant usage on schema graphql to postgres, anon, authenticated, service_role;
    grant execute on function graphql.resolve to postgres, anon, authenticated, service_role;
    grant usage on schema graphql to postgres with grant option;
    grant usage on schema graphql_public to postgres with grant option;
end;
$_$;


ALTER FUNCTION extensions.grant_pg_graphql_access() OWNER TO supabase_admin;

--
-- Name: FUNCTION grant_pg_graphql_access(); Type: COMMENT; Schema: extensions; Owner: supabase_admin
--

COMMENT ON FUNCTION extensions.grant_pg_graphql_access() IS 'Grants access to pg_graphql';


--
-- Name: grant_pg_net_access(); Type: FUNCTION; Schema: extensions; Owner: supabase_admin
--

CREATE FUNCTION extensions.grant_pg_net_access() RETURNS event_trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_event_trigger_ddl_commands() AS ev
    JOIN pg_extension AS ext
    ON ev.objid = ext.oid
    WHERE ext.extname = 'pg_net'
  )
  THEN
    IF NOT EXISTS (
      SELECT 1
      FROM pg_roles
      WHERE rolname = 'supabase_functions_admin'
    )
    THEN
      CREATE USER supabase_functions_admin NOINHERIT CREATEROLE LOGIN NOREPLICATION;
    END IF;

    GRANT USAGE ON SCHEMA net TO supabase_functions_admin, postgres, anon, authenticated, service_role;

    IF EXISTS (
      SELECT FROM pg_extension
      WHERE extname = 'pg_net'
      -- all versions in use on existing projects as of 2025-02-20
      -- version 0.12.0 onwards don't need these applied
      AND extversion IN ('0.2', '0.6', '0.7', '0.7.1', '0.8.0', '0.10.0', '0.11.0')
    ) THEN
      ALTER function net.http_get(url text, params jsonb, headers jsonb, timeout_milliseconds integer) SECURITY DEFINER;
      ALTER function net.http_post(url text, body jsonb, params jsonb, headers jsonb, timeout_milliseconds integer) SECURITY DEFINER;

      ALTER function net.http_get(url text, params jsonb, headers jsonb, timeout_milliseconds integer) SET search_path = net;
      ALTER function net.http_post(url text, body jsonb, params jsonb, headers jsonb, timeout_milliseconds integer) SET search_path = net;

      REVOKE ALL ON FUNCTION net.http_get(url text, params jsonb, headers jsonb, timeout_milliseconds integer) FROM PUBLIC;
      REVOKE ALL ON FUNCTION net.http_post(url text, body jsonb, params jsonb, headers jsonb, timeout_milliseconds integer) FROM PUBLIC;

      GRANT EXECUTE ON FUNCTION net.http_get(url text, params jsonb, headers jsonb, timeout_milliseconds integer) TO supabase_functions_admin, postgres, anon, authenticated, service_role;
      GRANT EXECUTE ON FUNCTION net.http_post(url text, body jsonb, params jsonb, headers jsonb, timeout_milliseconds integer) TO supabase_functions_admin, postgres, anon, authenticated, service_role;
    END IF;
  END IF;
END;
$$;


ALTER FUNCTION extensions.grant_pg_net_access() OWNER TO supabase_admin;

--
-- Name: FUNCTION grant_pg_net_access(); Type: COMMENT; Schema: extensions; Owner: supabase_admin
--

COMMENT ON FUNCTION extensions.grant_pg_net_access() IS 'Grants access to pg_net';


--
-- Name: pgrst_ddl_watch(); Type: FUNCTION; Schema: extensions; Owner: supabase_admin
--

CREATE FUNCTION extensions.pgrst_ddl_watch() RETURNS event_trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
DECLARE
  cmd record;
BEGIN
  FOR cmd IN SELECT * FROM pg_event_trigger_ddl_commands()
  LOOP
    IF cmd.command_tag IN (
      'CREATE SCHEMA', 'ALTER SCHEMA'
    , 'CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO', 'ALTER TABLE'
    , 'CREATE FOREIGN TABLE', 'ALTER FOREIGN TABLE'
    , 'CREATE VIEW', 'ALTER VIEW'
    , 'CREATE MATERIALIZED VIEW', 'ALTER MATERIALIZED VIEW'
    , 'CREATE FUNCTION', 'ALTER FUNCTION'
    , 'CREATE TRIGGER'
    , 'CREATE TYPE', 'ALTER TYPE'
    , 'CREATE RULE'
    , 'COMMENT'
    )
    -- don't notify in case of CREATE TEMP table or other objects created on pg_temp
    AND cmd.schema_name is distinct from 'pg_temp'
    THEN
      NOTIFY pgrst, 'reload schema';
    END IF;
  END LOOP;
END; $$;


ALTER FUNCTION extensions.pgrst_ddl_watch() OWNER TO supabase_admin;

--
-- Name: pgrst_drop_watch(); Type: FUNCTION; Schema: extensions; Owner: supabase_admin
--

CREATE FUNCTION extensions.pgrst_drop_watch() RETURNS event_trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
DECLARE
  obj record;
BEGIN
  FOR obj IN SELECT * FROM pg_event_trigger_dropped_objects()
  LOOP
    IF obj.object_type IN (
      'schema'
    , 'table'
    , 'foreign table'
    , 'view'
    , 'materialized view'
    , 'function'
    , 'trigger'
    , 'type'
    , 'rule'
    )
    AND obj.is_temporary IS false -- no pg_temp objects
    THEN
      NOTIFY pgrst, 'reload schema';
    END IF;
  END LOOP;
END; $$;


ALTER FUNCTION extensions.pgrst_drop_watch() OWNER TO supabase_admin;

--
-- Name: set_graphql_placeholder(); Type: FUNCTION; Schema: extensions; Owner: supabase_admin
--

CREATE FUNCTION extensions.set_graphql_placeholder() RETURNS event_trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $_$
    DECLARE
    graphql_is_dropped bool;
    BEGIN
    graphql_is_dropped = (
        SELECT ev.schema_name = 'graphql_public'
        FROM pg_event_trigger_dropped_objects() AS ev
        WHERE ev.schema_name = 'graphql_public'
    );

    IF graphql_is_dropped
    THEN
        create or replace function graphql_public.graphql(
            "operationName" text default null,
            query text default null,
            variables jsonb default null,
            extensions jsonb default null
        )
            returns jsonb
            language plpgsql
            set search_path to ''
        as $$
            DECLARE
                server_version float;
            BEGIN
                server_version = (SELECT (SPLIT_PART((select version()), ' ', 2))::float);

                IF server_version >= 14 THEN
                    RETURN jsonb_build_object(
                        'errors', jsonb_build_array(
                            jsonb_build_object(
                                'message', 'pg_graphql extension is not enabled.'
                            )
                        )
                    );
                ELSE
                    RETURN jsonb_build_object(
                        'errors', jsonb_build_array(
                            jsonb_build_object(
                                'message', 'pg_graphql is only available on projects running Postgres 14 onwards.'
                            )
                        )
                    );
                END IF;
            END;
        $$;
    END IF;

    END;
$_$;


ALTER FUNCTION extensions.set_graphql_placeholder() OWNER TO supabase_admin;

--
-- Name: FUNCTION set_graphql_placeholder(); Type: COMMENT; Schema: extensions; Owner: supabase_admin
--

COMMENT ON FUNCTION extensions.set_graphql_placeholder() IS 'Reintroduces placeholder function for graphql_public.graphql';


--
-- Name: graphql(text, text, jsonb, jsonb); Type: FUNCTION; Schema: graphql_public; Owner: supabase_admin
--

CREATE FUNCTION graphql_public.graphql("operationName" text DEFAULT NULL::text, query text DEFAULT NULL::text, variables jsonb DEFAULT NULL::jsonb, extensions jsonb DEFAULT NULL::jsonb) RETURNS jsonb
    LANGUAGE plpgsql
    AS $$
            DECLARE
                server_version float;
            BEGIN
                server_version = (SELECT (SPLIT_PART((select version()), ' ', 2))::float);

                IF server_version >= 14 THEN
                    RETURN jsonb_build_object(
                        'errors', jsonb_build_array(
                            jsonb_build_object(
                                'message', 'pg_graphql extension is not enabled.'
                            )
                        )
                    );
                ELSE
                    RETURN jsonb_build_object(
                        'errors', jsonb_build_array(
                            jsonb_build_object(
                                'message', 'pg_graphql is only available on projects running Postgres 14 onwards.'
                            )
                        )
                    );
                END IF;
            END;
        $$;


ALTER FUNCTION graphql_public.graphql("operationName" text, query text, variables jsonb, extensions jsonb) OWNER TO supabase_admin;

--
-- Name: get_auth(text); Type: FUNCTION; Schema: pgbouncer; Owner: supabase_admin
--

CREATE FUNCTION pgbouncer.get_auth(p_usename text) RETURNS TABLE(username text, password text)
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $_$
  BEGIN
      RAISE DEBUG 'PgBouncer auth request: %', p_usename;

      RETURN QUERY
      SELECT
          rolname::text,
          CASE WHEN rolvaliduntil < now()
              THEN null
              ELSE rolpassword::text
          END
      FROM pg_authid
      WHERE rolname=$1 and rolcanlogin;
  END;
  $_$;


ALTER FUNCTION pgbouncer.get_auth(p_usename text) OWNER TO supabase_admin;

--
-- Name: rls_auto_enable(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.rls_auto_enable() RETURNS event_trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'pg_catalog'
    AS $$
DECLARE
  cmd record;
BEGIN
  FOR cmd IN
    SELECT *
    FROM pg_event_trigger_ddl_commands()
    WHERE command_tag IN ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
      AND object_type IN ('table','partitioned table')
  LOOP
     IF cmd.schema_name IS NOT NULL AND cmd.schema_name IN ('public') AND cmd.schema_name NOT IN ('pg_catalog','information_schema') AND cmd.schema_name NOT LIKE 'pg_toast%' AND cmd.schema_name NOT LIKE 'pg_temp%' THEN
      BEGIN
        EXECUTE format('alter table if exists %s enable row level security', cmd.object_identity);
        RAISE LOG 'rls_auto_enable: enabled RLS on %', cmd.object_identity;
      EXCEPTION
        WHEN OTHERS THEN
          RAISE LOG 'rls_auto_enable: failed to enable RLS on %', cmd.object_identity;
      END;
     ELSE
        RAISE LOG 'rls_auto_enable: skip % (either system schema or not in enforced list: %.)', cmd.object_identity, cmd.schema_name;
     END IF;
  END LOOP;
END;
$$;


ALTER FUNCTION public.rls_auto_enable() OWNER TO postgres;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: achievements; Owner: postgres
--

CREATE TABLE achievements."Groenhout Kasteel" (
    user_uuid uuid NOT NULL,
    achievement_key text NOT NULL,
    earned_at timestamp with time zone DEFAULT now()
);

ALTER TABLE ONLY achievements."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE achievements."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: books; Owner: postgres
--

CREATE TABLE books."Groenhout Kasteel" (
    uuid uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    genre text,
    state text DEFAULT 'available'::text,
    code text,
    created_at timestamp with time zone DEFAULT now()
);

ALTER TABLE ONLY books."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE books."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: db_users; Owner: postgres
--

CREATE TABLE db_users."Groenhout Kasteel" (
    uuid uuid DEFAULT gen_random_uuid() NOT NULL,
    first_name text NOT NULL,
    middle_name text,
    last_name text NOT NULL,
    code text,
    role text DEFAULT 'user'::text,
    use_password boolean DEFAULT false,
    hashed_password text,
    first_login_done boolean DEFAULT false,
    first_login_code text,
    first_login_code_ip text,
    first_login_code_expires timestamp with time zone,
    missed_reservations integer DEFAULT 0,
    created_at timestamp with time zone DEFAULT now(),
    email text,
    is_beta_tester boolean DEFAULT false,
    login_code text,
    login_code_ip text,
    login_code_expires_at timestamp with time zone,
    failed_login_attempts integer DEFAULT 0,
    locked_until timestamp with time zone,
    can_report boolean DEFAULT true
);

ALTER TABLE ONLY db_users."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE db_users."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: COLUMN "Groenhout Kasteel".hashed_password; Type: COMMENT; Schema: db_users; Owner: postgres
--

COMMENT ON COLUMN db_users."Groenhout Kasteel".hashed_password IS '[SENSITIVE]';


--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: genres; Owner: postgres
--

CREATE TABLE genres."Groenhout Kasteel" (
    id integer NOT NULL,
    name text NOT NULL,
    code text,
    number_of_books integer DEFAULT 0
);

ALTER TABLE ONLY genres."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE genres."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE; Schema: genres; Owner: postgres
--

CREATE SEQUENCE genres."Groenhout Kasteel_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE genres."Groenhout Kasteel_id_seq" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE OWNED BY; Schema: genres; Owner: postgres
--

ALTER SEQUENCE genres."Groenhout Kasteel_id_seq" OWNED BY genres."Groenhout Kasteel".id;


--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: loans; Owner: postgres
--

CREATE TABLE loans."Groenhout Kasteel" (
    id integer NOT NULL,
    book_uuid uuid NOT NULL,
    user_uuid uuid NOT NULL,
    loaned_at timestamp with time zone DEFAULT now(),
    due_date date,
    returned_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now(),
    overdue_notified_at timestamp without time zone
);

ALTER TABLE ONLY loans."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE loans."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE; Schema: loans; Owner: postgres
--

CREATE SEQUENCE loans."Groenhout Kasteel_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE loans."Groenhout Kasteel_id_seq" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE OWNED BY; Schema: loans; Owner: postgres
--

ALTER SEQUENCE loans."Groenhout Kasteel_id_seq" OWNED BY loans."Groenhout Kasteel".id;


--
-- Name: all_dbs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.all_dbs (
    name_db text NOT NULL,
    discord_webhook text,
    book_code_system text DEFAULT 'genre'::text,
    book_code_custom_prefix text,
    email_suffix text
);


ALTER TABLE public.all_dbs OWNER TO postgres;

--
-- Name: demo_books; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.demo_books (
    uuid uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    genre text,
    state text DEFAULT 'available'::text
);


ALTER TABLE public.demo_books OWNER TO postgres;

--
-- Name: library_sessions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.library_sessions (
    token text NOT NULL,
    name_db text NOT NULL,
    user_name text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.library_sessions OWNER TO postgres;

--
-- Name: password_reset_tokens; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.password_reset_tokens (
    token text NOT NULL,
    user_uuid uuid NOT NULL,
    library text NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.password_reset_tokens OWNER TO postgres;

--
-- Name: verify_links; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.verify_links (
    token text NOT NULL,
    library text NOT NULL,
    user_uuid uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    used_at timestamp with time zone,
    expires_at timestamp with time zone NOT NULL
);


ALTER TABLE public.verify_links OWNER TO postgres;

--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: reservations; Owner: postgres
--

CREATE TABLE reservations."Groenhout Kasteel" (
    id integer NOT NULL,
    book_uuid uuid NOT NULL,
    user_uuid uuid NOT NULL,
    status text DEFAULT 'active'::text,
    reserved_at timestamp with time zone DEFAULT now(),
    expires_at timestamp with time zone
);

ALTER TABLE ONLY reservations."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE reservations."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE; Schema: reservations; Owner: postgres
--

CREATE SEQUENCE reservations."Groenhout Kasteel_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE reservations."Groenhout Kasteel_id_seq" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE OWNED BY; Schema: reservations; Owner: postgres
--

ALTER SEQUENCE reservations."Groenhout Kasteel_id_seq" OWNED BY reservations."Groenhout Kasteel".id;


--
-- Name: Groenhout Kasteel id; Type: DEFAULT; Schema: genres; Owner: postgres
--

ALTER TABLE ONLY genres."Groenhout Kasteel" ALTER COLUMN id SET DEFAULT nextval('genres."Groenhout Kasteel_id_seq"'::regclass);


--
-- Name: Groenhout Kasteel id; Type: DEFAULT; Schema: loans; Owner: postgres
--

ALTER TABLE ONLY loans."Groenhout Kasteel" ALTER COLUMN id SET DEFAULT nextval('loans."Groenhout Kasteel_id_seq"'::regclass);


--
-- Name: Groenhout Kasteel id; Type: DEFAULT; Schema: reservations; Owner: postgres
--

ALTER TABLE ONLY reservations."Groenhout Kasteel" ALTER COLUMN id SET DEFAULT nextval('reservations."Groenhout Kasteel_id_seq"'::regclass);


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: achievements; Owner: postgres
--

COPY achievements."Groenhout Kasteel" (user_uuid, achievement_key, earned_at) FROM stdin;
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: books; Owner: postgres
--

COPY books."Groenhout Kasteel" (uuid, name, genre, state, code, created_at) FROM stdin;
7fd183d7-4552-4e36-beca-0a066571f069	Niets is wat het lijkt	FRO (Fictie Roman)	available	FRO1	\N
849cefe4-fe36-441a-8844-eb3d54c07ae7	De laatste zes	FFA (Fictie Fantasie)	available	FFA1	\N
36c615e9-b857-443e-a34f-5c49d383a262	Dag van bekentenis	FTH (Fictie Thriller)	available	FTH1	\N
61b66a7b-79e6-4381-bda7-a45dd71ca3a0	Black Box	FRO (Fictie Roman)	available	FRO2	\N
aff81f15-e03a-41fd-9c48-b31607907aa9	Noem het nog geen nacht	FRO (Fictie Roman)	available	FRO3	\N
3e6544c8-49a3-4ff4-843e-4c8c6e922353	Dans in de branding	FRO (Fictie Roman)	available	FRO4	\N
625f75b9-fea1-4bf9-bf9b-1beff7da6233	Belladonna	FHR (Historische Roman)	available	FHR1	\N
b3aef193-9e99-4696-923d-6f6c515efc15	De arkvaarders	FHR (Historische Roman)	available	FHR2	\N
40a89a96-7e47-41f4-9767-40b727ec4b38	Hysterische jachtgodinnen	FAV (Fictie Avontuur)	available	FAV2	\N
eb417825-6d6c-43af-b6c7-92f83687a568	Alles is weg	FVR (Fictie Vrienden)	available	FVR1	\N
6256ba83-5383-4de5-be38-a295caba7785	Een eiland in zee	FHR (Historische Roman)	available	FHR3	\N
6b9752e6-6b6e-440e-a0bd-f9c361a4a98b	Vlinders in je buik, brok in je keel	FVR (Fictie Vrienden)	available	FVR2	\N
addb151d-30db-4fc1-97b1-9f110b85bd11	Snakehead	FAV (Fictie Avontuur)	available	FAV3	\N
4f061579-1355-49da-9ef5-64933e30f22c	Stormbreaker	FAV (Fictie Avontuur)	available	FAV4	\N
e6cb8c31-9a2a-4422-a6cf-413e52738b0e	De honden van Aktaioon	FAV (Fictie Avontuur)	available	FAV5	\N
844ad7ef-2870-4390-8612-bf8fcbef0348	Horowitz Horror	FTH (Fictie Thriller)	available	FTH2	\N
f013b5f0-8fea-456d-8cff-d637177f3c92	De bavianenkoning	FAV (Fictie Avontuur)	available	FAV6	\N
ea1b8043-1cb3-45d8-ac62-d54e50fb00f6	De onopgesmukte waarheid	FTH (Fictie Thriller)	available	FTH3	\N
3fdd913c-015c-455b-9329-a4d4dd0b56d3	De melkweg	NFO (Non Fictie Poëzie)	available	NFO1	\N
eda30d01-ce87-4a80-b1b1-1cf90ce22022	De schaduw van de revolutie: Napoleon	NFG (Non Fictie Geschiedenis)	available	NFG1	\N
2c5ca22f-01fc-4a4d-87b1-d545972af549	Ketchup en alligators	FVR (Fictie Vrienden)	available	FVR3	\N
bee3a4e0-8ef8-4d1d-bdde-88b0c8a31983	Mijn ontsnapping	FRO (Fictie Roman)	available	FRO5	\N
c19c198f-3316-4091-905d-6a0ae3c63901	Hersenschimmen	FRO (Fictie Roman)	available	FRO6	\N
1b9bfac2-65b2-440e-9541-e7c9041e9053	Kinderen van de weg	NFC (Non Fictie Cultuur)	available	NFC1	\N
788e9d5c-baa6-40fa-93b5-7418b629e729	Stormbreaker	FTH (Fictie Thriller)	available	FTH4	\N
42f71fbe-93ab-4dde-9896-cf340c39605f	Zoenoffer	FRO (Fictie Roman)	available	FRO7	\N
f08db251-1701-4a81-a8f4-c52bcfb7a223	De vriendschap	FVR (Fictie Vrienden)	available	FVR4	\N
3585fd9c-d443-4fdb-b671-fa772c1eef6f	Hou van mij	FVR (Fictie Vrienden)	available	FVR5	\N
76c41e65-8421-4698-b3ba-b10253d66450	Leif mijn Lief	FVR (Fictie Vrienden)	available	FVR6	\N
6157b667-7c49-4944-87e3-ae0af173414a	Elske	FHR (Historische Roman)	available	FHR4	\N
c3ccf75c-23e5-4d75-a8e2-63c2614cb5f8	Het Bernini Mysterie	FTH (Fictie Thriller)	available	FTH5	\N
abd19b85-0ed0-47a4-8f47-4f816ce65074	Hoe Napoleon zijn verjaardag vierde	FAV (Fictie Avontuur)	available	FAV7	\N
dcd37402-a699-4642-be4c-5582b11a79e4	Koppijn	FVR (Fictie Vrienden)	available	FVR7	\N
2588b5bc-46c5-44b3-b8ef-18628e08ac96	Henna op je huid	FRO (Fictie Roman)	available	FRO8	\N
11f38def-624c-432a-9259-7b18230cf1c7	Het engelenhuis	FRO (Fictie Roman)	available	FRO9	\N
f4ac09d9-5929-40c5-8502-1a9df2c08a07	Showbizzkiss	FVR (Fictie Vrienden)	available	FVR8	\N
09356683-edf3-486c-bc55-8fd3e807c74a	De draken-bruid	FFA (Fictie Fantasie)	available	FFA2	\N
8efb37c5-f36e-42b4-b243-2d5780e00f47	Geheimen van de wolven	FFA (Fictie Fantasie)	available	FFA3	\N
5cf2db62-4dd5-43b4-85a3-2d474b61b76f	Shampoo planet	FRO (Fictie Roman)	available	FRO10	\N
1b9e1e9d-0db8-4ef5-8c7d-a816b752384a	Jodendom Christendom verlichting	NFC (Non Fictie Cultuur)	available	NFC2	\N
a82ab1d0-b8be-40e0-94ff-fd6caa81bf84	De verrijzenis van Tony Tornado	FAV (Fictie Avontuur)	available	FAV8	\N
3965c867-2cbc-464f-9aa2-cbb6faa02ca2	De gelukvinder	FRO (Fictie Roman)	available	FRO11	\N
0f94ef5a-ba3d-4524-a419-37b4f2f3dc4c	Het verhaal met een tong	FAV (Fictie Avontuur)	available	FAV9	\N
4ca47ca3-fde2-417c-b3d4-db5bc1c539ac	Eten bidden beminnen	NFP (Non Fictie Psychologie)	available	NFP1	\N
d0a6ed04-a8dd-4b0b-91e5-63e94cd2e650	Op blote voeten	FRO (Fictie Roman)	available	FRO12	\N
4b7fcab9-706a-44dd-91f8-5964fc82e314	Eén mens is genoeg	FRO (Fictie Roman)	available	FRO13	\N
538e2949-b9e7-4fbe-b148-5593c14c1081	Voorbij de blauwe lucht	FRO (Fictie Roman)	available	FRO14	\N
447eb450-d9e0-43dd-a854-1ef13ca20576	Mijn tweede huid	FRO (Fictie Roman)	available	FRO15	\N
f88b3926-0531-4eca-a45a-523450f0c068	Suikerspin	FRO (Fictie Roman)	available	FRO16	\N
3d841d58-c8fd-45cc-bde2-0fbcf3455ff9	De passie van de puber	NFP (Non Fictie Psychologie)	available	NFP2	\N
e00dcb54-218c-42c9-a09e-c3cd93312162	Hedendaagse architectuur in België	NFC (Non Fictie Cultuur)	available	NFC3	\N
af787ba1-9ca5-4f03-a047-41fae411b2bb	Coriolis de stormplaneet	FSF (Fictie Science Fiction)	available	FSF1	\N
7967247b-c297-42c7-8e67-380fea302f05	Engel in rood	FRO (Fictie Roman)	available	FRO18	\N
16f4e19d-72e2-4629-a136-3473c5da181d	Anna was hier	FVR (Fictie Vrienden)	available	FVR9	\N
72132de5-63b9-468f-864a-77857e15299f	HouteKiet	FRO (Fictie Roman)	available	FRO19	\N
e9d84470-a716-4f66-9eef-fbfad08b845a	Madame Bovary	FRO (Fictie Roman)	available	FRO20	\N
4c51517c-a184-44b2-8cea-515e35eee852	Nee Pedro nee	FVR (Fictie Vrienden)	available	FVR10	\N
59bc8551-b5a0-4162-a159-b56a81b2c657	Een andere Elliot	FVR (Fictie Vrienden)	available	FVR11	\N
33421507-aeb2-4350-a404-e19b81787d54	Roest	FRO (Fictie Roman)	available	FRO21	\N
7057e1ee-131c-4923-a236-ccd62cb64935	De Aanslag	FHR (Historische Roman)	available	FHR5	\N
0a4308e1-284c-4457-a40d-571652123b3c	Het stenen bruidsbed	FRO (Fictie Roman)	available	FRO22	\N
ff4427d8-85fa-4ae0-8af8-9c13724499d2	Het woud der verwachting	FHR (Historische Roman)	available	FHR6	\N
0faefdc7-828b-4107-8a44-b7ed49c57d99	Een Kei in een rivier	FRO (Fictie Roman)	available	FRO23	\N
3ea8d69f-8665-43ea-88c4-f47f863eb284	Moord op een schilderij	FTH (Fictie Thriller)	available	FTH6	\N
40ba51e4-d11b-4280-a885-5872c5e56b4e	De ijzer proef	FFA (Fictie Fantasie)	available	FFA4	\N
f4720cfa-c184-414d-95bd-b5783228a9f2	Een venetiaans geheim	FTH (Fictie Thriller)	available	FTH7	\N
6596dd64-1f71-4726-a3e3-7af19938f110	Wie niet weg is wordt gezien	FHR (Historische Roman)	available	FHR7	\N
79867c2c-a731-4ed2-8d36-4c06a70094cb	Witte Pijn	FRO (Fictie Roman)	available	FRO24	\N
68268009-bf65-4a73-b17e-d84e607cf4dd	Het vervloekte land	FAV (Fictie Avontuur)	available	FAV11	\N
32d49ee5-c20f-4492-8fc0-6403b62a0ba2	SlideSs	FAV (Fictie Avontuur)	available	FAV12	\N
faa1636d-38f1-4366-8b4a-03cb35240e03	Yildiz, een van ons	FVR (Fictie Vrienden)	available	FVR12	\N
086d9071-cb66-4726-9172-4561385241dc	De detectivedoos	FAV (Fictie Avontuur)	available	FAV13	\N
73e59d1e-e38e-4110-91a1-ebd83a0f0846	Harry Potter en de relieken van de dood	FFA (Fictie Fantasie)	available	FFA5	\N
32dd5282-db6e-4a41-ad46-32b216d393e7	Harry Potter en de orde van de feniks	FFA (Fictie Fantasie)	available	FFA6	\N
6f1716c0-5f76-4a5c-85bd-657e5b592577	Blij dat ik vrij	FRO (Fictie Roman)	available	FRO25	\N
cc251e88-1c8b-4a2e-841d-c0504912ee35	Afval en dorre bladeren	FRO (Fictie Roman)	available	FRO17	\N
31e00fc8-4535-42e7-b2bb-0357108fb18e	Alleen op de wereld	FAV (Fictie Avontuur)	available	FAV10	\N
dd5fe611-435c-4d23-b5dc-6acf73dd936c	Altijd prijs	FVR (Fictie Vrienden)	available	FVR13	\N
00708e33-3d80-48bb-8ede-975d807ecb36	Texas	FHR (Historische Roman)	available	FHR8	\N
2852f518-5531-40b6-9933-213546e7b33f	De kloof	FAV (Fictie Avontuur)	available	FAV14	\N
87e3413b-9ab0-477a-b038-08ad51f08d36	Pjotr	FAV (Fictie Avontuur)	available	FAV15	\N
e057f01c-c989-4364-8b26-5db3bdacabbc	De kunstrijder	FAV (Fictie Avontuur)	available	FAV16	\N
a031296a-10a5-4cf6-a84e-2bfc3b53c7ed	Met gekleurde billen zou het leven gelukkiger zijn	NFO (Non Fictie Poëzie)	available	NFO2	\N
cbe58919-7a93-4110-8d7e-22e27a779a0f	Ik ben Alice	FVR (Fictie Vrienden)	available	FVR14	\N
005e1e3c-7f5a-44fd-b7bf-90a15058f05f	Vederland	FRO (Fictie Roman)	available	FRO26	\N
5a8a12a1-8be7-48cd-bf6d-9c7bb454ae50	De penderwicks	FVR (Fictie Vrienden)	available	FVR15	\N
29f31ef0-2522-4ec2-8daf-e44a72894354	Bezonken rood	FRO (Fictie Roman)	available	FRO27	\N
ba2af253-1818-4729-bf7d-79c58565d0b7	Its a wonderful life	FRO (Fictie Roman)	available	FRO28	\N
a222bde9-b31b-4f59-8606-2201403c032c	Garfield	FAV (Fictie Avontuur)	available	FAV17	\N
f93741af-1561-4401-823f-2ea35ace8228	Garfield doet onderzoek	FAV (Fictie Avontuur)	available	FAV18	\N
2b6305a5-c995-4023-94b6-be1994754479	De blinde vlek	FTH (Fictie Thriller)	available	FTH8	\N
59f40fed-6dc1-4b29-8843-ac99a04585aa	Nachtwild	FFA (Fictie Fantasie)	available	FFA7	\N
7b30c380-09df-4b66-ac62-c0ee8cc0ca8f	Het grote misschien	FVR (Fictie Vrienden)	available	FVR16	\N
ae1be504-1295-4405-9261-8d3a8e643c38	De jongen in de gestreepte pyjama	FHR (Historische Roman)	available	FHR9	\N
619cd35b-f7ce-43c3-9934-3e0dd52ff626	De afgrond	FTH (Fictie Thriller)	available	FTH10	\N
15564a64-7c13-4bb4-8b94-5332f466d178	Obsessie	FTH (Fictie Thriller)	available	FTH11	\N
aa0f2298-a07e-42d0-8046-70e39dbdb87a	De wereld van sofie	NFF (Non Fictie Filosofie)	available	NFF1	\N
52ed6057-dcc2-48d5-a717-09ed55dffdc9	Blauw	FRO (Fictie Roman)	available	FRO29	\N
96955e34-76e1-48ac-9e0b-95c5aaa0e5cd	Kattenman	FAV (Fictie Avontuur)	available	FAV19	\N
7d4727e0-913c-44bb-840d-fabac1f1ad54	De Keuze	FRO (Fictie Roman)	available	FRO30	\N
75814486-26e5-48a0-b452-5fc3b7e20be4	Vervloekt geluk	FTH (Fictie Thriller)	available	FTH12	\N
cb337f49-48d6-4b72-8cf0-7cf1fb7d282a	Mosjes en Reizele	FRO (Fictie Roman)	available	FRO31	\N
b72b0c0f-5870-4c80-b168-45adbeb73ce7	Woodwalkers gevaarlijke vriendschap	FFA (Fictie Fantasie)	available	FFA8	\N
fdd3a3ac-b3ff-4733-bf3e-018b75988315	Zeepbellen voor Noa	FRO (Fictie Roman)	available	FRO32	\N
af358ae4-3004-42cd-9809-f03ae18ce260	Pepijn en de doos der deugden	FRO (Fictie Roman)	available	FRO33	\N
df2d3a6b-0e57-4e92-91da-c932a71f434d	Het verhaal van de olifant en de goochelaar	FFA (Fictie Fantasie)	available	FFA9	\N
36b639e5-ad81-4aea-bc50-1af04edf4dba	Eiland	FAV (Fictie Avontuur)	available	FAV20	\N
c702df0a-0897-484e-9854-2a6a9cd2cfec	Dreiging en duisternis	FFA (Fictie Fantasie)	available	FFA10	\N
f7d84b79-0eae-456a-ba7d-c2fa2c047cea	The world book of love	NFP (Non Fictie Psychologie)	available	NFP3	\N
d0b3d7af-f1e0-49d9-8109-07a93335c77f	De waarheid volgens Mason Buttle	FVR (Fictie Vrienden)	available	FVR17	\N
b847a309-79cd-4b70-8ee8-56da0a37b03f	Miss dakloos	FRO (Fictie Roman)	available	FRO34	\N
696e1a2d-717e-4e20-b5ba-da2a40e74f80	Omgevallen boekenkast	NFC (Non Fictie Cultuur)	available	NFC4	\N
cdf797a4-05b9-4401-8c68-71e75fee90ec	technologie en mensbeeld	NFF (Non Fictie Filosofie)	available	NFF2	\N
e371469a-3e7d-4a88-a293-d9e3641c5b02	Fonkel	FAV (Fictie Avontuur)	available	FAV21	\N
840f9574-74fb-4501-be1a-a141d121b699	De veertiende brief	FAV (Fictie Avontuur)	available	FAV22	\N
db43bee7-1b22-4a9a-886b-70bca97bbd07	De ridders van de geflambeerde onderbroek	FAV (Fictie Avontuur)	available	FAV23	\N
3ec36a16-d75d-42d7-b547-b61e42372c9e	Groot scheld-woordenboek	NFT (Non Fictie Talen)	available	NFT1	\N
c3955567-d2dd-495c-b550-c5d7611d90d5	Wolken en een beetje regen	FVR (Fictie Vrienden)	available	FVR18	\N
5e535ceb-0e73-40b1-8fac-c823064a90c1	Indiaan met blanke voet	FHR (Historische Roman)	available	FHR10	\N
43647f17-d099-4f82-ad42-7c497972c678	veldheer banner	FRO (Fictie Roman)	available	FRO35	\N
b38c40e3-b201-42d9-87bd-411391f5a69f	Als Niemand kijkt	FVR (Fictie Vrienden)	available	FVR19	\N
654d437c-6158-44c9-840a-957608aec767	Tom Sawyer	FAV (Fictie Avontuur)	available	FAV24	\N
e12a301b-97df-4c78-886b-a3fe93bceaa5	Verrukkelijke leugens	FRO (Fictie Roman)	available	FRO36	\N
c09c8220-01d0-4e99-a496-6e6e3808b5fb	Het oneindige verhaal	FFA (Fictie Fantasie)	available	FFA11	\N
57873834-7a21-41f3-b6db-ca2ae9f97965	Gone verlaten	FFA (Fictie Fantasie)	available	FFA12	\N
d4f3751d-270a-4860-913a-f9f7cc1c53ae	a reader in the anthropology of religon	NFC (Non Fictie Cultuur)	available	NFC5	\N
c9e3cdaf-5200-4b10-bee8-2626f145e7d8	De cirkel rond	FAV (Fictie Avontuur)	available	FAV25	\N
6e3daf76-d259-4553-acf9-cbd68ee4916a	De ondraaglijke lichtheid van het bestaan	FRO (Fictie Roman)	available	FRO37	\N
6399b7a8-5b1d-4a0a-bd5e-9a8aca7d74dd	Want ik raakte de hemel aan	FSF (Fictie Science Fiction)	available	FSF2	\N
e30f2e42-54fc-464f-90a0-66075ae1fa10	Misschien moet je iest lager mikken	NFP (Non Fictie Psychologie)	available	NFP4	\N
7bf7676b-b807-4c8e-9653-8b1f7a8bcee9	De buskruit oorlog	FFA (Fictie Fantasie)	available	FFA13	\N
f789a1f1-ff09-45e7-9a55-4030a73d2cc2	Dit zijn mijn woorden	FRO (Fictie Roman)	available	FRO38	\N
13ff30f3-8e95-4f41-8446-fab50a28db67	Sint-petersbrug en cde omgeving	NFC (Non Fictie Cultuur)	available	NFC6	\N
e1f111ab-f835-401e-ad53-60c00bd86b16	Een perfecte valentijn	FRO (Fictie Roman)	available	FRO39	\N
b8c5aa75-3203-4fde-aa39-a6694b17f9fe	Medeplichtig	FTH (Fictie Thriller)	available	FTH13	\N
05b3372e-135d-4baa-9a7a-9d561f63bcbc	De verborgen glimlach	FTH (Fictie Thriller)	available	FTH14	\N
39e88268-3bcb-4489-a20e-ff7f0b1077a3	De vrouw met het rode haar	FRO (Fictie Roman)	available	FRO40	\N
51205f6f-5df8-43a4-bc1c-1d41425b5b20	Het huis van de stilte	FRO (Fictie Roman)	available	FRO41	\N
e70b982a-0b93-409b-b5a5-789c0273cbb7	Hallucinaties	NFW (Non Fictie Wetenschappen)	available	NFW1	\N
67543df7-0e04-4c20-a0f3-01de1db249ae	Hof van mirakelen	FHR (Historische Roman)	available	FHR11	\N
0ef1f2e8-6670-4fdd-b018-bda70022c946	Verliefd	FTH (Fictie Thriller)	available	FTH15	\N
87d089ea-47e2-4d75-89f9-946dcc1a33ae	Het BEEST van de canigou	FAV (Fictie Avontuur)	available	FAV26	\N
92309855-a05a-4647-8113-137e445b7c29	Offer in de Andes	FAV (Fictie Avontuur)	available	FAV27	\N
05418649-abc2-4ebb-a3f2-cc68aa4c42a6	SterreKind	FAV (Fictie Avontuur)	available	FAV28	\N
2b336c09-4a8c-4010-b84d-a7ad50d51a90	De Stormentemmer	FAV (Fictie Avontuur)	available	FAV29	\N
7b7e1429-ba4d-46bf-bb07-2053dcdb5c4d	Terreur op school	FRO (Fictie Roman)	available	FRO42	\N
e828705e-a530-4bac-ab8c-99aa0f860884	De midas moorden	FTH (Fictie Thriller)	available	FTH16	\N
a3702f9c-f005-4349-8659-e8ba30ab5615	Op drift	FTH (Fictie Thriller)	available	FTH17	\N
c5ba6050-81c3-4c2d-92c2-ea029c54b0d2	Spot uit	FVR (Fictie Vrienden)	available	FVR20	\N
7110317c-b499-493e-a591-3e6f7b6407d0	Breekpunt	FTH (Fictie Thriller)	available	FTH18	\N
a4c4eab9-59ca-4afe-a7ba-270945511192	De troon van vuur	FFA (Fictie Fantasie)	available	FFA14	\N
de4b76a2-993a-463e-8619-3042472826a9	Percy Jackson de laatste olympiër	FFA (Fictie Fantasie)	available	FFA15	\N
636470ec-74ff-4453-888d-48b53932285a	De waarheid over de zaak harry quebert	FTH (Fictie Thriller)	available	FTH9	\N
7e533055-bd8d-4925-9b21-6f3a04448c43	De naam van mijn vader	FHR (Historische Roman)	available	FHR12	\N
3d38c028-56a5-47ee-b359-0cd6cc8fb83b	Top secret Missie 1	FAV (Fictie Avontuur)	available	FAV30	\N
2cf6da5f-a8dd-463e-834e-2a9bb4baf945	Tot zij de wijn is gedichten	NFO (Non Fictie Poëzie)	available	NFO3	\N
a287d9df-a30e-49d4-adce-df230655a712	time travelling with a hamster	FSF (Fictie Science Fiction)	available	FSF3	\N
e96b5cd1-e2c4-41ea-afa5-e89f4e202633	De duivelsverzen	FRO (Fictie Roman)	available	FRO43	\N
75c07862-a7ea-4b29-ae14-1caccf0db3a7	Romeo en Julia	FRO (Fictie Roman)	available	FRO44	\N
6e38e91b-5d39-49bb-a595-e7801adb051b	De burgemeester van Veurne	FTH (Fictie Thriller)	available	FTH19	\N
64946d41-80d5-4c2c-8aef-840abd008c01	Schijndood	FHR (Historische Roman)	available	FHR13	\N
2e17f697-7544-4421-8985-43ad55651c0f	Quentin Durward in dienst van de Fransen	FHR (Historische Roman)	available	FHR14	\N
0617d1fe-021e-4cb1-8980-08b6e5c6c446	Valstrik	FRO (Fictie Roman)	available	FRO45	\N
43d0d3bc-22c4-4f63-bffb-5c2a1d52e0e9	Zielen	FSF (Fictie Science Fiction)	available	FSF4	\N
061886ed-4ff2-4a62-b77b-5402addef724	Naar merelbeke	FRO (Fictie Roman)	available	FRO46	\N
269a5112-515f-4218-acc9-e4c25a00c2d9	Shabanu	FRO (Fictie Roman)	available	FRO47	\N
43ffdedf-49ac-412c-b122-250aed775d47	In mijn kop staat alles op zijn hoofd	FVR (Fictie Vrienden)	available	FVR21	\N
a742b8a1-a30e-4e3d-a75b-b6392422cd08	Hogfather	FFA (Fictie Fantasie)	available	FFA17	\N
67e8f002-623d-419c-bd43-83fbb22bad06	Mort	FFA (Fictie Fantasie)	available	FFA18	\N
b7c9742f-1330-42bb-99d5-2c5260cbdd3d	Lords and ladies	FFA (Fictie Fantasie)	available	FFA19	\N
4a0fb5f9-e39f-4a09-bb3d-319dd6e5c134	witches abroad	FFA (Fictie Fantasie)	available	FFA20	\N
7cff3444-2749-4627-af74-0fc5b33a00b8	Die gave Grieken	NFG (Non Fictie Geschiedenis)	available	NFG3	\N
247f1400-bdf7-4f53-ae6c-fbb370eb40ac	Kruistocht in spijker broek	FHR (Historische Roman)	available	FHR15	\N
1666f81b-6615-40c8-a333-80fead1c482e	Hot spot	FVR (Fictie Vrienden)	available	FVR22	\N
dfd0bd6f-8afd-4fb5-ab17-e1ca626087b8	Knap stom!	FVR (Fictie Vrienden)	available	FVR23	\N
dbd5892b-a4ff-4ec5-b797-47466f0b5d6b	De brief voor de koning	FAV (Fictie Avontuur)	available	FAV31	\N
aeb2f990-6161-4cae-98a4-c1f1171a639b	De torens van februari	FAV (Fictie Avontuur)	available	FAV32	\N
6f7bc0c7-f575-4faf-9abe-0cea2577659d	Een werkstuk? Een spreekbeurt? Geen probleem!	NFC (Non Fictie Cultuur)	available	NFC7	\N
c6789c2c-82dc-4391-86c3-24b2d3dd180b	Beekman en Beekman	FRO (Fictie Roman)	available	FRO48	\N
ad3abd12-1058-4200-bab7-e7e9a6ffb4cf	Er ligt een appel op een schaal	NFO (Non Fictie Poëzie)	available	NFO4	\N
45b7be8d-97fb-476d-b2a2-bec34b81adbe	Lolita	FRO (Fictie Roman)	available	FRO49	\N
9ea04724-b99a-49fe-bba8-28c7c3bb6005	Tibor de vlucht naar vrijheid	FAV (Fictie Avontuur)	available	FAV33	\N
727a25c3-c146-414b-9099-d674a4fba385	Heer der vliegen	FRO (Fictie Roman)	available	FRO50	\N
a19195c6-9a2c-4dfd-8d1c-915b3514afb2	Stilstaan	FRO (Fictie Roman)	available	FRO51	\N
cd16690d-7663-4715-93de-b621df29accd	en pluisje van de zee	FRO (Fictie Roman)	available	FRO52	\N
05f2370f-7e25-467b-8fcf-63e9ebde1096	De Muur	FHR (Historische Roman)	available	FHR16	\N
8b70ba43-0b4f-4b8e-b4cb-399d9b81949b	Het koopkind	FRO (Fictie Roman)	available	FRO53	\N
fb676805-268d-4292-b4e6-22f7e40df352	Het grote foute clichés boek	NFC (Non Fictie Cultuur)	available	NFC8	\N
263e090f-ae03-4f2b-9dff-39b8470731c9	sapiens een kleine geschiedenis van de mensheid	NFG (Non Fictie Geschiedenis)	available	NFG4	\N
5ab8a407-59bd-49b7-81fc-27f77ae006d4	De Harpijdoder	FAV (Fictie Avontuur)	available	FAV1	2026-08-28 11:07:02.119831+00
10ed0f06-97b0-48b1-9cc2-f98f6ab8d0ae	Alle verhalen	FFA (Fictie Fantasie)	available	FFA16	\N
189aa43d-4b1b-4118-95b1-fe73d4416c98	Straks doet het geen pijn meer	NFP (Non Fictie Psychologie)	available	NFP16	2026-09-08 10:43:11.41427+00
904b78dd-e4be-41df-827e-95fd3abda0fe	A history of Europe in the Modern World	NFG (Non Fictie Geschiedenis)	available	NFG2	\N
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: db_users; Owner: postgres
--

COPY db_users."Groenhout Kasteel" (uuid, first_name, middle_name, last_name, code, role, use_password, hashed_password, first_login_done, first_login_code, first_login_code_ip, first_login_code_expires, missed_reservations, created_at, email, is_beta_tester, login_code, login_code_ip, login_code_expires_at, failed_login_attempts, locked_until, can_report) FROM stdin;
f79e5e8a-9f77-49e5-b513-1ea30254fc3b	Nelly	\N	Ouedraogo	NO1	user	f	NULL	f	\N	\N	\N	0	2026-09-08 10:44:11.102981+00	\N	f	\N	\N	\N	0	\N	t
594e6b0b-0ac7-4356-9678-0c4966efff8b	Finn	\N	Rijnhout	FR1	super_owner	t	$2b$12$BKLFXbPOTCuKX9SBQmsZHunXL/l04vBvevMexd4EPBE2dHou/zwpm	t	\N	\N	\N	1	2026-08-25 09:27:53.401666+00	finn.rijnhout@gmail.com	t	\N	\N	\N	0	\N	t
73111e57-9dec-4caf-b08e-7c3f07dc7f9c	test	\N	test	TT1	user	f	NULL	f	\N	\N	\N	0	2026-09-09 14:39:51.035816+00	finnrijnhout@cuvox.de	f	572523	127.0.0.1	2026-09-09 14:49:51.068093+00	0	\N	t
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: genres; Owner: postgres
--

COPY genres."Groenhout Kasteel" (id, name, code, number_of_books) FROM stdin;
1	FRO (Fictie Roman)	FRO	53
2	FFA (Fictie Fantasie)	FFA	20
3	FTH (Fictie Thriller)	FTH	19
4	FHR (Historische Roman)	FHR	16
5	FAV (Fictie Avontuur)	FAV	33
6	FVR (Fictie Vrienden)	FVR	23
7	NFO (Non Fictie Poëzie)	NFO	4
8	NFG (Non Fictie Geschiedenis)	NFG	4
9	NFC (Non Fictie Cultuur)	NFC	8
11	FSF (Fictie Science Fiction)	FSF	4
12	NFF (Non Fictie Filosofie)	NFF	2
13	NFT (Non Fictie Talen)	NFT	1
14	NFW (Non Fictie Wetenschappen)	NFW	1
10	NFP (Non Fictie Psychologie)	NFP	5
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: loans; Owner: postgres
--

COPY loans."Groenhout Kasteel" (id, book_uuid, user_uuid, loaned_at, due_date, returned_at, created_at, overdue_notified_at) FROM stdin;
2	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-08-27 18:54:20.88025+00	2026-09-17	2026-08-27 18:54:32.703003+00	2026-08-27 18:54:20.88025+00	\N
3	3af8760d-279e-4a53-b700-b6b79f2ffcea	e4a86165-dfad-4338-9e62-ef41346e8d35	2026-08-27 19:26:33.262283+00	2026-09-17	2026-08-27 19:27:08.807736+00	2026-08-27 19:26:33.262283+00	\N
4	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-08-27 19:27:02.607927+00	2000-01-01	2026-08-27 19:30:20.304713+00	2026-08-27 19:27:02.607927+00	\N
6	10ed0f06-97b0-48b1-9cc2-f98f6ab8d0ae	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-06 07:21:44.771856+00	2026-09-27	2026-09-07 19:18:58.691734+00	2026-09-06 07:21:44.771856+00	\N
9	189aa43d-4b1b-4118-95b1-fe73d4416c98	f79e5e8a-9f77-49e5-b513-1ea30254fc3b	2026-09-08 10:44:19.534348+00	2026-09-29	2026-09-08 10:44:37.912176+00	2026-09-08 10:44:19.534348+00	\N
10	904b78dd-e4be-41df-827e-95fd3abda0fe	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-08 10:45:32.249475+00	2026-09-29	2026-09-08 10:46:33.934896+00	2026-09-08 10:45:32.249475+00	\N
11	31e00fc8-4535-42e7-b2bb-0357108fb18e	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-08 11:07:28.696055+00	2026-09-29	2026-09-08 11:07:36.592758+00	2026-09-08 11:07:28.696055+00	\N
\.


--
-- Data for Name: all_dbs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.all_dbs (name_db, discord_webhook, book_code_system, book_code_custom_prefix, email_suffix) FROM stdin;
Groenhout Kasteel	\N	genre	\N	\N
\.


--
-- Data for Name: demo_books; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.demo_books (uuid, name, genre, state) FROM stdin;
a1b2c3d4-e5f6-4a1b-8c2d-3e4f5a6b7c8d	De Ontdekking van de Hemel	Literatuur	beschikbaar
b2c3d4e5-f6a1-4b2c-9d3e-4f5a6b7c8d9e	Het Diner	Thriller	gereserveerd
c3d4e5f6-a1b2-4c3d-0e4f-5a6b7c8d9e0f	Hex	Horror	uitgeleend
d4e5f6a1-b2c3-4d4e-1f5a-6b7c8d9e0f1a	De Donkere Kamer van Damokles	Oorlogsroman	beschikbaar
e5f6a1b2-c3d4-4e5f-2a6b-7c8d9e0f1a2b	Max Havelaar	Klassieker	beschikbaar
f6a1b2c3-d4e5-4f6a-3b7c-8d9e0f1a2b3c	Sapiens	Non-fictie	gereserveerd
a2b3c4d5-e6f1-4a2b-8c3d-4e5f6a7b8c9d	De Engelenmaker	Literatuur	uitgeleend
b3c4d5e6-f1a2-4b3c-9d4e-5f6a7b8c9d0e	Joe Speedboot	Roman	beschikbaar
c4d5e6f1-a2b3-4c4d-0e5f-6a7b8c9d0e1f	Sonny Boy	Biografie	beschikbaar
d5e6f1a2-b3c4-4d5e-1f6a-7b8c9d0e1f2a	De Brief voor de Koning	Jeugdliteratuur	gereserveerd
e6f1a2b3-c4d5-4e6f-2a7b-8c9d0e1f2a3b	Kruistocht in Spijkerbroek	Historische fictie	uitgeleend
f1a2b3c4-d5e6-4f1a-3b8c-9d0e1f2a3b4c	De Aanslag	Oorlogsroman	beschikbaar
b4c5d6e7-f2a3-4b4c-9d5e-6f7a8b9c0d1e	De Avonden	Klassieker	gereserveerd
c5d6e7f2-a3b4-4c5d-0e6f-7a8b9c0d1e2f	Lampje	Jeugdliteratuur	beschikbaar
d6e7f2a3-b4c5-4d6e-1f7a-8b9c0d1e2f3a	Alleen met de goden	Roman	uitgeleend
e7f2a3b4-c5d6-4e7f-2a8b-9c0d1e2f3a4b	De Acht Bergen	Literatuur	beschikbaar
f2a3b4c5-d6e7-4f2a-3b9c-0d1e2f3a4b5c	De Alchemist	Filosofische fictie	gereserveerd
b5c6d7e8-f3a4-4b5c-9d6e-7f8a9b0c1d2e	1984	Dystopie	uitgeleend
c6d7e8f3-a4b5-4c6d-0e7f-8a9b0c1d2e3f	De Hobbit	Fantasy	beschikbaar
d7e8f3a4-b5c6-4d7e-1f8a-9b0c1d2e3f4a	In de Ban van de Ring	Fantasy	gereserveerd
e8f3a4b5-c6d7-4e8f-2a9b-0c1d2e3f4a5b	Het Parfum	Mysterie	beschikbaar
a4b5c6d7-e8f3-4a4b-8c5d-6e7f8a9b0c1d	Dune	Sciencefiction	beschikbaar
a3b4c5d6-e7f2-4a3b-8c4d-5e6f7a8b9c0d	Bovengrondse Godsdienst	Poëzie	beschikbaar
\.


--
-- Data for Name: library_sessions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.library_sessions (token, name_db, user_name, created_at) FROM stdin;
61748dc8-69e4-44fb-9779-d4ccf4784c44	Groenhout Kasteel	\N	2026-08-24 21:33:17.818881+00
91e34c20-0810-4b65-ae9f-09d33497b46d	Groenhout Kasteel	\N	2026-08-25 09:27:04.515644+00
4a66614c-05c9-4951-9d4b-81b4fefe5399	Groenhout Kasteel	\N	2026-08-25 09:27:16.435235+00
26e9daf7-98ea-4c9c-b410-803b409eb8ac	Groenhout Kasteel	\N	2026-08-25 09:27:26.42317+00
778395ed-df70-4c9a-af35-6d74d12c04af	Groenhout Kasteel	Finn Rijnhout	2026-08-25 09:27:39.1588+00
ed6cdf94-548f-4822-be67-090ce5cc3956	Groenhout Kasteel	Test Test	2026-08-25 09:48:43.258823+00
6be17c17-da59-44ea-b595-725e3b35c56f	Groenhout Kasteel	\N	2026-08-25 09:50:00.006291+00
da38f370-b9ad-4235-9d95-4153485924d2	Groenhout Kasteel	\N	2026-08-25 09:51:05.011031+00
c1e0fbee-70a3-4243-aa6e-b6f78cbfcf51	Groenhout Kasteel	\N	2026-08-26 09:17:28.992943+00
37e7a7b2-8c3b-43e0-85c8-3c6c643d2029	Groenhout Kasteel	Test test	2026-08-26 09:17:35.955739+00
da72cbbd-533c-4623-85b2-f235855163db	Groenhout Kasteel	\N	2026-08-26 09:37:58.142589+00
b1afdd38-9144-400a-85dd-f78b59b36d9d	Groenhout Kasteel	Test test	2026-08-26 09:38:03.881091+00
99822a5f-9b86-4fe1-be40-c8e32a0f76d0	Groenhout Kasteel	\N	2026-08-26 20:38:24.119709+00
e13405bc-a2e6-4b5f-bebe-cd9ca9419723	Groenhout Kasteel	Test test	2026-08-26 20:38:55.640723+00
28f4afbb-1636-49b2-a708-12e1f2e7f637	Groenhout Kasteel	\N	2026-08-26 20:53:21.186913+00
83963ca4-0b37-4d3e-9d11-c085f10fa514	Groenhout Kasteel	\N	2026-08-26 21:18:29.674551+00
2586e11c-9882-48da-80c0-fba69d750b50	Groenhout Kasteel	\N	2026-08-26 21:18:39.960085+00
c32ae0d9-5e62-460a-a402-077f5dbe89bd	Groenhout Kasteel	\N	2026-08-27 10:22:27.976499+00
eab58da4-0810-49f0-8b51-6190b886eedb	Groenhout Kasteel	\N	2026-08-27 10:23:58.669953+00
d0e5917d-a8d8-40fc-9cb8-834d1883e31e	Groenhout Kasteel	\N	2026-08-27 10:24:38.710966+00
15f6b620-51ba-4c9d-854c-bc8199440a73	Groenhout Kasteel	\N	2026-08-27 10:24:45.614211+00
ef3bfd87-d48d-488e-a98a-096f5cd6b55e	Groenhout Kasteel	Finn Rijnhout	2026-08-27 10:35:58.7285+00
aa8a86b8-b485-47b6-a04b-cb29143195dd	Groenhout Kasteel	\N	2026-08-27 11:08:22.234328+00
64e0045b-e592-4451-804f-a76313bf0f09	Groenhout Kasteel	Finn Rijnhout	2026-08-27 11:08:28.381519+00
f9f27314-e439-44d5-91ce-c7f0fd5cc307	Groenhout Kasteel	\N	2026-08-27 11:24:06.976807+00
f1a3a195-bb9a-4e5f-a319-3a15e03702ad	Groenhout Kasteel	\N	2026-08-27 14:36:40.949493+00
94a8a79b-df3c-40d4-81c6-0e5db5107d55	Groenhout Kasteel	Finn Rijnhout	2026-08-27 14:36:54.716675+00
a24c66d6-610a-4fcb-9b2a-789beae818c7	Groenhout Kasteel	\N	2026-08-27 14:59:56.317367+00
bdced374-a99b-471a-bfa2-56030e1a7198	Groenhout Kasteel	\N	2026-08-27 15:28:05.295723+00
f45c9ddb-9b18-47e0-bd05-59348ba1d49f	Groenhout Kasteel	Sjim Rijnhout	2026-08-27 15:28:24.303605+00
99428f03-2f91-41f6-af15-8f0522f9ea53	Groenhout Kasteel	Finnie Testmans	2026-08-27 19:08:24.636365+00
fc8a9e46-e7ee-41f4-9570-2f7661132764	Groenhout Kasteel	Finnie Testmans	2026-08-27 19:11:15.878064+00
a58a472e-ce03-4fca-81e0-a30bc252bf9a	Groenhout Kasteel	\N	2026-08-27 19:15:57.617975+00
c1b10c77-1ef0-4219-bd3b-451a7d8375de	Groenhout Kasteel	\N	2026-08-27 20:03:14.736894+00
a31a05f6-55e8-4e0f-a675-fd513945e4c7	Groenhout Kasteel	Violetta Rijnhout	2026-08-27 20:09:02.414264+00
3bc6ec51-0089-471b-a473-d72ece86a6b5	Groenhout Kasteel	Sjim Rijnhout	2026-08-28 12:29:52.938086+00
d97317d8-5482-4b37-a1c1-a315db820d6a	Groenhout Kasteel	TEst mailding	2026-08-28 15:06:37.288313+00
9062a17b-e4f5-4cd2-a98a-0f0d17c5c231	Groenhout Kasteel	\N	2026-08-29 15:59:47.062354+00
83be2f45-b2d4-4dbd-9e55-9ea0bada4745	Groenhout Kasteel	Finnerd Rijnhout	2026-08-29 16:08:23.620935+00
12622d99-a078-462c-af30-1884b66f63a0	Groenhout Kasteel	\N	2026-08-30 14:07:36.620205+00
8013e9aa-87ce-474a-bfbf-8b98cf891930	Groenhout Kasteel	\N	2026-09-02 13:53:01.697827+00
ece62c90-2ec9-44a7-9dde-1391b53eddb7	Groenhout Kasteel	\N	2026-09-05 12:49:47.267243+00
d1392f12-eee8-4776-826e-899f2a28eaa5	Groenhout Kasteel	\N	2026-09-05 12:56:01.756542+00
09c8b134-6513-4d26-a3c3-e922b037a738	Groenhout Kasteel	\N	2026-09-05 12:57:20.418722+00
edc01e98-f6cd-478d-819f-ff37a1fbd70c	Groenhout Kasteel	\N	2026-09-05 15:48:14.87954+00
0ec60ec4-36f8-4a44-9529-fedde8ed67fa	Groenhout Kasteel	Eric Manzi	2026-09-05 15:48:22.832805+00
397ee37e-66c1-472d-b6bb-1eb79e513bda	Groenhout Kasteel	\N	2026-09-06 07:17:02.077894+00
ccf63278-2722-418c-b512-bbd0e5d29180	Groenhout Kasteel	\N	2026-09-06 12:27:46.924125+00
ec3009e8-188a-42d3-a0c4-50eba9d2abb6	Groenhout Kasteel	\N	2026-09-06 12:28:51.305341+00
742edd48-5c97-496d-bba1-da45ff1aaf12	Groenhout Kasteel	Jan Pieter	2026-09-07 18:24:17.872412+00
8022ff19-55e8-4290-a752-f904bf0311d7	Groenhout Kasteel	\N	2026-09-08 10:55:07.438387+00
abbc7f56-a00d-434a-aa7c-4f71215e9e4e	Groenhout Kasteel	\N	2026-09-08 17:26:31.993267+00
48aaa8bd-28e6-42e2-91ed-d6ad734dc1b7	Groenhout Kasteel	\N	2026-09-09 14:20:13.774046+00
0bc0d213-f770-4073-bca1-cce36e96ad03	Groenhout Kasteel	test test	2026-09-09 14:39:42.105696+00
\.


--
-- Data for Name: password_reset_tokens; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.password_reset_tokens (token, user_uuid, library, expires_at, created_at) FROM stdin;
LsSV0ccKl4HGKnOrDedGab9iqcH1mbRAq4HqhZeyKb0	594e6b0b-0ac7-4356-9678-0c4966efff8b	Groenhout Kasteel	2026-08-29 17:11:59.567238+00	2026-08-29 16:11:59.569692+00
\.


--
-- Data for Name: verify_links; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.verify_links (token, library, user_uuid, created_at, used_at, expires_at) FROM stdin;
v4090ffSW_Qz9ZN5dTrACfiK3hNOm2MHkRv9ttKz0_I	Groenhout Kasteel	e4a86165-dfad-4338-9e62-ef41346e8d35	2026-08-27 19:13:10.569012+00	2026-08-27 19:13:29.125017+00	2026-09-03 19:13:08.899163+00
Nzbk31sBoYraOUZB7g9dr02TE5q1kemTueG5q2wj9Gw	Groenhout Kasteel	6464fb03-88a3-47f5-9a4b-cad41b47f590	2026-08-29 16:06:44.435564+00	\N	2026-09-05 16:06:44.43386+00
jdPomVKVUvLOEb73ozkdDyqbbRezOBuBZGB_29uoNeo	Groenhout Kasteel	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-06 12:34:15.153298+00	\N	2026-09-13 12:34:15.151705+00
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: reservations; Owner: postgres
--

COPY reservations."Groenhout Kasteel" (id, book_uuid, user_uuid, status, reserved_at, expires_at) FROM stdin;
1	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	fulfilled	2026-08-27 18:53:35.438992+00	2026-09-03 18:53:35.438992+00
2	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	fulfilled	2026-08-27 19:26:10.808778+00	2026-09-03 19:26:10.808778+00
3	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	expired	2026-08-27 20:03:44.547552+00	2026-09-03 20:03:44.547552+00
10	904b78dd-e4be-41df-827e-95fd3abda0fe	594e6b0b-0ac7-4356-9678-0c4966efff8b	cancelled	2026-09-08 10:45:48.34752+00	\N
\.


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: genres; Owner: postgres
--

SELECT pg_catalog.setval('genres."Groenhout Kasteel_id_seq"', 1, true);


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: loans; Owner: postgres
--

SELECT pg_catalog.setval('loans."Groenhout Kasteel_id_seq"', 11, true);


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: reservations; Owner: postgres
--

SELECT pg_catalog.setval('reservations."Groenhout Kasteel_id_seq"', 10, true);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: achievements; Owner: postgres
--

ALTER TABLE ONLY achievements."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (user_uuid, achievement_key);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: books; Owner: postgres
--

ALTER TABLE ONLY books."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (uuid);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: db_users; Owner: postgres
--

ALTER TABLE ONLY db_users."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (uuid);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_name_key; Type: CONSTRAINT; Schema: genres; Owner: postgres
--

ALTER TABLE ONLY genres."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_name_key" UNIQUE (name);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: genres; Owner: postgres
--

ALTER TABLE ONLY genres."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (id);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: loans; Owner: postgres
--

ALTER TABLE ONLY loans."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (id);


--
-- Name: all_dbs all_dbs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.all_dbs
    ADD CONSTRAINT all_dbs_pkey PRIMARY KEY (name_db);


--
-- Name: demo_books demo_books_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.demo_books
    ADD CONSTRAINT demo_books_pkey PRIMARY KEY (uuid);


--
-- Name: library_sessions library_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.library_sessions
    ADD CONSTRAINT library_sessions_pkey PRIMARY KEY (token);


--
-- Name: password_reset_tokens password_reset_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.password_reset_tokens
    ADD CONSTRAINT password_reset_tokens_pkey PRIMARY KEY (token);


--
-- Name: verify_links verify_links_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.verify_links
    ADD CONSTRAINT verify_links_pkey PRIMARY KEY (token);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: reservations; Owner: postgres
--

ALTER TABLE ONLY reservations."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (id);


--
-- Name: idx_books_genre_Groenhout Kasteel; Type: INDEX; Schema: books; Owner: postgres
--

CREATE INDEX "idx_books_genre_Groenhout Kasteel" ON books."Groenhout Kasteel" USING btree (genre);


--
-- Name: idx_books_name_Groenhout Kasteel; Type: INDEX; Schema: books; Owner: postgres
--

CREATE INDEX "idx_books_name_Groenhout Kasteel" ON books."Groenhout Kasteel" USING btree (name);


--
-- Name: idx_users_code_Groenhout Kasteel; Type: INDEX; Schema: db_users; Owner: postgres
--

CREATE INDEX "idx_users_code_Groenhout Kasteel" ON db_users."Groenhout Kasteel" USING btree (code text_pattern_ops);


--
-- Name: idx_users_email_Groenhout Kasteel; Type: INDEX; Schema: db_users; Owner: postgres
--

CREATE INDEX "idx_users_email_Groenhout Kasteel" ON db_users."Groenhout Kasteel" USING btree (lower(TRIM(BOTH FROM email)));


--
-- Name: users_email_uniq; Type: INDEX; Schema: db_users; Owner: postgres
--

CREATE UNIQUE INDEX users_email_uniq ON db_users."Groenhout Kasteel" USING btree (lower(TRIM(BOTH FROM email))) WHERE ((email IS NOT NULL) AND (TRIM(BOTH FROM email) <> ''::text));


--
-- Name: idx_loans_book_Groenhout Kasteel; Type: INDEX; Schema: loans; Owner: postgres
--

CREATE INDEX "idx_loans_book_Groenhout Kasteel" ON loans."Groenhout Kasteel" USING btree (book_uuid);


--
-- Name: idx_loans_open_due_Groenhout Kasteel; Type: INDEX; Schema: loans; Owner: postgres
--

CREATE INDEX "idx_loans_open_due_Groenhout Kasteel" ON loans."Groenhout Kasteel" USING btree (due_date) WHERE (returned_at IS NULL);


--
-- Name: idx_loans_user_returned_Groenhout Kasteel; Type: INDEX; Schema: loans; Owner: postgres
--

CREATE INDEX "idx_loans_user_returned_Groenhout Kasteel" ON loans."Groenhout Kasteel" USING btree (user_uuid, returned_at);


--
-- Name: idx_library_sessions_created_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_library_sessions_created_at ON public.library_sessions USING btree (created_at);


--
-- Name: idx_password_reset_tokens_expires_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX idx_password_reset_tokens_expires_at ON public.password_reset_tokens USING btree (expires_at);


--
-- Name: idx_res_active_expires_Groenhout Kasteel; Type: INDEX; Schema: reservations; Owner: postgres
--

CREATE INDEX "idx_res_active_expires_Groenhout Kasteel" ON reservations."Groenhout Kasteel" USING btree (expires_at) WHERE (status = 'active'::text);


--
-- Name: idx_res_book_status_Groenhout Kasteel; Type: INDEX; Schema: reservations; Owner: postgres
--

CREATE INDEX "idx_res_book_status_Groenhout Kasteel" ON reservations."Groenhout Kasteel" USING btree (book_uuid, status);


--
-- Name: idx_res_user_status_Groenhout Kasteel; Type: INDEX; Schema: reservations; Owner: postgres
--

CREATE INDEX "idx_res_user_status_Groenhout Kasteel" ON reservations."Groenhout Kasteel" USING btree (user_uuid, status);


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: achievements; Owner: postgres
--

ALTER TABLE achievements."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: achievements; Owner: postgres
--

CREATE POLICY library_isolation ON achievements."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: books; Owner: postgres
--

ALTER TABLE books."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: books; Owner: postgres
--

CREATE POLICY library_isolation ON books."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: db_users; Owner: postgres
--

ALTER TABLE db_users."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: db_users; Owner: postgres
--

CREATE POLICY library_isolation ON db_users."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: genres; Owner: postgres
--

ALTER TABLE genres."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: genres; Owner: postgres
--

CREATE POLICY library_isolation ON genres."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: loans; Owner: postgres
--

ALTER TABLE loans."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: loans; Owner: postgres
--

CREATE POLICY library_isolation ON loans."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: reservations; Owner: postgres
--

ALTER TABLE reservations."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: reservations; Owner: postgres
--

CREATE POLICY library_isolation ON reservations."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: supabase_realtime; Type: PUBLICATION; Schema: -; Owner: postgres
--

CREATE PUBLICATION supabase_realtime WITH (publish = 'insert, update, delete, truncate');


ALTER PUBLICATION supabase_realtime OWNER TO postgres;

--
-- Name: SCHEMA achievements; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA achievements TO app_role;
GRANT USAGE ON SCHEMA achievements TO backup_readonly;


--
-- Name: SCHEMA books; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA books TO app_role;
GRANT USAGE ON SCHEMA books TO backup_readonly;


--
-- Name: SCHEMA db_users; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA db_users TO app_role;
GRANT USAGE ON SCHEMA db_users TO backup_readonly;


--
-- Name: SCHEMA extensions; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA extensions TO anon;
GRANT USAGE ON SCHEMA extensions TO authenticated;
GRANT USAGE ON SCHEMA extensions TO service_role;
GRANT ALL ON SCHEMA extensions TO dashboard_user;


--
-- Name: SCHEMA genres; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA genres TO app_role;
GRANT USAGE ON SCHEMA genres TO backup_readonly;


--
-- Name: SCHEMA loans; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA loans TO app_role;
GRANT USAGE ON SCHEMA loans TO backup_readonly;


--
-- Name: SCHEMA public; Type: ACL; Schema: -; Owner: pg_database_owner
--

GRANT USAGE ON SCHEMA public TO postgres;
GRANT USAGE ON SCHEMA public TO anon;
GRANT USAGE ON SCHEMA public TO authenticated;
GRANT USAGE ON SCHEMA public TO service_role;
GRANT USAGE ON SCHEMA public TO app_role;
GRANT USAGE ON SCHEMA public TO backup_readonly;


--
-- Name: SCHEMA reservations; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA reservations TO app_role;
GRANT USAGE ON SCHEMA reservations TO backup_readonly;


--
-- Name: FUNCTION gtrgm_in(cstring); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_in(cstring) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_in(cstring) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_in(cstring) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_in(cstring) TO service_role;


--
-- Name: FUNCTION gtrgm_out(public.gtrgm); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_out(public.gtrgm) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_out(public.gtrgm) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_out(public.gtrgm) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_out(public.gtrgm) TO service_role;


--
-- Name: FUNCTION armor(bytea); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.armor(bytea) FROM postgres;
GRANT ALL ON FUNCTION extensions.armor(bytea) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.armor(bytea) TO dashboard_user;


--
-- Name: FUNCTION armor(bytea, text[], text[]); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.armor(bytea, text[], text[]) FROM postgres;
GRANT ALL ON FUNCTION extensions.armor(bytea, text[], text[]) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.armor(bytea, text[], text[]) TO dashboard_user;


--
-- Name: FUNCTION crypt(text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.crypt(text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.crypt(text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.crypt(text, text) TO dashboard_user;


--
-- Name: FUNCTION dearmor(text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.dearmor(text) FROM postgres;
GRANT ALL ON FUNCTION extensions.dearmor(text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.dearmor(text) TO dashboard_user;


--
-- Name: FUNCTION decrypt(bytea, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.decrypt(bytea, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.decrypt(bytea, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.decrypt(bytea, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION decrypt_iv(bytea, bytea, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.decrypt_iv(bytea, bytea, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.decrypt_iv(bytea, bytea, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.decrypt_iv(bytea, bytea, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION digest(bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.digest(bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.digest(bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.digest(bytea, text) TO dashboard_user;


--
-- Name: FUNCTION digest(text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.digest(text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.digest(text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.digest(text, text) TO dashboard_user;


--
-- Name: FUNCTION encrypt(bytea, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.encrypt(bytea, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.encrypt(bytea, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.encrypt(bytea, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION encrypt_iv(bytea, bytea, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.encrypt_iv(bytea, bytea, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.encrypt_iv(bytea, bytea, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.encrypt_iv(bytea, bytea, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION gen_random_bytes(integer); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.gen_random_bytes(integer) FROM postgres;
GRANT ALL ON FUNCTION extensions.gen_random_bytes(integer) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.gen_random_bytes(integer) TO dashboard_user;


--
-- Name: FUNCTION gen_random_uuid(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.gen_random_uuid() FROM postgres;
GRANT ALL ON FUNCTION extensions.gen_random_uuid() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.gen_random_uuid() TO dashboard_user;


--
-- Name: FUNCTION gen_salt(text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.gen_salt(text) FROM postgres;
GRANT ALL ON FUNCTION extensions.gen_salt(text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.gen_salt(text) TO dashboard_user;


--
-- Name: FUNCTION gen_salt(text, integer); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.gen_salt(text, integer) FROM postgres;
GRANT ALL ON FUNCTION extensions.gen_salt(text, integer) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.gen_salt(text, integer) TO dashboard_user;


--
-- Name: FUNCTION grant_pg_cron_access(); Type: ACL; Schema: extensions; Owner: supabase_admin
--

REVOKE ALL ON FUNCTION extensions.grant_pg_cron_access() FROM supabase_admin;
GRANT ALL ON FUNCTION extensions.grant_pg_cron_access() TO supabase_admin WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.grant_pg_cron_access() TO dashboard_user;


--
-- Name: FUNCTION grant_pg_graphql_access(); Type: ACL; Schema: extensions; Owner: supabase_admin
--

GRANT ALL ON FUNCTION extensions.grant_pg_graphql_access() TO postgres WITH GRANT OPTION;


--
-- Name: FUNCTION grant_pg_net_access(); Type: ACL; Schema: extensions; Owner: supabase_admin
--

REVOKE ALL ON FUNCTION extensions.grant_pg_net_access() FROM supabase_admin;
GRANT ALL ON FUNCTION extensions.grant_pg_net_access() TO supabase_admin WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.grant_pg_net_access() TO dashboard_user;


--
-- Name: FUNCTION hmac(bytea, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.hmac(bytea, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.hmac(bytea, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.hmac(bytea, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION hmac(text, text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.hmac(text, text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.hmac(text, text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.hmac(text, text, text) TO dashboard_user;


--
-- Name: FUNCTION pg_stat_statements(showtext boolean, OUT userid oid, OUT dbid oid, OUT toplevel boolean, OUT queryid bigint, OUT query text, OUT plans bigint, OUT total_plan_time double precision, OUT min_plan_time double precision, OUT max_plan_time double precision, OUT mean_plan_time double precision, OUT stddev_plan_time double precision, OUT calls bigint, OUT total_exec_time double precision, OUT min_exec_time double precision, OUT max_exec_time double precision, OUT mean_exec_time double precision, OUT stddev_exec_time double precision, OUT rows bigint, OUT shared_blks_hit bigint, OUT shared_blks_read bigint, OUT shared_blks_dirtied bigint, OUT shared_blks_written bigint, OUT local_blks_hit bigint, OUT local_blks_read bigint, OUT local_blks_dirtied bigint, OUT local_blks_written bigint, OUT temp_blks_read bigint, OUT temp_blks_written bigint, OUT shared_blk_read_time double precision, OUT shared_blk_write_time double precision, OUT local_blk_read_time double precision, OUT local_blk_write_time double precision, OUT temp_blk_read_time double precision, OUT temp_blk_write_time double precision, OUT wal_records bigint, OUT wal_fpi bigint, OUT wal_bytes numeric, OUT jit_functions bigint, OUT jit_generation_time double precision, OUT jit_inlining_count bigint, OUT jit_inlining_time double precision, OUT jit_optimization_count bigint, OUT jit_optimization_time double precision, OUT jit_emission_count bigint, OUT jit_emission_time double precision, OUT jit_deform_count bigint, OUT jit_deform_time double precision, OUT stats_since timestamp with time zone, OUT minmax_stats_since timestamp with time zone); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pg_stat_statements(showtext boolean, OUT userid oid, OUT dbid oid, OUT toplevel boolean, OUT queryid bigint, OUT query text, OUT plans bigint, OUT total_plan_time double precision, OUT min_plan_time double precision, OUT max_plan_time double precision, OUT mean_plan_time double precision, OUT stddev_plan_time double precision, OUT calls bigint, OUT total_exec_time double precision, OUT min_exec_time double precision, OUT max_exec_time double precision, OUT mean_exec_time double precision, OUT stddev_exec_time double precision, OUT rows bigint, OUT shared_blks_hit bigint, OUT shared_blks_read bigint, OUT shared_blks_dirtied bigint, OUT shared_blks_written bigint, OUT local_blks_hit bigint, OUT local_blks_read bigint, OUT local_blks_dirtied bigint, OUT local_blks_written bigint, OUT temp_blks_read bigint, OUT temp_blks_written bigint, OUT shared_blk_read_time double precision, OUT shared_blk_write_time double precision, OUT local_blk_read_time double precision, OUT local_blk_write_time double precision, OUT temp_blk_read_time double precision, OUT temp_blk_write_time double precision, OUT wal_records bigint, OUT wal_fpi bigint, OUT wal_bytes numeric, OUT jit_functions bigint, OUT jit_generation_time double precision, OUT jit_inlining_count bigint, OUT jit_inlining_time double precision, OUT jit_optimization_count bigint, OUT jit_optimization_time double precision, OUT jit_emission_count bigint, OUT jit_emission_time double precision, OUT jit_deform_count bigint, OUT jit_deform_time double precision, OUT stats_since timestamp with time zone, OUT minmax_stats_since timestamp with time zone) FROM postgres;
GRANT ALL ON FUNCTION extensions.pg_stat_statements(showtext boolean, OUT userid oid, OUT dbid oid, OUT toplevel boolean, OUT queryid bigint, OUT query text, OUT plans bigint, OUT total_plan_time double precision, OUT min_plan_time double precision, OUT max_plan_time double precision, OUT mean_plan_time double precision, OUT stddev_plan_time double precision, OUT calls bigint, OUT total_exec_time double precision, OUT min_exec_time double precision, OUT max_exec_time double precision, OUT mean_exec_time double precision, OUT stddev_exec_time double precision, OUT rows bigint, OUT shared_blks_hit bigint, OUT shared_blks_read bigint, OUT shared_blks_dirtied bigint, OUT shared_blks_written bigint, OUT local_blks_hit bigint, OUT local_blks_read bigint, OUT local_blks_dirtied bigint, OUT local_blks_written bigint, OUT temp_blks_read bigint, OUT temp_blks_written bigint, OUT shared_blk_read_time double precision, OUT shared_blk_write_time double precision, OUT local_blk_read_time double precision, OUT local_blk_write_time double precision, OUT temp_blk_read_time double precision, OUT temp_blk_write_time double precision, OUT wal_records bigint, OUT wal_fpi bigint, OUT wal_bytes numeric, OUT jit_functions bigint, OUT jit_generation_time double precision, OUT jit_inlining_count bigint, OUT jit_inlining_time double precision, OUT jit_optimization_count bigint, OUT jit_optimization_time double precision, OUT jit_emission_count bigint, OUT jit_emission_time double precision, OUT jit_deform_count bigint, OUT jit_deform_time double precision, OUT stats_since timestamp with time zone, OUT minmax_stats_since timestamp with time zone) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pg_stat_statements(showtext boolean, OUT userid oid, OUT dbid oid, OUT toplevel boolean, OUT queryid bigint, OUT query text, OUT plans bigint, OUT total_plan_time double precision, OUT min_plan_time double precision, OUT max_plan_time double precision, OUT mean_plan_time double precision, OUT stddev_plan_time double precision, OUT calls bigint, OUT total_exec_time double precision, OUT min_exec_time double precision, OUT max_exec_time double precision, OUT mean_exec_time double precision, OUT stddev_exec_time double precision, OUT rows bigint, OUT shared_blks_hit bigint, OUT shared_blks_read bigint, OUT shared_blks_dirtied bigint, OUT shared_blks_written bigint, OUT local_blks_hit bigint, OUT local_blks_read bigint, OUT local_blks_dirtied bigint, OUT local_blks_written bigint, OUT temp_blks_read bigint, OUT temp_blks_written bigint, OUT shared_blk_read_time double precision, OUT shared_blk_write_time double precision, OUT local_blk_read_time double precision, OUT local_blk_write_time double precision, OUT temp_blk_read_time double precision, OUT temp_blk_write_time double precision, OUT wal_records bigint, OUT wal_fpi bigint, OUT wal_bytes numeric, OUT jit_functions bigint, OUT jit_generation_time double precision, OUT jit_inlining_count bigint, OUT jit_inlining_time double precision, OUT jit_optimization_count bigint, OUT jit_optimization_time double precision, OUT jit_emission_count bigint, OUT jit_emission_time double precision, OUT jit_deform_count bigint, OUT jit_deform_time double precision, OUT stats_since timestamp with time zone, OUT minmax_stats_since timestamp with time zone) TO dashboard_user;


--
-- Name: FUNCTION pg_stat_statements_info(OUT dealloc bigint, OUT stats_reset timestamp with time zone); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pg_stat_statements_info(OUT dealloc bigint, OUT stats_reset timestamp with time zone) FROM postgres;
GRANT ALL ON FUNCTION extensions.pg_stat_statements_info(OUT dealloc bigint, OUT stats_reset timestamp with time zone) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pg_stat_statements_info(OUT dealloc bigint, OUT stats_reset timestamp with time zone) TO dashboard_user;


--
-- Name: FUNCTION pg_stat_statements_reset(userid oid, dbid oid, queryid bigint, minmax_only boolean); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pg_stat_statements_reset(userid oid, dbid oid, queryid bigint, minmax_only boolean) FROM postgres;
GRANT ALL ON FUNCTION extensions.pg_stat_statements_reset(userid oid, dbid oid, queryid bigint, minmax_only boolean) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pg_stat_statements_reset(userid oid, dbid oid, queryid bigint, minmax_only boolean) TO dashboard_user;


--
-- Name: FUNCTION pgp_armor_headers(text, OUT key text, OUT value text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_armor_headers(text, OUT key text, OUT value text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_armor_headers(text, OUT key text, OUT value text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_armor_headers(text, OUT key text, OUT value text) TO dashboard_user;


--
-- Name: FUNCTION pgp_key_id(bytea); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_key_id(bytea) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_key_id(bytea) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_key_id(bytea) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_decrypt(bytea, bytea); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_decrypt(bytea, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_decrypt(bytea, bytea, text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea, text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea, text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt(bytea, bytea, text, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_decrypt_bytea(bytea, bytea); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_decrypt_bytea(bytea, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_decrypt_bytea(bytea, bytea, text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea, text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea, text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_decrypt_bytea(bytea, bytea, text, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_encrypt(text, bytea); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_encrypt(text, bytea) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_encrypt(text, bytea) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_encrypt(text, bytea) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_encrypt(text, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_encrypt(text, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_encrypt(text, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_encrypt(text, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_encrypt_bytea(bytea, bytea); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_encrypt_bytea(bytea, bytea) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_encrypt_bytea(bytea, bytea) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_encrypt_bytea(bytea, bytea) TO dashboard_user;


--
-- Name: FUNCTION pgp_pub_encrypt_bytea(bytea, bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_pub_encrypt_bytea(bytea, bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_pub_encrypt_bytea(bytea, bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_pub_encrypt_bytea(bytea, bytea, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_sym_decrypt(bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_sym_decrypt(bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_sym_decrypt(bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_sym_decrypt(bytea, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_sym_decrypt(bytea, text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_sym_decrypt(bytea, text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_sym_decrypt(bytea, text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_sym_decrypt(bytea, text, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_sym_decrypt_bytea(bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_sym_decrypt_bytea(bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_sym_decrypt_bytea(bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_sym_decrypt_bytea(bytea, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_sym_decrypt_bytea(bytea, text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_sym_decrypt_bytea(bytea, text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_sym_decrypt_bytea(bytea, text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_sym_decrypt_bytea(bytea, text, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_sym_encrypt(text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_sym_encrypt(text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_sym_encrypt(text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_sym_encrypt(text, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_sym_encrypt(text, text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_sym_encrypt(text, text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_sym_encrypt(text, text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_sym_encrypt(text, text, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_sym_encrypt_bytea(bytea, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_sym_encrypt_bytea(bytea, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_sym_encrypt_bytea(bytea, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_sym_encrypt_bytea(bytea, text) TO dashboard_user;


--
-- Name: FUNCTION pgp_sym_encrypt_bytea(bytea, text, text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.pgp_sym_encrypt_bytea(bytea, text, text) FROM postgres;
GRANT ALL ON FUNCTION extensions.pgp_sym_encrypt_bytea(bytea, text, text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.pgp_sym_encrypt_bytea(bytea, text, text) TO dashboard_user;


--
-- Name: FUNCTION pgrst_ddl_watch(); Type: ACL; Schema: extensions; Owner: supabase_admin
--

GRANT ALL ON FUNCTION extensions.pgrst_ddl_watch() TO postgres WITH GRANT OPTION;


--
-- Name: FUNCTION pgrst_drop_watch(); Type: ACL; Schema: extensions; Owner: supabase_admin
--

GRANT ALL ON FUNCTION extensions.pgrst_drop_watch() TO postgres WITH GRANT OPTION;


--
-- Name: FUNCTION set_graphql_placeholder(); Type: ACL; Schema: extensions; Owner: supabase_admin
--

GRANT ALL ON FUNCTION extensions.set_graphql_placeholder() TO postgres WITH GRANT OPTION;


--
-- Name: FUNCTION uuid_generate_v1(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_generate_v1() FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_generate_v1() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_generate_v1() TO dashboard_user;


--
-- Name: FUNCTION uuid_generate_v1mc(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_generate_v1mc() FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_generate_v1mc() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_generate_v1mc() TO dashboard_user;


--
-- Name: FUNCTION uuid_generate_v3(namespace uuid, name text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_generate_v3(namespace uuid, name text) FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_generate_v3(namespace uuid, name text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_generate_v3(namespace uuid, name text) TO dashboard_user;


--
-- Name: FUNCTION uuid_generate_v4(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_generate_v4() FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_generate_v4() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_generate_v4() TO dashboard_user;


--
-- Name: FUNCTION uuid_generate_v5(namespace uuid, name text); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_generate_v5(namespace uuid, name text) FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_generate_v5(namespace uuid, name text) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_generate_v5(namespace uuid, name text) TO dashboard_user;


--
-- Name: FUNCTION uuid_nil(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_nil() FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_nil() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_nil() TO dashboard_user;


--
-- Name: FUNCTION uuid_ns_dns(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_ns_dns() FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_ns_dns() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_ns_dns() TO dashboard_user;


--
-- Name: FUNCTION uuid_ns_oid(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_ns_oid() FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_ns_oid() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_ns_oid() TO dashboard_user;


--
-- Name: FUNCTION uuid_ns_url(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_ns_url() FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_ns_url() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_ns_url() TO dashboard_user;


--
-- Name: FUNCTION uuid_ns_x500(); Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON FUNCTION extensions.uuid_ns_x500() FROM postgres;
GRANT ALL ON FUNCTION extensions.uuid_ns_x500() TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION extensions.uuid_ns_x500() TO dashboard_user;


--
-- Name: FUNCTION graphql("operationName" text, query text, variables jsonb, extensions jsonb); Type: ACL; Schema: graphql_public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION graphql_public.graphql("operationName" text, query text, variables jsonb, extensions jsonb) TO postgres;
GRANT ALL ON FUNCTION graphql_public.graphql("operationName" text, query text, variables jsonb, extensions jsonb) TO anon;
GRANT ALL ON FUNCTION graphql_public.graphql("operationName" text, query text, variables jsonb, extensions jsonb) TO authenticated;
GRANT ALL ON FUNCTION graphql_public.graphql("operationName" text, query text, variables jsonb, extensions jsonb) TO service_role;


--
-- Name: FUNCTION pg_reload_conf(); Type: ACL; Schema: pg_catalog; Owner: supabase_admin
--

GRANT ALL ON FUNCTION pg_catalog.pg_reload_conf() TO postgres WITH GRANT OPTION;


--
-- Name: FUNCTION get_auth(p_usename text); Type: ACL; Schema: pgbouncer; Owner: supabase_admin
--

REVOKE ALL ON FUNCTION pgbouncer.get_auth(p_usename text) FROM PUBLIC;
GRANT ALL ON FUNCTION pgbouncer.get_auth(p_usename text) TO pgbouncer;


--
-- Name: FUNCTION gin_extract_query_trgm(text, internal, smallint, internal, internal, internal, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gin_extract_query_trgm(text, internal, smallint, internal, internal, internal, internal) TO postgres;
GRANT ALL ON FUNCTION public.gin_extract_query_trgm(text, internal, smallint, internal, internal, internal, internal) TO anon;
GRANT ALL ON FUNCTION public.gin_extract_query_trgm(text, internal, smallint, internal, internal, internal, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gin_extract_query_trgm(text, internal, smallint, internal, internal, internal, internal) TO service_role;


--
-- Name: FUNCTION gin_extract_value_trgm(text, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gin_extract_value_trgm(text, internal) TO postgres;
GRANT ALL ON FUNCTION public.gin_extract_value_trgm(text, internal) TO anon;
GRANT ALL ON FUNCTION public.gin_extract_value_trgm(text, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gin_extract_value_trgm(text, internal) TO service_role;


--
-- Name: FUNCTION gin_trgm_consistent(internal, smallint, text, integer, internal, internal, internal, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gin_trgm_consistent(internal, smallint, text, integer, internal, internal, internal, internal) TO postgres;
GRANT ALL ON FUNCTION public.gin_trgm_consistent(internal, smallint, text, integer, internal, internal, internal, internal) TO anon;
GRANT ALL ON FUNCTION public.gin_trgm_consistent(internal, smallint, text, integer, internal, internal, internal, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gin_trgm_consistent(internal, smallint, text, integer, internal, internal, internal, internal) TO service_role;


--
-- Name: FUNCTION gin_trgm_triconsistent(internal, smallint, text, integer, internal, internal, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gin_trgm_triconsistent(internal, smallint, text, integer, internal, internal, internal) TO postgres;
GRANT ALL ON FUNCTION public.gin_trgm_triconsistent(internal, smallint, text, integer, internal, internal, internal) TO anon;
GRANT ALL ON FUNCTION public.gin_trgm_triconsistent(internal, smallint, text, integer, internal, internal, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gin_trgm_triconsistent(internal, smallint, text, integer, internal, internal, internal) TO service_role;


--
-- Name: FUNCTION gtrgm_compress(internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_compress(internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_compress(internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_compress(internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_compress(internal) TO service_role;


--
-- Name: FUNCTION gtrgm_consistent(internal, text, smallint, oid, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_consistent(internal, text, smallint, oid, internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_consistent(internal, text, smallint, oid, internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_consistent(internal, text, smallint, oid, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_consistent(internal, text, smallint, oid, internal) TO service_role;


--
-- Name: FUNCTION gtrgm_decompress(internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_decompress(internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_decompress(internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_decompress(internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_decompress(internal) TO service_role;


--
-- Name: FUNCTION gtrgm_distance(internal, text, smallint, oid, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_distance(internal, text, smallint, oid, internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_distance(internal, text, smallint, oid, internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_distance(internal, text, smallint, oid, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_distance(internal, text, smallint, oid, internal) TO service_role;


--
-- Name: FUNCTION gtrgm_options(internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_options(internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_options(internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_options(internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_options(internal) TO service_role;


--
-- Name: FUNCTION gtrgm_penalty(internal, internal, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_penalty(internal, internal, internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_penalty(internal, internal, internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_penalty(internal, internal, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_penalty(internal, internal, internal) TO service_role;


--
-- Name: FUNCTION gtrgm_picksplit(internal, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_picksplit(internal, internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_picksplit(internal, internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_picksplit(internal, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_picksplit(internal, internal) TO service_role;


--
-- Name: FUNCTION gtrgm_same(public.gtrgm, public.gtrgm, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_same(public.gtrgm, public.gtrgm, internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_same(public.gtrgm, public.gtrgm, internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_same(public.gtrgm, public.gtrgm, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_same(public.gtrgm, public.gtrgm, internal) TO service_role;


--
-- Name: FUNCTION gtrgm_union(internal, internal); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.gtrgm_union(internal, internal) TO postgres;
GRANT ALL ON FUNCTION public.gtrgm_union(internal, internal) TO anon;
GRANT ALL ON FUNCTION public.gtrgm_union(internal, internal) TO authenticated;
GRANT ALL ON FUNCTION public.gtrgm_union(internal, internal) TO service_role;


--
-- Name: FUNCTION rls_auto_enable(); Type: ACL; Schema: public; Owner: postgres
--

GRANT ALL ON FUNCTION public.rls_auto_enable() TO anon;
GRANT ALL ON FUNCTION public.rls_auto_enable() TO authenticated;
GRANT ALL ON FUNCTION public.rls_auto_enable() TO service_role;


--
-- Name: FUNCTION set_limit(real); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.set_limit(real) TO postgres;
GRANT ALL ON FUNCTION public.set_limit(real) TO anon;
GRANT ALL ON FUNCTION public.set_limit(real) TO authenticated;
GRANT ALL ON FUNCTION public.set_limit(real) TO service_role;


--
-- Name: FUNCTION show_limit(); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.show_limit() TO postgres;
GRANT ALL ON FUNCTION public.show_limit() TO anon;
GRANT ALL ON FUNCTION public.show_limit() TO authenticated;
GRANT ALL ON FUNCTION public.show_limit() TO service_role;


--
-- Name: FUNCTION show_trgm(text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.show_trgm(text) TO postgres;
GRANT ALL ON FUNCTION public.show_trgm(text) TO anon;
GRANT ALL ON FUNCTION public.show_trgm(text) TO authenticated;
GRANT ALL ON FUNCTION public.show_trgm(text) TO service_role;


--
-- Name: FUNCTION similarity(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.similarity(text, text) TO postgres;
GRANT ALL ON FUNCTION public.similarity(text, text) TO anon;
GRANT ALL ON FUNCTION public.similarity(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.similarity(text, text) TO service_role;


--
-- Name: FUNCTION similarity_dist(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.similarity_dist(text, text) TO postgres;
GRANT ALL ON FUNCTION public.similarity_dist(text, text) TO anon;
GRANT ALL ON FUNCTION public.similarity_dist(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.similarity_dist(text, text) TO service_role;


--
-- Name: FUNCTION similarity_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.similarity_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.similarity_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.similarity_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.similarity_op(text, text) TO service_role;


--
-- Name: FUNCTION strict_word_similarity(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.strict_word_similarity(text, text) TO postgres;
GRANT ALL ON FUNCTION public.strict_word_similarity(text, text) TO anon;
GRANT ALL ON FUNCTION public.strict_word_similarity(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.strict_word_similarity(text, text) TO service_role;


--
-- Name: FUNCTION strict_word_similarity_commutator_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.strict_word_similarity_commutator_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.strict_word_similarity_commutator_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.strict_word_similarity_commutator_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.strict_word_similarity_commutator_op(text, text) TO service_role;


--
-- Name: FUNCTION strict_word_similarity_dist_commutator_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.strict_word_similarity_dist_commutator_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.strict_word_similarity_dist_commutator_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.strict_word_similarity_dist_commutator_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.strict_word_similarity_dist_commutator_op(text, text) TO service_role;


--
-- Name: FUNCTION strict_word_similarity_dist_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.strict_word_similarity_dist_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.strict_word_similarity_dist_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.strict_word_similarity_dist_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.strict_word_similarity_dist_op(text, text) TO service_role;


--
-- Name: FUNCTION strict_word_similarity_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.strict_word_similarity_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.strict_word_similarity_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.strict_word_similarity_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.strict_word_similarity_op(text, text) TO service_role;


--
-- Name: FUNCTION word_similarity(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.word_similarity(text, text) TO postgres;
GRANT ALL ON FUNCTION public.word_similarity(text, text) TO anon;
GRANT ALL ON FUNCTION public.word_similarity(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.word_similarity(text, text) TO service_role;


--
-- Name: FUNCTION word_similarity_commutator_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.word_similarity_commutator_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.word_similarity_commutator_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.word_similarity_commutator_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.word_similarity_commutator_op(text, text) TO service_role;


--
-- Name: FUNCTION word_similarity_dist_commutator_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.word_similarity_dist_commutator_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.word_similarity_dist_commutator_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.word_similarity_dist_commutator_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.word_similarity_dist_commutator_op(text, text) TO service_role;


--
-- Name: FUNCTION word_similarity_dist_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.word_similarity_dist_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.word_similarity_dist_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.word_similarity_dist_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.word_similarity_dist_op(text, text) TO service_role;


--
-- Name: FUNCTION word_similarity_op(text, text); Type: ACL; Schema: public; Owner: supabase_admin
--

GRANT ALL ON FUNCTION public.word_similarity_op(text, text) TO postgres;
GRANT ALL ON FUNCTION public.word_similarity_op(text, text) TO anon;
GRANT ALL ON FUNCTION public.word_similarity_op(text, text) TO authenticated;
GRANT ALL ON FUNCTION public.word_similarity_op(text, text) TO service_role;


--
-- Name: FUNCTION _crypto_aead_det_decrypt(message bytea, additional bytea, key_id bigint, context bytea, nonce bytea); Type: ACL; Schema: vault; Owner: supabase_admin
--

GRANT ALL ON FUNCTION vault._crypto_aead_det_decrypt(message bytea, additional bytea, key_id bigint, context bytea, nonce bytea) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION vault._crypto_aead_det_decrypt(message bytea, additional bytea, key_id bigint, context bytea, nonce bytea) TO service_role;


--
-- Name: FUNCTION create_secret(new_secret text, new_name text, new_description text, new_key_id uuid); Type: ACL; Schema: vault; Owner: supabase_admin
--

GRANT ALL ON FUNCTION vault.create_secret(new_secret text, new_name text, new_description text, new_key_id uuid) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION vault.create_secret(new_secret text, new_name text, new_description text, new_key_id uuid) TO service_role;


--
-- Name: FUNCTION update_secret(secret_id uuid, new_secret text, new_name text, new_description text, new_key_id uuid); Type: ACL; Schema: vault; Owner: supabase_admin
--

GRANT ALL ON FUNCTION vault.update_secret(secret_id uuid, new_secret text, new_name text, new_description text, new_key_id uuid) TO postgres WITH GRANT OPTION;
GRANT ALL ON FUNCTION vault.update_secret(secret_id uuid, new_secret text, new_name text, new_description text, new_key_id uuid) TO service_role;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: achievements; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE achievements."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE achievements."Groenhout Kasteel" TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: books; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE books."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE books."Groenhout Kasteel" TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: db_users; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE db_users."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE db_users."Groenhout Kasteel" TO backup_readonly;


--
-- Name: TABLE pg_stat_statements; Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON TABLE extensions.pg_stat_statements FROM postgres;
GRANT ALL ON TABLE extensions.pg_stat_statements TO postgres WITH GRANT OPTION;
GRANT ALL ON TABLE extensions.pg_stat_statements TO dashboard_user;


--
-- Name: TABLE pg_stat_statements_info; Type: ACL; Schema: extensions; Owner: postgres
--

REVOKE ALL ON TABLE extensions.pg_stat_statements_info FROM postgres;
GRANT ALL ON TABLE extensions.pg_stat_statements_info TO postgres WITH GRANT OPTION;
GRANT ALL ON TABLE extensions.pg_stat_statements_info TO dashboard_user;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: genres; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE genres."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE genres."Groenhout Kasteel" TO backup_readonly;


--
-- Name: SEQUENCE "Groenhout Kasteel_id_seq"; Type: ACL; Schema: genres; Owner: postgres
--

GRANT USAGE ON SEQUENCE genres."Groenhout Kasteel_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE genres."Groenhout Kasteel_id_seq" TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: loans; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE loans."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE loans."Groenhout Kasteel" TO backup_readonly;


--
-- Name: SEQUENCE "Groenhout Kasteel_id_seq"; Type: ACL; Schema: loans; Owner: postgres
--

GRANT USAGE ON SEQUENCE loans."Groenhout Kasteel_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE loans."Groenhout Kasteel_id_seq" TO backup_readonly;


--
-- Name: TABLE all_dbs; Type: ACL; Schema: public; Owner: postgres
--

GRANT SELECT,REFERENCES,TRIGGER,MAINTAIN ON TABLE public.all_dbs TO anon;
GRANT SELECT,REFERENCES,TRIGGER,MAINTAIN ON TABLE public.all_dbs TO authenticated;
GRANT ALL ON TABLE public.all_dbs TO service_role;
GRANT SELECT ON TABLE public.all_dbs TO app_role;
GRANT SELECT ON TABLE public.all_dbs TO backup_readonly;


--
-- Name: TABLE demo_books; Type: ACL; Schema: public; Owner: postgres
--

GRANT SELECT,REFERENCES,TRIGGER,MAINTAIN ON TABLE public.demo_books TO anon;
GRANT SELECT,REFERENCES,TRIGGER,MAINTAIN ON TABLE public.demo_books TO authenticated;
GRANT ALL ON TABLE public.demo_books TO service_role;
GRANT SELECT ON TABLE public.demo_books TO app_role;
GRANT SELECT ON TABLE public.demo_books TO backup_readonly;


--
-- Name: TABLE library_sessions; Type: ACL; Schema: public; Owner: postgres
--

GRANT ALL ON TABLE public.library_sessions TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.library_sessions TO app_role;
GRANT SELECT ON TABLE public.library_sessions TO backup_readonly;


--
-- Name: TABLE password_reset_tokens; Type: ACL; Schema: public; Owner: postgres
--

GRANT ALL ON TABLE public.password_reset_tokens TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.password_reset_tokens TO app_role;
GRANT SELECT ON TABLE public.password_reset_tokens TO backup_readonly;


--
-- Name: TABLE verify_links; Type: ACL; Schema: public; Owner: postgres
--

GRANT ALL ON TABLE public.verify_links TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.verify_links TO app_role;
GRANT SELECT ON TABLE public.verify_links TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: reservations; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE reservations."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE reservations."Groenhout Kasteel" TO backup_readonly;


--
-- Name: SEQUENCE "Groenhout Kasteel_id_seq"; Type: ACL; Schema: reservations; Owner: postgres
--

GRANT USAGE ON SEQUENCE reservations."Groenhout Kasteel_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE reservations."Groenhout Kasteel_id_seq" TO backup_readonly;


--
-- Name: TABLE secrets; Type: ACL; Schema: vault; Owner: supabase_admin
--

GRANT SELECT,REFERENCES,DELETE,TRUNCATE ON TABLE vault.secrets TO postgres WITH GRANT OPTION;
GRANT SELECT,DELETE ON TABLE vault.secrets TO service_role;


--
-- Name: TABLE decrypted_secrets; Type: ACL; Schema: vault; Owner: supabase_admin
--

GRANT SELECT,REFERENCES,DELETE,TRUNCATE ON TABLE vault.decrypted_secrets TO postgres WITH GRANT OPTION;
GRANT SELECT,DELETE ON TABLE vault.decrypted_secrets TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: achievements; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA achievements GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: books; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA books GRANT USAGE ON SEQUENCES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: books; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA books GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: db_users; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA db_users GRANT USAGE ON SEQUENCES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: db_users; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA db_users GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: extensions; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA extensions GRANT ALL ON SEQUENCES TO postgres WITH GRANT OPTION;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: extensions; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA extensions GRANT ALL ON FUNCTIONS TO postgres WITH GRANT OPTION;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: extensions; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA extensions GRANT ALL ON TABLES TO postgres WITH GRANT OPTION;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: genres; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA genres GRANT USAGE ON SEQUENCES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: genres; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA genres GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: graphql; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON SEQUENCES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON SEQUENCES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON SEQUENCES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON SEQUENCES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: graphql; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON FUNCTIONS TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON FUNCTIONS TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON FUNCTIONS TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON FUNCTIONS TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: graphql; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON TABLES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql GRANT ALL ON TABLES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: graphql_public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON SEQUENCES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON SEQUENCES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON SEQUENCES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON SEQUENCES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: graphql_public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON FUNCTIONS TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON FUNCTIONS TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON FUNCTIONS TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON FUNCTIONS TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: graphql_public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON TABLES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA graphql_public GRANT ALL ON TABLES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: loans; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA loans GRANT USAGE ON SEQUENCES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: loans; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA loans GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: public; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: public; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: public; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: public; Owner: supabase_admin
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: reservations; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA reservations GRANT USAGE ON SEQUENCES TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: reservations; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA reservations GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;


--
-- Name: ensure_rls; Type: EVENT TRIGGER; Schema: -; Owner: postgres
--

CREATE EVENT TRIGGER ensure_rls ON ddl_command_end
         WHEN TAG IN ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
   EXECUTE FUNCTION public.rls_auto_enable();


ALTER EVENT TRIGGER ensure_rls OWNER TO postgres;

--
-- Name: issue_graphql_placeholder; Type: EVENT TRIGGER; Schema: -; Owner: supabase_admin
--

CREATE EVENT TRIGGER issue_graphql_placeholder ON sql_drop
         WHEN TAG IN ('DROP EXTENSION')
   EXECUTE FUNCTION extensions.set_graphql_placeholder();


ALTER EVENT TRIGGER issue_graphql_placeholder OWNER TO supabase_admin;

--
-- Name: issue_pg_cron_access; Type: EVENT TRIGGER; Schema: -; Owner: supabase_admin
--

CREATE EVENT TRIGGER issue_pg_cron_access ON ddl_command_end
         WHEN TAG IN ('CREATE EXTENSION')
   EXECUTE FUNCTION extensions.grant_pg_cron_access();


ALTER EVENT TRIGGER issue_pg_cron_access OWNER TO supabase_admin;

--
-- Name: issue_pg_graphql_access; Type: EVENT TRIGGER; Schema: -; Owner: supabase_admin
--

CREATE EVENT TRIGGER issue_pg_graphql_access ON ddl_command_end
         WHEN TAG IN ('CREATE EXTENSION')
   EXECUTE FUNCTION extensions.grant_pg_graphql_access();


ALTER EVENT TRIGGER issue_pg_graphql_access OWNER TO supabase_admin;

--
-- Name: issue_pg_net_access; Type: EVENT TRIGGER; Schema: -; Owner: supabase_admin
--

CREATE EVENT TRIGGER issue_pg_net_access ON ddl_command_end
         WHEN TAG IN ('CREATE EXTENSION')
   EXECUTE FUNCTION extensions.grant_pg_net_access();


ALTER EVENT TRIGGER issue_pg_net_access OWNER TO supabase_admin;

--
-- Name: pgrst_ddl_watch; Type: EVENT TRIGGER; Schema: -; Owner: supabase_admin
--

CREATE EVENT TRIGGER pgrst_ddl_watch ON ddl_command_end
   EXECUTE FUNCTION extensions.pgrst_ddl_watch();


ALTER EVENT TRIGGER pgrst_ddl_watch OWNER TO supabase_admin;

--
-- Name: pgrst_drop_watch; Type: EVENT TRIGGER; Schema: -; Owner: supabase_admin
--

CREATE EVENT TRIGGER pgrst_drop_watch ON sql_drop
   EXECUTE FUNCTION extensions.pgrst_drop_watch();


ALTER EVENT TRIGGER pgrst_drop_watch OWNER TO supabase_admin;

--
-- PostgreSQL database dump complete
--

\unrestrict cgCSAeNqaIrGtnwlfVJPLS0UMekEAPnPcLEXgUB8rg8aJcTjUd9eF29RLsxmz3l

