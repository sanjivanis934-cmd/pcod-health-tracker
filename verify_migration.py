import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

tables = ["users", "tracker", "daily_routine"]

with psycopg.connect(DATABASE_URL) as conn:
    with conn.cursor() as cur:

        for table in tables:
            cur.execute(f'SELECT COUNT(*) FROM "{table}"')
            count = cur.fetchone()[0]

            print(f"{table}: {count} records in Neon")

print("Verification completed!")