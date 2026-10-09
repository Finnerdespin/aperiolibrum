--
-- PostgreSQL database dump
--

\restrict l3w1yO2amwnbpXcv3a6DkfPwufFWCVfC3fTMnkvzPYB52zUTrFTqN1Lj5iMHuZs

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
-- Name: book_request_votes; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA book_request_votes;


ALTER SCHEMA book_request_votes OWNER TO postgres;

--
-- Name: book_requests; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA book_requests;


ALTER SCHEMA book_requests OWNER TO postgres;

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
-- Name: xp_boosts; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA xp_boosts;


ALTER SCHEMA xp_boosts OWNER TO postgres;

--
-- Name: xp_log; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA xp_log;


ALTER SCHEMA xp_log OWNER TO postgres;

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
    earned_at timestamp with time zone DEFAULT now(),
    xp integer DEFAULT 0 NOT NULL
);

ALTER TABLE ONLY achievements."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE achievements."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: TESTBIB; Type: TABLE; Schema: achievements; Owner: postgres
--

CREATE TABLE achievements."TESTBIB" (
    user_uuid uuid NOT NULL,
    achievement_key text NOT NULL,
    earned_at timestamp with time zone DEFAULT now(),
    xp integer DEFAULT 0 NOT NULL
);

ALTER TABLE ONLY achievements."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE achievements."TESTBIB" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE; Schema: book_request_votes; Owner: postgres
--

CREATE SEQUENCE book_request_votes."Groenhout Kasteel_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE book_request_votes."Groenhout Kasteel_id_seq" OWNER TO postgres;

--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: book_request_votes; Owner: postgres
--

