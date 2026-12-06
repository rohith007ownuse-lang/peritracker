# Spider Tracker – Phase 1 + hardening

Student-powered campus faculty finder. FastAPI + SQLite backend, plain HTML/CSS/JS frontend (mobile-friendly).

## Run
    pip install -r requirements.txt
    python -m uvicorn app.main:app --reload
    # open http://localhost:8000

The database (`spider.db`) is created and seeded on first start with sample departments, faculty, and a placeholder campus layout. An existing database is migrated in place on startup.

Admin login: `admin@campus.local` / `SpiderAdmin@2026!`. The seeded password is flagged for replacement on first run unless `SPIDER_ADMIN_PASSWORD` is set before the first run. Spider Credits are backed by the SQLite `points` ledger; Spider Tokens are derived as one per 20 credits. Campus map locations and faculty are development sample data.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `SPIDER_DB` | `spider.db` | SQLite file path |
| `SPIDER_ADMIN_PASSWORD` | `admin123` | Password for the seeded admin on first run |
| `SPIDER_SESSION_HOURS` | `24` | Login lifetime; expired tokens are rejected and deleted |
| `SPIDER_EMAIL_DOMAINS` | `campus.local` | Comma-separated domains allowed to register; `""` allows any |
| `SPIDER_REPORT_EXPIRY_MIN` | `120` | Minutes before a location report stops counting |
| `SPIDER_MAX_REPORTS_PER_HOUR` | `6` | Per-student submission cap |

## What's included
- Student registration and login (PBKDF2-hashed passwords, expiring bearer tokens, server-side logout)
- Domain-restricted registration, forced password change for the seeded admin
- Faculty directory and search (name, department, designation, specialization)
- Interactive SVG campus map with last-reported markers (placeholder layout)
- Manual location reporting ("I saw them"), observation time up to 60 minutes ago
- Weighted confidence: independent reporters weighted by recency (half-life = expiry/2) and reporter reliability; disagreement across locations is penalised; accounts with repeated flagged reports count less. One report per account never raises confidence
- Faculty self-service: a faculty login sees reports about them, can dispute a report (immediately removed from confidence pending review), and opt in/out themselves
- Admin console: recent reports with flag/restore, open correction requests, faculty visibility, add map locations, and the active policy values

## Privacy and abuse safeguards
- Reports auto-expire; only the last reported location is shown, never a movement trail
- Per-student hourly cap; repeat reports by one account never add confidence
- Faculty participation is opt-in and revocable by the faculty member or an admin
- Admin investigations: report flagging, correction requests, and a 90-day reliability penalty for accounts with multiple flagged reports

## Next
- Replace `LOCATIONS` in `app/db.py` (or add them from the admin console) with the real college map
- Replace sample faculty; set `SPIDER_EMAIL_DOMAINS` to the college domain
- Phase 2 remainder: WebSocket live updates
- Phase 3: Spider Points, leaderboard, Spider Connect, Lost & Found
