"""Migratie: te-laat boetes (Koha-inspired) per bibliotheek."""

import os
from dotenv import load_dotenv
load_dotenv()

import psycopg

DATABASE_URL = os.getenv("DATABASE_URL")
LIBRARY = os.getenv("LIBRARY", "TESTBIB")


def run():
    conn = psycopg.connect(DATABASE_URL)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("RESET ROLE")
    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS books."{LIBRARY}_fines" (
            id SERIAL PRIMARY KEY,
            user_uuid UUID NOT NULL,
            loan_uuid UUID,
            amount NUMERIC(10,2) NOT NULL DEFAULT 0,
            reason TEXT,
            created_at timestamptz DEFAULT now(),
            paid_at timestamptz
        )
    """)
    cur.close()
    conn.close()
    print("fines migratie voltooid")


if __name__ == "__main__":
    run()
PY