"""CS348 Project - Study Room Reservations (Flask + SQLite)

Requirement 1: /reservations          -> add / edit / delete reservations
               (also adds/edits/deletes rows in ReservationAttendees)
Requirement 2: /report                -> filter reservations + statistics

Stage 3 course concepts (see the comments marked STAGE 3):
  * SQL injection: every query uses ? placeholders (prepared statements);
    user input is also type-checked / format-checked in read_form().
  * Transactions + isolation: transaction() below. Writes use BEGIN IMMEDIATE
    so the double-booking check and the INSERT/UPDATE happen atomically.
    The report uses one read transaction so its 3 queries see the same data.
  * Indexes: defined in schema.sql (see explain_indexes.py).
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from flask import Flask, flash, g, redirect, render_template, request, url_for

DB_PATH = "studyrooms.db"

app = Flask(__name__)
app.secret_key = "cs348-dev-key"  # only used for flash messages


# ---------------------------------------------------------------------------
# Database connection helpers
# ---------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        # isolation_level=None turns off Python's automatic BEGIN, so we control
        # exactly where each transaction starts and ends (see transaction()).
        # timeout=10: wait up to 10 s for another user's write lock instead of failing.
        g.db = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
        g.db.row_factory = sqlite3.Row          # rows behave like dicts
        g.db.execute("PRAGMA foreign_keys = ON")  # SQLite needs this per connection
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ---------------------------------------------------------------------------
# STAGE 3: transactions
# ---------------------------------------------------------------------------
# SQLite transactions are SERIALIZABLE. The begin mode decides when locks are taken:
#   DEFERRED  - no lock until the first read/write. Used for the read-only report.
#   IMMEDIATE - takes the database write lock right away, so only one writer at a
#               time. Used for add/edit/delete so nobody can slip a booking in
#               between our "is the room free?" check and our INSERT.
_BEGIN_MODES = {"DEFERRED", "IMMEDIATE"}


@contextmanager
def transaction(db, mode="DEFERRED"):
    if mode not in _BEGIN_MODES:          # fixed keywords only, never user input
        raise ValueError(mode)
    db.execute(f"BEGIN {mode}")
    try:
        yield db
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")            # undo everything in this transaction
        raise


class BookingError(Exception):
    """Validation failed inside a transaction; message is shown to the user."""


# ---------------------------------------------------------------------------
# Queries that build the drop-downs / check-boxes (Requirement c)
# Nothing in the UI is hard-coded: every list comes from these queries.
# ---------------------------------------------------------------------------
def get_rooms():
    return get_db().execute(
        """SELECT r.room_id, r.room_number, r.capacity, b.code AS building_code
           FROM Rooms r JOIN Buildings b ON r.building_id = b.building_id
           ORDER BY b.code, r.room_number""").fetchall()


def get_buildings():
    return get_db().execute(
        "SELECT building_id, name, code FROM Buildings ORDER BY name").fetchall()


def get_students():
    return get_db().execute(
        "SELECT student_id, name, email FROM Students ORDER BY name").fetchall()


def get_statuses():
    return get_db().execute(
        "SELECT status_id, name FROM ReservationStatuses ORDER BY status_id").fetchall()


@app.route("/")
def home():
    return redirect(url_for("list_reservations"))


# ---------------------------------------------------------------------------
# REQUIREMENT 1: insert / update / delete on the Reservations table
# ---------------------------------------------------------------------------
@app.route("/reservations")
def list_reservations():
    rows = get_db().execute(
        """SELECT res.reservation_id, res.res_date, res.start_time, res.duration_min,
                  res.purpose, b.code AS building_code, r.room_number,
                  s.name AS booked_by, st.name AS status,
                  (SELECT COUNT(*) FROM ReservationAttendees a
                   WHERE a.reservation_id = res.reservation_id) + 1 AS group_size
           FROM Reservations res
           JOIN Rooms r                ON res.room_id = r.room_id
           JOIN Buildings b            ON r.building_id = b.building_id
           JOIN Students s             ON res.student_id = s.student_id
           JOIN ReservationStatuses st ON res.status_id = st.status_id
           ORDER BY res.res_date DESC, res.start_time DESC""").fetchall()
    return render_template("reservations.html", reservations=rows)


def is_valid_format(value, fmt):
    try:
        datetime.strptime(value, fmt)
        return True
    except ValueError:
        return False


def read_form():
    """Pull the reservation fields out of the submitted form.

    STAGE 3 (input sanitization, a second layer on top of prepared statements):
    ids must be integers (type=int returns None otherwise), the date must be
    YYYY-MM-DD, the time HH:MM, and purpose is limited to 200 characters.
    Returns (data, error_message_or_None).
    """
    data = {
        "room_id": request.form.get("room_id", type=int),
        "student_id": request.form.get("student_id", type=int),
        "status_id": request.form.get("status_id", type=int),
        "res_date": request.form.get("res_date", "").strip(),
        "start_time": request.form.get("start_time", "").strip(),
        "duration_min": request.form.get("duration_min", type=int),
        "purpose": request.form.get("purpose", "").strip()[:200],
        # check-boxes: list of student ids for the other attendees
        "attendees": [int(x) for x in request.form.getlist("attendees") if x.isdigit()],
    }
    if data["res_date"] and not is_valid_format(data["res_date"], "%Y-%m-%d"):
        return data, "Date must be in YYYY-MM-DD format."
    if data["start_time"] and not is_valid_format(data["start_time"], "%H:%M"):
        return data, "Start time must be in HH:MM format."
    return data, None


def validate(data, reservation_id=None):
    """Return an error message, or None if the reservation is OK."""
    db = get_db()
    if not all([data["room_id"], data["student_id"], data["status_id"],
                data["res_date"], data["start_time"], data["duration_min"]]):
        return "Please fill in every required field."
    if not 15 <= data["duration_min"] <= 240:
        return "Duration must be between 15 and 240 minutes."

    # The booker should not also be listed as an attendee
    data["attendees"] = [a for a in data["attendees"] if a != data["student_id"]]

    cap = db.execute("SELECT capacity FROM Rooms WHERE room_id = ?",
                     (data["room_id"],)).fetchone()
    if cap is None:
        return "That room does not exist."
    if len(data["attendees"]) + 1 > cap["capacity"]:
        return f"Group of {len(data['attendees']) + 1} is over the room capacity ({cap['capacity']})."

    # No overlapping bookings in the same room on the same day
    # (cancelled reservations don't count).
    clash = db.execute(
        """SELECT res.reservation_id FROM Reservations res
           JOIN ReservationStatuses st ON res.status_id = st.status_id
           WHERE res.room_id = ? AND res.res_date = ? AND st.name <> 'Cancelled'
             AND res.reservation_id <> ?
             AND time(res.start_time) < time(?, '+' || ? || ' minutes')
             AND time(?) < time(res.start_time, '+' || res.duration_min || ' minutes')""",
        (data["room_id"], data["res_date"], reservation_id or -1,
         data["start_time"], data["duration_min"], data["start_time"])).fetchone()
    if clash:
        return f"Room is already booked at that time (reservation #{clash['reservation_id']})."
    return None


def render_form(reservation=None, attendee_ids=None):
    return render_template(
        "reservation_form.html",
        reservation=reservation,
        attendee_ids=attendee_ids or [],
        rooms=get_rooms(), students=get_students(), statuses=get_statuses())


# ----- INSERT -----
@app.route("/reservations/new", methods=["GET", "POST"])
def new_reservation():
    if request.method == "GET":
        return render_form()

    data, error = read_form()
    if error:
        flash(error, "error")
        return render_form(data, data["attendees"])

    db = get_db()
    try:
        # STAGE 3: BEGIN IMMEDIATE -> the clash check and both INSERTs are one
        # atomic unit. A second user booking the same room waits for our COMMIT,
        # then their check sees our row and is rejected (no double booking).
        with transaction(db, "IMMEDIATE"):
            error = validate(data)
            if error:
                raise BookingError(error)      # -> ROLLBACK
            cur = db.execute(
                """INSERT INTO Reservations
                   (room_id, student_id, status_id, res_date, start_time, duration_min, purpose)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (data["room_id"], data["student_id"], data["status_id"], data["res_date"],
                 data["start_time"], data["duration_min"], data["purpose"]))
            new_id = cur.lastrowid
            db.executemany(
                "INSERT INTO ReservationAttendees (reservation_id, student_id) VALUES (?, ?)",
                [(new_id, s) for s in data["attendees"]])
    except BookingError as e:
        flash(str(e), "error")
        return render_form(data, data["attendees"])
    except sqlite3.OperationalError:           # e.g. "database is locked" after timeout
        flash("The system is busy, please try again.", "error")
        return render_form(data, data["attendees"])
    flash(f"Reservation #{new_id} created.", "ok")
    return redirect(url_for("list_reservations"))


