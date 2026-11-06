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
    # League-achievements: verdiend bij het bereiken van een XP-drempel
    {"key": "league_silver", "name": "Zilveren lid", "description": "Je hebt 100 XP bereikt en de Zilver-league betreden.", "badge": True, "icon": "star", "xp": 15},
    {"key": "league_gold", "name": "Gouden lid", "description": "Je hebt 300 XP bereikt en de Goud-league betreden.", "badge": True, "icon": "star", "xp": 25},
    {"key": "league_platinum", "name": "Platinum lid", "description": "Je hebt 600 XP bereikt en de Platinum-league betreden.", "badge": True, "icon": "star", "xp": 40},
    {"key": "league_diamond", "name": "Diamond lid", "description": "Je hebt 1000 XP bereikt en de Diamond-league betreden.", "badge": True, "icon": "star", "xp": 60},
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
_RESERVATION_MILESTONES = [
    (5, "five_reservations"),
]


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
    earned = _earned_map(library, user_uuid)
    badges = []
    for a in ACHIEVEMENTS:
        if a["badge"] and a["key"] in earned:
            badges.append({"key": a["key"], "name": a["name"], "icon": a["icon"], "earned_at": earned[a["key"]]["earned_at"]})
    badges.sort(key=lambda b: b["earned_at"])
    return badges


def badges_for_users(library, user_uuids):
    """Geeft {user_uuid: [badge_key, ...]} terug voor een set gebruikers (ledenlijst)."""
    if not user_uuids:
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
    return result


# ==========================================
# XP & LEVEL
# ==========================================
LEVEL_XP_DIVISOR = 70
LEVEL_EXPONENT = 5 / 6
MAX_LEVEL = 50
XP_PER_LOAN = 5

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
    try:
        with _library_context(library):
            sql_execute(
                sql.SQL("INSERT INTO {0} (user_uuid, amount, reason) VALUES (%s, %s, %s)").format(find_table("xp_log", library)),
                (user_uuid, amount, reason),
            )
    except Exception:
        logger.exception("Fout bij loggen XP")


def award_league_achievements(library, user_uuid):
    """Kent league-achievements toe op basis van het totaal aantal XP (idempotent)."""
    if not user_uuid or not library:
        return []
    xp = total_xp(library, user_uuid)
    earned = set(_earned_map(library, user_uuid).keys()) if False else set()
    try:
        earned = set(_earned_map(library, user_uuid).keys())
    except Exception:
        earned = set()
    inserted = []
    thresholds = [(100, "league_silver"), (300, "league_gold"), (600, "league_platinum"), (1000, "league_diamond")]
    for threshold, key in thresholds:
        if xp >= threshold and key not in earned:
            try:
                with _library_context(library):
                    sql_execute(
                        sql.SQL("INSERT INTO {0} (user_uuid, achievement_key, xp) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING").format(_table(library)),
                        (user_uuid, key, ACHIEVEMENT_BY_KEY[key]["xp"]),
                    )
                inserted.append(key)
                earned.add(key)
            except Exception:
                logger.exception("Fout bij toekennen league-achievement %s", key)
    return inserted
    """Voegt een XP-regel toe (bv. per lening of handmatig). Faalt nooit."""
    if not library or not user_uuid or not amount:
        return
    try:
        with _library_context(library):
            sql_execute(
                sql.SQL("INSERT INTO {0} (user_uuid, amount, reason) VALUES (%s, %s, %s)").format(
                    find_table("xp_log", library)
                ),
                (user_uuid, int(amount), reason or None),
            )
    except Exception:
        logger.exception("Fout bij XP-log voor user %s", user_uuid)


# ==========================================
# XP-BOOSTS
# ==========================================
def _boost_table(library):
    return find_table("xp_boosts", library)


def get_xp_multiplier(library, user_uuid):
    """Geeft de huidige XP-vermenigvuldiger (1 als er geen actieve boost is)."""
    if not library or not user_uuid:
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
    multiplier = int(multiplier)
    if multiplier < 2:
        return 0
    current = get_xp_multiplier(library, user_uuid)
    new_mult = min(current * multiplier, BOOST_MAX)
    try:
        with _library_context(library):
            sql_execute(
                sql.SQL(
                    "INSERT INTO {0} (user_uuid, multiplier, source, expires_at) VALUES (%s, %s, %s, now() + interval '%s days') "
                    "ON CONFLICT (user_uuid) DO UPDATE SET multiplier = EXCLUDED.multiplier, source = EXCLUDED.source, "
                    "expires_at = EXCLUDED.expires_at, updated_at = now()"
                ).format(_boost_table(library)),
                (user_uuid, new_mult, source or None, BOOST_DAYS),
            )
        return new_mult
    except Exception:
        logger.exception("Fout bij toekennen xp-boost voor user %s", user_uuid)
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
    try:
        granted = _boost_roll(random.random())
        if granted:
            add_xp_boost(library, user_uuid, granted, "login")
        return granted
    except Exception:
        logger.exception("Fout bij login xp-boost-rol voor user %s", user_uuid)
        return 0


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
    add_xp_log(library, user_uuid, XP_PER_LOAN, "uitlening")
    _boost_bonus(library, user_uuid, XP_PER_LOAN)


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