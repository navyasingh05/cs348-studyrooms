"""STAGE 3 demo: show which index SQLite uses for each important query.

Run:  python explain_indexes.py
"""
import sqlite3

DB_PATH = "studyrooms.db"

QUERIES = {
    "Double-booking check (add/edit reservation) -> idx_res_room_date": (
        """SELECT res.reservation_id FROM Reservations res
           JOIN ReservationStatuses st ON res.status_id = st.status_id
           WHERE res.room_id = ? AND res.res_date = ? AND st.name <> 'Cancelled'
             AND res.reservation_id <> ?
             AND time(res.start_time) < time(?, '+' || ? || ' minutes')
             AND time(?) < time(res.start_time, '+' || res.duration_min || ' minutes')""",
        (3, "2026-11-20", -1, "13:00", 60, "13:00")),
    "Report, date range filter -> idx_res_date_time": (
        """SELECT res.reservation_id FROM Reservations res
           WHERE res.res_date >= ? AND res.res_date <= ?
           ORDER BY res.res_date, res.start_time""",
        ("2026-11-01", "2026-11-07")),
    "Report, room filter -> idx_res_room_date": (
        "SELECT res.reservation_id FROM Reservations res WHERE res.room_id = ?", (3,)),
    "Report, status filter -> idx_res_status": (
        "SELECT res.reservation_id FROM Reservations res WHERE res.status_id = ?", (3,)),
    "Reservations list page sort -> idx_res_date_time": (
        """SELECT reservation_id FROM Reservations
           ORDER BY res_date DESC, start_time DESC""", ()),
    "Students drop-down -> idx_students_name": (
        "SELECT student_id, name, email FROM Students ORDER BY name", ()),
}

conn = sqlite3.connect(DB_PATH)
print("Indexes in the database:")
for name, tbl in conn.execute(
        "SELECT name, tbl_name FROM sqlite_master WHERE type='index' "
        "AND name NOT LIKE 'sqlite_autoindex%' ORDER BY tbl_name"):
    print(f"  {name} on {tbl}")
print()
for label, (sql, params) in QUERIES.items():
    print(label)
    for row in conn.execute("EXPLAIN QUERY PLAN " + sql, params):
        print("    ", row[3])
    print()
