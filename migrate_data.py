import sqlite3
import os
import psycopg
from psycopg import sql
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

tables = ["users", "tracker", "daily_routine"]

try:
    # Read existing SQLite database
    sqlite_conn = sqlite3.connect("database.db")
    sqlite_conn.row_factory = sqlite3.Row

    # Connect to Neon PostgreSQL
    with psycopg.connect(DATABASE_URL) as pg_conn:
        with pg_conn.cursor() as cur:

            for table in tables:
                rows = sqlite_conn.execute(
                    f"SELECT * FROM {table}"
                ).fetchall()

                if not rows:
                    print(f"{table}: No records to migrate")
                    continue

                columns = rows[0].keys()

                insert_query = sql.SQL("""
                    INSERT INTO {} ({})
                    VALUES ({})
                    ON CONFLICT (id) DO UPDATE SET {}
                """).format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(
                        sql.Identifier(col) for col in columns
                    ),
                    sql.SQL(", ").join(
                        sql.Placeholder() for _ in columns
                    ),
                    sql.SQL(", ").join(
                        sql.SQL("{} = EXCLUDED.{}").format(
                            sql.Identifier(col),
                            sql.Identifier(col)
                        )
                        for col in columns if col != "id"
                    )
                )

                for row in rows:
                    cur.execute(insert_query, tuple(row))

                # Reset PostgreSQL identity sequence
                cur.execute(
                    """
                    SELECT setval(
                        pg_get_serial_sequence(%s, 'id'),
                        COALESCE(MAX(id), 1),
                        MAX(id) IS NOT NULL
                    )
                    FROM {}
                    """.format(f'"{table}"'),
                    (table,)
                )

                print(f"{table}: {len(rows)} records migrated")

    sqlite_conn.close()
    print("\nMigration completed successfully!")

except Exception as e:
    print("Migration failed:", e)