"""Constanten uit het oude `api_routes.py` en `non_api_routes.py`.

Stonden als module-level variabelen in die twee bestanden; staan nu op één
plek, zodat elk route-module ze via `from ._constants import *` krijgt. De
`RESERVATION_*`-waarden stonden dubbel in beide bestanden (met dezelfde waarden)
en zijn nu één definitie.
"""
import os
import re

import github

# LOGIN VARS
FAILED_LOGIN_MAX = 10
FAILED_LOGIN_LOCK_MINUTES = 5
LOGIN_CODE_LENGTH = 6
LOGIN_CODE_EXPIRY_MINUTES = 10

# RESERVATION VARS
RESERVATION_MAX_MISSED = 5
RESERVATION_MAX_ACTIVE = 5
RESERVATION_HOLD_DAYS = 7
LIBRARY_SESSION_MAX_AGE_DAYS = 30

# MAIL VARS
WELCOME_MAIL_TEMPLATE_ID = "welcome-email"
WELCOME_MAIL_SENDER_EMAIL = "finn.rijnhout@aperiolibrum.com"
WELCOME_MAIL_SENDER_NAME = "Finn Rijnhout"
PASSWORD_FORGOTTEN_TEMPLATE_ID = "password-forgotten"
PASSWORD_FORGOTTEN_SENDER_EMAIL = "password_reset@aperiolibrum.com"
PASSWORD_FORGOTTEN_SENDER_NAME = "AperioLibrum | Wachtwoord vergeten"
FIRST_LOGIN_CODE_TEMPLATE_ID = "first-login-code"
FIRST_LOGIN_CODE_SENDER_EMAIL = "register@aperiolibrum.com"
FIRST_LOGIN_CODE_SENDER_NAME = "AperioLibrum | Eerste login"
SUPPORT_EMAIL = "mailto:contact@aperiolibrum.com"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VERIFY_LINK_EXPIRY_DAYS = 7

# GITHUB VARS
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
g = github.Github(GITHUB_TOKEN)
REPO_NAME = "Finnerdespin/aperiolibrum"

# AVATAR VARS
AVATAR_MAX_BASE64_LENGTH = 400_000  # ~300 KB binaire data
AVATAR_ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}
AVATAR_MAX_DIMENSION = 1024

# RETENTIE VARS
RETENTION_LOANS_DAYS = 730      # 2 jaar
RETENTION_RESERVATIONS_DAYS = 365  # 1 jaar

# KIOSK VARS
# Rollen die op het kiosk-toestel mogen uitlenen en terugbrengen. `leerkracht`
# valt af: die mag alleen aan zichzelf lenen, de kiosk werkt voor iedereen.
KIOSK_ROLES = ("super_owner", "owner", "co-owner", "admin")
KIOSK_PIN_MIN_DIGITS = 4
KIOSK_PIN_MAX_DIGITS = 8

# Rollen die boeken mogen toevoegen; ook gebruikt door de barcode-bridge en
# de ISBN-lookup. `leerkracht` telt mee, `user` niet.
BOOK_MANAGE_ROLES = ("super_owner", "owner", "co-owner", "admin", "leerkracht")

# Onderdelen waar een melder kan aangeven waar het misging (bug-melder).
BUG_COMPONENTS = [
    "Dashboard",
    "Boeken",
    "Leden",
    "Uitleningen",
    "Reserveringen",
    "Boek-aanvragen",
    "Statistieken",
    "Prestaties",
    "Instellingen",
    "Export (PDF)",
    "Import",
    "Inloggen",
    "Anders",
]

# `from ._constants import *` haalt alleen deze namen op, zodat de imports van
# dit bestand (os, re, github) niet in de route-modules terechtkomen.
__all__ = [
    "FAILED_LOGIN_MAX",
    "FAILED_LOGIN_LOCK_MINUTES",
    "LOGIN_CODE_LENGTH",
    "LOGIN_CODE_EXPIRY_MINUTES",
    "RESERVATION_MAX_MISSED",
    "RESERVATION_MAX_ACTIVE",
    "RESERVATION_HOLD_DAYS",
    "LIBRARY_SESSION_MAX_AGE_DAYS",
    "WELCOME_MAIL_TEMPLATE_ID",
    "WELCOME_MAIL_SENDER_EMAIL",
    "WELCOME_MAIL_SENDER_NAME",
    "PASSWORD_FORGOTTEN_TEMPLATE_ID",
    "PASSWORD_FORGOTTEN_SENDER_EMAIL",
    "PASSWORD_FORGOTTEN_SENDER_NAME",
    "FIRST_LOGIN_CODE_TEMPLATE_ID",
    "FIRST_LOGIN_CODE_SENDER_EMAIL",
    "FIRST_LOGIN_CODE_SENDER_NAME",
    "SUPPORT_EMAIL",
    "EMAIL_PATTERN",
    "VERIFY_LINK_EXPIRY_DAYS",
    "GITHUB_TOKEN",
    "g",
    "REPO_NAME",
    "AVATAR_MAX_BASE64_LENGTH",
    "AVATAR_ALLOWED_FORMATS",
    "AVATAR_MAX_DIMENSION",
    "RETENTION_LOANS_DAYS",
    "RETENTION_RESERVATIONS_DAYS",
    "KIOSK_ROLES",
    "KIOSK_PIN_MIN_DIGITS",
    "KIOSK_PIN_MAX_DIGITS",
    "BOOK_MANAGE_ROLES",
    "BUG_COMPONENTS",
]