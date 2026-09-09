import os
import json
import threading
import time
import logging
import random
from datetime import datetime, timedelta, date
from pathlib import Path

from python.mail import send_email, send_plain_email

logger = logging.getLogger(__name__)

SEND_DAILY_MAIL = os.environ.get("SEND_DAILY_MAIL", "false").lower() == "true"

DAILY_EMAIL_RECIPIENTS = [
    "finn.rijnhout@gmail.com",
    "violetta_rijnhout@hotmail.com",
    "violetta.biegel@gmail.com"
]

DAILY_EMAIL_TEMPLATE_IDS = ["pindakaas"]
DAILY_EMAIL_SENDER_NAME = ["AperioLibrum | Pindakaas"]
DAILY_EMAIL_SENDER_EMAIL = ["pindakaas@aperiolibrum.com"]

SEND_WINDOW_START_HOUR = 8
SEND_WINDOW_END_HOUR = 20

MAX_EMAILS_PER_DAY = 2
MIN_EMAILS_PER_DAY = 1

STATE_FILE = Path(__file__).parent.parent / "data" / "daily_emails_state.json"


def _load_state():
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            logger.exception("Kon daily_emails state niet laden")
    return {"last_sent_date": None, "sent_times": [], "emails_sent_today": 0}


def _save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f)
    except Exception:
        logger.exception("Kon daily_emails state niet opslaan")


def _get_random_send_time():
    start_minutes = SEND_WINDOW_START_HOUR * 60
    end_minutes = SEND_WINDOW_END_HOUR * 60
    random_minute = random.randint(start_minutes, end_minutes - 1)
    hour = random_minute // 60
    minute = random_minute % 60
    return hour, minute


def _generate_schedule_for_today():
    num_emails = random.randint(MIN_EMAILS_PER_DAY, MAX_EMAILS_PER_DAY)
    times = set()
    while len(times) < num_emails:
        times.add(_get_random_send_time())
    return sorted(times)


def _send_daily_email():
    today = date.today().isoformat()
    state = _load_state()

    if state.get("last_sent_date") != today:
        state = {
            "last_sent_date": today,
            "sent_times": [],
            "emails_sent_today": 0,
            "schedule": [(h * 60 + m) for h, m in _generate_schedule_for_today()],
        }
        _save_state(state)

    now_minutes = datetime.now().hour * 60 + datetime.now().minute
    schedule = state.get("schedule", [])

    for scheduled_minutes in list(schedule):
        if scheduled_minutes in state.get("sent_times", []):
            continue

        if now_minutes >= scheduled_minutes:
            if state["emails_sent_today"] >= MAX_EMAILS_PER_DAY:
                break

            recipient = random.choice(DAILY_EMAIL_RECIPIENTS)
            mail_nr = random.randint(0, len(DAILY_EMAIL_TEMPLATE_IDS) - 1)
            try:
                send_email(
                    DAILY_EMAIL_TEMPLATE_IDS[mail_nr],
                    DAILY_EMAIL_SENDER_NAME[mail_nr],
                    DAILY_EMAIL_SENDER_EMAIL[mail_nr],
                    recipient,
                    date=today,
                )
                logger.info("Dagelijkse e-mail verstuurd naar %s", recipient)
            except Exception:
                logger.exception("Kon dagelijkse e-mail niet versturen naar %s", recipient)

            state["sent_times"].append(scheduled_minutes)
            state["emails_sent_today"] += 1
            _save_state(state)


def start_daily_email_scheduler():
    if not SEND_DAILY_MAIL:
        logger.info("SEND_DAILY_MAIL is false, dagelijkse e-mail scheduler niet gestart")
        return None

    def loop():
        while True:
            try:
                _send_daily_email()
            except Exception:
                logger.exception("Fout in dagelijkse e-mail loop")
            time.sleep(60)

    thread = threading.Thread(target=loop, name="daily-emails", daemon=True)
    thread.start()
    logger.info("Dagelijkse e-mail scheduler gestart")
    return thread