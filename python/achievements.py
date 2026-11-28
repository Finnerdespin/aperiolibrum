from contextlib import contextmanager
from psycopg import sql
from datetime import datetime, timezone, timedelta
import logging
import math
import random

from python.sql_utils import (
    _current_library,
    set_current_library,
    clear_current_library,
    find_table,
    sql_command,
    sql_execute,
)
from python.utils import subscription_allows, full_name_sql

logger = logging.getLogger(__name__)

# ==========================================
# ACHIEVEMENTS-CATALOGUS
# ==========================================
ACHIEVEMENTS = [
    {"key": "welcome", "name": "Welkom", "description": "Je hebt je account aangemaakt.", "badge": False, "icon": "smile", "xp": 10},
    {"key": "first_loan", "name": "Lener", "description": "Je hebt je eerste boek uitgeleend.", "badge": True, "icon": "book", "xp": 20},
    {"key": "first_return", "name": "Teruggebracht", "description": "Je hebt je eerste boek teruggebracht.", "badge": True, "icon": "rotate-ccw", "xp": 20},
    {"key": "first_reservation", "name": "Reserveerder", "description": "Je hebt je eerste boek gereserveerd.", "badge": True, "icon": "calendar", "xp": 20},
    {"key": "three_loans", "name": "Vlotte start", "description": "Je hebt 3 boeken uitgeleend.", "badge": False, "icon": "book", "xp": 25},
    {"key": "five_loans", "name": "Boekenworm", "description": "Je hebt 5 boeken uitgeleend.", "badge": True, "icon": "book", "xp": 35},
    {"key": "ten_loans", "name": "Avid Reader", "description": "Je hebt 10 boeken uitgeleend.", "badge": False, "icon": "book", "xp": 50},
    {"key": "star_collector", "name": "Sterrenverzamelaar", "description": "Je hebt 5 badges verdient.", "badge": True, "icon": "star", "xp": 40},
    {"key": "twenty_five_loans", "name": "Boekenverslinder", "description": "Je hebt 25 boeken uitgeleend.", "badge": True, "icon": "book", "xp": 75},
]

ACHIEVEMENT_BY_KEY = {a["key"]: a for a in ACHIEVEMENTS}
BADGE_KEYS = [a["key"] for a in ACHIEVEMENTS if a["badge"]]

# Mijlpaal-tellers, oplopend. Er wordt telkens maar één volgende, nog niet
# verdiende mijlpaal toegekend, zodat bestaande (historische) tellers niet
# alle badges in één keer uitdelen.
_LOAN_MILESTONES = [
    (3, "three_loans"),
    (5, "five_loans"),
    (10, "ten_loans"),
    (25, "twenty_five_loans"),
]
_RESERVATION_MILESTONES = []


def _next_loan_milestone(earned, count):
    """Geeft de eerstvolgende nog niet verdiende uitleen-mijlpaal, of None."""
    if count <= 0:
        return None
    if "first_loan" not in earned:
        return "first_loan"
    for threshold, key in _LOAN_MILESTONES:
        if key not in earned and count >= threshold:
            return key
    return None


def _next_reservation_milestone(earned, count):
    """Geeft de eerstvolgende nog niet verdiende reserverings-mijlpaal, of None."""
    if count <= 0:
        return None
    if "first_reservation" not in earned:
        return "first_reservation"
    for threshold, key in _RESERVATION_MILESTONES:
        if key not in earned and count >= threshold:
            return key
    return None


def _feature_enabled(feature, library):
    """True als de bibliotheek de betaalde add-on heeft (fail-closed)."""
    if not library:
        return False
    try:
        return bool(subscription_allows(feature, library))
    except Exception:
        logger.exception("Fout bij subscription_allows('%s')", feature)
        return False


def _shared_book_enabled(library):
    """Gedeelde-boekbeloning vraagt vrienden, prestaties én xp (fail-closed)."""
    return all(_feature_enabled(feature, library) for feature in ("vrienden", "prestaties", "xp"))


