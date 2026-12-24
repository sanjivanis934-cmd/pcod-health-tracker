import psycopg
from dotenv import load_dotenv
import os

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

try:
    conn = psycopg.connect(DATABASE_URL)
    cur = conn.cursor()

    cur.execute("SELECT version();")
    result = cur.fetchone()

    print("Neon PostgreSQL connected successfully!")
    print(result[0])

    cur.close()
    conn.close()

except Exception as e:
    print("Connection failed!")
    print(e)