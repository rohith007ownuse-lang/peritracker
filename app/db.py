"""SQLite layer and seed data for PeriTracker (Phase 1)."""
import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager

DB_PATH = os.environ.get("SPIDER_DB", os.path.join(os.path.dirname(__file__), "..", "spider.db"))
TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "").strip()
USE_TURSO = bool(TURSO_DATABASE_URL)


class _Row:
    """Row object that supports both index and column-name access."""

    def __init__(self, columns, values):
        self._columns = list(columns)
        self._values = tuple(values)
        self._index = {name: i for i, name in enumerate(self._columns)}

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._values[key]
        return self._values[self._index[key]]

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def keys(self):
        return list(self._columns)

    def __repr__(self):
        return f"_Row({self._columns!r}, {self._values!r})"


def _raise_db_error(exc):
    text = str(exc)
    if "SQLITE_CONSTRAINT" in text or "constraint failed" in text.lower():
        raise sqlite3.IntegrityError(text) from exc
    raise exc


class _TursoCursor:
    def __init__(self, cursor):
        self._cursor = cursor

    @property
    def description(self):
        return self._cursor.description

    @property
    def lastrowid(self):
        return getattr(self._cursor, "lastrowid", None)

    @property
    def rowcount(self):
        return getattr(self._cursor, "rowcount", -1)

    def _row(self, values):
        columns = [d[0] for d in (self._cursor.description or [])]
        return _Row(columns, values)

    def fetchone(self):
        values = self._cursor.fetchone()
        if values is None:
            return None
        return self._row(values)

    def fetchall(self):
        rows = self._cursor.fetchall()
        columns = [d[0] for d in (self._cursor.description or [])]
        return [_Row(columns, values) for values in rows]

    def fetchmany(self, size=None):
        rows = self._cursor.fetchmany() if size is None else self._cursor.fetchmany(size)
        columns = [d[0] for d in (self._cursor.description or [])]
        return [_Row(columns, values) for values in rows]

    def __iter__(self):
        return iter(self.fetchall())


class _TursoConnection:
    """Small sqlite3-compatible wrapper around the Turso libsql connection."""

    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql, params=()):
        if isinstance(params, list):
            params = tuple(params)
        try:
            return _TursoCursor(self._raw.execute(sql, params))
        except Exception as exc:
            _raise_db_error(exc)

    def executemany(self, sql, params):
        params = [tuple(p) if isinstance(p, list) else p for p in params]
        try:
            return _TursoCursor(self._raw.executemany(sql, params))
        except Exception as exc:
            _raise_db_error(exc)

    def executescript(self, script):
        try:
            self._raw.executescript(script)
        except Exception as exc:
            _raise_db_error(exc)

    def commit(self):
        self._raw.commit()

    def rollback(self):
        self._raw.rollback()

    def close(self):
        self._raw.close()

