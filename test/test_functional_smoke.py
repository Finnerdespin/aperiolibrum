"""Deterministische functionele rooktests zonder echte database.

Draait met Flask test_client en gepatchte DB-functies. Geen productie-
secrets, geen netwerk, geen echte DB.
"""
import os
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("SECRET_KEY", "ci-functional-smoke")
os.environ.setdefault("DATABASE_URL", "postgresql://offline:offline@127.0.0.1:5432/offline")

import app as app_module  # noqa: E402


class FunctionalSmokeTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        app_module.app.config["WTF_CSRF_ENABLED"] = False
        self.client = app_module.app.test_client()

    def login(self, role="admin", library="TESTBIB", user="u1", extra=None):
        with self.client.session_transaction() as sess:
            sess["user"] = user
            sess["user_name"] = "Tester"
            sess["user_role"] = role
            sess["library"] = library
            sess["avatar_url"] = None
            sess["is_beta"] = False
            if extra:
                sess.update(extra)

    # --- auth/role gates ---
    def test_books_page_redirects_anonymous(self):
        r = self.client.get("/books/")
        self.assertIn(r.status_code, (302, 401))

    def test_vacations_admin_only(self):
        self.login(role="user")
        with mock.patch("python.utils.subscription_allows", return_value=True), \
             mock.patch("python.site_routes.api_vacations.subscription_allows", return_value=True):
            r = self.client.get("/api/vacations")
        self.assertEqual(r.status_code, 403)

    # --- subscription gates ---
    def test_vacations_subscription_gate(self):
        self.login(role="admin")
        with mock.patch("python.site_routes.api_vacations.subscription_allows", return_value=False):
            r = self.client.get("/api/vacations")
        self.assertEqual(r.status_code, 403)
        self.assertIn("Add-on", (r.get_json() or {}).get("message", ""))

    def test_collection_status_subscription_gate(self):
        self.login(role="admin")
        with mock.patch("python.site_routes.api_books.subscription_allows", return_value=False):
            r = self.client.post("/api/books/some-id/collection-status", json={"status": "damaged"})
        self.assertEqual(r.status_code, 403)

    # --- barcode pairing ---
    def test_barcode_pair_requires_token(self):
        r = self.client.post("/api/barcode/pair", json={"code": "123456"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Koppeltoken", (r.get_json() or {}).get("message", ""))

    def test_barcode_pair_rejects_bad_code(self):
        r = self.client.post("/api/barcode/pair", json={"code": "abc", "token": "t"})
        self.assertEqual(r.status_code, 400)

    def test_barcode_pair_success_atomic(self):
        expires = datetime(2030, 1, 1, tzinfo=timezone.utc)
        with mock.patch("python.site_routes.api_barcode.sql_command") as sc, \
             mock.patch("python.site_routes.api_barcode._token_hash", return_value="h"):
            sc.side_effect = [
                [(1, "h", expires)],  # lookup
                [(1, expires)],       # atomic update RETURNING
            ]
            r = self.client.post("/api/barcode/pair", json={"code": "123456", "token": "bootstrap"})
        self.assertEqual(r.status_code, 200)
        data = r.get_json() or {}
        self.assertEqual(data.get("status"), "success")
        self.assertTrue(data.get("token"))
        update_call = sc.call_args_list[1]
        q = update_call[0][0]
        qtext = q.as_string(None) if hasattr(q, "as_string") else str(q)
        self.assertIn("RETURNING", qtext.upper())

    # --- core loan/reservation behavior (mocked DB) ---
    def test_create_loan_success(self):
        self.login(role="admin")
        with mock.patch("python.site_routes.api_loans.sql_command", return_value=[]), \
             mock.patch("python.site_routes.api_loans.sql_execute", return_value=1), \
             mock.patch("python.site_routes.api_loans.sql_transaction", return_value=None), \
             mock.patch("python.site_routes.api_loans.sql_transaction_fn", return_value=None), \
             mock.patch("python.site_routes.api_loans.expire_reservations", return_value=None), \
             mock.patch("python.site_routes.api_loans.notify_available_reservations", return_value=None), \
             mock.patch("python.site_routes.api_loans.notify_loaned_reservation", return_value=None), \
             mock.patch("python.site_routes.api_loans.award_loan_xp", return_value=None), \
             mock.patch("python.site_routes.api_loans.award_after_lending", return_value=None), \
             mock.patch("python.site_routes.api_loans.sync_badge_achievement", return_value=None), \
             mock.patch("python.site_routes.api_vacations.check_vacation_conflict", side_effect=lambda lib, d: d):
            r = self.client.post("/api/loans", json={
                "book_uuid": "b1", "user_uuid": "u1", "due_date": "2030-01-01"
            })
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.get_json() or {}).get("status"), "success")

    def test_create_loan_denied_when_unavailable(self):
        self.login(role="admin")
        def _tx(fn):
            raise ValueError("loaned")
        with mock.patch("python.site_routes.api_loans.sql_transaction_fn", side_effect=_tx), \
             mock.patch("python.site_routes.api_loans.expire_reservations", return_value=None), \
             mock.patch("python.site_routes.api_vacations.check_vacation_conflict", side_effect=lambda lib, d: d):
            r = self.client.post("/api/loans", json={
                "book_uuid": "b1", "user_uuid": "u1", "due_date": "2030-01-01"
            })
        self.assertEqual(r.status_code, 400)

    def test_create_loan_vacation_none_returns_400(self):
        self.login(role="admin")
        with mock.patch("python.site_routes.api_loans.expire_reservations", return_value=None), \
             mock.patch("python.site_routes.api_vacations.check_vacation_conflict", return_value=None):
            r = self.client.post("/api/loans", json={
                "book_uuid": "b1", "user_uuid": "u1", "due_date": "2030-01-01"
            })
        self.assertEqual(r.status_code, 400)
        self.assertIn("geldige inleverdatum", (r.get_json() or {}).get("message", ""))

    def test_create_loan_vacation_lookup_error_returns_500(self):
        self.login(role="admin")
        from python.site_routes.api_vacations import VacationLookupError
        with mock.patch("python.site_routes.api_loans.expire_reservations", return_value=None), \
             mock.patch("python.site_routes.api_vacations.check_vacation_conflict", side_effect=VacationLookupError("db")):
            r = self.client.post("/api/loans", json={
                "book_uuid": "b1", "user_uuid": "u1", "due_date": "2030-01-01"
            })
        self.assertEqual(r.status_code, 500)
        self.assertIn("niet worden geladen", (r.get_json() or {}).get("message", ""))

    def test_reserve_requires_login(self):
        r = self.client.post("/api/books/b1/reserve", json={})
        self.assertIn(r.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
