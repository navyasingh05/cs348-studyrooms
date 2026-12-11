"""Creates studyrooms.db from schema.sql and fills it with sample data.

Run:  python init_db.py
(Re-running wipes the database and starts fresh.)
"""
import random
import sqlite3
from datetime import date, timedelta

DB_PATH = "studyrooms.db"

BUILDINGS = [
    ("Wilmeth Active Learning Center", "WALC"),
    ("Hicks Undergraduate Library", "HIKS"),
    ("Lawson Computer Science Building", "LWSN"),
    ("Krach Leadership Center", "KRCH"),
]

# (building code, room number, capacity)
ROOMS = [
    ("WALC", "B058", 4), ("WALC", "B066", 6), ("WALC", "3121", 8),
    ("HIKS", "G980A", 4), ("HIKS", "G980B", 4), ("HIKS", "G959", 10),
    ("LWSN", "B131", 6), ("LWSN", "H151", 12),
    ("KRCH", "160", 6), ("KRCH", "220", 8),
]

STUDENTS = [
    ("Navya Singh", "Computer Science"), ("Prajwal Shah", "Computer Science"),
    ("Ruhaan Shinde", "Data Science"), ("Suhani Lodha", "Biomedical Engineering"),
    ("Sam Shekhar", "Computer Science"), ("Ava Crouch", "Pharmacy"),
    ("Nishaant Shah", "Electrical Engineering"), ("Malia Brehm", "Psychology"),
    ("Sania Kapoor", "Cybersecurity"), ("Sai Chebrolu", "Computer Science"),
    ("Mihika Sane", "Industrial Engineering"), ("Aafiyah Chohan", "Political Science"),
    ("Aarav Uppadhyay", "Computer Engineering"), ("Srihaas Pabbaraju", "Cybersecurity"),
    ("Addi Stindle", "Aerospace Engineering"), ("Rachel Budig", "Nursing"),
]

STATUSES = ["Booked", "Checked-in", "No-show", "Cancelled"] 
PURPOSES = ["CS348 project", "Exam review", "Group study", "Interview prep",
            "Lab meeting", "Club meeting", "Tutoring"]


def main():
    random.seed(348)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    with open("schema.sql") as f:
        conn.executescript(f.read())

    for name, code in BUILDINGS:
        conn.execute("INSERT INTO Buildings (name, code) VALUES (?, ?)", (name, code))

    for code, number, cap in ROOMS:
        conn.execute(
            """INSERT INTO Rooms (building_id, room_number, capacity)
               VALUES ((SELECT building_id FROM Buildings WHERE code = ?), ?, ?)""",
            (code, number, cap))

    for name, major in STUDENTS:
        email = name.lower().replace(" ", ".") + "@purdue.edu"
        conn.execute("INSERT INTO Students (name, email, major) VALUES (?, ?, ?)",
                     (name, email, major))

    for s in STATUSES:
        conn.execute("INSERT INTO ReservationStatuses (name) VALUES (?)", (s,))

    rooms = conn.execute("SELECT room_id, capacity FROM Rooms").fetchall()
    student_ids = [r[0] for r in conn.execute("SELECT student_id FROM Students")]
    status_id = {name: sid for sid, name in
                 conn.execute("SELECT status_id, name FROM ReservationStatuses")}

    # One reservation per (room, date, slot) so there are no double bookings.
    start = date(2026, 10, 1)
    today = date(2026, 11, 10)
    slots = ["09:00", "11:00", "13:00", "15:00", "17:00", "19:00"]
    used = set()
    count = 0
    while count < 80:
        room_id, cap = random.choice(rooms)
        d = start + timedelta(days=random.randint(0, 50))
        slot = random.choice(slots)
        if (room_id, d, slot) in used:
            continue
        used.add((room_id, d, slot))

        if d < today:
            status = random.choices(["Checked-in", "No-show", "Cancelled"], [70, 20, 10])[0]
        else:
            status = random.choices(["Booked", "Cancelled"], [90, 10])[0]

        booker = random.choice(student_ids)
        cur = conn.execute(
            """INSERT INTO Reservations
               (room_id, student_id, status_id, res_date, start_time, duration_min, purpose)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (room_id, booker, status_id[status], d.isoformat(), slot,
             random.choice([30, 60, 90, 120]), random.choice(PURPOSES)))
        res_id = cur.lastrowid

        others = [s for s in student_ids if s != booker]
        for s in random.sample(others, random.randint(0, cap - 1)):
            conn.execute(
                "INSERT INTO ReservationAttendees (reservation_id, student_id) VALUES (?, ?)",
                (res_id, s))
        count += 1

    conn.commit()
    conn.close()
    print(f"Created {DB_PATH} with sample data ({count} reservations).")


if __name__ == "__main__":
    main()