CREATE TABLE book_request_votes."Groenhout Kasteel" (
    id integer DEFAULT nextval('book_request_votes."Groenhout Kasteel_id_seq"'::regclass) NOT NULL,
    request_uuid uuid NOT NULL,
    user_uuid uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

ALTER TABLE ONLY book_request_votes."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE book_request_votes."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE; Schema: book_request_votes; Owner: postgres
--

CREATE SEQUENCE book_request_votes."TESTBIB_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE book_request_votes."TESTBIB_id_seq" OWNER TO postgres;

--
-- Name: TESTBIB; Type: TABLE; Schema: book_request_votes; Owner: postgres
--

CREATE TABLE book_request_votes."TESTBIB" (
    id integer DEFAULT nextval('book_request_votes."TESTBIB_id_seq"'::regclass) NOT NULL,
    request_uuid uuid NOT NULL,
    user_uuid uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

ALTER TABLE ONLY book_request_votes."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE book_request_votes."TESTBIB" OWNER TO postgres;

--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: book_requests; Owner: postgres
--

CREATE TABLE book_requests."Groenhout Kasteel" (
    uuid uuid DEFAULT gen_random_uuid() NOT NULL,
    title text NOT NULL,
    author text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    requested_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT "Groenhout Kasteel_status_check" CHECK ((status = ANY (ARRAY['open'::text, 'gekocht'::text, 'geweigerd'::text])))
);

ALTER TABLE ONLY book_requests."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE book_requests."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: TESTBIB; Type: TABLE; Schema: book_requests; Owner: postgres
--

CREATE TABLE book_requests."TESTBIB" (
    uuid uuid DEFAULT gen_random_uuid() NOT NULL,
    title text NOT NULL,
    author text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    requested_by uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT "TESTBIB_status_check" CHECK ((status = ANY (ARRAY['open'::text, 'gekocht'::text, 'geweigerd'::text])))
);

ALTER TABLE ONLY book_requests."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE book_requests."TESTBIB" OWNER TO postgres;

--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: books; Owner: postgres
--

CREATE TABLE books."Groenhout Kasteel" (
    uuid uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    genre text,
    state text DEFAULT 'available'::text,
    code text,
    created_at timestamp with time zone DEFAULT now(),
    class_name text,
    subject text,
    cover_url text,
    isbn text
);

ALTER TABLE ONLY books."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE books."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: TESTBIB; Type: TABLE; Schema: books; Owner: postgres
--

CREATE TABLE books."TESTBIB" (
    uuid uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    genre text,
    state text DEFAULT 'available'::text,
    code text,
    created_at timestamp with time zone DEFAULT now(),
    class_name text,
    subject text,
    cover_url text,
    isbn text
);

ALTER TABLE ONLY books."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE books."TESTBIB" OWNER TO postgres;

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
    can_report boolean DEFAULT true,
    avatar_url text,
    email_notifications boolean DEFAULT true NOT NULL,
    bio text,
    favorite_book text
);

ALTER TABLE ONLY db_users."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE db_users."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: COLUMN "Groenhout Kasteel".hashed_password; Type: COMMENT; Schema: db_users; Owner: postgres
--

COMMENT ON COLUMN db_users."Groenhout Kasteel".hashed_password IS '[SENSITIVE]';


--
-- Name: TESTBIB; Type: TABLE; Schema: db_users; Owner: postgres
--

CREATE TABLE db_users."TESTBIB" (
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
    can_report boolean DEFAULT true,
    avatar_url text,
    email_notifications boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    email text,
    is_beta_tester boolean DEFAULT false,
    login_code text,
    login_code_ip text,
    login_code_expires_at timestamp with time zone,
    failed_login_attempts integer DEFAULT 0,
    locked_until timestamp with time zone,
    bio text,
    favorite_book text
);

ALTER TABLE ONLY db_users."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE db_users."TESTBIB" OWNER TO postgres;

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
-- Name: TESTBIB; Type: TABLE; Schema: genres; Owner: postgres
--

CREATE TABLE genres."TESTBIB" (
    id integer NOT NULL,
    name text NOT NULL,
    code text,
    number_of_books integer DEFAULT 0
);

ALTER TABLE ONLY genres."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE genres."TESTBIB" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE; Schema: genres; Owner: postgres
--

CREATE SEQUENCE genres."TESTBIB_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE genres."TESTBIB_id_seq" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE OWNED BY; Schema: genres; Owner: postgres
--

ALTER SEQUENCE genres."TESTBIB_id_seq" OWNED BY genres."TESTBIB".id;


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
    overdue_notified_at timestamp without time zone,
    class_name text,
    subject text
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
-- Name: TESTBIB; Type: TABLE; Schema: loans; Owner: postgres
--

CREATE TABLE loans."TESTBIB" (
    id integer NOT NULL,
    book_uuid uuid NOT NULL,
    user_uuid uuid NOT NULL,
    loaned_at timestamp with time zone DEFAULT now(),
    due_date date,
    returned_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now(),
    class_name text,
    subject text
);

ALTER TABLE ONLY loans."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE loans."TESTBIB" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE; Schema: loans; Owner: postgres
--

CREATE SEQUENCE loans."TESTBIB_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE loans."TESTBIB_id_seq" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE OWNED BY; Schema: loans; Owner: postgres
--

ALTER SEQUENCE loans."TESTBIB_id_seq" OWNED BY loans."TESTBIB".id;


--
-- Name: all_dbs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.all_dbs (
    name_db text NOT NULL,
    discord_webhook text,
    book_code_system text DEFAULT 'genre'::text,
    book_code_custom_prefix text,
    email_suffix text,
    hidden boolean DEFAULT false NOT NULL,
    beta_always_on boolean DEFAULT false NOT NULL,
    subscription text DEFAULT 'starter'::text NOT NULL,
    CONSTRAINT all_dbs_subscription_check CHECK ((subscription = ANY (ARRAY['starter'::text, 'pro'::text, 'ultra'::text])))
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
-- Name: subscription_features; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.subscription_features (
    feature text NOT NULL,
    display_name text NOT NULL
);


ALTER TABLE public.subscription_features OWNER TO postgres;

--
-- Name: subscriptions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.subscriptions (
    tier text NOT NULL,
    boeken boolean NOT NULL,
    uitleningen boolean NOT NULL,
    leden boolean NOT NULL,
    reserveringen boolean NOT NULL,
    statistieken boolean NOT NULL,
    exports boolean NOT NULL,
    "e-mail_meldingen" boolean NOT NULL,
    discord boolean NOT NULL,
    prestaties boolean NOT NULL,
    monthly_pricing numeric(10,2) DEFAULT 0 NOT NULL,
    yearly_pricing numeric(10,2) DEFAULT 0 NOT NULL,
    boek_aanvragen boolean DEFAULT false NOT NULL
);


ALTER TABLE public.subscriptions OWNER TO postgres;

--
-- Name: COLUMN subscriptions.tier; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.tier IS 'Abonnement';


--
-- Name: COLUMN subscriptions.boeken; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.boeken IS 'Boeken';


--
-- Name: COLUMN subscriptions.uitleningen; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.uitleningen IS 'Uitleningen';


--
-- Name: COLUMN subscriptions.leden; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.leden IS 'Leden';


--
-- Name: COLUMN subscriptions.reserveringen; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.reserveringen IS 'Reserveringen';


--
-- Name: COLUMN subscriptions.statistieken; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.statistieken IS 'Statistieken';


--
-- Name: COLUMN subscriptions.exports; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.exports IS 'Exports';


--
-- Name: COLUMN subscriptions."e-mail_meldingen"; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions."e-mail_meldingen" IS 'E-mailmeldingen';


--
-- Name: COLUMN subscriptions.discord; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.discord IS 'Discord';


--
-- Name: COLUMN subscriptions.prestaties; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.prestaties IS 'Prestaties';


--
-- Name: COLUMN subscriptions.boek_aanvragen; Type: COMMENT; Schema: public; Owner: postgres
--

COMMENT ON COLUMN public.subscriptions.boek_aanvragen IS 'Boek aanvragen';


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
    expires_at timestamp with time zone,
    class_name text,
    subject text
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
-- Name: TESTBIB; Type: TABLE; Schema: reservations; Owner: postgres
--

CREATE TABLE reservations."TESTBIB" (
    id integer NOT NULL,
    book_uuid uuid NOT NULL,
    user_uuid uuid NOT NULL,
    status text DEFAULT 'active'::text,
    reserved_at timestamp with time zone DEFAULT now(),
    expires_at timestamp with time zone,
    class_name text,
    subject text
);

ALTER TABLE ONLY reservations."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE reservations."TESTBIB" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE; Schema: reservations; Owner: postgres
--

CREATE SEQUENCE reservations."TESTBIB_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE reservations."TESTBIB_id_seq" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE OWNED BY; Schema: reservations; Owner: postgres
--

ALTER SEQUENCE reservations."TESTBIB_id_seq" OWNED BY reservations."TESTBIB".id;


--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: xp_boosts; Owner: postgres
--

CREATE TABLE xp_boosts."Groenhout Kasteel" (
    id integer NOT NULL,
    user_uuid uuid NOT NULL,
    multiplier integer NOT NULL,
    source text,
    expires_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);

ALTER TABLE ONLY xp_boosts."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE xp_boosts."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE; Schema: xp_boosts; Owner: postgres
--

CREATE SEQUENCE xp_boosts."Groenhout Kasteel_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE xp_boosts."Groenhout Kasteel_id_seq" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE OWNED BY; Schema: xp_boosts; Owner: postgres
--

ALTER SEQUENCE xp_boosts."Groenhout Kasteel_id_seq" OWNED BY xp_boosts."Groenhout Kasteel".id;


--
-- Name: TESTBIB; Type: TABLE; Schema: xp_boosts; Owner: postgres
--

CREATE TABLE xp_boosts."TESTBIB" (
    id integer NOT NULL,
    user_uuid uuid NOT NULL,
    multiplier integer NOT NULL,
    source text,
    expires_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);

ALTER TABLE ONLY xp_boosts."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE xp_boosts."TESTBIB" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE; Schema: xp_boosts; Owner: postgres
--

CREATE SEQUENCE xp_boosts."TESTBIB_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE xp_boosts."TESTBIB_id_seq" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE OWNED BY; Schema: xp_boosts; Owner: postgres
--

ALTER SEQUENCE xp_boosts."TESTBIB_id_seq" OWNED BY xp_boosts."TESTBIB".id;


--
-- Name: Groenhout Kasteel; Type: TABLE; Schema: xp_log; Owner: postgres
--

CREATE TABLE xp_log."Groenhout Kasteel" (
    id integer NOT NULL,
    user_uuid uuid NOT NULL,
    amount integer NOT NULL,
    reason text,
    created_at timestamp with time zone DEFAULT now()
);

ALTER TABLE ONLY xp_log."Groenhout Kasteel" FORCE ROW LEVEL SECURITY;


ALTER TABLE xp_log."Groenhout Kasteel" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE; Schema: xp_log; Owner: postgres
--

CREATE SEQUENCE xp_log."Groenhout Kasteel_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE xp_log."Groenhout Kasteel_id_seq" OWNER TO postgres;

--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE OWNED BY; Schema: xp_log; Owner: postgres
--

ALTER SEQUENCE xp_log."Groenhout Kasteel_id_seq" OWNED BY xp_log."Groenhout Kasteel".id;


--
-- Name: TESTBIB; Type: TABLE; Schema: xp_log; Owner: postgres
--

CREATE TABLE xp_log."TESTBIB" (
    id integer NOT NULL,
    user_uuid uuid NOT NULL,
    amount integer NOT NULL,
    reason text,
    created_at timestamp with time zone DEFAULT now()
);

ALTER TABLE ONLY xp_log."TESTBIB" FORCE ROW LEVEL SECURITY;


ALTER TABLE xp_log."TESTBIB" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE; Schema: xp_log; Owner: postgres
--

CREATE SEQUENCE xp_log."TESTBIB_id_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE xp_log."TESTBIB_id_seq" OWNER TO postgres;

--
-- Name: TESTBIB_id_seq; Type: SEQUENCE OWNED BY; Schema: xp_log; Owner: postgres
--

ALTER SEQUENCE xp_log."TESTBIB_id_seq" OWNED BY xp_log."TESTBIB".id;


--
-- Name: Groenhout Kasteel id; Type: DEFAULT; Schema: genres; Owner: postgres
--

ALTER TABLE ONLY genres."Groenhout Kasteel" ALTER COLUMN id SET DEFAULT nextval('genres."Groenhout Kasteel_id_seq"'::regclass);


--
-- Name: TESTBIB id; Type: DEFAULT; Schema: genres; Owner: postgres
--

ALTER TABLE ONLY genres."TESTBIB" ALTER COLUMN id SET DEFAULT nextval('genres."TESTBIB_id_seq"'::regclass);


--
-- Name: Groenhout Kasteel id; Type: DEFAULT; Schema: loans; Owner: postgres
--

ALTER TABLE ONLY loans."Groenhout Kasteel" ALTER COLUMN id SET DEFAULT nextval('loans."Groenhout Kasteel_id_seq"'::regclass);


--
-- Name: TESTBIB id; Type: DEFAULT; Schema: loans; Owner: postgres
--

ALTER TABLE ONLY loans."TESTBIB" ALTER COLUMN id SET DEFAULT nextval('loans."TESTBIB_id_seq"'::regclass);


--
-- Name: Groenhout Kasteel id; Type: DEFAULT; Schema: reservations; Owner: postgres
--

ALTER TABLE ONLY reservations."Groenhout Kasteel" ALTER COLUMN id SET DEFAULT nextval('reservations."Groenhout Kasteel_id_seq"'::regclass);


--
-- Name: TESTBIB id; Type: DEFAULT; Schema: reservations; Owner: postgres
--

ALTER TABLE ONLY reservations."TESTBIB" ALTER COLUMN id SET DEFAULT nextval('reservations."TESTBIB_id_seq"'::regclass);


--
-- Name: Groenhout Kasteel id; Type: DEFAULT; Schema: xp_boosts; Owner: postgres
--

ALTER TABLE ONLY xp_boosts."Groenhout Kasteel" ALTER COLUMN id SET DEFAULT nextval('xp_boosts."Groenhout Kasteel_id_seq"'::regclass);


--
-- Name: TESTBIB id; Type: DEFAULT; Schema: xp_boosts; Owner: postgres
--

ALTER TABLE ONLY xp_boosts."TESTBIB" ALTER COLUMN id SET DEFAULT nextval('xp_boosts."TESTBIB_id_seq"'::regclass);


--
-- Name: Groenhout Kasteel id; Type: DEFAULT; Schema: xp_log; Owner: postgres
--

ALTER TABLE ONLY xp_log."Groenhout Kasteel" ALTER COLUMN id SET DEFAULT nextval('xp_log."Groenhout Kasteel_id_seq"'::regclass);


--
-- Name: TESTBIB id; Type: DEFAULT; Schema: xp_log; Owner: postgres
--

ALTER TABLE ONLY xp_log."TESTBIB" ALTER COLUMN id SET DEFAULT nextval('xp_log."TESTBIB_id_seq"'::regclass);


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: achievements; Owner: postgres
--

COPY achievements."Groenhout Kasteel" (user_uuid, achievement_key, earned_at, xp) FROM stdin;
594e6b0b-0ac7-4356-9678-0c4966efff8b	first_return	2026-09-13 10:21:56.610157+00	0
594e6b0b-0ac7-4356-9678-0c4966efff8b	five_reservations	2026-09-13 10:21:59.126098+00	0
594e6b0b-0ac7-4356-9678-0c4966efff8b	first_loan	2026-09-13 10:21:39.316017+00	20
594e6b0b-0ac7-4356-9678-0c4966efff8b	first_reservation	2026-09-13 10:21:40.876085+00	20
594e6b0b-0ac7-4356-9678-0c4966efff8b	five_loans	2026-09-13 10:21:52.802892+00	35
594e6b0b-0ac7-4356-9678-0c4966efff8b	ten_loans	2026-09-13 10:21:54.362006+00	50
594e6b0b-0ac7-4356-9678-0c4966efff8b	star_collector	2026-09-13 10:21:37.42993+00	40
594e6b0b-0ac7-4356-9678-0c4966efff8b	welcome	2026-09-13 10:43:35.114709+00	10
594e6b0b-0ac7-4356-9678-0c4966efff8b	three_loans	2026-09-13 10:43:35.234576+00	25
594e6b0b-0ac7-4356-9678-0c4966efff8b	twenty_five_loans	2026-09-13 13:35:00.129209+00	75
5bd325f0-8cd6-4cb5-b1d0-9e730ab2db1f	welcome	2026-09-22 11:20:31.937225+00	10
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: achievements; Owner: postgres
--

COPY achievements."TESTBIB" (user_uuid, achievement_key, earned_at, xp) FROM stdin;
f15fb081-6770-4360-8476-79cae52f5b72	welcome	2026-09-14 17:48:13.048028+00	10
fb8fd415-7465-4a24-8cd4-43e1f7e3faf2	welcome	2026-09-14 18:08:01.49634+00	10
5c768e56-617c-49ce-9476-39f5369b8a08	welcome	2026-09-14 18:10:14.152219+00	10
0662cd1e-c0f8-4710-9d69-97f8c77fb0be	welcome	2026-09-14 18:13:07.570353+00	10
594e6b0b-0ac7-4356-9678-0c4966efff8b	welcome	2026-09-16 11:28:58.256944+00	10
fe597972-0f77-4a5f-95ff-238ef490abb5	welcome	2026-09-16 11:30:37.413584+00	10
97b2d359-d0b2-4744-91ef-b422240b3a3f	welcome	2026-09-16 11:41:58.560058+00	10
97b2d359-d0b2-4744-91ef-b422240b3a3f	first_loan	2026-09-16 11:42:28.955734+00	20
97b2d359-d0b2-4744-91ef-b422240b3a3f	first_reservation	2026-09-16 15:22:54.888839+00	20
97b2d359-d0b2-4744-91ef-b422240b3a3f	first_return	2026-09-16 15:23:02.198179+00	20
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: book_request_votes; Owner: postgres
--

COPY book_request_votes."Groenhout Kasteel" (id, request_uuid, user_uuid, created_at) FROM stdin;
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: book_request_votes; Owner: postgres
--

COPY book_request_votes."TESTBIB" (id, request_uuid, user_uuid, created_at) FROM stdin;
5	c11ef6ae-890a-44aa-91d9-887cf7a08eff	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-24 10:41:34.310099+00
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: book_requests; Owner: postgres
--

COPY book_requests."Groenhout Kasteel" (uuid, title, author, status, requested_by, created_at) FROM stdin;
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: book_requests; Owner: postgres
--

COPY book_requests."TESTBIB" (uuid, title, author, status, requested_by, created_at) FROM stdin;
c11ef6ae-890a-44aa-91d9-887cf7a08eff	jh	yy	gekocht	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-24 10:41:23.735807+00
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: books; Owner: postgres
--

COPY books."Groenhout Kasteel" (uuid, name, genre, state, code, created_at, class_name, subject, cover_url, isbn) FROM stdin;
e7cf7c3b-df17-4792-b2de-b39a4bcab496	Harry Potter en de orde van de Feniks	FFA (Fictie Fantasie)	available	FFA10	2026-09-18 11:15:59.363044+00	\N	\N	\N	\N
0ef7f3ce-f35e-4f30-a053-add4be0d07a7	Shabanu	FFA (Fictie Fantasie)	available	FFA21	2026-09-18 11:16:47.2776+00	\N	\N	\N	\N
4fa3514a-7bab-4c4b-81aa-6906bddf2f6d	De geheimen van de Wolven	FFA (Fictie Fantasie)	available	FFA7	2026-09-18 11:17:48.497477+00	\N	\N	\N	\N
eef2ebe3-da4e-4ebf-8c5c-f9a9361b2656	Tibor: Vlucht naar vrijheid	FFA (Fictie Fantasie)	available	FFA4	2026-09-18 11:18:29.936977+00	\N	\N	\N	\N
dd0e5156-1b6b-4b69-a177-c23689185c2d	De kleine Prins	FFA (Fictie Fantasie)	available	FFA14	2026-09-18 11:18:54.986684+00	\N	\N	\N	\N
5853c5f8-8616-4f44-a927-a84237f88597	Madame Bovary	NFG (Non Fictie Geschiedenis)	available	NFG10	2026-09-24 10:58:35.321729+00	\N	\N	\N	\N
d91a0963-f5cf-4178-8826-2996a5a31800	De Honden van Aktaioon	FFA (Fictie Fantasie)	available	FFA24	2026-09-18 11:20:23.57931+00	\N	\N	\N	\N
8f3c4eb5-1369-494e-a9a2-79e3e14ab4fc	Nachtwild	FFA (Fictie Fantasie)	available	FFA23	2026-09-18 11:21:15.71467+00	\N	\N	\N	\N
bf7abbbd-e5c4-4fc4-9c51-adb9cf4d69b9	De laatste zes	FFA (Fictie Fantasie)	available	FFA27	2026-09-18 11:21:43.22238+00	\N	\N	\N	\N
b1091831-5588-480a-85e4-607975e170d9	Witches Abroad	FFA (Fictie Fantasie)	available	FFA22	2026-09-18 11:22:35.087916+00	\N	\N	\N	\N
7f6fc2c2-44b7-4b92-9cc5-7620935dbb18	The Fifth Elephant	FFA (Fictie Fantasie)	available	FFA20	2026-09-18 11:23:05.5167+00	\N	\N	\N	\N
dcaec143-0d72-43cf-8422-9ee1dc1c0b20	Hogfather	FFA (Fictie Fantasie)	available	FFA28	2026-09-18 11:23:26.584111+00	\N	\N	\N	\N
caed131a-62c4-453e-94d2-b69f96ce633a	Belladonna	NFP (Non Fictie Psychologie)	available	NFP20	2026-09-25 11:00:08.555377+00	\N	\N	\N	\N
e12d3283-78cd-4585-9370-09a7a34a4782	The Wee Free Men	FFA (Fictie Fantasie)	available	FFA18	2026-09-18 11:24:31.782703+00	\N	\N	\N	\N
9ff503a4-b5f2-4268-ae7b-9883a331755a	De brief voor de Koning	FFA (Fictie Fantasie)	available	FFA2	2026-09-18 11:19:46.370167+00	\N	\N	\N	\N
cedea886-8314-4078-854a-c2fc87d1686d	In mijn kop staat alles op zijn hoofd	FFA (Fictie Fantasie)	available	FFA25	2026-09-24 10:46:46.186194+00	\N	\N	\N	\N
c00f5846-1aff-4cc3-b552-6f030f2b1bb3	Storm	FFA (Fictie Fantasie)	available	FFA26	2026-09-24 10:47:20.629945+00	\N	\N	\N	\N
7f3002e9-a241-4735-ab01-d3b0fa6069a4	Harry Potter en de Relieken van de Dood	FFA (Fictie Fantasie)	available	FFA3	2026-09-24 10:48:40.898919+00	\N	\N	\N	\N
72aed68b-db2c-4e85-88c2-c82f27e8c85d	Harry Potter en de Relieken van de Dood	FFA (Fictie Fantasie)	available	FFA12	2026-09-24 10:49:19.100312+00	\N	\N	\N	\N
70eb32eb-bb60-4a80-a275-4a7f75e33ffd	De bavianenkoning	NFG (Non Fictie Geschiedenis)	available	NFG11	2026-09-24 11:13:02.97493+00	\N	\N	\N	\N
8f561846-a530-4d91-bc51-00987502ff2f	De torens van Februari	FSF (Fictie Science Fiction)	available	FSF4	2026-09-24 11:13:28.081032+00	\N	\N	\N	\N
a6b2fa55-fdb8-4d5d-9850-81c1e6d3d2a2	Coriolis, de Stormplaneet	FSF (Fictie Science Fiction)	available	FSF5	2026-09-24 11:14:09.737684+00	\N	\N	\N	\N
d176a2dd-56e9-4172-8ebe-7e311175f6ed	Nacht	NFO (Non Fictie Poëzie)	available	NFO4	2026-09-24 11:14:29.698214+00	\N	\N	\N	\N
8e07f31c-fdf1-44f8-b13a-d99da440c03c	Kleur	NFO (Non Fictie Poëzie)	available	NFO2	2026-09-24 11:15:20.304305+00	\N	\N	\N	\N
07546528-e8db-4d22-9692-443548a67bea	A History of Europe in the Modern World	NFG (Non Fictie Geschiedenis)	available	NFG4	2026-09-24 10:52:32.002665+00	\N	\N	\N	\N
ce3b5104-4aab-41f3-8a08-3670b9d59529	Beelden van een Verdwijnend Ras	NFG (Non Fictie Geschiedenis)	available	NFG5	2026-09-24 10:53:35.020928+00	\N	\N	\N	\N
54e3b7aa-2fac-47ff-a551-eaa9aefdffe4	Mohammed	NFG (Non Fictie Geschiedenis)	available	NFG9	2026-09-24 10:55:46.235251+00	\N	\N	\N	\N
975df918-544c-4a5f-97b2-6275b2066cf5	Native American Portraits	NFG (Non Fictie Geschiedenis)	available	NFG7	2026-09-24 10:56:21.938226+00	\N	\N	\N	\N
7659a1d8-c2ad-47c5-90b7-0ded3ae2eaec	The Life and Art of the North American Indian	NFG (Non Fictie Geschiedenis)	available	NFG8	2026-09-24 10:57:49.650981+00	\N	\N	\N	\N
43b12f8f-8381-4bd3-8cb4-f91727d83398	Mosje en Reizele	NFG (Non Fictie Geschiedenis)	available	NFG3	2026-09-24 11:16:46.766341+00	\N	\N	\N	\N
c47673cc-f1ee-49a2-aa50-c6dcefbb65e6	Roest	FSF (Fictie Science Fiction)	available	FSF1	2026-09-24 11:17:14.127083+00	\N	\N	\N	\N
c1d91864-fdb4-4b28-b8de-cb4621899f25	Straks doet het geen pijn meer	NFP (Non Fictie Psychologie)	available	NFP16	2026-09-24 11:17:58.39889+00	\N	\N	\N	\N
a5801140-8a51-4bb3-bf54-0621450ad554	Anna was hier	NFP (Non Fictie Psychologie)	available	NFP8	2026-09-24 11:18:29.226921+00	\N	\N	\N	\N
3b999784-a1bc-4aa9-8d96-d7be43249764	Kinderen van de Weg	NFP (Non Fictie Psychologie)	available	NFP6	2026-09-24 11:18:59.236444+00	\N	\N	\N	\N
437a565c-4fa2-4496-95b2-9427606cf842	Voorbij de Blauwe Lucht	NFP (Non Fictie Psychologie)	available	NFP9	2026-09-24 11:19:38.913638+00	\N	\N	\N	\N
674415cd-ccf9-4330-8c41-01a6ed0b4c03	Hartslag	NFP (Non Fictie Psychologie)	available	NFP12	2026-09-24 11:20:38.388377+00	\N	\N	\N	\N
6fdf4d5e-aec6-4d61-84d7-6500f3bbda49	Land zonder Grote Mensen	NFP (Non Fictie Psychologie)	available	NFP13	2026-09-24 11:21:08.029719+00	\N	\N	\N	\N
72edad2b-7e23-4c2e-9796-73925e4b0c08	Zielen	NFP (Non Fictie Psychologie)	available	NFP19	2026-09-24 11:21:47.909956+00	\N	\N	\N	\N
c8652fa5-4a91-4c72-ac59-1d564050ee56	De bewoonde wereld	NFP (Non Fictie Psychologie)	available	NFP14	2026-09-24 11:22:15.749022+00	\N	\N	\N	\N
fab01e00-7b62-4444-b798-29fbec862671	Morgen ben ik beter	NFP (Non Fictie Psychologie)	available	NFP15	2026-09-24 11:22:45.045888+00	\N	\N	\N	\N
c5ee12c3-df86-48b8-a1fc-9843ff3f64de	Mort	FFA (Fictie Fantasie)	available	FFA19	2026-09-18 11:23:49.86737+00	\N	\N	\N	\N
67dc4970-bea3-4969-a191-58d09245e173	Vreugedevuur	NFP (Non Fictie Psychologie)	available	NFP21	2026-09-25 10:59:19.149598+00	\N	\N	\N	\N
40a1106f-fa9f-4d43-8ea9-18a4b3897c1d	Niets is wat het lijkt	NFP (Non Fictie Psychologie)	available	NFP19	2026-09-25 11:00:36.027847+00	\N	\N	\N	\N
5c5d8b42-279a-4dad-953e-4bdf76f86458	De jacht op de andere sexe	NFP (Non Fictie Psychologie)	available	NFP15	2026-09-25 11:01:14.929629+00	\N	\N	\N	\N
8f2e0aff-5394-4a2a-a519-77a5e4ff45db	Diagnose ADHD	NFP (Non Fictie Psychologie)	available	NFP17	2026-09-25 11:01:51.810429+00	\N	\N	\N	\N
8e75f3f4-2856-4399-a26d-ddb643af371b	Wolken en een beetje regen	NFP (Non Fictie Psychologie)	available	NFP5	2026-09-25 11:03:28.804627+00	\N	\N	\N	\N
ee3385cc-ca22-45c1-878b-28cbeef39c00	Wolken en een beetje regen	NFP (Non Fictie Psychologie)	available	NFP3	2026-09-25 11:04:08.527155+00	\N	\N	\N	\N
c7c44ba0-676c-4ba1-89c3-cef295f578cb	Wolken en een beetje regen	NFP (Non Fictie Psychologie)	available	NFP4	2026-09-25 11:04:35.669542+00	\N	\N	\N	\N
be554c3f-3091-4ff1-a3e2-93fe0270e432	Ancient Greece	NFC (Non Fictie Cultuur)	available	NFC10	2026-09-25 11:06:28.079189+00	\N	\N	\N	\N
82aebf8f-04f6-42f8-8e0c-e62b8ba80eba	The Light Fantastic	NFC (Non Fictie Cultuur)	available	NFC2	2026-09-25 11:07:03.30641+00	\N	\N	\N	\N
11c945cf-50d1-4609-89f3-38e34eb2dd96	Tallinn	NFC (Non Fictie Cultuur)	available	NFC1	2026-09-25 11:07:55.108811+00	\N	\N	\N	\N
2bf43731-8496-49f1-a6c8-dc69e652b536	A Reader in the Anthropology of Religion	NFC (Non Fictie Cultuur)	available	NFC3	2026-09-25 11:08:42.123705+00	\N	\N	\N	\N
3a6ed6e4-73b8-42d7-8ab0-5f353097d3c4	De Hermitage	NFC (Non Fictie Cultuur)	available	NFC8	2026-09-25 11:09:25.627628+00	\N	\N	\N	\N
9b4b8301-afdd-4a8a-8e6d-09fcc8dfc99b	Ik ga naar China en ik neem mee...	NFC (Non Fictie Cultuur)	available	NFC7	2026-09-25 11:09:53.052051+00	\N	\N	\N	\N
6092f188-33cd-493c-8ae9-27599ebdc62d	Dwalen door Antwerpen	NFC (Non Fictie Cultuur)	available	NFC6	2026-09-25 11:14:41.362385+00	\N	\N	\N	\N
0a996b37-e465-439b-854c-46e60e845770	100 bouwkundige en natuurlijke monumenten	NFC (Non Fictie Cultuur)	available	NFC5	2026-09-25 11:16:27.871758+00	\N	\N	\N	\N
4aadc4d1-c656-4f5d-9a0c-ebe80195ffde	Native American Art	NFC (Non Fictie Cultuur)	available	NFC6	2026-09-25 11:17:46.992643+00	\N	\N	\N	\N
3369c6c3-551f-4451-bec1-128cfa6781dc	Hedendaagse architectuur in België	NFC (Non Fictie Cultuur)	available	NFC12	2026-09-25 11:23:44.617547+00	\N	\N	\N	\N
adaf5564-a64a-4ae4-a83c-d6621c986bba	The Classical Tradition	NFC (Non Fictie Cultuur)	available	NFC11	2026-09-25 11:24:25.949925+00	\N	\N	\N	\N
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: books; Owner: postgres
--

COPY books."TESTBIB" (uuid, name, genre, state, code, created_at, class_name, subject, cover_url, isbn) FROM stdin;
b6f7f058-0cc5-4e1c-bb28-6068027aa5ec	Test	\N	available	\N	2026-09-16 11:42:17.423512+00	\N	\N	\N	\N
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: db_users; Owner: postgres
--

COPY db_users."Groenhout Kasteel" (uuid, first_name, middle_name, last_name, code, role, use_password, hashed_password, first_login_done, first_login_code, first_login_code_ip, first_login_code_expires, missed_reservations, created_at, email, is_beta_tester, login_code, login_code_ip, login_code_expires_at, failed_login_attempts, locked_until, can_report, avatar_url, email_notifications, bio, favorite_book) FROM stdin;
594e6b0b-0ac7-4356-9678-0c4966efff8b	Finn	\N	Rijnhout	FR1	super_owner	t	$2b$12$BKLFXbPOTCuKX9SBQmsZHunXL/l04vBvevMexd4EPBE2dHou/zwpm	t	\N	\N	\N	1	2026-08-25 09:27:53.401666+00	finn.rijnhout@gmail.com	t	\N	\N	\N	0	\N	t	https://xhtjlqvyueqtfcodcptp.supabase.co/storage/v1/object/public/profile_pictures/594e6b0b-0ac7-4356-9678-0c4966efff8b	t	Ik ben je moeder	\N
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: db_users; Owner: postgres
--

COPY db_users."TESTBIB" (uuid, first_name, middle_name, last_name, code, role, use_password, hashed_password, first_login_done, first_login_code, first_login_code_ip, first_login_code_expires, missed_reservations, can_report, avatar_url, email_notifications, created_at, email, is_beta_tester, login_code, login_code_ip, login_code_expires_at, failed_login_attempts, locked_until, bio, favorite_book) FROM stdin;
594e6b0b-0ac7-4356-9678-0c4966efff8b	Finn	\N	Rijnhout	FR1	super_owner	t	$2b$12$BKLFXbPOTCuKX9SBQmsZHunXL/l04vBvevMexd4EPBE2dHou/zwpm	t	\N	\N	\N	1	t	https://xhtjlqvyueqtfcodcptp.supabase.co/storage/v1/object/public/profile_pictures/594e6b0b-0ac7-4356-9678-0c4966efff8b	f	2026-08-25 09:27:53.401666+00	finn.rijnhout@gmail.com	t	\N	\N	\N	0	\N	\N	\N
97b2d359-d0b2-4744-91ef-b422240b3a3f	Jantje	\N	De Leerkracht	JD1	leerkracht	t	$2b$12$12pDg94T/TSLqYQVQJ77B.7M172zUqVD6/ay7qBFQcLpeQDkfn9ZK	t	\N	\N	\N	0	t	\N	t	2026-09-16 11:29:56.64061+00	finn.rijnhout+1@gmail.com	f	\N	\N	\N	0	\N	\N	\N
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: genres; Owner: postgres
--

COPY genres."Groenhout Kasteel" (id, name, code, number_of_books) FROM stdin;
3	FTH (Fictie Thriller)	FTH	19
4	FHR (Historische Roman)	FHR	16
5	FAV (Fictie Avontuur)	FAV	33
6	FVR (Fictie Vrienden)	FVR	23
12	NFF (Non Fictie Filosofie)	NFF	2
13	NFT (Non Fictie Talen)	NFT	1
14	NFW (Non Fictie Wetenschappen)	NFW	1
10	NFP (Non Fictie Psychologie)	NFP	22
9	NFC (Non Fictie Cultuur)	NFC	18
2	FFA (Fictie Fantasie)	FFA	37
1	FRO (Fictie Roman)	FRO	52
7	NFO (Non Fictie Poëzie)	NFO	6
8	NFG (Non Fictie Geschiedenis)	NFG	11
11	FSF (Fictie Science Fiction)	FSF	7
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: genres; Owner: postgres
--

COPY genres."TESTBIB" (id, name, code, number_of_books) FROM stdin;
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: loans; Owner: postgres
--

COPY loans."Groenhout Kasteel" (id, book_uuid, user_uuid, loaned_at, due_date, returned_at, created_at, overdue_notified_at, class_name, subject) FROM stdin;
50	904b78dd-e4be-41df-827e-95fd3abda0fe	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-13 13:35:35.1212+00	2026-10-04	2026-09-13 13:36:02.622777+00	2026-09-13 13:35:35.1212+00	\N	\N	\N
2	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-08-27 18:54:20.88025+00	2026-09-17	2026-08-27 18:54:32.703003+00	2026-08-27 18:54:20.88025+00	\N	\N	\N
12	cc251e88-1c8b-4a2e-841d-c0504912ee35	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-13 09:51:21.254016+00	2026-10-04	2026-09-13 13:36:09.068865+00	2026-09-13 09:51:21.254016+00	\N	\N	\N
3	3af8760d-279e-4a53-b700-b6b79f2ffcea	e4a86165-dfad-4338-9e62-ef41346e8d35	2026-08-27 19:26:33.262283+00	2026-09-17	2026-08-27 19:27:08.807736+00	2026-08-27 19:26:33.262283+00	\N	\N	\N
4	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-08-27 19:27:02.607927+00	2000-01-01	2026-08-27 19:30:20.304713+00	2026-08-27 19:27:02.607927+00	\N	\N	\N
6	10ed0f06-97b0-48b1-9cc2-f98f6ab8d0ae	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-06 07:21:44.771856+00	2026-09-27	2026-09-07 19:18:58.691734+00	2026-09-06 07:21:44.771856+00	\N	\N	\N
10	904b78dd-e4be-41df-827e-95fd3abda0fe	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-08 10:45:32.249475+00	2026-09-29	2026-09-08 10:46:33.934896+00	2026-09-08 10:45:32.249475+00	\N	\N	\N
11	31e00fc8-4535-42e7-b2bb-0357108fb18e	594e6b0b-0ac7-4356-9678-0c4966efff8b	2026-09-08 11:07:28.696055+00	2026-09-29	2026-09-08 11:07:36.592758+00	2026-09-08 11:07:28.696055+00	\N	\N	\N
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: loans; Owner: postgres
--

COPY loans."TESTBIB" (id, book_uuid, user_uuid, loaned_at, due_date, returned_at, created_at, class_name, subject) FROM stdin;
1	b6f7f058-0cc5-4e1c-bb28-6068027aa5ec	97b2d359-d0b2-4744-91ef-b422240b3a3f	2026-09-16 11:42:28.90811+00	2026-10-07	2026-09-16 15:23:01.8246+00	2026-09-16 11:42:28.90811+00	\N	\N
2	b6f7f058-0cc5-4e1c-bb28-6068027aa5ec	97b2d359-d0b2-4744-91ef-b422240b3a3f	2026-09-16 15:23:35.401687+00	2026-10-07	2026-09-17 13:27:31.22634+00	2026-09-16 15:23:35.401687+00	2J	Artistiek
\.


--
-- Data for Name: all_dbs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.all_dbs (name_db, discord_webhook, book_code_system, book_code_custom_prefix, email_suffix, hidden, beta_always_on, subscription) FROM stdin;
TESTBIB	\N	genre	\N	\N	t	t	ultra
Groenhout Kasteel	\N	genre	\N	so.antwerpen.be	f	f	ultra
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
2d79bc26-691b-4e04-abb3-5fc000698983	Groenhout Kasteel	\N	2026-09-30 13:52:20.049875+00
09ef574c-407b-483e-bded-185b0a2af2d9	Groenhout Kasteel	\N	2026-10-03 10:02:44.695117+00
93bf01ee-059a-4e95-906e-6af5e3783186	Groenhout Kasteel	\N	2026-09-25 10:57:25.374177+00
48f1b56e-843f-476c-a7cc-e8bdade257d1	Groenhout Kasteel	\N	2026-09-25 14:19:38.169588+00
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
9e3ef6ed-d0dd-4492-800a-26b4e34c0e63	TESTBIB	\N	2026-09-14 17:46:52.029386+00
ddd0df0f-68df-4295-9cc4-f8daa13fafff	TESTBIB	\N	2026-09-14 17:48:11.889716+00
b5b8394e-0942-4181-a9f7-a4365a145eb4	Groenhout Kasteel	\N	2026-09-15 11:18:52.475239+00
80dced30-91ff-4dd7-a67d-5193ea9ad760	Groenhout Kasteel	\N	2026-09-15 11:24:18.650533+00
80b2b5f2-e8a2-4f56-be5d-26efe33c695c	TESTBIB	\N	2026-09-16 11:25:37.628723+00
c7c95611-83a3-4510-928c-4445e480e203	TESTBIB	Jantje De Leerkracht	2026-09-16 11:30:17.522364+00
3d2a8452-4ce0-4fa1-9c6e-8dbea68cf1da	TESTBIB	\N	2026-09-16 15:07:49.095212+00
b1d291a6-f0b7-419c-bd94-952a11509989	Groenhout Kasteel	\N	2026-09-16 15:15:34.780617+00
c9a50cc8-466d-46b8-bfb1-9dc8c748446b	TESTBIB	\N	2026-09-16 15:22:29.091898+00
6ddeacf2-be50-40e5-8178-810df5bc4a08	TESTBIB	\N	2026-09-17 13:26:23.233351+00
9b382c45-cc58-4c7e-b2dd-1a14559b93f7	Groenhout Kasteel	Daan Peeraer	2026-09-20 13:24:47.613489+00
68aa5b0f-df82-4120-9faa-f4080f783fb9	Groenhout Kasteel	Jonas Catala	2026-09-22 11:20:02.843978+00
004452f1-5541-4b09-9b96-403d144573fe	Groenhout Kasteel	\N	2026-09-23 09:38:00.998428+00
2f9363db-8342-4848-b1ce-057d3d35a4e2	Groenhout Kasteel	\N	2026-09-23 11:30:46.63748+00
5f3f85c2-cf5a-44e4-9e75-a2ef0cebe1f5	Groenhout Kasteel	\N	2026-09-23 13:07:43.500238+00
a03f5af4-4734-40ae-9661-08d6e945c1c3	TESTBIB	\N	2026-09-24 10:40:35.447368+00
77ceeaec-6921-4301-8ae1-e2badbe9c8cc	Groenhout Kasteel	\N	2026-09-24 10:42:10.117395+00
f780c467-3ecb-4aa3-8a96-7368706c10c9	Groenhout Kasteel	\N	2026-09-24 10:42:44.389279+00
\.


--
-- Data for Name: password_reset_tokens; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.password_reset_tokens (token, user_uuid, library, expires_at, created_at) FROM stdin;
\.


--
-- Data for Name: subscription_features; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.subscription_features (feature, display_name) FROM stdin;
tier	Abonnement
boeken	Boeken
uitleningen	Uitleningen
leden	Leden
reserveringen	Reserveringen
statistieken	Statistieken
exports	Exports
e-mail_meldingen	E-mailmeldingen
discord	Discord
prestaties	Prestaties
boek_aanvragen	Boek aanvragen
\.


--
-- Data for Name: subscriptions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.subscriptions (tier, boeken, uitleningen, leden, reserveringen, statistieken, exports, "e-mail_meldingen", discord, prestaties, monthly_pricing, yearly_pricing, boek_aanvragen) FROM stdin;
starter	t	t	t	f	f	f	f	f	f	20.00	180.00	f
pro	t	t	t	t	t	t	t	f	f	25.00	220.00	t
ultra	t	t	t	t	t	t	t	t	t	30.00	275.00	t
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

COPY reservations."Groenhout Kasteel" (id, book_uuid, user_uuid, status, reserved_at, expires_at, class_name, subject) FROM stdin;
1	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	fulfilled	2026-08-27 18:53:35.438992+00	2026-09-03 18:53:35.438992+00	\N	\N
2	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	fulfilled	2026-08-27 19:26:10.808778+00	2026-09-03 19:26:10.808778+00	\N	\N
3	d03e8d2a-b93f-473e-b54f-941f7395a493	594e6b0b-0ac7-4356-9678-0c4966efff8b	expired	2026-08-27 20:03:44.547552+00	2026-09-03 20:03:44.547552+00	\N	\N
10	904b78dd-e4be-41df-827e-95fd3abda0fe	594e6b0b-0ac7-4356-9678-0c4966efff8b	cancelled	2026-09-08 10:45:48.34752+00	\N	\N	\N
11	904b78dd-e4be-41df-827e-95fd3abda0fe	594e6b0b-0ac7-4356-9678-0c4966efff8b	fulfilled	2026-09-13 09:50:47.862063+00	2026-09-20 09:50:47.862063+00	\N	\N
12	cedea886-8314-4078-854a-c2fc87d1686d	594e6b0b-0ac7-4356-9678-0c4966efff8b	cancelled	2026-09-24 10:47:28.025944+00	2026-10-01 10:47:28.025944+00	\N	\N
13	7f3002e9-a241-4735-ab01-d3b0fa6069a4	594e6b0b-0ac7-4356-9678-0c4966efff8b	cancelled	2026-09-29 10:56:21.576698+00	2026-10-06 10:56:21.576698+00	\N	\N
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: reservations; Owner: postgres
--

COPY reservations."TESTBIB" (id, book_uuid, user_uuid, status, reserved_at, expires_at, class_name, subject) FROM stdin;
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: xp_boosts; Owner: postgres
--

COPY xp_boosts."Groenhout Kasteel" (id, user_uuid, multiplier, source, expires_at, created_at, updated_at) FROM stdin;
13	5bd325f0-8cd6-4cb5-b1d0-9e730ab2db1f	2	achievement	2026-09-26 11:20:31.98223+00	2026-09-22 11:20:31.98223+00	2026-09-22 11:20:31.98223+00
14	c30e2de2-8261-44ce-99d9-5ac62a7be0f0	2	achievement	2026-09-28 10:54:57.94973+00	2026-09-24 10:54:57.94973+00	2026-09-24 10:54:57.94973+00
12	594e6b0b-0ac7-4356-9678-0c4966efff8b	3	login	2026-09-28 11:12:06.679729+00	2026-09-18 10:58:12.64559+00	2026-09-24 11:12:06.679729+00
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: xp_boosts; Owner: postgres
--

COPY xp_boosts."TESTBIB" (id, user_uuid, multiplier, source, expires_at, created_at, updated_at) FROM stdin;
1	f15fb081-6770-4360-8476-79cae52f5b72	6	login	2026-09-18 17:48:13.628264+00	2026-09-14 17:48:13.404412+00	2026-09-14 17:48:13.628264+00
3	fb8fd415-7465-4a24-8cd4-43e1f7e3faf2	2	achievement	2026-09-18 18:08:01.875133+00	2026-09-14 18:08:01.875133+00	2026-09-14 18:08:01.875133+00
4	5c768e56-617c-49ce-9476-39f5369b8a08	2	achievement	2026-09-18 18:10:14.519497+00	2026-09-14 18:10:14.519497+00	2026-09-14 18:10:14.519497+00
5	0662cd1e-c0f8-4710-9d69-97f8c77fb0be	2	achievement	2026-09-18 18:13:07.973844+00	2026-09-14 18:13:07.973844+00	2026-09-14 18:13:07.973844+00
6	594e6b0b-0ac7-4356-9678-0c4966efff8b	2	achievement	2026-09-20 11:28:58.306695+00	2026-09-16 11:28:58.306695+00	2026-09-16 11:28:58.306695+00
7	fe597972-0f77-4a5f-95ff-238ef490abb5	2	achievement	2026-09-20 11:30:37.457869+00	2026-09-16 11:30:37.457869+00	2026-09-16 11:30:37.457869+00
8	97b2d359-d0b2-4744-91ef-b422240b3a3f	10	achievement	2026-09-20 15:23:02.934724+00	2026-09-16 11:41:58.639409+00	2026-09-16 15:23:02.934724+00
\.


--
-- Data for Name: Groenhout Kasteel; Type: TABLE DATA; Schema: xp_log; Owner: postgres
--

COPY xp_log."Groenhout Kasteel" (id, user_uuid, amount, reason, created_at) FROM stdin;
31	594e6b0b-0ac7-4356-9678-0c4966efff8b	100	handmatig	2026-09-29 10:58:03.928172+00
\.


--
-- Data for Name: TESTBIB; Type: TABLE DATA; Schema: xp_log; Owner: postgres
--

COPY xp_log."TESTBIB" (id, user_uuid, amount, reason, created_at) FROM stdin;
1	97b2d359-d0b2-4744-91ef-b422240b3a3f	20	boost	2026-09-16 11:42:28.982652+00
2	97b2d359-d0b2-4744-91ef-b422240b3a3f	5	uitlening	2026-09-16 11:42:29.037347+00
3	97b2d359-d0b2-4744-91ef-b422240b3a3f	15	boost	2026-09-16 11:42:29.063934+00
4	97b2d359-d0b2-4744-91ef-b422240b3a3f	60	boost	2026-09-16 15:22:55.268856+00
5	97b2d359-d0b2-4744-91ef-b422240b3a3f	140	boost	2026-09-16 15:23:02.565516+00
6	97b2d359-d0b2-4744-91ef-b422240b3a3f	5	uitlening	2026-09-16 15:23:36.116906+00
7	97b2d359-d0b2-4744-91ef-b422240b3a3f	45	boost	2026-09-16 15:23:36.492655+00
\.


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: book_request_votes; Owner: postgres
--

SELECT pg_catalog.setval('book_request_votes."Groenhout Kasteel_id_seq"', 2, true);


--
-- Name: TESTBIB_id_seq; Type: SEQUENCE SET; Schema: book_request_votes; Owner: postgres
--

SELECT pg_catalog.setval('book_request_votes."TESTBIB_id_seq"', 5, true);


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: genres; Owner: postgres
--

SELECT pg_catalog.setval('genres."Groenhout Kasteel_id_seq"', 3, true);


--
-- Name: TESTBIB_id_seq; Type: SEQUENCE SET; Schema: genres; Owner: postgres
--

SELECT pg_catalog.setval('genres."TESTBIB_id_seq"', 1, false);


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: loans; Owner: postgres
--

SELECT pg_catalog.setval('loans."Groenhout Kasteel_id_seq"', 50, true);


--
-- Name: TESTBIB_id_seq; Type: SEQUENCE SET; Schema: loans; Owner: postgres
--

SELECT pg_catalog.setval('loans."TESTBIB_id_seq"', 2, true);


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: reservations; Owner: postgres
--

SELECT pg_catalog.setval('reservations."Groenhout Kasteel_id_seq"', 13, true);


--
-- Name: TESTBIB_id_seq; Type: SEQUENCE SET; Schema: reservations; Owner: postgres
--

SELECT pg_catalog.setval('reservations."TESTBIB_id_seq"', 1, true);


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: xp_boosts; Owner: postgres
--

SELECT pg_catalog.setval('xp_boosts."Groenhout Kasteel_id_seq"', 15, true);


--
-- Name: TESTBIB_id_seq; Type: SEQUENCE SET; Schema: xp_boosts; Owner: postgres
--

SELECT pg_catalog.setval('xp_boosts."TESTBIB_id_seq"', 11, true);


--
-- Name: Groenhout Kasteel_id_seq; Type: SEQUENCE SET; Schema: xp_log; Owner: postgres
--

SELECT pg_catalog.setval('xp_log."Groenhout Kasteel_id_seq"', 31, true);


--
-- Name: TESTBIB_id_seq; Type: SEQUENCE SET; Schema: xp_log; Owner: postgres
--

SELECT pg_catalog.setval('xp_log."TESTBIB_id_seq"', 7, true);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: achievements; Owner: postgres
--

ALTER TABLE ONLY achievements."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (user_uuid, achievement_key);


--
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: achievements; Owner: postgres
--

ALTER TABLE ONLY achievements."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (user_uuid, achievement_key);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: book_requests; Owner: postgres
--

ALTER TABLE ONLY book_requests."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (uuid);


--
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: book_requests; Owner: postgres
--

ALTER TABLE ONLY book_requests."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (uuid);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: books; Owner: postgres
--

ALTER TABLE ONLY books."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (uuid);


--
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: books; Owner: postgres
--

ALTER TABLE ONLY books."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (uuid);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: db_users; Owner: postgres
--

ALTER TABLE ONLY db_users."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (uuid);


--
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: db_users; Owner: postgres
--

ALTER TABLE ONLY db_users."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (uuid);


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
-- Name: TESTBIB TESTBIB_name_key; Type: CONSTRAINT; Schema: genres; Owner: postgres
--

ALTER TABLE ONLY genres."TESTBIB"
    ADD CONSTRAINT "TESTBIB_name_key" UNIQUE (name);


--
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: genres; Owner: postgres
--

ALTER TABLE ONLY genres."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (id);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: loans; Owner: postgres
--

ALTER TABLE ONLY loans."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (id);


--
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: loans; Owner: postgres
--

ALTER TABLE ONLY loans."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (id);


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
-- Name: subscription_features subscription_features_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.subscription_features
    ADD CONSTRAINT subscription_features_pkey PRIMARY KEY (feature);


--
-- Name: subscriptions subscriptions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.subscriptions
    ADD CONSTRAINT subscriptions_pkey PRIMARY KEY (tier);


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
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: reservations; Owner: postgres
--

ALTER TABLE ONLY reservations."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (id);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: xp_boosts; Owner: postgres
--

ALTER TABLE ONLY xp_boosts."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (id);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_user_uuid_key; Type: CONSTRAINT; Schema: xp_boosts; Owner: postgres
--

ALTER TABLE ONLY xp_boosts."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_user_uuid_key" UNIQUE (user_uuid);


--
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: xp_boosts; Owner: postgres
--

ALTER TABLE ONLY xp_boosts."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (id);


--
-- Name: TESTBIB TESTBIB_user_uuid_key; Type: CONSTRAINT; Schema: xp_boosts; Owner: postgres
--

ALTER TABLE ONLY xp_boosts."TESTBIB"
    ADD CONSTRAINT "TESTBIB_user_uuid_key" UNIQUE (user_uuid);


--
-- Name: Groenhout Kasteel Groenhout Kasteel_pkey; Type: CONSTRAINT; Schema: xp_log; Owner: postgres
--

ALTER TABLE ONLY xp_log."Groenhout Kasteel"
    ADD CONSTRAINT "Groenhout Kasteel_pkey" PRIMARY KEY (id);


--
-- Name: TESTBIB TESTBIB_pkey; Type: CONSTRAINT; Schema: xp_log; Owner: postgres
--

ALTER TABLE ONLY xp_log."TESTBIB"
    ADD CONSTRAINT "TESTBIB_pkey" PRIMARY KEY (id);


--
-- Name: Groenhout Kasteel_one_vote_idx; Type: INDEX; Schema: book_request_votes; Owner: postgres
--

CREATE UNIQUE INDEX "Groenhout Kasteel_one_vote_idx" ON book_request_votes."Groenhout Kasteel" USING btree (request_uuid, user_uuid);


--
-- Name: Groenhout Kasteel_request_idx; Type: INDEX; Schema: book_request_votes; Owner: postgres
--

CREATE INDEX "Groenhout Kasteel_request_idx" ON book_request_votes."Groenhout Kasteel" USING btree (request_uuid);


--
-- Name: TESTBIB_one_vote_idx; Type: INDEX; Schema: book_request_votes; Owner: postgres
--

CREATE UNIQUE INDEX "TESTBIB_one_vote_idx" ON book_request_votes."TESTBIB" USING btree (request_uuid, user_uuid);


--
-- Name: TESTBIB_request_idx; Type: INDEX; Schema: book_request_votes; Owner: postgres
--

CREATE INDEX "TESTBIB_request_idx" ON book_request_votes."TESTBIB" USING btree (request_uuid);


--
-- Name: Groenhout Kasteel_created_idx; Type: INDEX; Schema: book_requests; Owner: postgres
--

CREATE INDEX "Groenhout Kasteel_created_idx" ON book_requests."Groenhout Kasteel" USING btree (created_at DESC);


--
-- Name: Groenhout Kasteel_status_idx; Type: INDEX; Schema: book_requests; Owner: postgres
--

CREATE INDEX "Groenhout Kasteel_status_idx" ON book_requests."Groenhout Kasteel" USING btree (status);


--
-- Name: TESTBIB_created_idx; Type: INDEX; Schema: book_requests; Owner: postgres
--

CREATE INDEX "TESTBIB_created_idx" ON book_requests."TESTBIB" USING btree (created_at DESC);


--
-- Name: TESTBIB_status_idx; Type: INDEX; Schema: book_requests; Owner: postgres
--

CREATE INDEX "TESTBIB_status_idx" ON book_requests."TESTBIB" USING btree (status);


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
-- Name: TESTBIB; Type: ROW SECURITY; Schema: achievements; Owner: postgres
--

ALTER TABLE achievements."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: achievements; Owner: postgres
--

CREATE POLICY library_isolation ON achievements."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: achievements; Owner: postgres
--

CREATE POLICY library_isolation ON achievements."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: book_request_votes; Owner: postgres
--

ALTER TABLE book_request_votes."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: book_request_votes; Owner: postgres
--

ALTER TABLE book_request_votes."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: book_request_votes; Owner: postgres
--

CREATE POLICY library_isolation ON book_request_votes."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: book_request_votes; Owner: postgres
--

CREATE POLICY library_isolation ON book_request_votes."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: book_requests; Owner: postgres
--

ALTER TABLE book_requests."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: book_requests; Owner: postgres
--

ALTER TABLE book_requests."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: book_requests; Owner: postgres
--

CREATE POLICY library_isolation ON book_requests."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: book_requests; Owner: postgres
--

CREATE POLICY library_isolation ON book_requests."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: books; Owner: postgres
--

ALTER TABLE books."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: books; Owner: postgres
--

ALTER TABLE books."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: books; Owner: postgres
--

CREATE POLICY library_isolation ON books."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: books; Owner: postgres
--

CREATE POLICY library_isolation ON books."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: db_users; Owner: postgres
--

ALTER TABLE db_users."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: db_users; Owner: postgres
--

ALTER TABLE db_users."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: db_users; Owner: postgres
--

CREATE POLICY library_isolation ON db_users."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: db_users; Owner: postgres
--

CREATE POLICY library_isolation ON db_users."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: genres; Owner: postgres
--

ALTER TABLE genres."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: genres; Owner: postgres
--

ALTER TABLE genres."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: genres; Owner: postgres
--

CREATE POLICY library_isolation ON genres."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: genres; Owner: postgres
--

CREATE POLICY library_isolation ON genres."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: loans; Owner: postgres
--

ALTER TABLE loans."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: loans; Owner: postgres
--

ALTER TABLE loans."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: loans; Owner: postgres
--

CREATE POLICY library_isolation ON loans."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: loans; Owner: postgres
--

CREATE POLICY library_isolation ON loans."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: all_dbs; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.all_dbs ENABLE ROW LEVEL SECURITY;

--
-- Name: all_dbs all_dbs_app_access; Type: POLICY; Schema: public; Owner: postgres
--

CREATE POLICY all_dbs_app_access ON public.all_dbs TO app_role USING (true) WITH CHECK (true);


--
-- Name: demo_books; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.demo_books ENABLE ROW LEVEL SECURITY;

--
-- Name: demo_books demo_books_app_read; Type: POLICY; Schema: public; Owner: postgres
--

CREATE POLICY demo_books_app_read ON public.demo_books FOR SELECT TO app_role USING (true);


--
-- Name: subscription_features; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.subscription_features ENABLE ROW LEVEL SECURITY;

--
-- Name: subscription_features subscription_features_app_access; Type: POLICY; Schema: public; Owner: postgres
--

CREATE POLICY subscription_features_app_access ON public.subscription_features TO app_role USING (true) WITH CHECK (true);


--
-- Name: subscriptions; Type: ROW SECURITY; Schema: public; Owner: postgres
--

ALTER TABLE public.subscriptions ENABLE ROW LEVEL SECURITY;

--
-- Name: subscriptions subscriptions_app_access; Type: POLICY; Schema: public; Owner: postgres
--

CREATE POLICY subscriptions_app_access ON public.subscriptions TO app_role USING (true) WITH CHECK (true);


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: reservations; Owner: postgres
--

ALTER TABLE reservations."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: reservations; Owner: postgres
--

ALTER TABLE reservations."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: reservations; Owner: postgres
--

CREATE POLICY library_isolation ON reservations."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: reservations; Owner: postgres
--

CREATE POLICY library_isolation ON reservations."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: xp_boosts; Owner: postgres
--

ALTER TABLE xp_boosts."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: xp_boosts; Owner: postgres
--

ALTER TABLE xp_boosts."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: xp_boosts; Owner: postgres
--

CREATE POLICY library_isolation ON xp_boosts."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: xp_boosts; Owner: postgres
--

CREATE POLICY library_isolation ON xp_boosts."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


--
-- Name: Groenhout Kasteel; Type: ROW SECURITY; Schema: xp_log; Owner: postgres
--

ALTER TABLE xp_log."Groenhout Kasteel" ENABLE ROW LEVEL SECURITY;

--
-- Name: TESTBIB; Type: ROW SECURITY; Schema: xp_log; Owner: postgres
--

ALTER TABLE xp_log."TESTBIB" ENABLE ROW LEVEL SECURITY;

--
-- Name: Groenhout Kasteel library_isolation; Type: POLICY; Schema: xp_log; Owner: postgres
--

CREATE POLICY library_isolation ON xp_log."Groenhout Kasteel" USING ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'Groenhout Kasteel'::text));


