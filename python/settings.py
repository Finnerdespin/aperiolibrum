import logging
from flask import g
from psycopg import sql

from python.sql_utils import sql_command, sql_execute, find_table

logger = logging.getLogger(__name__)

LIBRARY_SETTINGS = {
    "default_loan_days": ("default_loan_days", int, 21),
    "reservation_hold_days": ("reservation_hold_days", int, 7),
    "reservation_max_active": ("reservation_max_active", int, 5),
    "reservation_max_missed": ("reservation_max_missed", int, 5),
    "retention_loans_days": ("retention_loans_days", int, 730),
    "retention_reservations_days": ("retention_reservations_days", int, 365),
    "loan_reminder_days": ("loan_reminder_days", str, "7,5,3,2,1"),
    "notify_hour": ("notify_hour", int, 8),
    "email_notifications_default": ("email_notifications_default", bool, True),
    "kiosk_roles": ("kiosk_roles", str, "super_owner,owner,co-owner,admin"),
    "fine_grace_days": ("fine_grace_days", int, 0),
    "barcode_enter": ("barcode_enter", bool, False),
    "primary_color": ("primary_color", str, ""),
}

USER_SETTINGS = {
    "theme": ("theme", str, "light"),
    "language": ("language", str, "nl"),
    "timezone": ("timezone", str, ""),
    "dashboard_period": ("dashboard_period", str, "365d"),
    "notify_reminders": ("notify_reminders", bool, True),
    "notify_overdue": ("notify_overdue", bool, True),
    "profile_visibility": ("profile_visibility", str, "public"),
}


def _col(settings_map, key):
    spec = settings_map.get(key)
    if not spec:
        return None
    return spec[0]


def library_setting(library, key, default=None):
    if default is None:
        default = LIBRARY_SETTINGS.get(key, (None, None, None))[2]
    col = _col(LIBRARY_SETTINGS, key)
    if not col or not library:
        return default
    try:
        rows = sql_command("SELECT {} FROM all_dbs WHERE name_db = %s".format(col), (library,))
        if rows and rows[0][0] is not None:
            val = rows[0][0]
            typ = LIBRARY_SETTINGS[key][1]
            if typ is bool:
                return bool(val)
            if typ is int:
                return int(val)
            return val
    except Exception:
        logger.exception("Fout bij lezen bibliotheekinstelling '%s'", key)
    return default


def user_setting(library, user_uuid, key, default=None):
    if default is None:
        default = USER_SETTINGS.get(key, (None, None, None))[2]
    col = _col(USER_SETTINGS, key)
    if not col or not library or not user_uuid:
        return default
    try:
        table = find_table("db_users", library)
        rows = sql_command(
            sql.SQL("SELECT " + col + " FROM {0} WHERE uuid = %s").format(table),
            (user_uuid,),
        )
        if rows and rows[0][0] is not None:
            val = rows[0][0]
            typ = USER_SETTINGS[key][1]
            if typ is bool:
                return bool(val)
            return val
    except Exception:
        logger.exception("Fout bij lezen gebruikersinstelling '%s'", key)
    return default


def _user_setting_cache():
    """Per-request cache voor user_setting (zonder app-context: lege dict)."""
    try:
        cache = getattr(g, "_user_setting_cache", None)
        if cache is None:
            cache = {}
            g._user_setting_cache = cache
        return cache
    except RuntimeError:
        return {}


def cached_user_setting(library, user_uuid, key, default=None):
    """Leest een gebruikersinstelling één keer per request uit de DB.

    De cache staat op `flask.g` (net als bij subscription_allows), dus er is
    geen cross-request-lekkage en de sessie wordt niet aangepast. Zonder
    bibliotheek of gebruiker wordt direct de default teruggegeven.
    """
    if default is None:
        default = USER_SETTINGS.get(key, (None, None, None))[2]
    if not library or not user_uuid:
        return default
    cache = _user_setting_cache()
    cache_key = (library, str(user_uuid), key, repr(default))
    if cache_key not in cache:
        cache[cache_key] = user_setting(library, user_uuid, key, default)
    return cache[cache_key]


def set_library_setting(library, key, value):
    col = _col(LIBRARY_SETTINGS, key)
    if not col or not library:
        return False
    try:
        sql_execute("UPDATE all_dbs SET {} = %s WHERE name_db = %s".format(col), (value, library))
        return True
    except Exception:
        logger.exception("Fout bij schrijven bibliotheekinstelling '%s'", key)
        return False


def set_user_setting(library, user_uuid, key, value):
    col = _col(USER_SETTINGS, key)
    if not col or not library or not user_uuid:
        return False
    try:
        table = find_table("db_users", library)
        sql_execute(
            sql.SQL("UPDATE {0} SET " + col + " = %s WHERE uuid = %s").format(table),
            (value, user_uuid),
        )
        # Invalideer de per-request cache, zodat een latere render in dezelfde
        # request niet de oude waarde toont.
        cache = _user_setting_cache()
        for cache_key in [k for k in cache if k[:3] == (library, str(user_uuid), key)]:
            del cache[cache_key]
        return True
    except Exception:
        logger.exception("Fout bij schrijven gebruikersinstelling '%s'", key)
        return False


def parse_int_list(value, default=None):
    if default is None:
        default = []
    if value is None:
        return list(default)
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            try:
                out.append(int(v))
            except (TypeError, ValueError):
                pass
        return out or list(default)
    try:
        return [int(x.strip()) for x in str(value).split(",") if x.strip() != ""]
    except (TypeError, ValueError):
        return list(default)


def parse_str_list(value, default=None):
    if default is None:
        default = []
    if value is None:
        return list(default)
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [x.strip() for x in str(value).split(",") if x.strip()]


def library_setting_int_list(library, key, default=None):
    return parse_int_list(library_setting(library, key), default)


def library_setting_str_list(library, key, default=None):
    return parse_str_list(library_setting(library, key), default)
