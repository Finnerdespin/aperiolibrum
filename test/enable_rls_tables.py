"""Idempotent helper: schakel RLS in voor globale public-tabellen en tenant-tabellen.

Gebruik: python test/enable_rls_tables.py [--dry-run]
Dit script is een startpunt; pas de tabellijsten aan na inventarisatie.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from python.sql_utils import sql_command, sql_execute

GLOBAL_TABLES = ["library_sessions", "password_reset_tokens", "verify_links", "subscription_features", "all_dbs"]

def main():
    dry = "--dry-run" in sys.argv
    for t in GLOBAL_TABLES:
        print(f"public.{t}: enable RLS")
        if not dry:
            sql_execute(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY;')
            sql_execute(f'CREATE POLICY IF NOT EXISTS app_role_all ON public."{t}" TO app_role USING (true) WITH CHECK (true);')
    print("Klaar. Tenant-tabellen per bibliotheek apart afhandelen.")

if __name__ == "__main__":
    main()