--
-- Name: TESTBIB library_isolation; Type: POLICY; Schema: xp_log; Owner: postgres
--

CREATE POLICY library_isolation ON xp_log."TESTBIB" USING ((current_setting('app.current_library'::text) = 'TESTBIB'::text)) WITH CHECK ((current_setting('app.current_library'::text) = 'TESTBIB'::text));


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
-- Name: SCHEMA book_request_votes; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA book_request_votes TO app_role;
GRANT USAGE ON SCHEMA book_request_votes TO backup_readonly;


--
-- Name: SCHEMA book_requests; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA book_requests TO app_role;
GRANT USAGE ON SCHEMA book_requests TO backup_readonly;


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
-- Name: SCHEMA xp_boosts; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA xp_boosts TO app_role;
GRANT USAGE ON SCHEMA xp_boosts TO backup_readonly;


--
-- Name: SCHEMA xp_log; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA xp_log TO app_role;
GRANT USAGE ON SCHEMA xp_log TO backup_readonly;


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
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: achievements; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE achievements."TESTBIB" TO app_role;
GRANT SELECT ON TABLE achievements."TESTBIB" TO backup_readonly;


--
-- Name: SEQUENCE "Groenhout Kasteel_id_seq"; Type: ACL; Schema: book_request_votes; Owner: postgres
--