@contextmanager
def _library_context(library):
    """Zet de RLS-bibliotheek voor de duur van de actie, zonder de oude waarde te breken."""
    if not library:
        yield
        return
    had_prev = False
    prev = None
    try:
        prev = _current_library.get()
        had_prev = True
    except Exception:
        pass
    if prev != library:
        set_current_library(library)
    try:
        yield
    finally:
        if prev != library:
            if had_prev and prev is not None:
                set_current_library(prev)
            else:
                clear_current_library()


def _table(library):
    return find_table("achievements", library)


def _pair_key(a, b):
    """Canonieke sleutel voor een vriendenpaar (kleinste uuid eerst)."""
    if not a or not b:
        return ""
    low, high = sorted((str(a), str(b)))
    return f"{low}:{high}"


def _friendship_exists(library, user_uuid, other_uuid):
    """True als de vriendschap nog bestaat (paar staat in friendships)."""
    pair = _pair_key(user_uuid, other_uuid)
    if not library or not pair:
        return False
    low, high = pair.split(":", 1)
    try:
        with _library_context(library):
            rows = sql_command(
                sql.SQL("SELECT 1 FROM {0} WHERE user_a = %s AND user_b = %s").format(
                    find_table("friendships", library)
                ),
                (low, high),
            )
        return bool(rows)
    except Exception:
        logger.exception("Fout bij opzoeken vriendschap")
        return False


def _friend_display_name(library, other_uuid):
    """Naam van de andere vriend, met een veilige fallback."""
    if not library or not other_uuid:
        return "een vriend"
    try:
        with _library_context(library):
            rows = sql_command(
                sql.SQL("SELECT {0} FROM {1} WHERE uuid = %s").format(
                    full_name_sql(), find_table("db_users", library)
                ),
                (other_uuid,),
            )
        name = str(rows[0][0]).strip() if rows and rows[0] and rows[0][0] else ""
        return name or "een vriend"
    except Exception:
        logger.exception("Fout bij opzoeken naam van vriend")
        return "een vriend"


def _friend_badges(library, user_uuid):
    """Dynamische 'Beste vriend'-badges uit de vriendenboek-markers (nieuwste eerst)."""
    if not user_uuid or not _shared_book_enabled(library):
        return []
    badges = []
    try:
        with _library_context(library):
            rows = sql_command(
                sql.SQL(
                    "SELECT achievement_key, earned_at FROM {0} "
                    "WHERE user_uuid = %s AND achievement_key LIKE %s "
                    "ORDER BY earned_at DESC NULLS LAST"
                ).format(_table(library)),
                (user_uuid, SHARED_MARKER_PREFIX + "%"),
            )
        own_uuid = str(user_uuid)
        for key, earned_at in rows or []:
            # Oudere markers kunnen de canonieke pair bevatten: neem de uuid van de ander.
            others = [
                part for part in str(key)[len(SHARED_MARKER_PREFIX):].split(":")
                if part and part != own_uuid
            ]
            if not others or not _friendship_exists(library, own_uuid, others[0]):
                continue
            other_uuid = others[0]
            badges.append({
                "key": f"beste_vriend_{other_uuid}",
                "name": f"Beste vriend van {_friend_display_name(library, other_uuid)}",
                "icon": "users",
                "earned_at": earned_at,
            })
    except Exception:
        logger.exception("Fout bij ophalen vriendenbadges")
    return badges


def _friend_badges_for_users(library, user_uuids):
    """Geeft {uuid: [legacy badge-key of dynamische vriendenbadge, ...]} terug voor de ledenlijst."""
    result = {str(u): [] for u in user_uuids or []}
    if not result:
        return result
    try:
        with _library_context(library):
            rows = sql_command(sql.SQL("SELECT user_uuid, achievement_key FROM {0}").format(_table(library)))
        for user_uuid, key in rows or []:
            uuid_str = str(user_uuid)
            if uuid_str in result and str(key) in BADGE_KEYS:
                result[uuid_str].append(str(key))
    except Exception:
        logger.exception("Fout bij ophalen badges voor ledenlijst")
    # De extra gating (vrienden + prestaties + xp) zit in de helper; catalogus-badges blijven ongewijzigd.
    if _shared_book_enabled(library):
        for uuid_str in result:
            result[uuid_str].extend(_friend_badges(library, uuid_str))
    return result


