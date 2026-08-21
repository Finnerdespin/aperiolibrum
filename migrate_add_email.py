import dotenv
dotenv.load_dotenv()

from psycopg import sql
from sql_utils import pool

MIGRATION = "ALTER TABLE {0} ADD COLUMN IF NOT EXISTS email TEXT"


def migrate():
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT name_db FROM all_dbs ORDER BY name_db")
            libraries = [row[0] for row in cur.fetchall()]

            for library in libraries:
                cur.execute(sql.SQL(MIGRATION).format(sql.Identifier("db_users", library)))
                print(f"email-kolom toegevoegd/gecontroleerd: db_users.{library}")

        conn.commit()
    print(f"Klaar. {len(libraries)} bibliotheken bijgewerkt.")


if __name__ == "__main__":
    try:
        migrate()
    finally:
        pool.close()