# ----- UPDATE -----
@app.route("/reservations/<int:reservation_id>/edit", methods=["GET", "POST"])
def edit_reservation(reservation_id):
    db = get_db()
    if request.method == "GET":
        res = db.execute("SELECT * FROM Reservations WHERE reservation_id = ?",
                         (reservation_id,)).fetchone()
        if res is None:
            flash("Reservation not found.", "error")
            return redirect(url_for("list_reservations"))
        attendee_ids = [row["student_id"] for row in db.execute(
            "SELECT student_id FROM ReservationAttendees WHERE reservation_id = ?",
            (reservation_id,))]
        return render_form(res, attendee_ids)

    data, error = read_form()
    data["reservation_id"] = reservation_id
    if error:
        flash(error, "error")
        return render_form(data, data["attendees"])

    try:
        # STAGE 3: same as insert - check + UPDATE + attendee rows in one
        # IMMEDIATE transaction, so all of it commits or none of it does.
        with transaction(db, "IMMEDIATE"):
            error = validate(data, reservation_id)
            if error:
                raise BookingError(error)
            db.execute(
                """UPDATE Reservations
                   SET room_id = ?, student_id = ?, status_id = ?, res_date = ?,
                       start_time = ?, duration_min = ?, purpose = ?
                   WHERE reservation_id = ?""",
                (data["room_id"], data["student_id"], data["status_id"], data["res_date"],
                 data["start_time"], data["duration_min"], data["purpose"], reservation_id))
            db.execute("DELETE FROM ReservationAttendees WHERE reservation_id = ?",
                       (reservation_id,))
            db.executemany(
                "INSERT INTO ReservationAttendees (reservation_id, student_id) VALUES (?, ?)",
                [(reservation_id, s) for s in data["attendees"]])
    except BookingError as e:
        flash(str(e), "error")
        return render_form(data, data["attendees"])
    except sqlite3.OperationalError:
        flash("The system is busy, please try again.", "error")
        return render_form(data, data["attendees"])
    flash(f"Reservation #{reservation_id} updated.", "ok")
    return redirect(url_for("list_reservations"))


