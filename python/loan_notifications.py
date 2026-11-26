import os
import threading
import time
import logging
import psycopg
from datetime import datetime, timedelta
from psycopg import sql
from python.sql_utils import sql_command, sql_execute, find_table, set_current_library, clear_current_library
from python.mail import send_email
from python.utils import subscription_allows
from python.settings import library_setting, library_setting_int_list

logger = logging.getLogger(__name__)

SUPPORT_EMAIL = "mailto:contact@aperiolibrum.com"
BASE_URL = (os.environ.get("BASE_URL") or "").rstrip("/")

LOAN_REMINDER_TEMPLATE_ID = "last-loan-day"
MISSED_LOAN_TEMPLATE_ID = "missed-loan"
RESERVATION_LOANED_TEMPLATE_ID = "reservation-loaned-book"
RESERVATION_AVAILABLE_TEMPLATE_ID = "reservation-available-book"

LOAN_SENDER_EMAIL = "loans@aperiolibrum.com"
LOAN_SENDER_NAME = "AperioLibrum | Uitleningen"
RESERVATION_SENDER_EMAIL = "reservations@aperiolibrum.com"
RESERVATION_SENDER_NAME = "AperioLibrum | Reservaties"

LOAN_REMINDER_DAYS = (7, 5, 3, 2, 1)
NOTIFY_HOUR = 8


def _book_label(name, code):
    "Geeft BOOK (CODE) terug als er een code is, anders BOOK"
    return f"{name} ({code})" if code else name


def _reminder_days_sql(library=None):
    """Geeft de reminder dagen terug als een SQL"""
    days = library_setting_int_list(library, "loan_reminder_days", [7, 5, 3, 2, 1]) if library else list(LOAN_REMINDER_DAYS)
    if not days:
        days = list(LOAN_REMINDER_DAYS)
    return sql.SQL(", ".join(str(d) for d in days)) # NOQA


def _notifications_enabled(library):
    """E-mailmeldingen zijn een betaalde add-on; zonder add-on versturen we niets."""
    if subscription_allows("e-mail_meldingen", library):
        return True
    logger.info(
        "E-mailmeldingen overgeslagen: add-on niet actief voor bibliotheek %s", library
    )
    return False


def notify_due_loans(library):
    """Verstuurt last-loan-day mails voor leningen die binnenkort verlopen."""
    if not _notifications_enabled(library):
        return
    try:
        rows = sql_command(
            sql.SQL("""SELECT u.first_name, u.email, b.name, b.code,
                              (l.due_date::date - CURRENT_DATE)::int AS remaining_days
                       FROM {0} l
                       JOIN {1} u ON u.uuid = l.user_uuid
                       JOIN {2} b ON b.uuid = l.book_uuid
                       WHERE l.returned_at IS NULL
                         AND u.email IS NOT NULL
                         AND COALESCE(u.email_notifications, TRUE)
                         AND COALESCE(u.notify_reminders, TRUE)
                         AND (l.due_date::date - CURRENT_DATE) IN ({3})""").format(
                find_table("loans", library),
                find_table("db_users", library),
                find_table("books", library),
                _reminder_days_sql(library),
            )
        )
    except psycopg.Error:
        logger.exception("Kon vervallende leningen niet ophalen (bibliotheek: %s)", library)
        return

    for first_name, email, book_name, book_code, remaining_days in rows:
        try:
            send_email(
                LOAN_REMINDER_TEMPLATE_ID,
                LOAN_SENDER_NAME,
                LOAN_SENDER_EMAIL,
                email,
                first_name=first_name or "",
                book=_book_label(book_name, book_code),
                remaining_days=int(remaining_days),
                library_name=str(library),
                support_email=SUPPORT_EMAIL,
            )
        except Exception:
            logger.exception("Kon last-loan-day e-mail niet versturen aan %s", email)


def notify_overdue_loans(library):
    """Verstuurt missed-loan mails voor te laat teruggebrachte boeken (één keer per lening)."""
    if not _notifications_enabled(library):
        return
    try:
        rows = sql_command(
            sql.SQL("""SELECT l.book_uuid, u.first_name, u.email, b.name, b.code,
                              (SELECT COUNT(*)::int FROM {0} l2
                               WHERE l2.user_uuid = l.user_uuid
                                 AND l2.returned_at IS NULL
                                 AND l2.due_date < CURRENT_DATE) AS missed_loans
                       FROM {0} l
                       JOIN {1} u ON u.uuid = l.user_uuid
                       JOIN {2} b ON b.uuid = l.book_uuid
                       WHERE l.returned_at IS NULL
                         AND l.due_date < CURRENT_DATE
                         AND l.overdue_notified_at IS NULL
                         AND u.email IS NOT NULL
                         AND COALESCE(u.email_notifications, TRUE)
                         AND COALESCE(u.notify_overdue, TRUE)""").format(
                find_table("loans", library),
                find_table("db_users", library),
                find_table("books", library),
            )
        )
    except psycopg.Error:
        logger.exception("Kon te late leningen niet ophalen (bibliotheek: %s)", library)
        return

    for book_uuid, first_name, email, book_name, book_code, missed_count in rows:
        try:
            send_email(
                MISSED_LOAN_TEMPLATE_ID,
                LOAN_SENDER_NAME,
                LOAN_SENDER_EMAIL,
                email,
                first_name=first_name or "",
                book=_book_label(book_name, book_code),
                library_name=str(library),
                missed_loans=int(missed_count),
                support_email=SUPPORT_EMAIL,
            )
        except Exception:
            logger.exception("Kon missed-loan e-mail niet versturen aan %s", email)
            continue
        try:
            sql_execute(
                sql.SQL("UPDATE {0} SET overdue_notified_at = now() WHERE book_uuid = %s AND returned_at IS NULL AND overdue_notified_at IS NULL").format(
                    find_table("loans", library)
                ),
                (book_uuid,),
            )
        except psycopg.Error:
            logger.exception("Kon overdue_notified_at niet zetten (boek: %s)", book_uuid)


