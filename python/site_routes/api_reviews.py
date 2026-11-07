"""Boekbeoordelingen en sterrenwaarderingen.

Onderdeel van `python.site_routes`; zie `__init__.py` voor de structuur.
"""

from flask import jsonify
from python.sql_utils import *
from python.utils import *
from ._shared import api_routes, csrf, limiter, logger
from ._constants import *


def _reviews_table(library):
    return sql.Identifier("books", library + "_reviews")


@csrf.exempt
@api_routes.route("/api/books/<book_uuid>/reviews", methods=["GET"])
@limiter.limit("60 per minute")
def list_reviews(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        rows = sql_command(
            sql.SQL("""SELECT r.id, r.user_uuid, {0}, r.rating, r.review, r.created_at, r.updated_at
                       FROM {1} r
                       JOIN {2} u ON u.uuid = r.user_uuid
                       WHERE r.book_uuid = %s
                       ORDER BY r.created_at DESC""").format(
                full_name_sql(),
                _reviews_table(library),
                find_table("db_users", library),
            ),
            (book_uuid,),
        )
        reviews = [
            {
                "id": r[0],
                "user_uuid": str(r[1]),
                "user": r[2],
                "rating": r[3],
                "review": r[4],
                "created_at": r[5].isoformat() if r[5] else None,
                "updated_at": r[6].isoformat() if r[6] else None,
                "own": str(r[1]) == str(user_uuid),
            }
            for r in rows
        ]
        # samenvatting
        agg = sql_command(
            sql.SQL("SELECT COALESCE(AVG(rating),0)::numeric(3,2), COUNT(*)::int FROM {0} WHERE book_uuid = %s").format(_reviews_table(library)),
            (book_uuid,),
        )
        avg_rating = float(agg[0][0]) if agg else 0.0
        count = agg[0][1] if agg else 0
    except Exception:
        logger.exception("Database error bij list_reviews")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "reviews": reviews, "average": avg_rating, "count": count}), 200


@csrf.exempt
@api_routes.route("/api/books/<book_uuid>/reviews", methods=["POST"])
@limiter.limit("20 per minute")
def upsert_review(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    data = request.get_json(silent=True) or {}
    try:
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        return jsonify({"status": "fail", "message": "Rating (1-5) vereist"}), 400
    if rating < 1 or rating > 5:
        return jsonify({"status": "fail", "message": "Rating moet tussen 1 en 5 zijn"}), 400
    review = (data.get("review") or "").strip() or None
    if review and len(review) > 2000:
        return jsonify({"status": "fail", "message": "Beoordeling te lang (max 2000 tekens)"}), 400

    # alleen lezers die het boek hebben geleend (of admins) mogen beoordelen
    role = session.get("user_role")
    if role not in ("super_owner", "owner", "co-owner", "admin"):
        loaned = sql_command(
            sql.SQL("SELECT 1 FROM {0} WHERE book_uuid = %s AND user_uuid = %s LIMIT 1").format(find_table("loans", library)),
            (book_uuid, user_uuid),
        )
        if not loaned:
            return jsonify({"status": "fail", "message": "Je kunt alleen boeken beoordelen die je hebt geleend"}), 403

    try:
        sql_command(
            sql.SQL("""INSERT INTO {0} (book_uuid, user_uuid, rating, review)
                       VALUES (%s, %s, %s, %s)
                       ON CONFLICT (book_uuid, user_uuid)
                       DO UPDATE SET rating = EXCLUDED.rating, review = EXCLUDED.review, updated_at = now()""").format(_reviews_table(library)),
            (book_uuid, user_uuid, rating, review),
        )
    except Exception:
        logger.exception("Database error bij upsert_review")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Beoordeling opgeslagen"}), 200


@csrf.exempt
@api_routes.route("/api/books/<book_uuid>/reviews/mine", methods=["DELETE"])
@limiter.limit("20 per minute")
def delete_my_review(book_uuid):
    library = session.get("library")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE book_uuid = %s AND user_uuid = %s").format(_reviews_table(library)),
            (book_uuid, user_uuid),
        )
    except Exception:
        logger.exception("Database error bij delete_my_review")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Beoordeling verwijderd"}), 200


@csrf.exempt
@api_routes.route("/api/reviews/<int:review_id>", methods=["DELETE"])
@limiter.limit("30 per minute")
def delete_review(review_id):
    library = session.get("library")
    role = session.get("user_role")
    user_uuid = session.get("user")
    if not library or not user_uuid:
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403
    if role not in ("super_owner", "owner", "co-owner", "admin"):
        return jsonify({"status": "fail", "message": "Geen toegang"}), 403

    try:
        sql_execute(
            sql.SQL("DELETE FROM {0} WHERE id = %s").format(_reviews_table(library)),
            (review_id,),
        )
    except Exception:
        logger.exception("Database error bij delete_review")
        return jsonify({"status": "fail", "message": "Serverfout"}), 500

    return jsonify({"status": "success", "message": "Beoordeling verwijderd"}), 200
