-- STAGE 3: indexes (also included at the end of schema.sql).
-- Safe to run on an existing database: python add_indexes.py

-- 1) Double-booking check in validate() (runs on every add/edit):
--      WHERE res.room_id = ? AND res.res_date = ?
--    Also used by the report's Room filter and the per-room breakdown.
CREATE INDEX IF NOT EXISTS idx_res_room_date ON Reservations(room_id, res_date);

-- 2) Report date-range filter and sort:
--      WHERE res.res_date >= ? AND res.res_date <= ?  ORDER BY res_date, start_time
--    Also the sort on the /reservations list page (ORDER BY res_date DESC, start_time DESC).
CREATE INDEX IF NOT EXISTS idx_res_date_time ON Reservations(res_date, start_time);

-- 3) Report Status filter:  WHERE res.status_id = ?
CREATE INDEX IF NOT EXISTS idx_res_status ON Reservations(status_id);

-- 4) Students drop-down / attendee check-boxes:  ORDER BY name
CREATE INDEX IF NOT EXISTS idx_students_name ON Students(name);

-- Already indexed automatically (no new index needed):
--   * every PRIMARY KEY (e.g. ReservationAttendees(reservation_id, student_id) is
--     used to count group size per reservation)
--   * UNIQUE(building_id, room_number) on Rooms -> supports the Building filter join
--   * UNIQUE name on Buildings / ReservationStatuses -> drop-down ORDER BY name
