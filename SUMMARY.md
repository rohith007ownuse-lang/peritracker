# Spider Tracker — Feature Summary

Generated: December 7, 2026. Project root: `/home/rohith/Documents/projects/spider-tracker`.
Backend: FastAPI + SQLite on port 8010 (port 8000 untouched). Frontend: plain HTML/CSS/JS, dark neon theme.

## 1. Authentication & Accounts
- Register (college email domain restricted, default `campus.local`), login, logout, session expiry.
- Roles: `student`, `campus_editor`, `faculty`, `dept_admin`, `super_admin`.
- Must-change-password flag for seeded admin; password change endpoint.
- Forgot-password / reset-password (token-based, 30-min expiry) + "Sign up" link on login.
- Logout all devices; account status (active/suspended) with admin toggle.
- Admin: `admin@campus.local` / `SpiderAdmin@2026!`. Test student: `studenta@campus.local` / `password123`.

## 2. Credits, Tokens & Gamification
- Credits authoritative via `points` ledger; tokens derived as `points // 20`.
- Daily login +5 (deduped), report submit +10, validated report +20.
- Leaderboard (global), credits/tokens on home & profile.

## 3. Campus Map & Editor (admin-only edit)
- Official campus image as background (931×1186); transparent hotspots + faculty pins.
- 20 seeded PERI locations; category filters (blocks/facilities/sports).
- In-map details card; hotspot click shows info.
- Admin map editor: drag-move, resize, add/delete, edit name/kind, Save All (POST/PUT/DELETE).
- Locations CRUD endpoints (admin-only after revert).

## 4. Faculty Finder
- Search by name/dept, faculty detail, availability slots, free-now, last reported location + timestamp, confidence (HIGH/MEDIUM/LOW/UNCONFIRMED), report verification.

## 5. Reporting
- Submit report (location + minutes ago + note); duplicate prevention (same user/faculty/location within 10 min); rate limit (6/hour); report expiry (120 min default).
- Time-based confidence, independent confirmation, auto-expiry. Report ID returned.

## 6. Announcements
- Create (title, body, image_url, pinned, department), update, delete (admin).
- Pinned announcements render as gold banner at top of Home (with optional image).
- Image upload (base64 JSON → `/static/uploads/`).

## 7. Admin Panel (admin-only)
Tabs: Faculty, Departments, Announcements, Buildings, Users & Roles, Audit Log, Broadcast, Locations (map).
- Faculty CRUD; Departments CRUD (guarded if faculty assigned).
- Announcements CRUD with images + pinning.
- Buildings CRUD (Spider Campus).
- Users & Roles: list users, change role, suspend/activate.
- Audit Log viewer.
- Broadcast notification to all users (info/alert/emergency).

## 8. Spider Campus — Buildings & Search
- `buildings` table: name, short, description, floors, departments, labs, classrooms, facilities, image_url, linked location_id.
- Admin CRUD; public list/detail.
- Universal campus search (`/api/search`): buildings, locations, faculty, departments, announcements; live search bar on Home.

## 9. Campus Updates (Approval Workflow)
- Students submit updates (pending); editors/admins approve or reject; status filters; audit logged.

## 10. Complaints / Maintenance (Spider Services)
- Submit complaint (title, description, category, location); statuses: Submitted → Under Review → Assigned → In Progress → Resolved; admin status updates; student sees own, admin sees all.

## 11. Events (Spider Connect)
- Events CRUD (admin), list/detail, start/end, location, department, image, results.
- Register/unregister; registration counts; admin views registrations.

## 12. Notifications (Spider Alerts)
- In-app inbox (list, mark read, mark all read); broadcast from admin; emergency kind.

## 13. Emergency Screen (Spider Alerts)
- Contacts (phone/email/location) seeded; offline cached fallback in localStorage.

## 14. Spider Assist (AI)
- Database-powered Q&A: searches buildings, locations, faculty, departments, announcements by keywords; returns answer + links.

## 15. Rewards — Badges
- `badges` + `user_badges` tables seeded (First Report, Verifier, Contributor); `/api/me/badges`; displayed on Profile.

## 16. Audit & RBAC Infrastructure
- `audit_log` table; `_audit()` helper called on all admin CRUD.
- `require_ready`, `require_admin`, `require_faculty`, `require_editor` (campus_editor+) dependencies.
- Campus map editing restricted to admin per latest user request.

## Pending / Future
- Floor-wise interactive maps & multi-floor navigation.
- Navigation/routing between buildings.
- Rewards: daily/weekly challenges, department leaderboard with podium, contribution history, admin token adjustments.
- Spider Finder 2.0: official availability status, office location, crowd reporting.
- Lost & Found full wiring, event reminders/results publishing.
- Advanced: classroom finder, accessibility navigation, analytics dashboard, QR markers.
- Automated API tests, security testing, HTTPS deployment, persistent DB migration, Android (Capacitor).

