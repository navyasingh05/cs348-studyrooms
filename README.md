# CS348 Project – Study Room Reservations

Flask + SQLite web app for booking campus study rooms.

- **Requirement 1** (`/reservations`): add, edit, and delete reservations. The form also
  adds/edits/deletes rows in `ReservationAttendees` (group members).
- **Requirement 2** (`/report`): filter by building, room, status, and date range; shows the
  matching reservations, summary statistics, and a per-room breakdown.
- All drop-downs and check-boxes are built from database queries (`get_rooms`, `get_buildings`,
  `get_students`, `get_statuses` in `app.py`).

## Run

```
pip install -r requirements.txt
python init_db.py      # creates studyrooms.db with sample data (re-run to reset)
python app.py          # http://127.0.0.1:5000
```

## Stage 3 (course concepts)

- **SQL injection:** every query in `app.py` uses `?` placeholders (prepared statements), so user
  input is always sent as data, never as SQL. The report builds its WHERE clause only from fixed
  strings. On top of that, `read_form()` type-checks ids and format-checks the date/time.
- **Indexes:** `indexes.sql` (also in `schema.sql`). `python explain_indexes.py` prints the query
  plan for each important query and shows the index it uses.
- **Transactions / isolation:** `transaction()` in `app.py`. Add/edit/delete use `BEGIN IMMEDIATE`
  so the double-booking check and the write are atomic; the report uses one read transaction.
  `python concurrency_demo.py` shows two users booking the same room at once, with and without it.

## Files

- `schema.sql` – tables, primary keys, foreign keys
- `init_db.py` – builds the database and inserts sample data
- `app.py` – Flask routes and all SQL
- `templates/` – HTML pages (Jinja)
- `indexes.sql`, `add_indexes.py` – Stage 3 indexes (add to an existing database)
- `explain_indexes.py` – shows which index each query uses
- `concurrency_demo.py` – race-condition demo (runs on a temporary copy of the database)

## AI Usage

- Which AI tools were used: Claude
- What tasks the AI assisted with: It helped wsith converting logic into actual syntax and format/cleanup my codebase.
- How I verified or modified the AI-generated output: I verified the output by checking each feature it helped me with myself. Anytime something was modified, I tested the output and verified that it was only performing whatever function I expected it to.
