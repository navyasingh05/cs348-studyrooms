"""STAGE 3 demo: two users try to book the SAME room at the SAME time, at the
same moment. Runs on a temporary copy of the database (your data is untouched).

Run:  python concurrency_demo.py

  unsafe mode: check "is the room free?" outside a transaction, then INSERT.
               Both users pass the check before either inserts -> double booking.
  safe mode:   check + INSERT inside BEGIN IMMEDIATE (what app.py does).
               The 2nd user waits for the 1st to COMMIT, then sees the booking
               and is rejected.
"""
import shutil
import sqlite3
import tempfile
import threading
import time

ROOM, DAY, START, MINUTES = 1, "2026-12-15", "14:00", 60

CLASH_SQL = """SELECT reservation_id FROM Reservations
               WHERE room_id = ? AND res_date = ? AND status_id <> 4
                 AND time(start_time) < time(?, '+' || ? || ' minutes')
                 AND time(?) < time(start_time, '+' || duration_min || ' minutes')"""
INSERT_SQL = """INSERT INTO Reservations
                (room_id, student_id, status_id, res_date, start_time, duration_min, purpose)
                VALUES (?, ?, 1, ?, ?, ?, 'concurrency demo')"""


def book(db_path, student_id, safe, barrier, results):
    conn = sqlite3.connect(db_path, timeout=10, isolation_level=None)
    barrier.wait()                                   # both users click "Save" together
    if safe:
        conn.execute("BEGIN IMMEDIATE")              # take the write lock first
    clash = conn.execute(CLASH_SQL, (ROOM, DAY, START, MINUTES, START)).fetchone()
    time.sleep(0.3)                                  # pretend the request is slow
    if clash:
        if safe:
            conn.execute("ROLLBACK")
        results.append(f"student {student_id}: REJECTED (room already booked)")
    else:
        if not safe:
            conn.execute("BEGIN")
        conn.execute(INSERT_SQL, (ROOM, student_id, DAY, START, MINUTES))
        conn.execute("COMMIT")
        results.append(f"student {student_id}: booked")
    conn.close()


def run(safe):
    tmp = tempfile.mkdtemp()
    db_path = f"{tmp}/demo.db"
    shutil.copy("studyrooms.db", db_path)
    barrier, results = threading.Barrier(2), []
    threads = [threading.Thread(target=book, args=(db_path, s, safe, barrier, results))
               for s in (1, 2)]
    for t in threads: t.start()
    for t in threads: t.join()
    n = sqlite3.connect(db_path).execute(
        "SELECT COUNT(*) FROM Reservations WHERE room_id=? AND res_date=? AND start_time=?",
        (ROOM, DAY, START)).fetchone()[0]
    print(("SAFE (BEGIN IMMEDIATE)" if safe else "UNSAFE (no transaction)") + ":")
    for r in results:
        print("   ", r)
    print(f"    -> bookings for room {ROOM} on {DAY} at {START}: {n}"
          + ("   <-- DOUBLE BOOKED!" if n > 1 else ""))
    print()
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run(safe=False)
    run(safe=True)
