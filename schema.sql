PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY,
 full_name TEXT NOT NULL,
 username TEXT NOT NULL UNIQUE COLLATE NOCASE,
 email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password_hash TEXT NOT NULL,
 district TEXT NOT NULL DEFAULT '',
 travel_style TEXT NOT NULL,
 phone TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS trips (
 id INTEGER PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 district TEXT NOT NULL,
 duration INTEGER NOT NULL CHECK(duration BETWEEN 1 AND 14),
 travel_style TEXT NOT NULL,
 start_date TEXT NOT NULL DEFAULT '',
 end_date TEXT NOT NULL DEFAULT '',
 notes TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS expenses (
 id INTEGER PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 title TEXT NOT NULL,
 amount_paise INTEGER NOT NULL CHECK(amount_paise > 0),
 category TEXT NOT NULL,
 expense_date TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS bookings (
 id INTEGER PRIMARY KEY,
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 property_name TEXT NOT NULL,
 district TEXT NOT NULL,
 booking_type TEXT NOT NULL,
 check_in TEXT NOT NULL,
 check_out TEXT NOT NULL,
 guests INTEGER NOT NULL CHECK(guests BETWEEN 1 AND 30),
 status TEXT NOT NULL DEFAULT 'Saved',
 created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS trips_user ON trips(user_id, id);
CREATE INDEX IF NOT EXISTS expenses_user ON expenses(user_id, expense_date);
CREATE INDEX IF NOT EXISTS bookings_user ON bookings(user_id, id);
