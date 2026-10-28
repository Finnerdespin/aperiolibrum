from flask import session, request, jsonify
from ._shared import api_routes, csrf, limiter

@csrf.exempt
@api_routes.route("/api/lang", methods=["POST"])
@limiter.limit("30 per minute")
def set_lang():
    data = request.get_json(silent=True) or {}
    lang = (data.get("lang") or "").strip().lower()
    if lang in ("nl", "en"):
        session["lang"] = lang
        return jsonify({"status": "ok", "lang": lang})
    return jsonify({"status": "error", "message": "Taal niet ondersteund"}), 400
