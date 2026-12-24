import sqlite3

conn = sqlite3.connect("database.db")
cur = conn.cursor()

tables = ["users", "tracker", "daily_routine"]

for table in tables:
    print(f"\n--- {table} ---")

    cur.execute(f"PRAGMA table_info({table})")
    columns = cur.fetchall()

    for column in columns:
        print(column)

    cur.execute(f"SELECT COUNT(*) FROM {table}")
    print("Total records:", cur.fetchone()[0])

conn.close()