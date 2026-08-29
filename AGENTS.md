# AGENTS.md

## What this is
Flask 3 multi-tenant library app ("AperioLibrum", Dutch UI). Entrypoint `app.py` → gunicorn `app:app --workers 2 --threads 8`. Deployed on Render from the **development** branch. No lint/typecheck/test config exists.

## Never do
- **Never commit or push to `main`** — it's a broken stub. Work happens on `development`.
- Never build SQL table names by string interpolation. Multi-tenancy = per-library schemas (`db_users."Groenhout Kasteel"`, `books.…`, `genres.…`, `loans.…`). Always use `find_table("<schema>", library)` (psycopg `sql.SQL` composition).
- Never commit `.env` (DATABASE_URL, SECRET_KEY, DISCORD_WEBHOOK_URL, RESEND_API_KEY, BASE_URL).
- **Never work on a issue without the Opencode label**

## Database (python/sql_utils.py)
- `sql_command(query, params)` does **fetchall** — SELECT only; INSERT through it raises ProgrammingError. Use `sql_execute()` for writes.
- The pool is created at import time; importing anything that pulls in `sql_utils` requires a reachable DB (module calls `exit()` if `DATABASE_URL` unset).
- The production Supabase DB is directly reachable from this dev machine via `.env`. Test writes carefully and revert (e.g., promote/demote test rows).
- New library tables are created manually in Supabase; one-off migration scripts live in `test/` (misleadingly named — it contains ops/migrations like `add_indexes.py`, not a pytest suite).

## Auth conventions
- Three login flows exist (password `login_form_handler_2`, e-mail-code `login_check_code`, secret-link `secret_verify_login`). They share `_check_credentials()`. Any session/auth change must be applied to **all three**.
- API POST routes need, in this order: `@csrf.exempt`, then `@limiter.limit("N per minute")`, then `@api_routes.route(...)`. Misplaced decorators have caused real outages (CSRF 400s).
- Roles are ranks: `{"super_owner": 5, "owner": 4, "co-owner": 3, "admin": 2, "user": 1}` in `python/utils.py`; check via `is_allowed_to("admin")`.
- `super_owner` and beta-tester status are **only assignable via Supabase SQL**, never via UI dropdowns. Beta flag: `db_users.<lib>.is_beta_tester BOOLEAN` → `session["is_beta"]` → `<body data-beta>`; gate features server-side (`session.get("is_beta")`), not just in JS.

## Error handling contract (app.py)
- `HTTPException` handler renders an http.cat error page only for client errors (<500) on non-`/api/` paths; `/api/*` and ≥500 stay JSON/default. `after_request notify_discord_on_error` alerts Discord for any response ≥400 — don't break either.

## Frontend
- No Node/npm. Syntax-check JS with `py-mini-racer` (already in venv): `ctx.eval("new Function(" + json.dumps(src) + ")")` compiles without executing.
- `static/js/common.js` provides the global fetch-counter + button-spinner system (`window.setButtonLoading`, capture-phase submit hook); don't add per-form disable logic that fights it.
- `static/docs.html` (served at `/docs/`) is living documentation — update it when behavior changes.

## Environment gotchas (Windows dev machine)
- Shell is PowerShell 5.1. Nested quotes inside `python -c "..."` get mangled — write temp `.py` scripts (e.g., under `%TEMP%\opencode`) instead of inline `-c` one-liners.
- Run Python via `& ".venv\Scripts\python.exe"` from the repo root.
- `import app` starts the loan-notification scheduler daemon thread; shutdown traceback noise is normal.
- Templates: verify with `jinja2.Environment().parse(...)`; smoke-test routes with `app.app.test_client()`.
- The user edits files concurrently — always re-read a file before editing.

## Language
UI text, comments, and error messages are Dutch. Match that in user-facing strings.