## Key Files
- `app/main.py` — all API endpoints.
- `app/db.py` — schema, migrations, seed data.
- `app/gamify.py` — credits, leaderboard, badges/notify.
- `static/app.js` — 12+ screens + admin panel.
- `static/index.html`, `static/style.css`, `static/sw.js` (cache v16, network-first).
- `static/campus-map.jpg` — official campus map (931×1186).
- `README.md` — admin creds and sample-data notes.

## Server
- Run: `setsid nohup .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8010`
- Kill: `fuser -k 8010/tcp`. Never touch port 8000.
- Env: `SPIDER_DB`, `SPIDER_ADMIN_PASSWORD`, `SPIDER_SESSION_HOURS=24`, `SPIDER_EMAIL_DOMAINS=campus.local`, `SPIDER_REPORT_EXPIRY_MIN=120`, `SPIDER_MAX_REPORTS_PER_HOUR=6`.

## Git
- Branch: main. Latest commits through Phase 8/9 work (events, complaints, alerts, assist, badges).
EOF

## V2.0 – Credits, Rewards & Application Rules (implemented core)
- Dual currencies: Spider Credits (SP) and Spider Tokens (ST). Separate ledgers (`credit_transactions`, `token_transactions`); tokens are never auto-converted from credits.
- `student_wallets` stores credits, tokens and reputation per user.
- `reward_rules` table stores configurable values (activity code, credits, tokens, enabled, daily_limit, cooldown_minutes, description); admin endpoints to list/update rules, manually award credits, reverse transactions.
- Report status flow: Pending → Confirmed/Disputed/Expired, Accepted at HIGH confidence; independent confirmation endpoint (`POST /api/reports/{id}/confirm`, cannot confirm own report).
- Credits: first reporter +10 (FACULTY_REPORT_ACCEPTED), corroborating reports +5 (REPORT_CONFIRMATION); daily caps/cooldowns enforced; duplicates blocked by unique (user_id, activity, reference_id).
- Daily login: +2 credits (DAILY_LOGIN rule, daily_limit 2, cooldown 1440 min).
- Suspicious activity detection: >=5 reports within 60s flags user.
- Credit reversal: negative ledger transaction, original marked REVERSED.
- Reputation updated on accepted reports/valid confirmations.
- V2 leaderboards: `/api/leaderboard/v2?period=all|week|month&department_id=...`; hide_leaderboard per user.
- Endpoints: `/api/me/wallet`, `/api/me/credit-history`, `/api/me/token-history`, `/api/leaderboard/v2`, admin reward rule/transactions/suspicious endpoints.
- Profile: PATCH `/api/me/profile` for profile_picture and hide_leaderboard.
- Frontend: Rewards screen shows level + credit/token transaction history; Admin Panel has Rewards and Transactions tabs; daily login toast uses +2.

## Additional V2.0 core (round 2)
- Activity rewards wired: complaint resolved +5, campus update approved +10, lost & found verified +5, event registration +10.
- Challenge system: daily/weekly challenges with progress + claim endpoint and UI.
- Admin analytics endpoint + tab: totals, counts, open suspicious, top contributors.
- Faculty profile shows "Confirm this sighting" button using report_id from confidence engine.
- Challenge claims tracked in `reward_challenge_claims`.


## Repository Structure (current)
- `app/main.py` — FastAPI app, auth, reports, confirmations, rewards, admin endpoints, analytics, confidence/default on-campus logic.
- `app/db.py` — schema, migrations, seed data, reward rules/challenges, location refresh sync.
- `app/gamify.py` — wallet/ledger helpers, levels, leaderboards, reputation, caps/cooldowns.
- `app/campus.py` — campus search/helpers.
- `static/index.html` — app shell, modals, nav.
- `static/app.js` — screens, admin panel, rewards/profile UI, map editor, reporting, View on Map.
- `static/style.css` — dark neon theme + background image overlay.
- `static/sw.js` — service worker (network-first, cache v23).
- `static/campus-map.jpg` — official campus map (931×1186).
- `static/pasted-bg.png` — current background image.
- `static/uploads/` — user-uploaded images.
- `spider.db` — SQLite runtime database (gitignored).

## Latest State (round 3)
- Faculty with no recent report default to on-campus at Admin Block (location 57); all faculty show On Campus until overridden.
- Admin map edits are persisted in DB and synced into `LOCATIONS` seed data for sharing across deployments.
- Current background image for all screens: `static/pasted-bg.png` with 45% dark overlay.
- Service worker cache version: v23.


## Removed Features (latest)
- Emergency contacts/call feature removed from backend and frontend.
- Spider Assist (AI Q&A) removed.
- Complaints/maintenance feature removed.

## Future Work / Next Updates
- Floor-wise interactive maps and multi-floor navigation.
- Navigation/routing between buildings.
- Rewards: daily/weekly challenges polish, department leaderboard podium, contribution history, admin token adjustments.
- Spider Finder 2.0: official availability status, office location, crowd reporting.
- Lost & Found full wiring, event reminders/results publishing.
- Advanced: classroom finder, accessibility navigation, analytics dashboard, QR markers.
- Automated API tests, security testing, HTTPS deployment, persistent DB migration, Android (Capacitor).
- Campus data/hotspot tuning with real PERI data.
- Visual/UI verification and screenshots.