GRANT USAGE ON SEQUENCE book_request_votes."Groenhout Kasteel_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE book_request_votes."Groenhout Kasteel_id_seq" TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: book_request_votes; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE book_request_votes."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE book_request_votes."Groenhout Kasteel" TO backup_readonly;


--
-- Name: SEQUENCE "TESTBIB_id_seq"; Type: ACL; Schema: book_request_votes; Owner: postgres
--

GRANT USAGE ON SEQUENCE book_request_votes."TESTBIB_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE book_request_votes."TESTBIB_id_seq" TO backup_readonly;


--
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: book_request_votes; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE book_request_votes."TESTBIB" TO app_role;
GRANT SELECT ON TABLE book_request_votes."TESTBIB" TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: book_requests; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE book_requests."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE book_requests."Groenhout Kasteel" TO backup_readonly;


--
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: book_requests; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE book_requests."TESTBIB" TO app_role;
GRANT SELECT ON TABLE book_requests."TESTBIB" TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: books; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE books."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE books."Groenhout Kasteel" TO backup_readonly;


--
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: books; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE books."TESTBIB" TO app_role;
GRANT SELECT ON TABLE books."TESTBIB" TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: db_users; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE db_users."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE db_users."Groenhout Kasteel" TO backup_readonly;


--
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: db_users; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE db_users."TESTBIB" TO app_role;
GRANT SELECT ON TABLE db_users."TESTBIB" TO backup_readonly;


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
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: genres; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE genres."TESTBIB" TO app_role;
GRANT SELECT ON TABLE genres."TESTBIB" TO backup_readonly;