# Hours a login token remains valid (env: SPIDER_SESSION_HOURS).
SESSION_HOURS = int(os.environ.get("SPIDER_SESSION_HOURS", "24"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'student',   -- student | faculty | dept_admin | super_admin
    department_id INTEGER,
    faculty_id INTEGER,                     -- set for role 'faculty'
    must_change_password INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',  -- active | suspended
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (faculty_id) REFERENCES faculty(id)
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT NOT NULL,               -- UTC ISO
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    short TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'building',  -- building | lab | facility
    building TEXT,
    x REAL NOT NULL, y REAL NOT NULL, w REAL NOT NULL, h REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS faculty (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    department_id INTEGER NOT NULL,
    designation TEXT NOT NULL,
    specialization TEXT,
    visible INTEGER NOT NULL DEFAULT 1,      -- voluntary participation / opt-out
    FOREIGN KEY (department_id) REFERENCES departments(id)
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    faculty_id INTEGER NOT NULL,
    location_id INTEGER NOT NULL,
    observed_at TEXT NOT NULL,               -- UTC ISO
    submitted_at TEXT NOT NULL,              -- UTC ISO
    note TEXT,
    flagged INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (faculty_id) REFERENCES faculty(id),
    FOREIGN KEY (location_id) REFERENCES locations(id)
);
CREATE INDEX IF NOT EXISTS idx_reports_faculty ON reports(faculty_id, observed_at);
CREATE INDEX IF NOT EXISTS idx_reports_user ON reports(user_id, submitted_at);
CREATE TABLE IF NOT EXISTS disputes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    faculty_id INTEGER NOT NULL,
    report_id INTEGER,                       -- null = general correction request
    user_id INTEGER NOT NULL,                -- faculty account that raised it
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',     -- open | resolved | rejected
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    resolved_at TEXT,
    FOREIGN KEY (faculty_id) REFERENCES faculty(id),
    FOREIGN KEY (report_id) REFERENCES reports(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_disputes_status ON disputes(status, created_at);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL,                      -- report | verify | lost | help | connect
    points INTEGER NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_points_user ON points(user_id, created_at);
CREATE TABLE IF NOT EXISTS availability (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    faculty_id INTEGER NOT NULL,
    weekday INTEGER NOT NULL,                -- 0=Monday .. 6=Sunday (campus time)
    start_min INTEGER NOT NULL,              -- minutes from midnight
    end_min INTEGER NOT NULL,
    room TEXT,
    UNIQUE (faculty_id, weekday, start_min),
    FOREIGN KEY (faculty_id) REFERENCES faculty(id)
);
CREATE TABLE IF NOT EXISTS watchlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL,                      -- faculty | department
    target_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, kind, target_id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL,                      -- sighting | connect | system
    title TEXT NOT NULL,
    body TEXT,
    link TEXT,
    read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, read, created_at);
CREATE TABLE IF NOT EXISTS connect_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    faculty_id INTEGER NOT NULL,
    topic TEXT NOT NULL,
    message TEXT,
    preferred_at TEXT,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending | accepted | declined | done
    reply TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT,
    FOREIGN KEY (student_id) REFERENCES users(id),
    FOREIGN KEY (faculty_id) REFERENCES faculty(id)
);
CREATE INDEX IF NOT EXISTS idx_connect_faculty ON connect_requests(faculty_id, status);
CREATE TABLE IF NOT EXISTS lost_found (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    kind TEXT NOT NULL,                      -- lost | found
    title TEXT NOT NULL,
    description TEXT,
    location_id INTEGER,
    contact TEXT,
    status TEXT NOT NULL DEFAULT 'open',     -- open | resolved
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (location_id) REFERENCES locations(id)
);
CREATE INDEX IF NOT EXISTS idx_lost_status ON lost_found(status, created_at);
CREATE TABLE IF NOT EXISTS help_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT,
    status TEXT NOT NULL DEFAULT 'open',     -- open | answered | closed
    reply TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS timetable (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER NOT NULL,
    semester INTEGER NOT NULL,
    weekday INTEGER NOT NULL,                -- 0=Monday .. 4=Friday
    start_min INTEGER NOT NULL,
    end_min INTEGER NOT NULL,
    subject TEXT NOT NULL,
    faculty_id INTEGER,
    room TEXT,
    FOREIGN KEY (department_id) REFERENCES departments(id),
    FOREIGN KEY (faculty_id) REFERENCES faculty(id)
);
CREATE INDEX IF NOT EXISTS idx_timetable_lookup ON timetable(department_id, semester, weekday);
CREATE TABLE IF NOT EXISTS department_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    a_id INTEGER NOT NULL,
    b_id INTEGER NOT NULL,
    label TEXT NOT NULL,
    weight INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (a_id) REFERENCES departments(id),
    FOREIGN KEY (b_id) REFERENCES departments(id)
);
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT,
    image_url TEXT,
    pinned INTEGER NOT NULL DEFAULT 0,
    department_id INTEGER,
    author_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (department_id) REFERENCES departments(id),
    FOREIGN KEY (author_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_announcements_created ON announcements(created_at);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    user_email TEXT,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id INTEGER,
    details TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);

