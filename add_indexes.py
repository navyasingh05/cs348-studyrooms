"""Adds the Stage 3 indexes to an existing studyrooms.db without wiping data.

Run once:  python add_indexes.py
"""
import sqlite3

conn = sqlite3.connect("studyrooms.db")
with open("indexes.sql") as f:
    conn.executescript(f.read())
conn.execute("ANALYZE")  # gives the query planner table statistics
conn.commit()
conn.close()
print("Indexes added.")