--
-- Name: SEQUENCE "TESTBIB_id_seq"; Type: ACL; Schema: genres; Owner: postgres
--

GRANT SELECT,USAGE ON SEQUENCE genres."TESTBIB_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE genres."TESTBIB_id_seq" TO backup_readonly;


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
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: loans; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE loans."TESTBIB" TO app_role;
GRANT SELECT ON TABLE loans."TESTBIB" TO backup_readonly;


--
-- Name: SEQUENCE "TESTBIB_id_seq"; Type: ACL; Schema: loans; Owner: postgres
--

GRANT SELECT,USAGE ON SEQUENCE loans."TESTBIB_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE loans."TESTBIB_id_seq" TO backup_readonly;


--
-- Name: TABLE all_dbs; Type: ACL; Schema: public; Owner: postgres
--

GRANT ALL ON TABLE public.all_dbs TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.all_dbs TO app_role;
GRANT SELECT ON TABLE public.all_dbs TO backup_readonly;


--
-- Name: TABLE demo_books; Type: ACL; Schema: public; Owner: postgres
--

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
-- Name: TABLE subscription_features; Type: ACL; Schema: public; Owner: postgres
--

GRANT ALL ON TABLE public.subscription_features TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.subscription_features TO app_role;
GRANT SELECT ON TABLE public.subscription_features TO backup_readonly;