def _badge_sort_key(badge):
    """Sorteersleutel voor badges, ook met lege of gemengde datums."""
    value = badge.get("earned_at")
    if not isinstance(value, datetime):
        return datetime.min.replace(tzinfo=timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _earned_map(library, user_uuid):
    """Geeft {achievement_key: {"earned_at": …, "xp": …}} terug voor een gebruiker."""
    with _library_context(library):
        rows = sql_command(
            sql.SQL("SELECT achievement_key, earned_at, xp FROM {0} WHERE user_uuid = %s").format(_table(library)),
            (user_uuid,),
        )
    return {r[0]: {"earned_at": r[1], "xp": r[2] or 0} for r in rows} if rows else {}


def award(library, user_uuid, keys):
    """Kent achievements toe (idempotent). XP wordt meegegeven. Nieuwe prestaties leveren een boost-bonus
    én een x{ACHIEVEMENT_BOOST_MULTIPLIER}-boost op. Fouten mogen de hoofdaactie nooit breken."""
    if not keys or not user_uuid:
        return
    if not _feature_enabled("prestaties", library):
        return
    inserted_keys = []
    with _library_context(library):
        for key in keys:
            if key not in ACHIEVEMENT_BY_KEY:
                continue
            try:
                affected = sql_execute(
                    sql.SQL(
                        "INSERT INTO {0} (user_uuid, achievement_key, xp) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING"
                    ).format(_table(library)),
                    (user_uuid, key, ACHIEVEMENT_BY_KEY[key]["xp"]),
                )
                if affected:
                    inserted_keys.append(key)
            except Exception:
                logger.exception("Fout bij toekennen achievement '%s'", key)
    if inserted_keys:
        _boost_bonus(library, user_uuid, sum(ACHIEVEMENT_BY_KEY[k]["xp"] for k in inserted_keys))
        add_xp_boost(library, user_uuid, ACHIEVEMENT_BOOST_MULTIPLIER, "achievement")


def revoke(library, user_uuid, keys):
    """Trekt achievements in (idempotent). Fouten mogen de hoofdaactie nooit breken."""
    if not keys or not user_uuid:
        return
    with _library_context(library):
        for key in keys:
            try:
                sql_execute(
                    sql.SQL("DELETE FROM {0} WHERE user_uuid = %s AND achievement_key = %s").format(_table(library)),
                    (user_uuid, key),
                )
            except Exception:
                logger.exception("Fout bij intrekken achievement '%s'", key)


def award_after_lending(library, user_uuid):
    """Achievements na een uitlening (telkens één volgende mijlpaal)."""
    if not user_uuid:
        return
    try:
        with _library_context(library):
            loan_count_rows = sql_command(
                sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s").format(find_table("loans", library)),
                (user_uuid,),
            )
        loan_count = loan_count_rows[0][0] if loan_count_rows and loan_count_rows[0][0] else 0
        earned = _earned_map(library, user_uuid)
        next_key = _next_loan_milestone(earned, loan_count)
        if next_key:
            award(library, user_uuid, [next_key])
    except Exception:
        logger.exception("Fout bij achievement-award na uitlening")


def award_after_reservation(library, user_uuid):
    """Achievements na een reservering (telkens één volgende mijlpaal)."""
    if not user_uuid:
        return
    try:
        with _library_context(library):
            rew_count_rows = sql_command(
                sql.SQL("SELECT COUNT(*)::int FROM {0} WHERE user_uuid = %s").format(find_table("reservations", library)),
                (user_uuid,),
            )
        res_count = rew_count_rows[0][0] if rew_count_rows and rew_count_rows[0][0] else 0
        earned = _earned_map(library, user_uuid)
        next_key = _next_reservation_milestone(earned, res_count)
        if next_key:
            award(library, user_uuid, [next_key])
    except Exception:
        logger.exception("Fout bij achievement-award na reservering")


def award_after_return(library, user_uuid):
    """Achievements na terugbrengen."""
    if not user_uuid:
        return
    award(library, user_uuid, ["first_return"])


def award_welcome(library, user_uuid):
    """Welkom-achievement bij registratie of login."""
    if user_uuid:
        award(library, user_uuid, ["welcome"])


def sync_badge_achievement(library, user_uuid):
    """Kent 'star_collector' toe zodra iemand 5 badges heeft."""
    if not user_uuid:
        return
    try:
        earned = _earned_map(library, user_uuid)
        badge_count = sum(1 for k in BADGE_KEYS if k in earned)
        if badge_count >= 5:
            award(library, user_uuid, ["star_collector"])
    except Exception:
        logger.exception("Fout bij sync_badge_achievement")


def get_achievements(library, user_uuid):
    """Geeft de catalogus terug met per achievement of/wanneer ie verdiend is."""
    if not _feature_enabled("prestaties", library):
        return []
    earned = _earned_map(library, user_uuid)
    result = []
    for a in ACHIEVEMENTS:
        item = dict(a)
        info = earned.get(a["key"])
        item["earned_at"] = info["earned_at"] if info else None
        item["xp_gained"] = info["xp"] if info else None
        item["earned"] = a["key"] in earned
        result.append(item)
    return result


def get_user_badges(library, user_uuid):
    """Geeft de verdiende badges terug (badge=True), nieuwste eerst."""
    if not _feature_enabled("prestaties", library):
        return []
    earned = _earned_map(library, user_uuid)
    badges = []
    for a in ACHIEVEMENTS:
        if a["badge"] and a["key"] in earned:
            badges.append({"key": a["key"], "name": a["name"], "icon": a["icon"], "earned_at": earned[a["key"]]["earned_at"]})
    # Dynamische vriendenbadges zijn intern gegate op vrienden + prestaties + xp.
    badges.extend(_friend_badges(library, user_uuid))
    badges.sort(key=_badge_sort_key, reverse=True)
    return badges


def badges_for_users(library, user_uuids):
    """Geeft {user_uuid: [badge_key, ...]} terug voor een set gebruikers (ledenlijst)."""
    if not user_uuids:
        return {}
    if not _feature_enabled("prestaties", library):
        return {}
    result = {str(u): [] for u in user_uuids}
    try:
        with _library_context(library):
            rows = sql_command(sql.SQL("SELECT user_uuid, achievement_key FROM {0}").format(_table(library)))
        for user_uuid, key in rows:
            uuid_str = str(user_uuid)
            if uuid_str in result and str(key) in BADGE_KEYS:
                result[uuid_str].append(str(key))
    except Exception:
        logger.exception("Fout bij ophalen badges voor ledenlijst")
    # Dynamische vriendenbadges (dicts) naast de legacy badge-keys; interne gating geldt.
    for uuid_str in result:
        result[uuid_str].extend(_friend_badges(library, uuid_str))
    return result


# ==========================================
# XP & LEVEL
# ==========================================
LEVEL_XP_DIVISOR = 70
LEVEL_EXPONENT = 5 / 6
MAX_LEVEL = 50
XP_PER_LOAN = 5

# Gedeeld boek: beloning als twee vrienden hetzelfde boek terugbrengen.
SHARED_BOOK_XP = 100
SHARED_BOOST_MULTIPLIER = 3
SHARED_MARKER_PREFIX = "vriendenboek:"

# ==========================================
# XP-BOOSTS
# ==========================================
BOOST_DAYS = 3  # duur van een boost
BOOST_MAX = 10  # hoogste multiplier, hoger stapelen wordt afgekapt
BOOST_X2_CHANCE = 1 / 10  # kans op een x2-boost bij inloggen
BOOST_X3_CHANCE = 1 / 30  # kans op een x3-boost bij inloggen (max telt)
ACHIEVEMENT_BOOST_MULTIPLIER = 2  # boost die je krijgt bij een nieuwe prestatie


def total_xp(library, user_uuid):
    """Totaal verdiende XP van een gebruiker: achievements.xp + xp_log."""
    if not user_uuid or not library:
        return 0
    if not _feature_enabled("xp", library):
        return 0
    total = 0
    try:
        with _library_context(library):
            rows = sql_command(
                sql.SQL("SELECT COALESCE(SUM(xp), 0)::int FROM {0} WHERE user_uuid = %s").format(_table(library)),
                (user_uuid,),
            )
        total += rows[0][0] if rows else 0
    except Exception:
        logger.exception("Fout bij ophalen XP (achievements)")
    try:
        with _library_context(library):
            rows = sql_command(
                sql.SQL("SELECT COALESCE(SUM(amount), 0)::int FROM {0} WHERE user_uuid = %s").format(find_table("xp_log", library)),
                (user_uuid,),
            )
        total += rows[0][0] if rows else 0
    except Exception:
        logger.exception("Fout bij ophalen XP (xp_log)")
    return total


def add_xp_log(library, user_uuid, amount, reason=""):
    """Logt XP voor een gebruiker."""
    if not user_uuid or not library or not amount:
        return
    if not _feature_enabled("xp", library):
        return
    try:
        with _library_context(library):
            sql_execute(
                sql.SQL("INSERT INTO {0} (user_uuid, amount, reason) VALUES (%s, %s, %s)").format(find_table("xp_log", library)),
                (user_uuid, amount, reason),
            )
    except Exception:
        logger.exception("Fout bij loggen XP")

def get_level_progress(xp):
    """Level o.b.v. de formule LVL = (xp / 70)^(5/6), gecapt op MAX_LEVEL."""
    if xp <= 0:
        return {
            "xp": 0, "raw": 0.0, "level": 0, "into_next": 0.0,
            "next_level": 1, "xp_to_next": round(LEVEL_XP_DIVISOR), "maxed": False,
        }
    raw = (xp / LEVEL_XP_DIVISOR) ** LEVEL_EXPONENT
    level = int(math.floor(min(raw, MAX_LEVEL)))
    if level >= MAX_LEVEL:
        return {
            "xp": xp, "raw": float(MAX_LEVEL), "level": MAX_LEVEL,
            "into_next": 0.0, "next_level": MAX_LEVEL, "xp_to_next": 0, "maxed": True,
        }
    into_next = raw - level
    xp_to_next = round(LEVEL_XP_DIVISOR * ((level + 1) ** (1 / LEVEL_EXPONENT)) - xp)
    return {
        "xp": xp,
        "raw": raw,
        "level": level,
        "into_next": into_next,
        "next_level": level + 1,
        "xp_to_next": max(xp_to_next, 0),
        "maxed": False,
    }


def _boost_table(library):
    return find_table("xp_boosts", library)


def get_xp_multiplier(library, user_uuid):
    """Geeft de huidige XP-vermenigvuldiger (1 als er geen actieve boost is)."""
    if not library or not user_uuid:
        return 1
    if not _feature_enabled("xp", library):
        return 1
    try:
        with _library_context(library):
            rows = sql_command(
                sql.SQL("SELECT multiplier FROM {0} WHERE user_uuid = %s AND expires_at > now()").format(
                    _boost_table(library)
                ),
                (user_uuid,),
            )
        if rows and rows[0][0]:
            return int(rows[0][0])
        return 1
    except Exception:
        logger.exception("Fout bij ophalen xp-boost multiplier")
        return 1


def get_active_boost(library, user_uuid):
    """Geeft de actieve boost terug als dict, of None."""
    if not library or not user_uuid:
        return None
    if not _feature_enabled("xp", library):
        return None
    try:
        with _library_context(library):
            rows = sql_command(
                sql.SQL("SELECT multiplier, expires_at, source FROM {0} WHERE user_uuid = %s AND expires_at > now()").format(
                    _boost_table(library)
                ),
                (user_uuid,),
            )
        if not rows:
            return None
        expires_at = rows[0][1]
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return {
            "multiplier": int(rows[0][0]),
            "expires_at": expires_at,
            "source": rows[0][2],
        }
    except Exception:
        logger.exception("Fout bij ophalen actieve xp-boost")
        return None
def add_xp_boost(library, user_uuid, multiplier, source=""):
    """Kent een XP-boost toe (vermenigvuldigend, max BOOST_MAX, timer reset). Faalt nooit."""
    if not library or not user_uuid:
        return 0
    if not _feature_enabled("xp", library):
        return 0
    multiplier = int(multiplier)
    if multiplier < 2:
        return 0
    current = get_xp_multiplier(library, user_uuid)
    new_mult = min(current * multiplier, BOOST_MAX)
    try:
        with _library_context(library):
            sql_execute(
                sql.SQL(
                    "INSERT INTO {0} (user_uuid, multiplier, source, expires_at) VALUES (%s, %s, %s, now() + make_interval(days => %s)) "
                    "ON CONFLICT (user_uuid) DO UPDATE SET multiplier = EXCLUDED.multiplier, source = EXCLUDED.source, "
                    "expires_at = EXCLUDED.expires_at, updated_at = now()"
                ).format(_boost_table(library)),
                (user_uuid, new_mult, source or None, BOOST_DAYS),
            )
        return new_mult
    except Exception:
        logger.exception("Fout bij toekennen xp-boost voor user %s", user_uuid)
        return 0


def set_xp_boost(library, user_uuid, multiplier, source=""):
    """Zet een boost op minimaal multiplier (max BOOST_MAX) en reset de timer. Faalt nooit.

    Anders dan add_xp_boost() vermenigvuldigt dit niet met de huidige boost:
    een sterkere bestaande boost blijft dus behouden.
    """
    if not library or not user_uuid:
        return 0
    if not _feature_enabled("xp", library):
        return 0
    try:
        multiplier = int(multiplier)
    except (TypeError, ValueError):
        return 0
    if multiplier < 2:
        return 0
    current = get_xp_multiplier(library, user_uuid)
    new_mult = min(max(current, multiplier), BOOST_MAX)
    try:
        with _library_context(library):
            sql_execute(
                sql.SQL(
                    "INSERT INTO {0} (user_uuid, multiplier, source, expires_at) VALUES (%s, %s, %s, now() + make_interval(days => %s)) "
                    "ON CONFLICT (user_uuid) DO UPDATE SET multiplier = EXCLUDED.multiplier, source = EXCLUDED.source, "
                    "expires_at = EXCLUDED.expires_at, updated_at = now()"
                ).format(_boost_table(library)),
                (user_uuid, new_mult, source or None, BOOST_DAYS),
            )
        return new_mult
    except Exception:
        logger.exception("Fout bij instellen xp-boost voor user %s", user_uuid)
        return 0


def _boost_roll(r):
    """Bepaalt de boost op basis van één worp: first x3 (BOOST_X3_CHANCE), anders x2 (BOOST_X2_CHANCE). Max telt."""
    if r < BOOST_X3_CHANCE:
        return 3
    if r < BOOST_X2_CHANCE:
        return 2
    return 0


def roll_login_boost(library, user_uuid):
    """Worpt bij inloggen of de gebruiker een x2- of x3-boost krijgt. Geeft 0, 2 of 3 terug."""
    if not library or not user_uuid:
        return 0
    if not _feature_enabled("xp", library):
        return 0
    try:
        granted = _boost_roll(random.random())
        if granted:
            add_xp_boost(library, user_uuid, granted, "login")
        return granted
    except Exception:
        logger.exception("Fout bij login xp-boost-rol voor user %s", user_uuid)
        return 0


def award_login_rewards(user_uuid, library):
    """Kent alle inlogbeloningen toe en geeft de verkregen xp-boost terug (0, 2 of 3).

    Fail-soft: elke beloning wordt afzonderlijk beschermd, zodat een fout nooit
    de geslaagde login zelf laat mislukken. Er worden geen identifiers gelogd.
    """
    granted = 0
    try:
        award_welcome(library, user_uuid)
    except Exception:
        logger.exception("Fout bij toekennen welkomstprestatie na inloggen")
    try:
        granted = roll_login_boost(library, user_uuid) or 0
    except Exception:
        logger.exception("Fout bij toekennen xp-boost na inloggen")
    return granted


def _boost_bonus(library, user_uuid, base_xp):
    """Schrijft de bonus-XP weg wanneer er een boost actief is (alleen automatische XP)."""
    if not base_xp or base_xp <= 0:
        return
    mult = get_xp_multiplier(library, user_uuid)
    if mult > 1:
        add_xp_log(library, user_uuid, base_xp * (mult - 1), "boost")


def award_loan_xp(library, user_uuid):
    """XP per uitlening, inclusief eventuele boost-bonus."""
    if not library or not user_uuid:
        return
    if not _feature_enabled("xp", library):
        return
    add_xp_log(library, user_uuid, XP_PER_LOAN, "uitlening")
    _boost_bonus(library, user_uuid, XP_PER_LOAN)


def reward_shared_book(library, user_uuid, book_uuid):
    """Beloon twee vrienden die hetzelfde boek terugbrachten (één keer per vriendschap).

    Vereist vrienden, prestaties én xp. Fouten mogen de hoofdaactie nooit breken.
    """
    if not library or not user_uuid or not book_uuid:
        return False
    if not _shared_book_enabled(library):
        return False
    try:
        user_uuid = str(user_uuid)
        book_uuid = str(book_uuid)
        with _library_context(library):
            # Eén geaccepteerde vriend met een teruggebrachte lening voor ditzelfde boek.
            friend_rows = sql_command(
                sql.SQL("""
                    SELECT l.user_uuid
                    FROM {0} l
                    JOIN {1} f
                      ON (f.user_a = %s AND f.user_b = l.user_uuid)
                      OR (f.user_b = %s AND f.user_a = l.user_uuid)
                    WHERE l.book_uuid = %s
                      AND l.returned_at IS NOT NULL
                      AND l.user_uuid <> %s
                    ORDER BY l.returned_at DESC
                    LIMIT 1
                """).format(find_table("loans", library), find_table("friendships", library)),
                (user_uuid, user_uuid, book_uuid, user_uuid),
            )
            if not friend_rows or not friend_rows[0][0]:
                return False
            other_uuid = str(friend_rows[0][0])

            # Markers zijn de idempotency-check: één rij per kant van het paar.
            key_for_user = SHARED_MARKER_PREFIX + other_uuid
            key_for_other = SHARED_MARKER_PREFIX + user_uuid
            existing = sql_command(
                sql.SQL(
                    "SELECT 1 FROM {0} WHERE (user_uuid = %s AND achievement_key = %s) "
                    "OR (user_uuid = %s AND achievement_key = %s) LIMIT 1"
                ).format(_table(library)),
                (user_uuid, key_for_user, other_uuid, key_for_other),
            )
            if existing:
                return False

            insert_sql = sql.SQL(
                "INSERT INTO {0} (user_uuid, achievement_key, xp) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING"
            ).format(_table(library))
            delete_sql = sql.SQL("DELETE FROM {0} WHERE user_uuid = %s AND achievement_key = %s").format(_table(library))
            inserted_user = sql_execute(insert_sql, (user_uuid, key_for_user, 0))
            inserted_other = sql_execute(insert_sql, (other_uuid, key_for_other, 0))
            if not inserted_user or not inserted_other:
                # Half gemarkeerd paar blokkeert een retry: ruim op wat zojuist is ingevoegd.
                if inserted_user:
                    sql_execute(delete_sql, (user_uuid, key_for_user))
                if inserted_other:
                    sql_execute(delete_sql, (other_uuid, key_for_other))
                return False
    except Exception:
        logger.exception("Fout bij belonen gedeeld boek")
        return False

    for uuid in (user_uuid, other_uuid):
        add_xp_log(library, uuid, SHARED_BOOK_XP, "vriendenboek")
        set_xp_boost(library, uuid, SHARED_BOOST_MULTIPLIER, "vriendenboek")
    return True
