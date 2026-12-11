-- CS348 Project - Study Room Reservations
-- Database: SQLite

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS ReservationAttendees;
DROP TABLE IF EXISTS Reservations;
DROP TABLE IF EXISTS ReservationStatuses;
DROP TABLE IF EXISTS Students;
DROP TABLE IF EXISTS Rooms;
DROP TABLE IF EXISTS Buildings;

CREATE TABLE Buildings (
    building_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE,
    code          TEXT NOT NULL UNIQUE      -- short code, e.g. 'WALC'
);

CREATE TABLE Rooms (
    room_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    building_id   INTEGER NOT NULL,
    room_number   TEXT NOT NULL,
    capacity      INTEGER NOT NULL CHECK (capacity > 0),
    FOREIGN KEY (building_id) REFERENCES Buildings(building_id),
    UNIQUE (building_id, room_number)
);

CREATE TABLE Students (
    student_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    major         TEXT
);

-- Lookup table so the status drop-down is built from the database
CREATE TABLE ReservationStatuses (
    status_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE      -- Booked, Checked-in, No-show, Cancelled
);

-- MAIN TABLE (Requirement 1: add / edit / delete)
CREATE TABLE Reservations (
    reservation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id        INTEGER NOT NULL,
    student_id     INTEGER NOT NULL,        -- student who booked the room
    status_id      INTEGER NOT NULL,
    res_date       TEXT NOT NULL,           -- 'YYYY-MM-DD'
    start_time     TEXT NOT NULL,           -- 'HH:MM' (24-hour)
    duration_min   INTEGER NOT NULL CHECK (duration_min BETWEEN 15 AND 240),
    purpose        TEXT,
    FOREIGN KEY (room_id)    REFERENCES Rooms(room_id),
    FOREIGN KEY (student_id) REFERENCES Students(student_id),
    FOREIGN KEY (status_id)  REFERENCES ReservationStatuses(status_id)
);

-- SUPPORTING TABLE: other students in the group (many-to-many)
-- Rows here are added/edited/deleted from the reservation form.
CREATE TABLE ReservationAttendees (
    reservation_id INTEGER NOT NULL,
    student_id     INTEGER NOT NULL,
    PRIMARY KEY (reservation_id, student_id),
    FOREIGN KEY (reservation_id) REFERENCES Reservations(reservation_id) ON DELETE CASCADE,
    FOREIGN KEY (student_id)     REFERENCES Students(student_id)
);

-- ---------------------------------------------------------------------------
-- STAGE 3: indexes (see indexes.sql for which query each one supports)
-- ---------------------------------------------------------------------------
CREATE INDEX idx_res_room_date ON Reservations(room_id, res_date);     -- double-booking check, room filter
CREATE INDEX idx_res_date_time ON Reservations(res_date, start_time);  -- report date range + sort, list page sort
CREATE INDEX idx_res_status    ON Reservations(status_id);             -- report status filter
CREATE INDEX idx_students_name ON Students(name);                      -- students drop-down / check-boxes