--
-- Name: TABLE subscriptions; Type: ACL; Schema: public; Owner: postgres
--

GRANT ALL ON TABLE public.subscriptions TO service_role;
GRANT SELECT,UPDATE ON TABLE public.subscriptions TO app_role;
GRANT SELECT ON TABLE public.subscriptions TO backup_readonly;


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
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: reservations; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE reservations."TESTBIB" TO app_role;
GRANT SELECT ON TABLE reservations."TESTBIB" TO backup_readonly;


--
-- Name: SEQUENCE "TESTBIB_id_seq"; Type: ACL; Schema: reservations; Owner: postgres
--

GRANT USAGE ON SEQUENCE reservations."TESTBIB_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE reservations."TESTBIB_id_seq" TO backup_readonly;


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
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: xp_boosts; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE xp_boosts."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE xp_boosts."Groenhout Kasteel" TO backup_readonly;


--
-- Name: SEQUENCE "Groenhout Kasteel_id_seq"; Type: ACL; Schema: xp_boosts; Owner: postgres
--

GRANT SELECT,USAGE ON SEQUENCE xp_boosts."Groenhout Kasteel_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE xp_boosts."Groenhout Kasteel_id_seq" TO backup_readonly;


--
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: xp_boosts; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE xp_boosts."TESTBIB" TO app_role;
GRANT SELECT ON TABLE xp_boosts."TESTBIB" TO backup_readonly;