def _fetch_reservation_recipient(library, book_uuid, user_uuid):
    """Haalt reservaties op"""
    rows = sql_command(
        sql.SQL("""SELECT u.first_name, u.email, b.name, b.code
                   FROM {0} u
                   JOIN {1} b ON b.uuid = %s
                   WHERE u.uuid = %s AND u.email IS NOT NULL
                     AND COALESCE(u.email_notifications, TRUE)""").format(
            find_table("db_users", library), find_table("books", library)
        ),
        (book_uuid, user_uuid),
    )
    return rows[0] if rows else None


def notify_available_reservations(promoted, library):
    """Verstuurt reservation-available-book mails voor gepromoveerde reserveringen."""
    if not promoted:
        return
    if not _notifications_enabled(library):
        return
    try:
        rows = sql_command(
            sql.SQL("""SELECT t.book_uuid, u.first_name, u.email, b.name, b.code
                       FROM unnest(%s::uuid[], %s::uuid[]) WITH ORDINALITY AS t(book_uuid, user_uuid, ord)
                       JOIN {0} u ON u.uuid = t.user_uuid
                       JOIN {1} b ON b.uuid = t.book_uuid
                       WHERE u.email IS NOT NULL
                         AND COALESCE(u.email_notifications, TRUE)
                       ORDER BY t.ord""").format(
                find_table("db_users", library),
                find_table("books", library),
            ),
            ([str(p[0]) for p in promoted], [str(p[1]) for p in promoted]),
        )
    except psycopg.Error:
        logger.exception("Kon ontvangers van reservation-available-book niet ophalen (bibliotheek: %s)", library)
        return

    for book_uuid, first_name, email, book_name, book_code in rows:
        try:
            send_email(
                RESERVATION_AVAILABLE_TEMPLATE_ID,
                RESERVATION_SENDER_NAME,
                RESERVATION_SENDER_EMAIL,
                email,
                first_name=first_name or "",
                book=_book_label(book_name, book_code),
                reservation_link=f"{BASE_URL}/books/{book_uuid}/",
                library_name=str(library),
                support_email=SUPPORT_EMAIL,
            )
        except Exception:
            logger.exception("Kon reservation-available-book e-mail niet versturen")


def notify_loaned_reservation(library, book_uuid, user_uuid):
    """Verstuurt reservation-loaned-book na het reserveren van een uitgeleend boek."""
    if not _notifications_enabled(library):
        return
    try:
        recipient = _fetch_reservation_recipient(library, book_uuid, user_uuid)
        if not recipient:
            return
        first_name, email, book_name, book_code = recipient
        send_email(
            RESERVATION_LOANED_TEMPLATE_ID,
            RESERVATION_SENDER_NAME,
            RESERVATION_SENDER_EMAIL,
            email,
            first_name=first_name or "",
            book=_book_label(book_name, book_code),
            reservation_link=f"{BASE_URL}/books/{book_uuid}/",
            library_name=str(library),
            support_email=SUPPORT_EMAIL,
        )
    except Exception:
        logger.exception("Kon reservation-loaned-book e-mail niet versturen")


def run_daily_notifications():
    """Draait de dagelijkse lening-mails voor bibliotheken waarvan het ingestelde
    notificatie-uur overeenkomt met het huidige uur."""
    now_hour = datetime.now().hour
    libraries = [row[0] for row in sql_command(sql.SQL("SELECT name_db FROM all_dbs ORDER BY name_db"))]
    for library in libraries:
        try:
            if int(library_setting(library, "notify_hour", 8)) != now_hour:
                continue
        except Exception:
            pass
        logger.info("Dagelijkse lening-mails: %s", library)
        set_current_library(library)
        try:
            notify_due_loans(library)
            notify_overdue_loans(library)
        finally:
            clear_current_library()


def start_scheduler():
    """Start een achtergrondthread die dagelijks om NOTIFY_HOUR uur de mails verstuurt."""

    def loop():
        while True:
            now = datetime.now()
            target = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
            time.sleep(max(0.0, (target - now).total_seconds()))
            try:
                run_daily_notifications()
            except Exception:
                logger.exception("Dagelijkse lening-mails mislukt")

    thread = threading.Thread(target=loop, name="loan-notifications", daemon=True)
    thread.start()
    return thread
