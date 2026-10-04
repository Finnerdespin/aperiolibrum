"""Importeren vanuit Excel: boeken, leden en genres.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

import hmac
import bcrypt
import json
import secrets
from uuid import uuid4
from flask import jsonify

from python.sql_utils import *
from python.utils import *
from python.utils import _save_session_user
from python.mail import send_email
from python.sql_commands import update_reserved_books, expire_reservations, EXPIRE_THROTTLE_SECONDS
from python.loan_notifications import notify_available_reservations, notify_loaned_reservation
from python.bug_reports import build_issue_body, clean_text, resolve_labels
from python.achievements import (
    ACHIEVEMENT_BY_KEY,
    award_welcome,
    award_after_lending,
    award_after_reservation,
    award_after_return,
    sync_badge_achievement,
    award,
    revoke,
    add_xp_log,
    total_xp,
    get_level_progress,
    add_xp_boost,
    get_active_boost,
    roll_login_boost,
    award_loan_xp,
)

from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


@csrf.exempt
@api_routes.route("/api/import/books", methods=["POST"])
def import_books():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400
    if len(items) > 5000:
        return jsonify({"status": "fail", "message": "Maximaal 5000 items per import"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT name, uuid FROM {0}").format(find_table("books", library))
        )
        existing_map = {r[0].lower(): r[1] for r in existing_rows}

        genre_rows = sql_command(
            sql.SQL("SELECT name, code FROM {0}").format(find_table("genres", library))
        )
        genre_codes = {r[0]: r[1] for r in genre_rows}

        replace_updates = []
        new_items = []
        for item in items:
            name = (item.get("name") or "").strip()
            genre = (item.get("genre") or "").strip() or None
            if not name:
                continue

            if name.lower() in existing_map:
                if mode == "replace":
                    replace_updates.append((genre, existing_map[name.lower()]))
                    updated += 1
                else:
                    conflicts.append(name)
                continue

            new_items.append((name, genre))
            existing_map[name.lower()] = None

        prefix_cache = {}
        prepared = []
        for _n, genre in new_items:
            prefix = None
            if genre:
                prefix = genre_codes.get(genre)
                if not prefix:
                    if genre not in prefix_cache:
                        prefix_cache[genre] = genre_code_prefix(library, genre)
                    prefix = prefix_cache[genre]
            prepared.append(prefix)

        counters = next_code_counters(find_table("books", library), [p for p in prepared if p])

        inserts = []
        genre_increments = {}
        for (name, genre), prefix in zip(new_items, prepared):
            code = None
            if prefix:
                code = bump_code_counter(counters, prefix)
                genre_increments[genre] = genre_increments.get(genre, 0) + 1
            inserts.append((name, genre, code))

        steps = []
        if replace_updates:
            steps.append(
                (sql.SQL("UPDATE {0} SET genre = %s WHERE uuid = %s").format(find_table("books", library)), replace_updates)
            )
        if inserts:
            steps.append(
                (sql.SQL("INSERT INTO {0} (name, genre, state, code) VALUES (%s, %s, 'available', %s)").format(find_table("books", library)), inserts)
            )
        if genre_increments:
            steps.append(
                (
                    sql.SQL("UPDATE {0} SET number_of_books = number_of_books + %s WHERE name = %s").format(find_table("genres", library)),
                    [(count, name) for name, count in genre_increments.items()],
                )
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except Exception:
        logger.exception("Database error bij import_books")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    parts = []
    if added: parts.append(f"{added} toegevoegd")
    if updated: parts.append(f"{updated} bijgewerkt")
    return jsonify({
        "status": "success",
        "message": ", ".join(parts) if parts else "Niets gewijzigd",
        "conflicts": conflicts,
        "added": added,
        "updated": updated,
    }), 200

@csrf.exempt
@api_routes.route("/api/import/users", methods=["POST"])
def import_users():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400
    if len(items) > 5000:
        return jsonify({"status": "fail", "message": "Maximaal 5000 items per import"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT {0}, uuid FROM {1}").format(full_name_sql(), find_table("db_users", library))
        )
        existing_map = {r[0].lower(): r[1] for r in existing_rows}

        email_rows = sql_command(
            sql.SQL("SELECT LOWER(TRIM(email)), uuid FROM {0} WHERE email IS NOT NULL AND TRIM(email) <> ''").format(find_table("db_users", library))
        )
        email_owner = {r[0]: r[1] for r in email_rows}
        seen_emails = set()

        replace_updates = []
        new_items = []
        for item in items:
            first_name = (item.get("first_name") or "").strip()
            middle_name = (item.get("middle_name") or "").strip() or None
            last_name = (item.get("last_name") or "").strip()
            role = (item.get("role") or "user").strip()
            email = normalize_email(item.get("email"))

            if not first_name or not last_name:
                continue

            if email and not is_valid_email(email):
                conflicts.append(f"{first_name} {last_name}")
                continue

            full = " ".join(part for part in (first_name, middle_name, last_name) if part).lower()
            if role not in ("user", "leerkracht", "admin", "co-owner", "owner"):
                role = "user"

            target_uuid = existing_map.get(full) if mode == "replace" else None
            email_blocked = False
            if email:
                owner_uuid = email_owner.get(email)
                if owner_uuid is not None and (target_uuid is None or str(owner_uuid) != str(target_uuid)):
                    email_blocked = True
                elif owner_uuid is None and email in seen_emails:
                    email_blocked = True
            if email_blocked:
                conflicts.append(f"{first_name} {last_name}")
                continue
            if email:
                seen_emails.add(email)

            if full in existing_map:
                if mode == "replace":
                    replace_updates.append((first_name, middle_name, last_name, role, email, existing_map[full]))
                    updated += 1
                else:
                    conflicts.append(f"{first_name} {last_name}")
                continue

            new_items.append((first_name, middle_name, last_name, role, email))
            existing_map[full] = None

        prefixes = {initials_code(first, last) for first, _m, last, _r, _e in new_items}
        counters = next_code_counters(find_table("db_users", library), prefixes)

        inserts = [
            (first, middle, last, role, bump_code_counter(counters, initials_code(first, last)), email)
            for first, middle, last, role, email in new_items
        ]

        steps = []
        if replace_updates:
            steps.append(
                (
                    sql.SQL("UPDATE {0} SET first_name = %s, middle_name = %s, last_name = %s, role = %s, email = COALESCE(%s, email) WHERE uuid = %s").format(find_table("db_users", library)),
                    replace_updates,
                )
            )
        if inserts:
            steps.append(
                (
                    sql.SQL("INSERT INTO {0} (first_name, middle_name, last_name, role, use_password, hashed_password, code, email) VALUES (%s, %s, %s, %s, FALSE, 'NULL', %s, %s)").format(find_table("db_users", library)),
                    inserts,
                )
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except Exception as e:
        if "unique constraint" in str(e).lower() or "uniqueviolation" in type(e).__name__.lower():
            return jsonify({"status": "fail", "message": "Dubbel e-mailadres gevonden tijdens het importeren."}), 409
        logger.exception("Database error bij import_users")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    parts = []
    if added: parts.append(f"{added} toegevoegd")
    if updated: parts.append(f"{updated} bijgewerkt")
    return jsonify({
        "status": "success",
        "message": ", ".join(parts) if parts else "Niets gewijzigd",
        "conflicts": conflicts,
        "added": added,
        "updated": updated,
    }), 200

@csrf.exempt
@api_routes.route("/api/import/genres", methods=["POST"])
def import_genres():
    library = session.get("library")
    if not library or not is_allowed_to("admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    mode = data.get("mode", "add")

    if not items:
        return jsonify({"status": "fail", "message": "Geen items opgegeven"}), 400
    if len(items) > 5000:
        return jsonify({"status": "fail", "message": "Maximaal 5000 items per import"}), 400

    conflicts = []
    added = 0
    updated = 0

    try:
        existing_rows = sql_command(
            sql.SQL("SELECT name FROM {0}").format(find_table("genres", library))
        )
        existing_names = {r[0].lower() for r in existing_rows}

        replace_updates = []
        inserts = []
        for item in items:
            name = (item.get("name") or "").strip()
            code = normalize_code(item.get("code"))
            if not name:
                continue

            if name.lower() in existing_names:
                if mode == "replace":
                    replace_updates.append((code, name.lower()))
                    updated += 1
                else:
                    conflicts.append(name)
                continue

            inserts.append((name, code))
            existing_names.add(name.lower())

        steps = []
        if replace_updates:
            steps.append(
                (sql.SQL("UPDATE {0} SET code = %s WHERE LOWER(name) = %s").format(find_table("genres", library)), replace_updates)
            )
        if inserts:
            steps.append(
                (sql.SQL("INSERT INTO {0} (name, number_of_books, code) VALUES (%s, 0, %s)").format(find_table("genres", library)), inserts)
            )
        if steps:
            sql_transaction_bulk(steps)
        added = len(inserts)
    except Exception:
        logger.exception("Database error bij import_genres")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    parts = []
    if added: parts.append(f"{added} toegevoegd")
    if updated: parts.append(f"{updated} bijgewerkt")
    return jsonify({
        "status": "success",
        "message": ", ".join(parts) if parts else "Niets gewijzigd",
        "conflicts": conflicts,
        "added": added,
        "updated": updated,
    }), 200