--
-- Name: SEQUENCE "TESTBIB_id_seq"; Type: ACL; Schema: xp_boosts; Owner: postgres
--

GRANT SELECT,USAGE ON SEQUENCE xp_boosts."TESTBIB_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE xp_boosts."TESTBIB_id_seq" TO backup_readonly;


--
-- Name: TABLE "Groenhout Kasteel"; Type: ACL; Schema: xp_log; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE xp_log."Groenhout Kasteel" TO app_role;
GRANT SELECT ON TABLE xp_log."Groenhout Kasteel" TO backup_readonly;


--
-- Name: SEQUENCE "Groenhout Kasteel_id_seq"; Type: ACL; Schema: xp_log; Owner: postgres
--

GRANT SELECT,USAGE ON SEQUENCE xp_log."Groenhout Kasteel_id_seq" TO app_role;
GRANT SELECT,USAGE ON SEQUENCE xp_log."Groenhout Kasteel_id_seq" TO backup_readonly;


--
-- Name: TABLE "TESTBIB"; Type: ACL; Schema: xp_log; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE xp_log."TESTBIB" TO app_role;
GRANT SELECT ON TABLE xp_log."TESTBIB" TO backup_readonly;


--
-- Name: SEQUENCE "TESTBIB_id_seq"; Type: ACL; Schema: xp_log; Owner: postgres
--