CREATE TABLE IF NOT EXISTS campus_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT,
    entity TEXT NOT NULL DEFAULT 'campus',
    entity_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pending',
    reviewer_id INTEGER,
    review_note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    reviewed_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (reviewer_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_campus_updates_status ON campus_updates(status);

CREATE TABLE IF NOT EXISTS buildings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    short TEXT,
    description TEXT,
    floors TEXT,
    departments TEXT,
    labs TEXT,
    classrooms TEXT,
    facilities TEXT,
    image_url TEXT,
    location_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (location_id) REFERENCES locations(id)
);
CREATE INDEX IF NOT EXISTS idx_buildings_name ON buildings(name);

CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL DEFAULT 'facility',
    location_id INTEGER,
    status TEXT NOT NULL DEFAULT 'Submitted',
    assigned_to INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (location_id) REFERENCES locations(id),
    FOREIGN KEY (assigned_to) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status);

CREATE TABLE IF NOT EXISTS password_resets (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    department_id INTEGER,
    location TEXT,
    start_at TEXT,
    end_at TEXT,
    image_url TEXT,
    results TEXT,
    created_by INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (department_id) REFERENCES departments(id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS event_registrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'registered',
    registered_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (event_id, user_id),
    FOREIGN KEY (event_id) REFERENCES events(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_events_start ON events(start_at);

CREATE TABLE IF NOT EXISTS emergency_contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    value TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'phone',
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS badges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    icon TEXT
);
CREATE TABLE IF NOT EXISTS user_badges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    badge_id INTEGER NOT NULL,
    awarded_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, badge_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (badge_id) REFERENCES badges(id)
);

-- V2.0 reward system tables
CREATE TABLE IF NOT EXISTS student_wallets (
    user_id INTEGER PRIMARY KEY,
    credits_balance INTEGER NOT NULL DEFAULT 0,
    tokens_balance INTEGER NOT NULL DEFAULT 0,
    reputation INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS credit_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    transaction_type TEXT NOT NULL DEFAULT 'CREDIT',
    activity TEXT NOT NULL,
    reference_id INTEGER,
    amount INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'APPROVED',
    description TEXT,
    admin_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, activity, reference_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (admin_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_credit_tx_user ON credit_transactions(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_credit_tx_activity ON credit_transactions(activity, created_at);
CREATE TABLE IF NOT EXISTS token_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    transaction_type TEXT NOT NULL DEFAULT 'CREDIT',
    activity TEXT NOT NULL,
    reference_id INTEGER,
    amount INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'APPROVED',
    description TEXT,
    admin_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, activity, reference_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (admin_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_token_tx_user ON token_transactions(user_id, created_at);
CREATE TABLE IF NOT EXISTS reward_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    credits INTEGER NOT NULL DEFAULT 0,
    tokens INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    daily_limit INTEGER,
    cooldown_minutes INTEGER,
    description TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS reward_challenges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    challenge_type TEXT NOT NULL DEFAULT 'daily',
    requirement TEXT,
    reward_credits INTEGER NOT NULL DEFAULT 0,
    start_at TEXT,
    end_at TEXT,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS report_verifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id INTEGER NOT NULL,
    verifier_user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (report_id, verifier_user_id),
    FOREIGN KEY (report_id) REFERENCES reports(id),
    FOREIGN KEY (verifier_user_id) REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_report_verifications_report ON report_verifications(report_id);
CREATE TABLE IF NOT EXISTS suspicious_activities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    activity_type TEXT NOT NULL,
    details TEXT,
    severity TEXT NOT NULL DEFAULT 'low',
    reviewed INTEGER NOT NULL DEFAULT 0,
    reviewer_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (reviewer_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS reward_challenge_claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    challenge_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    period_key TEXT NOT NULL,
    claimed_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (challenge_id, user_id, period_key),
    FOREIGN KEY (challenge_id) REFERENCES reward_challenges(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
"""

DEPARTMENTS = [
    ("Robotics and Artificial Intelligence", "RAI"),
    ("Computer Science", "CSE"),
    ("Electronics and Communication", "ECE"),
    ("Mechanical Engineering", "MECH"),
    ("Civil Engineering", "CIVIL"),
]

# PERI Institute of Technology campus layout derived from the official campus map.
# Coordinates are (x, y, w, h) on a 900x1200 canvas.
LOCATIONS = [
    ('Main Gate', 'building', None, 488.3520965576172, 25.266557693481445, 214.8546142578125, 128.6995086669922),
    ('Security Desk', 'facility', 'Main Gate', 520.6542358398438, 156.24393463134766, 220.0, 45.0),
    ('Security Room', 'building', 'Main Gate', 454.38604736328125, 151.59933471679688, 93.66720581054688, 47.36671447753906),
    ('Parking Shed', 'facility', 'Parking', 718.1663818359375, 95.6219711303711, 160.0, 55.0),
    ('Parking Area', 'facility', 'Parking', 557.8674926757812, 211.51051330566406, 282.13250732421875, 120.17770385742188),
    ('Cricket Ground', 'facility', 'Sports', 151.59933471679688, 386.0985107421875, 201.47821044921875, 94.37802124023438),
    ('Admin Block', 'building', 'Admin Block', 245.74314880371094, 220.5896759033203, 260.0, 105.0),
    ('Fountain 1', 'facility', 'Central Lawn', 524.3215026855469, 350.2988586425781, 120.0, 70.0),
    ('Fountain 2', 'facility', 'Central Lawn', 483.6106872558594, 478.28753662109375, 120.0, 70.0),
    ('Delta Block', 'building', 'Delta Block', 146.51048278808594, 510.88848876953125, 220.0, 85.0),
    ('Canteen', 'facility', 'Canteen', 20.35541534423828, 610.7996215820312, 116.38934326171875, 176.77703857421875),
    ('Library', 'facility', 'Library', 160.76739501953125, 656.5993041992188, 77.8675537109375, 113.1663818359375),
    ('Beta Block', 'building', 'Beta Block', 422.89984130859375, 577.0436096191406, 209.82232666015625, 102.81097412109375),
    ('Volleyball Court', 'facility', 'Sports', 652.7221069335938, 571.2762451171875, 169.1114501953125, 102.81097412109375),
    ('Main Ground', 'facility', 'Sports', 441.83355712890625, 697.3101806640625, 380.0, 170.0),
    ('Basketball Court', 'facility', 'Sports', 272.9564208984375, 658.222900390625, 149.11148071289062, 130.79962158203125),
    ('Zeta Block', 'building', 'Zeta Block', 282.18902587890625, 814.7334594726562, 100.41195678710938, 227.48785400390625),
    ('Girls Hostel', 'building', 'Hostel', 65.08885192871094, 825.6219482421875, 141.12277221679688, 206.68817138671875),
    ('Boys Hostel', 'building', 'Hostel', 444.0792236328125, 863.788330078125, 275.97735595703125, 115.08880615234375),
    ('School', 'building', 'School', 419.5880432128906, 1010.7108764648438, 300.0, 95.0),
    ('New Location', 'building', None, 529.7657470703125, 858.7640991210938, 209.7657470703125, 115.97735595703125),
]

# Weekly consultation windows (weekday 0=Monday, minutes from midnight, campus time).
AVAILABILITY = [
    (1, 0, 600, 660, "RAI-201"), (1, 2, 840, 930, "RAI-201"), (1, 4, 660, 720, "Robotics Lab"),
    (2, 0, 840, 930, "RAI-204"), (2, 1, 600, 660, "RAI-204"), (2, 3, 900, 960, "RAI-204"),
    (3, 1, 780, 840, "RAI-108"), (3, 2, 600, 660, "Robotics Lab"),
    (4, 0, 540, 600, "CSE-301"), (4, 2, 780, 840, "CSE-301"), (4, 4, 840, 900, "CSE-301"),
    (5, 1, 840, 900, "CSE-212"), (5, 3, 600, 660, "CSE-212"),
    (6, 0, 720, 780, "CSE-305"), (6, 2, 960, 1020, "CSE-305"), (6, 4, 600, 660, "Networks Lab"),
    (7, 1, 600, 660, "ECE-201"), (7, 3, 840, 930, "ECE-201"),
    (8, 0, 900, 960, "ECE-115"), (8, 2, 660, 720, "ECE-115"),
    (9, 1, 720, 780, "MECH-104"), (9, 3, 600, 660, "MECH-104"),
    (10, 0, 660, 720, "MECH-207"), (10, 2, 840, 900, "CAD Lab"), (10, 4, 720, 780, "MECH-207"),
    (11, 1, 900, 960, "CIVIL-102"), (11, 3, 720, 780, "CIVIL-102"),
    (12, 0, 780, 840, "CIVIL-110"), (12, 4, 600, 660, "CIVIL-110"),
]

# (department, semester) -> subjects taught that week.
TIMETABLE_PLAN = {
    (1, 3): ["Linear Algebra", "Data Structures", "Digital Logic", "Robotics Lab", "Python for AI"],
    (1, 5): ["Computer Vision", "Control Systems", "Embedded AI", "SLAM Lab", "Technical Writing"],
    (2, 3): ["Data Structures", "DBMS", "Computer Networks", "Java Lab", "Discrete Maths"],
    (2, 5): ["Operating Systems", "Web Technologies", "Compiler Design", "Networks Lab", "Software Engineering"],
    (3, 3): ["Signals & Systems", "Analog Circuits", "Digital Design", "Circuits Lab", "Maths III"],
    (3, 5): ["VLSI Design", "Digital Signal Processing", "Communication Systems", "VLSI Lab", "Microcontrollers"],
    (4, 3): ["Thermodynamics", "Strength of Materials", "Fluid Mechanics", "CAD Lab", "Engineering Maths"],
    (4, 5): ["Heat Transfer", "Machine Design", "CAD/CAM", "Thermal Lab", "Industrial Engineering"],
    (5, 3): ["Surveying", "Building Materials", "Fluid Mechanics", "Survey Field Lab", "Engineering Maths"],
    (5, 5): ["Structural Analysis", "Concrete Technology", "Geotechnical Engineering", "Structures Lab", "Transportation"],
}

# Class start times in minutes from midnight and their length.
CLASS_SLOTS = [(540, 60), (600, 60), (690, 75), (810, 60), (870, 60)]
CLASS_ROOMS = {1: "RAI-LH1", 2: "CSE-LH2", 3: "ECE-LH1", 4: "MECH-LH3", 5: "CIVIL-LH1"}

# Interdisciplinary links shown in the Department Network view.
DEPARTMENT_LINKS = [
    (1, 2, "AI & Vision", 4),
    (1, 3, "Embedded Robotics", 3),
    (2, 3, "Embedded Systems", 3),
    (4, 1, "Mechatronics", 3),
    (4, 5, "Infrastructure", 2),
    (2, 5, "Smart Cities", 2),
    (3, 4, "Instrumentation", 2),
]

FACULTY = [
    ("Dr. Kumar", 1, "Professor", "Robotics, Control Systems"),
    ("Dr. Meena Iyer", 1, "Associate Professor", "Machine Learning, Computer Vision"),
    ("Prof. Arun Raj", 1, "Assistant Professor", "Embedded AI, IoT"),
    ("Dr. Lakshmi Narayanan", 2, "Professor", "Databases, Data Mining"),
    ("Prof. Divya S", 2, "Assistant Professor", "Web Technologies, Java"),
    ("Dr. Ramesh Babu", 2, "Associate Professor", "Operating Systems, Networks"),
    ("Dr. Priya Chandran", 3, "Professor", "VLSI Design"),
    ("Prof. Suresh K", 3, "Assistant Professor", "Signal Processing"),
    ("Dr. Anand Vel", 4, "Professor", "Thermal Engineering"),
    ("Prof. Karthik M", 4, "Assistant Professor", "CAD/CAM"),
    ("Dr. Fathima Begum", 5, "Associate Professor", "Structural Engineering"),
    ("Prof. Gopal R", 5, "Assistant Professor", "Surveying"),
]


def hash_password(password: str, salt: str | None = None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return digest.hex(), salt


@contextmanager
def conn():
    if USE_TURSO:
        import libsql_experimental as libsql

        raw = libsql.connect(TURSO_DATABASE_URL, auth_token=TURSO_AUTH_TOKEN)
        c = _TursoConnection(raw)
    else:
        c = sqlite3.connect(DB_PATH)
        c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys = ON")
        yield c
        c.commit()
    finally:
        c.close()


def _migrate(c):
    """Bring a database created by an earlier version up to the current schema."""
    user_cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
    if "faculty_id" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN faculty_id INTEGER")
    if "must_change_password" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
    if "department_id" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN department_id INTEGER")
    if "year" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN year TEXT")
    if "register_number" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN register_number TEXT")
    if "status" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'active'")
    if "profile_picture" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN profile_picture TEXT")
    if "hide_leaderboard" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN hide_leaderboard INTEGER NOT NULL DEFAULT 0")
    if "reputation" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN reputation INTEGER NOT NULL DEFAULT 0")

    report_cols = {r["name"] for r in c.execute("PRAGMA table_info(reports)")}
    if "status" not in report_cols:
        c.execute("ALTER TABLE reports ADD COLUMN status TEXT NOT NULL DEFAULT 'Pending'")
    if "confidence" not in report_cols:
        c.execute("ALTER TABLE reports ADD COLUMN confidence TEXT")
    if "expires_at" not in report_cols:
        c.execute("ALTER TABLE reports ADD COLUMN expires_at TEXT")
    if "updated_at" not in report_cols:
        c.execute("ALTER TABLE reports ADD COLUMN updated_at TEXT")

    # Accounts still using the seeded demo password must replace it before use.
    admin = c.execute(
        "SELECT id, salt, password_hash FROM users WHERE email = 'admin@campus.local'"
    ).fetchone()
    if admin and hash_password("admin123", admin["salt"])[0] == admin["password_hash"]:
        c.execute("UPDATE users SET must_change_password = 1 WHERE id = ?", (admin["id"],))

    ann_cols = {r["name"] for r in c.execute("PRAGMA table_info(announcements)")}
    if "image_url" not in ann_cols:
        c.execute("ALTER TABLE announcements ADD COLUMN image_url TEXT")
    if "pinned" not in ann_cols:
        c.execute("ALTER TABLE announcements ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0")

    session_cols = {r["name"] for r in c.execute("PRAGMA table_info(sessions)")}
    if "expires_at" not in session_cols:
        # Tokens issued before this change get the standard lifetime from their creation time.
        c.execute("ALTER TABLE sessions ADD COLUMN expires_at TEXT")
        c.execute(
            f"UPDATE sessions SET expires_at = datetime(created_at, '+{SESSION_HOURS} hours')"
        )


def _backfill_v2(c):
    """Ensure V2 wallets/transactions exist and reconcile balances."""
    for (uid,) in c.execute("SELECT id FROM users").fetchall():
        c.execute("INSERT OR IGNORE INTO student_wallets (user_id) VALUES (?)", (uid,))
    if c.execute("SELECT COUNT(*) FROM credit_transactions").fetchone()[0] == 0:
        for r in c.execute("SELECT user_id, kind, points, note, created_at FROM points").fetchall():
            try:
                c.execute(
                    """INSERT INTO credit_transactions
                       (user_id, transaction_type, activity, amount, status, description, created_at)
                       VALUES (?,?,?,?,?,?,?)""",
                    (r["user_id"], "CREDIT", r["kind"], r["points"], "APPROVED", r["note"], r["created_at"]),
                )
            except Exception:
                pass
    c.execute(
        """UPDATE student_wallets SET credits_balance = COALESCE(
             (SELECT SUM(amount) FROM credit_transactions WHERE user_id = student_wallets.user_id AND status = 'APPROVED'), 0
           ), updated_at = datetime('now')"""
    )
    # Seed default reward rules if empty
    if c.execute("SELECT COUNT(*) FROM reward_rules").fetchone()[0] == 0:
        rules = [
            ("FACULTY_REPORT_ACCEPTED", "Accepted faculty location report", 10, 0, 30, 30, "Report passes verification"),
            ("REPORT_CONFIRMATION", "Independent report confirmation", 5, 0, 20, None, "Validates another student's report"),
            ("FACILITY_ISSUE_ACCEPTED", "Accepted campus facility issue", 5, 0, None, None, "Admin accepts the issue"),
            ("CAMPUS_INFO", "Useful campus information", 3, 0, 10, None, "Contribution approved"),
            ("LOST_FOUND_VERIFIED", "Accepted lost-and-found submission", 5, 0, None, None, "Information is verified"),
            ("EVENT_PARTICIPATION", "Successful event participation", 10, 0, None, None, "Attendance confirmed"),
            ("CAMPUS_SUGGESTION", "Approved campus improvement suggestion", 10, 0, None, None, "Admin approves suggestion"),
            ("DAILY_LOGIN", "Daily login", 2, 0, 2, 1440, "One eligible reward per day"),
            ("WEEKLY_CHALLENGE", "Weekly contribution challenge", 15, 0, None, None, "Challenge requirements completed"),
        ]
        c.executemany(
            """INSERT INTO reward_rules (activity_code, name, credits, tokens, daily_limit, cooldown_minutes, description)
               VALUES (?,?,?,?,?,?,?)""",
            rules,
        )
    if c.execute("SELECT COUNT(*) FROM reward_challenges").fetchone()[0] == 0:
        c.executemany(
            """INSERT INTO reward_challenges (code, title, challenge_type, requirement, reward_credits, active)
               VALUES (?,?,?,?,?,1)""",
            [
                ("WEEKLY_CONTRIBUTOR", "Weekly Contributor", "weekly", "Submit 5 faculty reports this week", 15),
                ("WEEKLY_VERIFIER", "Weekly Verifier", "weekly", "Confirm 3 sightings this week", 10),
                ("DAILY_REPORTER", "Daily Reporter", "daily", "Submit 1 faculty report today", 5),
            ],
        )


def _seed_extras(c):
    """Seed availability, timetable and department links once."""
    if c.execute("SELECT COUNT(*) FROM availability").fetchone()[0] == 0:
        c.executemany(
            "INSERT INTO availability (faculty_id, weekday, start_min, end_min, room) VALUES (?,?,?,?,?)",
            AVAILABILITY,
        )
    if c.execute("SELECT COUNT(*) FROM timetable").fetchone()[0] == 0:
        for (dept_id, semester), subjects in TIMETABLE_PLAN.items():
            staff = [r[0] for r in c.execute(
                "SELECT id FROM faculty WHERE department_id = ? ORDER BY id", (dept_id,)
            )]
            for weekday in range(5):
                for i, (start, length) in enumerate(CLASS_SLOTS):
                    subject = subjects[(i + weekday) % len(subjects)]
                    c.execute(
                        """INSERT INTO timetable
                           (department_id, semester, weekday, start_min, end_min, subject, faculty_id, room)
                           VALUES (?,?,?,?,?,?,?,?)""",
                        (dept_id, semester, weekday, start, start + length, subject,
                         staff[(i + weekday) % len(staff)] if staff else None,
                         CLASS_ROOMS.get(dept_id, "LH-1")),
                    )
    if c.execute("SELECT COUNT(*) FROM department_links").fetchone()[0] == 0:
        c.executemany(
            "INSERT INTO department_links (a_id, b_id, label, weight) VALUES (?,?,?,?)",
            DEPARTMENT_LINKS,
        )


def _refresh_locations(c):
    """Replace placeholder/sample locations with the current LOCATIONS list.

    Locations are identified by name; if the stored set differs from LOCATIONS,
    dependent reports are cleared (they referenced the old layout) and the
    locations table is rebuilt. Users and other data are preserved.
    """
    db_rows = c.execute("SELECT name, x, y, w, h FROM locations").fetchall()
    db_sig = {(r[0], r[1], r[2], r[3], r[4]) for r in db_rows}
    new_sig = {(loc[0], loc[3], loc[4], loc[5], loc[6]) for loc in LOCATIONS}
    if db_sig == new_sig:
        return
    c.execute("DELETE FROM reports")
    c.execute("DELETE FROM locations")
    c.executemany(
        "INSERT INTO locations (name, kind, building, x, y, w, h) VALUES (?,?,?,?,?,?,?)",
        LOCATIONS,
    )


def init_db():
    with conn() as c:
        c.executescript(SCHEMA)
        _migrate(c)
        if c.execute("SELECT COUNT(*) FROM departments").fetchone()[0] == 0:
            c.executemany("INSERT INTO departments (name, short) VALUES (?, ?)", DEPARTMENTS)
            c.executemany(
                "INSERT INTO locations (name, kind, building, x, y, w, h) VALUES (?,?,?,?,?,?,?)",
                LOCATIONS,
            )
            c.executemany(
                "INSERT INTO faculty (name, department_id, designation, specialization) VALUES (?,?,?,?)",
                FACULTY,
            )
            admin_pw = os.environ.get("SPIDER_ADMIN_PASSWORD", "SpiderAdmin@2026!")
            h, s = hash_password(admin_pw)
            # The seeded password must be replaced on first login unless explicitly provided.
            c.execute(
                """INSERT INTO users (name, email, password_hash, salt, role, must_change_password)
                   VALUES (?,?,?,?,?,?)""",
                ("Super Admin", "admin@campus.local", h, s, "super_admin",
                 0 if os.environ.get("SPIDER_ADMIN_PASSWORD") else 1),
            )
        _refresh_locations(c)
        _seed_extras(c)
        _backfill_v2(c)
        if c.execute("SELECT COUNT(*) FROM emergency_contacts").fetchone()[0] == 0:
            c.executemany(
                "INSERT INTO emergency_contacts (label, value, kind, sort_order) VALUES (?,?,?,?)",
                [
                    ("Campus Security", "100", "phone", 1),
                    ("Medical Emergency", "108", "phone", 2),
                    ("Main Gate", "Gate 1, PERI Institute", "location", 3),
                    ("Admin Office", "admin@campus.local", "email", 4),
                ],
            )
        if c.execute("SELECT COUNT(*) FROM badges").fetchone()[0] == 0:
            c.executemany(
                "INSERT INTO badges (code, name, description, icon) VALUES (?,?,?,?)",
                [
                    ("first_report", "First Report", "Submitted your first faculty location report", "🎯"),
                    ("verifier", "Verifier", "Verified 5 reports", "✅"),
                    ("contributor", "Contributor", "Made 10 accepted contributions", "⭐"),
                ],
            )