# ----- DELETE -----
@app.route("/reservations/<int:reservation_id>/delete", methods=["POST"])
def delete_reservation(reservation_id):
    db = get_db()
    with transaction(db, "IMMEDIATE"):
        # Attendee rows are removed automatically by ON DELETE CASCADE
        db.execute("DELETE FROM Reservations WHERE reservation_id = ?", (reservation_id,))
    flash(f"Reservation #{reservation_id} deleted.", "ok")
    return redirect(url_for("list_reservations"))


# ---------------------------------------------------------------------------
# REQUIREMENT 2: report with filters + statistics
# ---------------------------------------------------------------------------
@app.route("/report")
def report():
    f = {
        "building_id": request.args.get("building_id", type=int),
        "room_id": request.args.get("room_id", type=int),
        "status_id": request.args.get("status_id", type=int),
        "date_from": request.args.get("date_from", "").strip(),
        "date_to": request.args.get("date_to", "").strip(),
    }
    # STAGE 3 sanitization: ignore a date filter that is not YYYY-MM-DD
    for key in ("date_from", "date_to"):
        if f[key] and not is_valid_format(f[key], "%Y-%m-%d"):
            f[key] = ""

    # Build the WHERE clause from whichever filters were chosen.
    # Only fixed SQL text is concatenated; the user's values go in `params`.
    where, params = [], []
    if f["building_id"]:
        where.append("b.building_id = ?"); params.append(f["building_id"])
    if f["room_id"]:
        where.append("r.room_id = ?"); params.append(f["room_id"])
    if f["status_id"]:
        where.append("res.status_id = ?"); params.append(f["status_id"])
    if f["date_from"]:
        where.append("res.res_date >= ?"); params.append(f["date_from"])
    if f["date_to"]:
        where.append("res.res_date <= ?"); params.append(f["date_to"])
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    base = f"""
        FROM Reservations res
        JOIN Rooms r                ON res.room_id = r.room_id
        JOIN Buildings b            ON r.building_id = b.building_id
        JOIN Students s             ON res.student_id = s.student_id
        JOIN ReservationStatuses st ON res.status_id = st.status_id
        LEFT JOIN (SELECT reservation_id, COUNT(*) AS n
                   FROM ReservationAttendees GROUP BY reservation_id) a
               ON a.reservation_id = res.reservation_id
        {where_sql}"""

    db = get_db()
    # STAGE 3: one read transaction for all three report queries, so the list,
    # the summary stats and the per-room table come from the same snapshot even
    # if someone adds a booking while the report is being built.
    with transaction(db, "DEFERRED"):
        rows = db.execute(
            f"""SELECT res.reservation_id, res.res_date, res.start_time, res.duration_min,
                       res.purpose, b.code AS building_code, r.room_number, r.capacity,
                       s.name AS booked_by, st.name AS status,
                       COALESCE(a.n, 0) + 1 AS group_size
                {base}
                ORDER BY res.res_date, res.start_time""", params).fetchall()

        stats = db.execute(
            f"""SELECT COUNT(*)                                   AS total,
                       ROUND(AVG(res.duration_min), 1)            AS avg_duration,
                       ROUND(AVG(COALESCE(a.n, 0) + 1), 2)        AS avg_group,
                       SUM(st.name = 'Checked-in')                AS checked_in,
                       SUM(st.name = 'No-show')                   AS no_shows,
                       SUM(st.name = 'Cancelled')                 AS cancelled,
                       ROUND(SUM(CASE WHEN st.name <> 'Cancelled'
                                      THEN res.duration_min ELSE 0 END) / 60.0, 1)
                                                                  AS hours_booked
                {base}""", params).fetchone()

        by_room = db.execute(
            f"""SELECT b.code AS building_code, r.room_number,
                       COUNT(*) AS total,
                       SUM(st.name = 'No-show') AS no_shows,
                       ROUND(SUM(CASE WHEN st.name <> 'Cancelled'
                                      THEN res.duration_min ELSE 0 END) / 60.0, 1) AS hours_booked
                {base}
                GROUP BY r.room_id
                ORDER BY total DESC""", params).fetchall()

    return render_template(
        "report.html", rows=rows, stats=stats, by_room=by_room, f=f,
        buildings=get_buildings(), rooms=get_rooms(), statuses=get_statuses())


if __name__ == "__main__":
    app.run(debug=True)
