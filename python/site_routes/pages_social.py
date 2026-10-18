"""Vriendenpagina: vriendenlijst, verzoeken en boekaanbevelingen.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import render_template, redirect, url_for

from python.sql_utils import *
from python.utils import *

from ._shared import non_api_routes, logger
from ._constants import *
from .api_friends import _is_recommend_blocked


@non_api_routes.route("/friends/")
def friends_menu():
    if not logged_in():
        return redirect(url_for("non_api_routes.home"))
    if not subscription_allows("vrienden"):
        return redirect(url_for("non_api_routes.books_menu"))

    library = session["library"]
    user_uuid = str(session.get("user"))

    friends = []
    incoming = []
    outgoing = []
    received = []
    sent = []
    members = []

    try:
        friends = [
            {"uuid": str(r[0]), "name": r[1], "avatar": r[2] or ""}
            for r in sql_command(
                sql.SQL("""
                    SELECT u.uuid, {2}, u.avatar_url
                    FROM {0} f
                    JOIN {1} u ON u.uuid = CASE WHEN f.user_a = %s THEN f.user_b ELSE f.user_a END
                    WHERE f.user_a = %s OR f.user_b = %s
                    ORDER BY {2}
                """).format(
                    find_table("friendships", library),
                    find_table("db_users", library),
                    full_name_sql(),
                ),
                (user_uuid, user_uuid, user_uuid),
            )
        ]
        incoming = [
            {"id": int(r[0]), "uuid": str(r[1]), "name": r[2], "avatar": r[3] or ""}
            for r in sql_command(
                sql.SQL("""
                    SELECT r.id, r.sender_uuid, {2}, u.avatar_url
                    FROM {0} r
                    JOIN {1} u ON u.uuid = r.sender_uuid
                    WHERE r.receiver_uuid = %s AND r.status = 'pending'
                    ORDER BY {2}
                """).format(
                    find_table("friend_requests", library),
                    find_table("db_users", library),
                    full_name_sql(),
                ),
                (user_uuid,),
            )
        ]
        outgoing = [
            {"id": int(r[0]), "uuid": str(r[1]), "name": r[2], "avatar": r[3] or ""}
            for r in sql_command(
                sql.SQL("""
                    SELECT r.id, r.receiver_uuid, {2}, u.avatar_url
                    FROM {0} r
                    JOIN {1} u ON u.uuid = r.receiver_uuid
                    WHERE r.sender_uuid = %s AND r.status = 'pending'
                    ORDER BY {2}
                """).format(
                    find_table("friend_requests", library),
                    find_table("db_users", library),
                    full_name_sql(),
                ),
                (user_uuid,),
            )
        ]
        received = [
            {
                "id": int(r[0]),
                "book_uuid": str(r[1]),
                "book_name": r[2],
                "book_code": r[3] or "",
                "person": r[4],
                "note": r[5] or "",
                "read": bool(r[6]),
            }
            for r in sql_command(
                sql.SQL("""
                    SELECT r.id, b.uuid, b.name, b.code, {3}, r.note, (r.read_at IS NOT NULL)
                    FROM {0} r
                    JOIN {1} b ON b.uuid = r.book_uuid
                    JOIN {2} u ON u.uuid = r.sender_uuid
                    WHERE r.receiver_uuid = %s
                    ORDER BY r.created_at DESC
                """).format(
                    find_table("book_recommendations", library),
                    find_table("books", library),
                    find_table("db_users", library),
                    full_name_sql(),
                ),
                (user_uuid,),
            )
        ]
        sent = [
            {
                "id": int(r[0]),
                "book_uuid": str(r[1]),
                "book_name": r[2],
                "book_code": r[3] or "",
                "person": r[4],
                "note": r[5] or "",
            }
            for r in sql_command(
                sql.SQL("""
                    SELECT r.id, b.uuid, b.name, b.code, {3}, r.note
                    FROM {0} r
                    JOIN {1} b ON b.uuid = r.book_uuid
                    JOIN {2} u ON u.uuid = r.receiver_uuid
                    WHERE r.sender_uuid = %s
                    ORDER BY r.created_at DESC
                """).format(
                    find_table("book_recommendations", library),
                    find_table("books", library),
                    find_table("db_users", library),
                    full_name_sql(),
                ),
                (user_uuid,),
            )
        ]
        members = [
            {"uuid": str(r[0]), "name": r[1], "avatar": r[2] or ""}
            for r in sql_command(
                sql.SQL("""
                    SELECT u.uuid, {1}, u.avatar_url
                    FROM {0} u
                    WHERE u.uuid <> %s
                      AND NOT EXISTS (
                          SELECT 1 FROM {2} f
                          WHERE f.user_a = LEAST(u.uuid, %s) AND f.user_b = GREATEST(u.uuid, %s)
                      )
                      AND NOT EXISTS (
                          SELECT 1 FROM {3} r
                          WHERE r.status = 'pending'
                            AND ((r.sender_uuid = u.uuid AND r.receiver_uuid = %s)
                                 OR (r.sender_uuid = %s AND r.receiver_uuid = u.uuid))
                      )
                    ORDER BY {1}
                """).format(
                    find_table("db_users", library),
                    full_name_sql(),
                    find_table("friendships", library),
                    find_table("friend_requests", library),
                ),
                (user_uuid, user_uuid, user_uuid, user_uuid, user_uuid),
            )
        ]
    except psycopg.Error:
        logger.exception("Database error bij friends_menu")

    try:
        recv_blocked = _is_recommend_blocked(library, user_uuid)
    except Exception:
        recv_blocked = False

    return render_template(
        "friends/main.html",
        friends=friends,
        incoming=incoming,
        outgoing=outgoing,
        received=received,
        sent=sent,
        members=members,
        recommend_blocked=recv_blocked,
        active="friends",
    )