GRANT SELECT,USAGE ON SEQUENCE xp_log."TESTBIB_id_seq" TO backup_readonly;
GRANT SELECT,USAGE ON SEQUENCE xp_log."TESTBIB_id_seq" TO app_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: achievements; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA achievements GRANT USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA achievements GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: achievements; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA achievements GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA achievements GRANT SELECT ON TABLES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: book_request_votes; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA book_request_votes GRANT USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA book_request_votes GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: book_request_votes; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA book_request_votes GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA book_request_votes GRANT SELECT ON TABLES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: book_requests; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA book_requests GRANT USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA book_requests GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: book_requests; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA book_requests GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA book_requests GRANT SELECT ON TABLES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: books; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA books GRANT USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA books GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: books; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA books GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA books GRANT SELECT ON TABLES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: db_users; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA db_users GRANT USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA db_users GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: db_users; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA db_users GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA db_users GRANT SELECT ON TABLES TO backup_readonly;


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

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA genres GRANT SELECT,USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA genres GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: genres; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA genres GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA genres GRANT SELECT ON TABLES TO backup_readonly;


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

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA loans GRANT SELECT,USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA loans GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: loans; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA loans GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA loans GRANT SELECT ON TABLES TO backup_readonly;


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
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT SELECT ON TABLES TO backup_readonly;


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
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA reservations GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: reservations; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA reservations GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA reservations GRANT SELECT ON TABLES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: xp_boosts; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA xp_boosts GRANT SELECT,USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA xp_boosts GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: xp_boosts; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA xp_boosts GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA xp_boosts GRANT SELECT ON TABLES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: xp_log; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA xp_log GRANT SELECT,USAGE ON SEQUENCES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA xp_log GRANT SELECT,USAGE ON SEQUENCES TO backup_readonly;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: xp_log; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA xp_log GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO app_role;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA xp_log GRANT SELECT ON TABLES TO backup_readonly;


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

\unrestrict l3w1yO2amwnbpXcv3a6DkfPwufFWCVfC3fTMnkvzPYB52zUTrFTqN1Lj5iMHuZs

