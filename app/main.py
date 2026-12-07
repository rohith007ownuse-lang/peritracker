"""Spider Tracker - backend (FastAPI + SQLite).

Phase 1 foundation plus Phase 2 hardening plus Phase 3 gamification and
Phase 4 departmental features: points/badges/leaderboard, availability,
timetable, department network, lost & found, connect requests, help tickets,
live confidence + notification engine.
"""
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import SESSION_HOURS, conn, hash_password, init_db
from .campus import (
    availability_for,
    free_now,
    slot_dict,
    hhmm,
    minutes_until_free,
    DAYS,
)

# Confidence engine — recency + reliability + conflict detection
# (same algorithm as the original Phase 1+2 implementation)
def _confidence(c, faculty_id: int):
    """Weighted last-reported location.

    Weighes independent reporters by recency (half-life) and reporter reliability,
    then penalises disagreement between reporters. Individual reports never
    stack: one account contributes at most its best weight per location.
    """
    from datetime import datetime, timedelta
    now = datetime.now(timezone.utc)
    RE = int(os.environ.get("SPIDER_REPORT_EXPIRY_MIN", "30"))
    HLM = max(5.0, RE / 2)
    cutoff = now - timedelta(minutes=RE)
    rows = c.execute(
        """SELECT r.id, r.user_id, r.location_id, r.observed_at, l.name AS location_name
           FROM reports r JOIN locations l ON l.id = r.location_id
           WHERE r.faculty_id = ? AND r.flagged = 0 AND r.observed_at >= ?
           ORDER BY r.observed_at DESC""",
        (faculty_id, iso(cutoff)),
    ).fetchall()

    empty = {
        "location_id": 57, "location_name": "Admin Block", "observed_at": iso(utcnow()),
        "reporters": 0, "status": "MEDIUM", "score": 0.5,
        "conflicts": 0, "age_min": 0.0, "report_id": None, "reasons": ["Default campus presence (no recent report)"],
    }
    if not rows:
        return empty

    bad_users = {
        r["user_id"]
        for r in c.execute(
            """SELECT user_id FROM reports WHERE flagged = 1 AND submitted_at >= ?
               GROUP BY user_id HAVING COUNT(*) >= 2""",
            (iso(now - timedelta(days=90)),),
        ).fetchall()
    }

    best: dict[tuple[int, int], float] = {}
    names: dict[int, str] = {}
    latest: dict[int, str] = {}
    latest_id: dict[int, int] = {}
    for r in rows:
        age = max(0.0, (now - datetime.fromisoformat(r["observed_at"])).total_seconds() / 60)
        freshness = 0.5 ** (age / HLM)
        reliability = 0.4 if r["user_id"] in bad_users else 1.0
        weight = max(0.05, freshness * reliability)
        key = (r["user_id"], r["location_id"])
        if weight > best.get(key, 0.0):
            best[key] = weight
        names.setdefault(r["location_id"], r["location_name"])
        latest.setdefault(r["location_id"], r["observed_at"])
        latest_id.setdefault(r["location_id"], r["id"])

    support: dict[int, float] = {}
    for (_, loc), weight in best.items():
        support[loc] = support.get(loc, 0.0) + weight
    lead = max(support, key=support.get)
    agreeing = {uid for (uid, loc) in best if loc == lead}
    conflicts = len({uid for (uid, loc) in best if loc != lead})
    penalty = 1.0 / (1.0 + 0.6 * conflicts)
    score = min(1.0, support[lead] / 2.0) * penalty

    if score >= 0.7 and len(agreeing) >= 2:
        status = "HIGH"
    elif score >= 0.25:
        status = "MEDIUM"
    else:
        status = "UNCONFIRMED"

    age_min = round((now - datetime.fromisoformat(latest[lead])).total_seconds() / 60, 1)
    reasons = [
        f"{len(agreeing)} independent student report{'s' if len(agreeing) != 1 else ''}",
        f"latest report {int(age_min)} min old",
    ]
    if conflicts:
        other = ", ".join(sorted({names[loc] for (uid, loc) in best if loc != lead}))
        reasons.append(f"{conflicts} conflicting report{'s' if conflicts != 1 else ''} ({other})")
    if bad_users & agreeing:
        reasons.append("includes contributors with flagged reports")

    return {
        "location_id": lead,
        "location_name": names[lead],
        "observed_at": latest[lead],
        "reporters": len(agreeing),
        "status": status,
        "score": round(score, 2),
        "conflicts": conflicts,
        "age_min": age_min,
        "report_id": latest_id.get(lead),
        "reasons": reasons,
    }

from .gamify import (
    award,
    points_total,
    points_since,
    leaderboard,
    rank_of,
    user_stats,
    badges_for,
    notify,
    notify_watchers,
    BADGES,
    REPORT_POINTS,
    REPORT_FIRST_POINTS,
    REPORT_CONFIRM_POINTS,
    VERIFY_BONUS,
    ensure_wallet,
    wallet_balances,
    award_credit,
    award_token,
    reverse_credit,
    credit_history,
    token_history,
    update_reputation,
    leaderboard_v2,
    level_for_credits,
)

# Configurable policy values
REPORT_EXPIRY_MINUTES = int(os.environ.get("SPIDER_REPORT_EXPIRY_MIN", "30"))
MAX_REPORTS_PER_HOUR = int(os.environ.get("SPIDER_MAX_REPORTS_PER_HOUR", "6"))
MAX_OBSERVATION_AGE_MIN = 60
CONFIDENCE_HALF_LIFE_MIN = max(5.0, REPORT_EXPIRY_MINUTES / 2)

# Email domain allowlist
EMAIL_DOMAINS = [
    d.strip().lower().lstrip("@")
    for d in os.environ.get("SPIDER_EMAIL_DOMAINS", "campus.local").split(",")
    if d.strip()
]

STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "static")

app = FastAPI(title="Spider Tracker", version="0.3.0")


@app.on_event("startup")
def _startup():
    init_db()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


# ---------- auth ----------

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    register_number: str | None = Field(default=None, max_length=40)
    department_id: int | None = None
    year: str | None = Field(default=None, max_length=20)


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileIn(BaseModel):
    profile_picture: str | None = None
    hide_leaderboard: bool | None = None


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


def _email_domain_ok(email: str) -> bool:
    if not EMAIL_DOMAINS:
        return True
    domain = email.rsplit("@", 1)[-1]
    return domain in EMAIL_DOMAINS


def current_user(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Login required")
    token = authorization.split(" ", 1)[1].strip()
    with conn() as c:
        row = c.execute(
            """SELECT u.id, u.name, u.email, u.role, u.faculty_id, u.must_change_password,
                      u.department_id, u.year, u.register_number
               FROM sessions s JOIN users u ON u.id = s.user_id
               WHERE s.token = ? AND s.expires_at > ?""",
            (token, iso(utcnow())),
        ).fetchone()
        if not row:
            c.execute("DELETE FROM sessions WHERE token = ?", (token,))
            raise HTTPException(401, "Invalid or expired session")
    return dict(row)


def require_ready(user=Depends(current_user)):
    if user.get("must_change_password"):
        raise HTTPException(403, "Set a new password before using Spider Tracker")
    if user.get("status") == "suspended":
        raise HTTPException(403, "Account suspended")
    return user


def require_admin(user=Depends(require_ready)):
    if user["role"] not in ("dept_admin", "super_admin"):
        raise HTTPException(403, "Administrator access required")
    return user


def require_faculty(user=Depends(require_ready)):
    if user["role"] != "faculty" or not user.get("faculty_id"):
        raise HTTPException(403, "Faculty account required")
    return user


def _audit(c, user, action, entity, entity_id=None, details=None):
    try:
        c.execute(
            "INSERT INTO audit_log (user_id, user_email, action, entity, entity_id, details) VALUES (?,?,?,?,?,?)",
            (user.get("id"), user.get("email"), action, entity, entity_id, details),
        )
    except Exception:
        pass


def _new_session(c, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    c.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
        (token, user_id, iso(utcnow() + timedelta(hours=SESSION_HOURS))),
    )
    return token


def _public_user(u) -> dict:
    keys = ("id", "name", "email", "role", "faculty_id", "must_change_password", "department_id", "year", "register_number", "profile_picture", "hide_leaderboard")
    return {k: u[k] for k in keys}


@app.post("/api/register")
def register(body: RegisterIn):
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(400, "Enter a valid email")
    if not _email_domain_ok(email):
        allowed = ", ".join(EMAIL_DOMAINS)
        raise HTTPException(403, f"Registration is limited to college email addresses ({allowed})")
    h, s = hash_password(body.password)
    with conn() as c:
        if c.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(409, "An account with this email already exists")
        cur = c.execute(
            """INSERT INTO users (name, email, password_hash, salt, role, register_number, department_id, year)
               VALUES (?,?,?,?, 'student', ?, ?, ?)""",
            (body.name.strip(), email, h, s, body.register_number, body.department_id, body.year),
        )
        user = c.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        ensure_wallet(c, user["id"])
        token = _new_session(c, user["id"])
    return {"token": token, "user": _public_user(user)}


@app.post("/api/login")
def login(body: LoginIn):
    email = body.email.strip().lower()
    with conn() as c:
        u = c.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not u:
            raise HTTPException(401, "Incorrect email or password")
        h, _ = hash_password(body.password, u["salt"])
        if not secrets.compare_digest(h, u["password_hash"]):
            raise HTTPException(401, "Incorrect email or password")
        c.execute("DELETE FROM sessions WHERE user_id = ?", (u["id"],))
        token = _new_session(c, u["id"])
    return {"token": token, "user": _public_user(u)}


@app.post("/api/logout")
def logout(authorization: str | None = Header(default=None)):
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        with conn() as c:
            c.execute("DELETE FROM sessions WHERE token = ?", (token,))
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


@app.patch("/api/me/profile")
def update_profile(body: ProfileIn, user=Depends(current_user)):
    with conn() as c:
        u = c.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        if body.profile_picture is not None:
            c.execute("UPDATE users SET profile_picture = ? WHERE id = ?", (body.profile_picture, user["id"]))
        if body.hide_leaderboard is not None:
            c.execute("UPDATE users SET hide_leaderboard = ? WHERE id = ?", (1 if body.hide_leaderboard else 0, user["id"]))
        u = c.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"ok": True, "user": _public_user(u)}


@app.post("/api/me/daily-login")
def daily_login(user=Depends(current_user)):
    """Award the daily login bonus at most once per UTC day (server-side dedup)."""
    today = utcnow().date().isoformat()
    with conn() as c:
        amt, reason = award_credit(c, user["id"], "DAILY_LOGIN", None, int(today.replace("-", "")),
                                   f"daily_login:{today}")
        bal = wallet_balances(c, user["id"])
        pts = bal["credits"]
    return {"awarded": amt > 0, "points": pts, "tokens": bal["tokens"], "credits": pts, "reason": reason}


@app.post("/api/me/password")
def change_password(body: PasswordIn, user=Depends(current_user)):
    if body.current_password == body.new_password:
        raise HTTPException(400, "Choose a password you have not used here before")
    h, s = hash_password(body.new_password)
    with conn() as c:
        row = c.execute("SELECT salt, password_hash FROM users WHERE id = ?", (user["id"],)).fetchone()
        current, _ = hash_password(body.current_password, row["salt"])
        if not secrets.compare_digest(current, row["password_hash"]):
            raise HTTPException(401, "Current password is incorrect")
        c.execute(
            "UPDATE users SET password_hash = ?, salt = ?, must_change_password = 0 WHERE id = ?",
            (h, s, user["id"]),
        )
    return {"ok": True}


# ---------- reference data ----------

@app.get("/api/departments")
def departments():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT id, name, short FROM departments ORDER BY name").fetchall()]


@app.get("/api/locations")
def locations():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM locations ORDER BY id").fetchall()]


# ---------- confidence ----------

# The _confidence engine from db.py is reused; its result dict now carries a
# `notified` flag for the frontend via /api/me/faculty.


# ---------- faculty (public search) ----------

def _faculty_dict(c, f):
    d = {k: f[k] for k in ("id", "name", "designation", "specialization")}
    d["department"] = f["department_name"]
    d["department_short"] = f["department_short"]
    d["department_id"] = f["department_id"]
    d["last_report"] = _confidence(c, f["id"])
    slots = availability_for(c, f["id"])
    d["availability"] = slots
    d["free_now"] = free_now(slots)
    return d


_FACULTY_SQL = """SELECT f.*, d.name AS department_name, d.short AS department_short
                  FROM faculty f JOIN departments d ON d.id = f.department_id
                  WHERE f.visible = 1"""


@app.get("/api/faculty")
def search_faculty(q: str = Query(default="", max_length=80), department_id: int | None = None):
    sql, args = _FACULTY_SQL, []
    if q.strip():
        like = f"%{q.strip()}%"
        sql += " AND (f.name LIKE ? OR f.designation LIKE ? OR f.specialization LIKE ? OR d.name LIKE ?)"
        args += [like] * 4
    if department_id:
        sql += " AND f.department_id = ?"
        args.append(department_id)
    sql += " ORDER BY f.name LIMIT 50"
    with conn() as c:
        return [_faculty_dict(c, f) for f in c.execute(sql, args).fetchall()]


@app.get("/api/faculty/{faculty_id}")
def faculty_detail(faculty_id: int):
    with conn() as c:
        f = c.execute(_FACULTY_SQL + " AND f.id = ?", (faculty_id,)).fetchone()
        if not f:
            raise HTTPException(404, "Faculty member not found")
        return _faculty_dict(c, f)


# ---------- faculty self-service ----------

_ME_FACULTY_SQL = """SELECT f.*, d.name AS department_name, d.short AS department_short
                     FROM faculty f JOIN departments d ON d.id = f.department_id
                     WHERE f.id = ?"""


@app.get("/api/me/faculty")
def my_faculty(user=Depends(require_faculty)):
    with conn() as c:
        f = c.execute(_ME_FACULTY_SQL, (user["faculty_id"],)).fetchone()
        if not f:
            raise HTTPException(404, "Faculty profile not found")
        d = _faculty_dict(c, f)
        d["visible"] = bool(f["visible"])
    return d


@app.get("/api/me/faculty/reports")
def my_reports(limit: int = Query(default=30, le=100), user=Depends(require_faculty)):
    with conn() as c:
        rows = c.execute(
            """SELECT r.id, r.observed_at, r.submitted_at, r.note, r.flagged,
                      l.name AS location
               FROM reports r JOIN locations l ON l.id = r.location_id
               WHERE r.faculty_id = ? AND r.submitted_at >= ?
               ORDER BY r.submitted_at DESC LIMIT ?""",
            (user["faculty_id"], iso(utcnow() - timedelta(days=7)), limit),
        ).fetchall()
    return [dict(r) for r in rows]


class DisputeIn(BaseModel):
    message: str = Field(min_length=5, max_length=500)
    report_id: int | None = None


@app.post("/api/me/faculty/disputes")
def raise_dispute(body: DisputeIn, user=Depends(require_faculty)):
    with conn() as c:
        if body.report_id is not None:
            report = c.execute(
                "SELECT id, faculty_id, flagged FROM reports WHERE id = ?", (body.report_id,)
            ).fetchone()
            if not report or report["faculty_id"] != user["faculty_id"]:
                raise HTTPException(404, "Report not found")
            c.execute("UPDATE reports SET flagged = 1 WHERE id = ?", (body.report_id,))
        c.execute(
            """INSERT INTO disputes (faculty_id, report_id, user_id, message)
               VALUES (?,?,?,?)""",
            (user["faculty_id"], body.report_id, user["id"], body.message.strip()),
        )
    return {"ok": True}


@app.post("/api/me/faculty/visibility")
def my_visibility(visible: bool, user=Depends(require_faculty)):
    with conn() as c:
        c.execute("UPDATE faculty SET visible = ? WHERE id = ?", (1 if visible else 0, user["faculty_id"]))
    return {"ok": True, "visible": visible}


# ---------- reporting ----------

class ReportIn(BaseModel):
    faculty_id: int
    location_id: int
    minutes_ago: int = Field(default=0, ge=0, le=MAX_OBSERVATION_AGE_MIN)
    note: str | None = Field(default=None, max_length=140)


@app.post("/api/reports")
def submit_report(body: ReportIn, user=Depends(require_ready)):
    now = utcnow()
    observed = now - timedelta(minutes=body.minutes_ago)
    with conn() as c:
        fac = c.execute("SELECT id FROM faculty WHERE id = ? AND visible = 1", (body.faculty_id,)).fetchone()
        loc = c.execute("SELECT id FROM locations WHERE id = ?", (body.location_id,)).fetchone()
        if not fac or not loc:
            raise HTTPException(404, "Unknown faculty member or location")
        recent = c.execute(
            "SELECT COUNT(*) FROM reports WHERE user_id = ? AND submitted_at >= ?",
            (user["id"], iso(now - timedelta(hours=1))),
        ).fetchone()[0]
        if recent >= MAX_REPORTS_PER_HOUR:
            raise HTTPException(429, f"Report limit reached ({MAX_REPORTS_PER_HOUR} per hour). Try again later.")
        dup = c.execute(
            """SELECT 1 FROM reports WHERE user_id = ? AND faculty_id = ? AND location_id = ?
               AND submitted_at >= ?""",
            (user["id"], body.faculty_id, body.location_id, iso(now - timedelta(minutes=10))),
        ).fetchone()
        if dup:
            raise HTTPException(409, "You already reported this faculty member at this location recently")
        RE = int(os.environ.get("SPIDER_REPORT_EXPIRY_MIN", "30"))
        expires_at = iso(observed + timedelta(minutes=RE))
        cur = c.execute(
            """INSERT INTO reports (user_id, faculty_id, location_id, observed_at, submitted_at, note, status, expires_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (user["id"], body.faculty_id, body.location_id, iso(observed), iso(now), (body.note or "").strip() or None, "Pending", expires_at),
        )
        report_id = cur.lastrowid
        # Suspicious activity detection: too many reports in 60s
        recent_1min = c.execute(
            "SELECT COUNT(*) FROM reports WHERE user_id = ? AND submitted_at >= ?",
            (user["id"], iso(now - timedelta(seconds=60))),
        ).fetchone()[0]
        if recent_1min >= 5:
            c.execute("INSERT INTO suspicious_activities (user_id, activity_type, details, severity) VALUES (?,?,?,?)",
                      (user["id"], "rapid_reports", f"{recent_1min} reports within 60s", "medium"))
        conf = _confidence(c, body.faculty_id)
        # Map confidence to status
        if conf.get("conflicts", 0) > 0:
            status = "Disputed"
        elif conf.get("status") == "HIGH":
            status = "Accepted"
        elif conf.get("status") == "MEDIUM":
            status = "Confirmed"
        else:
            status = "Pending"
        # Expiry check
        if conf.get("status") == "UNCONFIRMED" and conf.get("age_min") is not None and conf.get("age_min", 0) > RE:
            status = "Expired"
        c.execute("UPDATE reports SET status=?, confidence=?, updated_at=? WHERE id=?",
                  (status, conf.get("status"), iso(now), report_id))
        credits_awarded = 0
        if status == "Accepted":
            amt, _ = award_credit(c, user["id"], "FACULTY_REPORT_ACCEPTED", None, report_id,
                                  f"Accepted faculty location report #{report_id}")
            credits_awarded = amt
            update_reputation(c, user["id"], 2)
        # Notify watchers (only for MEDIUM/HIGH confidence)
        notify_watchers(c, body.faculty_id, conf, exclude_user_id=user["id"])
        # Acknowledge to admins when there are conflicting or many reports
        if conf.get("conflicts", 0) > 0 or conf.get("reporters", 0) >= 3:
            fac = c.execute("SELECT name FROM faculty WHERE id = ?", (body.faculty_id,)).fetchone()
            admins = c.execute("SELECT id FROM users WHERE role IN ('super_admin','dept_admin') AND status='active'").fetchall()
            title = f"Faculty sighting needs review: {fac['name'] if fac else body.faculty_id}"
            bodytxt = f"{conf.get('reporters',0)} report(s), {conf.get('conflicts',0)} conflict(s) at {conf.get('location_name')}"
            for a in admins:
                notify(c, a["id"], "report", title, bodytxt, "admin")
        last = conf
        return {"ok": True, "last_report": last, "report_id": report_id, "status": status, "credits_awarded": credits_awarded}


@app.post("/api/reports/{report_id}/confirm")
def confirm_report(report_id: int, user=Depends(require_ready)):
    """Independent student confirms an existing report. Cannot confirm own."""
    with conn() as c:
        rep = c.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        if not rep:
            raise HTTPException(404, "Report not found")
        if rep["user_id"] == user["id"]:
            raise HTTPException(400, "Cannot confirm your own report")
        # cooldown/duplicate handled by unique constraint
        try:
            c.execute("INSERT INTO report_verifications (report_id, verifier_user_id) VALUES (?,?)",
                      (report_id, user["id"]))
        except Exception:
            raise HTTPException(409, "Already confirmed")
        # Recompute confidence for faculty
        conf = _confidence(c, rep["faculty_id"])
        if conf.get("conflicts", 0) > 0:
            status = "Disputed"
        elif conf.get("status") == "HIGH":
            status = "Accepted"
        elif conf.get("status") == "MEDIUM":
            status = "Confirmed"
        else:
            status = "Pending"
        c.execute("UPDATE reports SET status=?, confidence=?, updated_at=? WHERE id=?",
                  (status, conf.get("status"), iso(utcnow()), report_id))
        credits_awarded = 0
        # Award confirmer +5 if report accepted
        if status in ("Confirmed", "Accepted"):
            amt, _ = award_credit(c, user["id"], "REPORT_CONFIRMATION", None, report_id,
                                  f"Confirmed report #{report_id}")
            credits_awarded += amt
        # If newly accepted, award original reporter if not already
        if status == "Accepted":
            amt2, _ = award_credit(c, rep["user_id"], "FACULTY_REPORT_ACCEPTED", None, report_id,
                                   f"Accepted faculty location report #{report_id}")
            credits_awarded += amt2
            update_reputation(c, rep["user_id"], 2)
        # Reputation: +1 for valid confirmation
        update_reputation(c, user["id"], 1)
        return {"ok": True, "status": status, "confidence": conf, "credits_awarded": credits_awarded}


# ---------- admin ----------

@app.get("/api/admin/reports")
def admin_reports(limit: int = Query(default=50, le=200), admin=Depends(require_admin)):
    with conn() as c:
        rows = c.execute(
            """SELECT r.id, r.user_id, r.observed_at, r.submitted_at, r.note, r.flagged,
                      u.email AS reporter, u.name AS reporter_name, f.name AS faculty, l.name AS location
               FROM reports r JOIN users u ON u.id = r.user_id
               JOIN faculty f ON f.id = r.faculty_id JOIN locations l ON l.id = r.location_id
               ORDER BY r.submitted_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/admin/reports/{report_id}/flag")
def flag_report(report_id: int, flagged: bool = True, admin=Depends(require_admin)):
    with conn() as c:
        cur = c.execute("UPDATE reports SET flagged = ? WHERE id = ?", (1 if flagged else 0, report_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Report not found")
    return {"ok": True}


@app.get("/api/admin/faculty")
def admin_faculty(admin=Depends(require_admin)):
    """Full faculty list including opted-out members."""
    with conn() as c:
        rows = c.execute(
            """SELECT f.id, f.name, f.designation, f.visible, d.name AS department,
                      (SELECT COUNT(*) FROM users u WHERE u.faculty_id = f.id) AS accounts
               FROM faculty f JOIN departments d ON d.id = f.department_id
               ORDER BY d.name, f.name"""
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/admin/faculty/{faculty_id}/visibility")
def set_visibility(faculty_id: int, visible: bool, admin=Depends(require_admin)):
    with conn() as c:
        cur = c.execute("UPDATE faculty SET visible = ? WHERE id = ?", (1 if visible else 0, faculty_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Faculty member not found")
    return {"ok": True, "visible": visible}


class LocationIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    kind: str = Field(default="building", pattern="^(building|lab|facility)$")
    building: str | None = Field(default=None, max_length=80)
    x: float = Field(ge=0, le=931)
    y: float = Field(ge=0, le=1186)
    w: float = Field(gt=5, le=931)
    h: float = Field(gt=5, le=1186)


@app.post("/api/admin/locations")
def add_location(body: LocationIn, user=Depends(require_admin)):
    with conn() as c:
        if body.x + body.w > 931 or body.y + body.h > 1186:
            raise HTTPException(400, "Location must fit inside the 931x1186 map canvas")
        cur = c.execute(
            "INSERT INTO locations (name, kind, building, x, y, w, h) VALUES (?,?,?,?,?,?,?)",
            (body.name.strip(), body.kind, (body.building or "").strip() or None,
             body.x, body.y, body.w, body.h),
        )
        row = c.execute("SELECT * FROM locations WHERE id = ?", (cur.lastrowid,)).fetchone()
        _audit(c, user, "create", "location", cur.lastrowid, body.name.strip())
    return dict(row)


@app.put("/api/admin/locations/{location_id}")
def update_location(location_id: int, body: LocationIn, user=Depends(require_admin)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM locations WHERE id = ?", (location_id,)).fetchone():
            raise HTTPException(404, "Location not found")
        if body.x + body.w > 931 or body.y + body.h > 1186:
            raise HTTPException(400, "Location must fit inside the 931x1186 map canvas")
        c.execute(
            """UPDATE locations SET name = ?, kind = ?, building = ?, x = ?, y = ?, w = ?, h = ?
               WHERE id = ?""",
            (body.name.strip(), body.kind, (body.building or "").strip() or None,
             body.x, body.y, body.w, body.h, location_id),
        )
        row = c.execute("SELECT * FROM locations WHERE id = ?", (location_id,)).fetchone()
        _audit(c, user, "update", "location", location_id, body.name.strip())
    return dict(row)


@app.delete("/api/admin/locations/{location_id}")
def delete_location(location_id: int, user=Depends(require_admin)):
    with conn() as c:
        cur = c.execute("DELETE FROM locations WHERE id = ?", (location_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Location not found")
        _audit(c, user, "delete", "location", location_id, None)
    return {"ok": True}


class FacultyIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    department_id: int = Field(ge=1)
    designation: str = Field(min_length=2, max_length=80)
    specialization: str | None = Field(default=None, max_length=200)
    visible: bool = True


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    short: str = Field(min_length=1, max_length=12)


class FacultyAccountIn(BaseModel):
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=128)


@app.post("/api/admin/faculty/{faculty_id}/account")
def create_faculty_account(faculty_id: int, body: FacultyAccountIn, admin=Depends(require_admin)):
    email = body.email.strip().lower()
    h, s = hash_password(body.password)
    with conn() as c:
        fac = c.execute("SELECT id, name, department_id FROM faculty WHERE id = ?", (faculty_id,)).fetchone()
        if not fac:
            raise HTTPException(404, "Faculty member not found")
        if c.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(409, "An account with this email already exists")
        c.execute(
            """INSERT INTO users (name, email, password_hash, salt, role, department_id, faculty_id)
               VALUES (?,?,?,?, 'faculty', ?, ?)""",
            (fac["name"], email, h, s, fac["department_id"], fac["id"]),
        )
    return {"ok": True, "email": email}


@app.post("/api/admin/faculty")
def create_faculty(body: FacultyIn, user=Depends(require_admin)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM departments WHERE id = ?", (body.department_id,)).fetchone():
            raise HTTPException(400, "Department not found")
        cur = c.execute(
            "INSERT INTO faculty (name, department_id, designation, specialization, visible) VALUES (?,?,?,?,?)",
            (body.name.strip(), body.department_id, body.designation.strip(), (body.specialization or "").strip() or None, 1 if body.visible else 0),
        )
        row = c.execute("SELECT f.*, d.name AS department_name, d.short AS department_short FROM faculty f JOIN departments d ON d.id=f.department_id WHERE f.id=?", (cur.lastrowid,)).fetchone()
        _audit(c, user, "create", "faculty", cur.lastrowid, body.name.strip())
    return dict(row)


@app.put("/api/admin/faculty/{faculty_id}")
def update_faculty(faculty_id: int, body: FacultyIn, user=Depends(require_admin)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM faculty WHERE id = ?", (faculty_id,)).fetchone():
            raise HTTPException(404, "Faculty not found")
        if not c.execute("SELECT 1 FROM departments WHERE id = ?", (body.department_id,)).fetchone():
            raise HTTPException(400, "Department not found")
        c.execute(
            "UPDATE faculty SET name=?, department_id=?, designation=?, specialization=?, visible=? WHERE id=?",
            (body.name.strip(), body.department_id, body.designation.strip(), (body.specialization or "").strip() or None, 1 if body.visible else 0, faculty_id),
        )
        row = c.execute("SELECT f.*, d.name AS department_name, d.short AS department_short FROM faculty f JOIN departments d ON d.id=f.department_id WHERE f.id=?", (faculty_id,)).fetchone()
        _audit(c, user, "update", "faculty", faculty_id, body.name.strip())
    return dict(row)


@app.delete("/api/admin/faculty/{faculty_id}")
def delete_faculty(faculty_id: int, user=Depends(require_admin)):
    with conn() as c:
        cur = c.execute("DELETE FROM faculty WHERE id = ?", (faculty_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Faculty not found")
        _audit(c, user, "delete", "faculty", faculty_id, None)
    return {"ok": True}


@app.post("/api/admin/departments")
def create_department(body: DepartmentIn, user=Depends(require_admin)):
    with conn() as c:
        try:
            cur = c.execute("INSERT INTO departments (name, short) VALUES (?,?)", (body.name.strip(), body.short.strip().upper()))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Department already exists")
        row = c.execute("SELECT id, name, short FROM departments WHERE id=?", (cur.lastrowid,)).fetchone()
        _audit(c, user, "create", "department", cur.lastrowid, body.name.strip())
    return dict(row)


@app.put("/api/admin/departments/{dept_id}")
def update_department(dept_id: int, body: DepartmentIn, user=Depends(require_admin)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM departments WHERE id = ?", (dept_id,)).fetchone():
            raise HTTPException(404, "Department not found")
        try:
            c.execute("UPDATE departments SET name=?, short=? WHERE id=?", (body.name.strip(), body.short.strip().upper(), dept_id))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Department already exists")
        row = c.execute("SELECT id, name, short FROM departments WHERE id=?", (dept_id,)).fetchone()
        _audit(c, user, "update", "department", dept_id, body.name.strip())
    return dict(row)


@app.delete("/api/admin/departments/{dept_id}")
def delete_department(dept_id: int, user=Depends(require_admin)):
    with conn() as c:
        if c.execute("SELECT 1 FROM faculty WHERE department_id=?", (dept_id,)).fetchone():
            raise HTTPException(400, "Cannot delete department with faculty assigned")
        cur = c.execute("DELETE FROM departments WHERE id=?", (dept_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Department not found")
        _audit(c, user, "delete", "department", dept_id, None)
    return {"ok": True}


@app.get("/api/admin/users")
def admin_users(user=Depends(require_admin)):
    with conn() as c:
        rows = c.execute("SELECT id, name, email, role, department_id, created_at FROM users ORDER BY id").fetchall()
    return [dict(r) for r in rows]


@app.put("/api/admin/users/{user_id}/role")
def set_user_role(user_id: int, role: str = Query(...), admin=Depends(require_admin)):
    if role not in ("student", "campus_editor", "faculty", "dept_admin", "super_admin"):
        raise HTTPException(400, "Invalid role")
    with conn() as c:
        if not c.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            raise HTTPException(404, "User not found")
        c.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
        _audit(c, admin, "set_role", "user", user_id, role)
    return {"ok": True}


@app.get("/api/admin/audit")
def admin_audit(limit: int = Query(default=50, le=200), admin=Depends(require_admin)):
    with conn() as c:
        rows = c.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/admin/disputes")
def admin_disputes(status: str = "open", admin=Depends(require_admin)):
    with conn() as c:
        rows = c.execute(
            """SELECT d.id, d.report_id, d.message, d.status, d.created_at,
                      f.name AS faculty, u.email AS raised_by
               FROM disputes d JOIN faculty f ON f.id = d.faculty_id
               JOIN users u ON u.id = d.user_id
               WHERE d.status = ? ORDER BY d.created_at DESC""",
            (status,),
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/admin/disputes/{dispute_id}/resolve")
def resolve_dispute(dispute_id: int, status: str = "resolved", unflag: bool = False, admin=Depends(require_admin)):
    if status not in ("resolved", "rejected"):
        raise HTTPException(400, "Status must be 'resolved' or 'rejected'")
    with conn() as c:
        d = c.execute("SELECT report_id FROM disputes WHERE id = ?", (dispute_id,)).fetchone()
        if not d:
            raise HTTPException(404, "Dispute not found")
        c.execute("UPDATE disputes SET status = ?, resolved_at = ? WHERE id = ?", (status, iso(utcnow()), dispute_id))
        if unflag and d["report_id"]:
            c.execute("UPDATE reports SET flagged = 0 WHERE id = ?", (d["report_id"],))
    return {"ok": True, "status": status}


@app.get("/api/admin/config")
def admin_config(admin=Depends(require_admin)):
    return {
        "report_expiry_minutes": REPORT_EXPIRY_MINUTES,
        "max_reports_per_hour": MAX_REPORTS_PER_HOUR,
        "max_observation_age_minutes": MAX_OBSERVATION_AGE_MIN,
        "session_hours": SESSION_HOURS,
        "confidence_half_life_minutes": CONFIDENCE_HALF_LIFE_MIN,
        "email_domains": EMAIL_DOMAINS or ["any domain"],
    }


# ---------- availability ----------

class FacultyAvailSlotIn(BaseModel):
    weekday: int = Field(ge=0, le=6)  # 0=Monday
    start_min: int
    end_min: int
    room: str | None = Field(default=None, max_length=20)


@app.post("/api/me/faculty/availability")
def set_availability(slots: list[FacultyAvailSlotIn], user=Depends(require_faculty)):
    """Set this faculty's weekly consultation windows (times in campus local minutes)."""
    with conn() as c:
        # Remove existing
        c.execute("DELETE FROM availability WHERE faculty_id = ?", (user["faculty_id"],))
        for s in slots:
            c.execute(
                "INSERT INTO availability (faculty_id, weekday, start_min, end_min, room) VALUES (?,?,?,?,?)",
                (user["faculty_id"], s.weekday, s.start_min, s.end_min, (s.room or "").strip()),
            )
    return {"ok": True, "count": len(slots)}


@app.get("/api/me/faculty/availability")
def get_availability(user=Depends(require_faculty)):
    with conn() as c:
        return availability_for(c, user["faculty_id"])


@app.get("/api/me/faculty/availability/now")
def free_now_slot(user=Depends(require_faculty)):
    with conn() as c:
        slots = availability_for(c, user["faculty_id"])
    return free_now(slots)


# ---------- timetable / department network ----------

class TimetableSlotIn(BaseModel):
    department_id: int
    semester: int
    weekday: int = Field(ge=0, le=4)  # 0..Friday
    start_min: int
    end_min: int
    subject: str = Field(min_length=1, max_length=80)
    faculty_id: int | None = Field(default=None, ge=0)
    room: str | None = Field(default=None, max_length=20)


@app.post("/api/me/faculty/timetable")
def set_timetable(slots: list[TimetableSlotIn], user=Depends(require_faculty)):
    """Set a faculty's weekly teaching slots. Faculty are assigned by dept admin; students see this view."""
    with conn() as c:
        c.execute("DELETE FROM timetable WHERE department_id IN (SELECT department_id FROM faculty WHERE id = ?)", (user["faculty_id"],))
        for s in slots:
            c.execute(
                """INSERT INTO timetable
                   (department_id, semester, weekday, start_min, end_min, subject, faculty_id, room)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (s.department_id, s.semester, s.weekday, s.start_min, s.end_min, s.subject, s.faculty_id, (s.room or "").strip()),
            )
    return {"ok": True, "count": len(slots)}


@app.get("/api/me/faculty/timetable")
def get_timetable(department_id: int = Query(default=None), semester: int = Query(default=None), user=Depends(require_faculty)):
    with conn() as c:
        q = "SELECT t.*, f.name AS faculty_name FROM timetable t LEFT JOIN faculty f ON f.id = t.faculty_id WHERE 1=1"
        args = []
        if department_id:
            q += " AND t.department_id = ?"
            args.append(department_id)
        if semester is not None:
            q += " AND t.semester = ?"
            args.append(semester)
        if user["role"] != "super_admin":
            q += " AND (t.faculty_id IS NULL OR t.faculty_id = ?)"
            args.append(user["faculty_id"])
        rows = c.execute(q, args).fetchall()
        out = []
        for r in rows:
            out.append({
                "id": r["id"],
                "weekday": r["weekday"],
                "day": DAYS[r["weekday"]],
                "start_min": r["start_min"],
                "end_min": r["end_min"],
                "start": hhmm(r["start_min"]),
                "end": hhmm(r["end_min"]),
                "subject": r["subject"],
                "faculty": r["faculty_name"],
                "room": r["room"],
            })
        return out


@app.get("/api/admin/timetable")
def admin_timetable(department_id: int = Query(default=None), semester: int = Query(default=None), admin=Depends(require_admin)):
    with conn() as c:
        q = "SELECT t.*, f.name AS faculty_name FROM timetable t LEFT JOIN faculty f ON f.id = t.faculty_id WHERE 1=1"
        args = []
        if department_id:
            q += " AND t.department_id = ?"
            args.append(department_id)
        if semester is not None:
            q += " AND t.semester = ?"
            args.append(semester)
        rows = c.execute(q, args).fetchall()
        out = []
        for r in rows:
            out.append({
                "id": r["id"],
                "department_id": r["department_id"],
                "semester": r["semester"],
                "weekday": r["weekday"],
                "day": DAYS[r["weekday"]],
                "start_min": r["start_min"],
                "end_min": r["end_min"],
                "start": hhmm(r["start_min"]),
                "end": hhmm(r["end_min"]),
                "subject": r["subject"],
                "faculty": r["faculty_name"],
                "room": r["room"],
            })
        return out


# ---------- department links (network graph) ----------

class LinkIn(BaseModel):
    label: str = Field(min_length=2, max_length=80)
    weight: int = Field(default=1, ge=1)


@app.post("/api/admin/department-links")
def add_link(link: LinkIn, admin=Depends(require_admin)):
    with conn() as c:
        c.execute(
            "INSERT INTO department_links (a_id, b_id, label, weight) VALUES (?,?,?,?)",
            (link.a_id, link.b_id, link.label, link.weight),
        )
    return {"ok": True}


@app.get("/api/admin/department-links")
def list_links(admin=Depends(require_admin)):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM department_links").fetchall()]


# ---------- watchlist (follow faculty / department) ----------

class WatchAddIn(BaseModel):
    kind: str = Field(pattern="^(faculty|department)$")
    target_id: int


@app.post("/api/me/faculty/watch")
def add_watch(body: WatchAddIn, user=Depends(require_faculty)):
    with conn() as c:
        c.execute(
            "INSERT INTO watchlist (user_id, kind, target_id) VALUES (?,?,?) ON CONFLICT DO NOTHING",
            (user["id"], body.kind, body.target_id),
        )
    return {"ok": True}


@app.get("/api/me/faculty/watchlist")
def list_watchlist(user=Depends(require_faculty)):
    with conn() as c:
        rows = c.execute("SELECT kind, target_id FROM watchlist WHERE user_id = ?", (user["id"],)).fetchall()
    return [{"kind": r["kind"], "target_id": r["target_id"]} for r in rows]


# ---------- lost & found ----------

class LostFoundIn(BaseModel):
    kind: str = Field(pattern="^(lost|found)$")
    title: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=300)
    location_id: int | None = Field(default=None, ge=0)


@app.post("/api/me/lost-found")
def post_lost_found(body: LostFoundIn, user=Depends(require_ready)):
    with conn() as c:
        c.execute(
            """INSERT INTO lost_found (user_id, kind, title, description, location_id, status)
               VALUES (?,?,?,?,?,?)""",
            (user["id"], body.kind, body.title, (body.description or "").strip(), body.location_id, "open"),
        )
    return {"ok": True}


@app.get("/api/admin/lost-found")
def admin_lost_found(status: str = "open", admin=Depends(require_admin)):
    with conn() as c:
        rows = c.execute(
            """SELECT lf.id, lf.title, lf.kind, u.name AS reporter, l.name AS location,
                      lf.status, lf.created_at
               FROM lost_found lf JOIN users u ON u.id = lf.user_id
               LEFT JOIN locations l ON l.id = lf.location_id
               WHERE lf.status = ? ORDER BY lf.created_at DESC""",
            (status,),
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/admin/lost-found/{lf_id}/resolve")
def resolve_lost_found(lf_id: int, status: str = "resolved", admin=Depends(require_admin)):
    with conn() as c:
        c.execute("UPDATE lost_found SET status = ?, resolved_at = ? WHERE id = ?", (status, iso(utcnow()), lf_id))
        if status == "resolved":
            row = c.execute("SELECT user_id FROM lost_found WHERE id = ?", (lf_id,)).fetchone()
            if row:
                award_credit(c, row["user_id"], "LOST_FOUND_VERIFIED", None, lf_id, f"Verified lost & found #{lf_id}")
    return {"ok": True}


# ---------- connect requests (student -> faculty) ----------

class ConnectIn(BaseModel):
    faculty_id: int = Field(ge=0)
    topic: str = Field(min_length=2, max_length=80)
    message: str = Field(default=None, max_length=500)
    preferred_at: str | None = Field(default=None, max_length=80)


@app.post("/api/me/connect")
def submit_connect(body: ConnectIn, user=Depends(require_ready)):
    with conn() as c:
        c.execute(
            """INSERT INTO connect_requests (student_id, faculty_id, topic, message, preferred_at, status)
               VALUES (?,?,?,?,?,?)""",
            (user["id"], body.faculty_id, body.topic, (body.message or "").strip(), body.preferred_at, "pending"),
        )
    return {"ok": True}


@app.get("/api/admin/connect-requests")
def admin_connect_requests(status: str = "pending", admin=Depends(require_admin)):
    with conn() as c:
        rows = c.execute(
            """SELECT cr.id, cr.topic, cr.message, cr.preferred_at, cr.status, cr.reply,
                      s.name AS student, f.name AS faculty
               FROM connect_requests cr JOIN users s ON s.id = cr.student_id
               JOIN faculty f ON f.id = cr.faculty_id
               WHERE cr.status = ? ORDER BY cr.created_at DESC""",
            (status,),
        ).fetchall()
    return [dict(r) for r in rows]


class ReplyIn(BaseModel):
    reply: str = Field(min_length=1, max_length=500)


@app.post("/api/admin/connect-requests/{req_id}/reply")
def reply_connect(req_id: int, body: ReplyIn, admin=Depends(require_admin)):
    with conn() as c:
        c.execute("UPDATE connect_requests SET status = 'done', reply = ? WHERE id = ?", (body.reply, req_id))
    return {"ok": True}


# ---------- help tickets ----------

class HelpTicketIn(BaseModel):
    category: str = Field(min_length=2, max_length=50)
    subject: str = Field(min_length=2, max_length=100)
    body: str = Field(min_length=5, max_length=1000)


@app.post("/api/me/help-ticket")
def post_help_ticket(body: HelpTicketIn, user=Depends(require_ready)):
    with conn() as c:
        c.execute(
            """INSERT INTO help_tickets (user_id, category, subject, body, status)
               VALUES (?,?,?,?,?)""",
            (user["id"], body.category, body.subject, body.body, "open"),
        )
    return {"ok": True}


@app.get("/api/admin/help-tickets")
def admin_help_tickets(status: str = "open", admin=Depends(require_admin)):
    with conn() as c:
        rows = c.execute(
            """SELECT ht.id, ht.category, ht.subject, ht.body, ht.status, ht.reply,
                      u.name AS asker
               FROM help_tickets ht JOIN users u ON u.id = ht.user_id
               WHERE ht.status = ? ORDER BY ht.created_at DESC""",
            (status,),
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/admin/help-tickets/{ht_id}/reply")
def reply_help_ticket(ht_id: int, body: ReplyIn, admin=Depends(require_admin)):
    with conn() as c:
        c.execute("UPDATE help_tickets SET status = 'answered', reply = ? WHERE id = ?", (body.reply, ht_id))
    return {"ok": True}


# ---------- announcements (Spider Connect / campus notices) ----------

class BuildingIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    short: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=2000)
    floors: str | None = Field(default=None, max_length=2000)
    departments: str | None = Field(default=None, max_length=2000)
    labs: str | None = Field(default=None, max_length=2000)
    classrooms: str | None = Field(default=None, max_length=2000)
    facilities: str | None = Field(default=None, max_length=2000)
    image_url: str | None = Field(default=None, max_length=500)
    location_id: int | None = Field(default=None, ge=1)


class EventIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    department_id: int | None = Field(default=None, ge=1)
    location: str | None = Field(default=None, max_length=120)
    start_at: str | None = Field(default=None, max_length=40)
    end_at: str | None = Field(default=None, max_length=40)
    image_url: str | None = Field(default=None, max_length=500)
    results: str | None = Field(default=None, max_length=2000)


class ComplaintIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    category: str = Field(default="facility", max_length=40)
    location_id: int | None = Field(default=None, ge=1)


class CampusUpdateIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    body: str | None = Field(default=None, max_length=1000)
    entity: str = Field(default="campus", max_length=40)
    entity_id: int | None = Field(default=None, ge=1)


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    body: str | None = Field(default=None, max_length=1000)
    image_url: str | None = Field(default=None, max_length=500)
    pinned: bool = False
    department_id: int | None = Field(default=None, ge=0)


@app.get("/api/announcements")
def list_announcements(limit: int = Query(default=30, le=100), department_id: int | None = None, user=Depends(current_user)):
    with conn() as c:
        q = "SELECT a.id, a.title, a.body, a.image_url, a.pinned, a.department_id, a.created_at, d.name AS department, d.short AS department_short, u.name AS author FROM announcements a LEFT JOIN departments d ON d.id = a.department_id LEFT JOIN users u ON u.id = a.author_id WHERE 1=1"
        args = []
        if department_id is not None:
            q += " AND (a.department_id IS NULL OR a.department_id = ?)"
            args.append(department_id)
        q += " ORDER BY a.created_at DESC LIMIT ?"
        args.append(limit)
        rows = c.execute(q, args).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/admin/announcements")
def create_announcement(body: AnnouncementIn, user=Depends(require_admin)):
    with conn() as c:
        cur = c.execute(
            "INSERT INTO announcements (title, body, image_url, pinned, department_id, author_id) VALUES (?,?,?,?,?,?)",
            (body.title.strip(), (body.body or "").strip() or None, (body.image_url or "").strip() or None, 1 if body.pinned else 0, body.department_id, user["id"]),
        )
        row = c.execute("SELECT a.id, a.title, a.body, a.image_url, a.pinned, a.department_id, a.created_at, d.name AS department, d.short AS department_short FROM announcements a LEFT JOIN departments d ON d.id = a.department_id WHERE a.id = ?", (cur.lastrowid,)).fetchone()
        _audit(c, user, "create", "announcement", cur.lastrowid, body.title.strip())
    return dict(row)


@app.put("/api/admin/announcements/{aid}")
def update_announcement(aid: int, body: AnnouncementIn, user=Depends(require_admin)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM announcements WHERE id = ?", (aid,)).fetchone():
            raise HTTPException(404, "Announcement not found")
        c.execute(
            "UPDATE announcements SET title=?, body=?, image_url=?, pinned=?, department_id=? WHERE id=?",
            (body.title.strip(), (body.body or "").strip() or None, (body.image_url or "").strip() or None, 1 if body.pinned else 0, body.department_id, aid),
        )
        row = c.execute("SELECT a.id, a.title, a.body, a.image_url, a.pinned, a.department_id, a.created_at, d.name AS department, d.short AS department_short FROM announcements a LEFT JOIN departments d ON d.id = a.department_id WHERE a.id = ?", (aid,)).fetchone()
        _audit(c, user, "update", "announcement", aid, body.title.strip())
    return dict(row)


@app.delete("/api/admin/announcements/{aid}")
def delete_announcement(aid: int, user=Depends(require_admin)):
    with conn() as c:
        cur = c.execute("DELETE FROM announcements WHERE id = ?", (aid,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Announcement not found")
        _audit(c, user, "delete", "announcement", aid, None)
    return {"ok": True}


# ---------- buildings (Spider Campus) ----------

@app.get("/api/buildings")
def list_buildings():
    with conn() as c:
        rows = c.execute("SELECT * FROM buildings ORDER BY name").fetchall()
    return [dict(r) for r in rows]


@app.get("/api/buildings/{building_id}")
def get_building(building_id: int):
    with conn() as c:
        row = c.execute("SELECT * FROM buildings WHERE id = ?", (building_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Building not found")
        return dict(row)


@app.post("/api/admin/buildings")
def create_building(body: BuildingIn, user=Depends(require_admin)):
    with conn() as c:
        cur = c.execute(
            """INSERT INTO buildings (name, short, description, floors, departments, labs, classrooms, facilities, image_url, location_id)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (body.name.strip(), (body.short or "").strip() or None, (body.description or "").strip() or None,
             body.floors, body.departments, body.labs, body.classrooms, body.facilities,
             (body.image_url or "").strip() or None, body.location_id),
        )
        row = c.execute("SELECT * FROM buildings WHERE id = ?", (cur.lastrowid,)).fetchone()
        _audit(c, user, "create", "building", cur.lastrowid, body.name.strip())
    return dict(row)


@app.put("/api/admin/buildings/{building_id}")
def update_building(building_id: int, body: BuildingIn, user=Depends(require_admin)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM buildings WHERE id = ?", (building_id,)).fetchone():
            raise HTTPException(404, "Building not found")
        c.execute(
            """UPDATE buildings SET name=?, short=?, description=?, floors=?, departments=?, labs=?, classrooms=?, facilities=?, image_url=?, location_id=? WHERE id=?""",
            (body.name.strip(), (body.short or "").strip() or None, (body.description or "").strip() or None,
             body.floors, body.departments, body.labs, body.classrooms, body.facilities,
             (body.image_url or "").strip() or None, body.location_id, building_id),
        )
        row = c.execute("SELECT * FROM buildings WHERE id = ?", (building_id,)).fetchone()
        _audit(c, user, "update", "building", building_id, body.name.strip())
    return dict(row)


@app.delete("/api/admin/buildings/{building_id}")
def delete_building(building_id: int, user=Depends(require_admin)):
    with conn() as c:
        cur = c.execute("DELETE FROM buildings WHERE id = ?", (building_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Building not found")
        _audit(c, user, "delete", "building", building_id, None)
    return {"ok": True}


# ---------- campus search ----------

@app.get("/api/search")
def campus_search(q: str = Query(default="", max_length=80)):
    term = q.strip()
    if not term:
        return {"results": []}
    like = f"%{term}%"
    results = []
    with conn() as c:
        for r in c.execute("SELECT id, name, short, description FROM buildings WHERE name LIKE ? OR short LIKE ? OR description LIKE ? LIMIT 10", (like, like, like)):
            results.append({"type": "building", "id": r["id"], "title": r["name"], "subtitle": r["short"] or r["description"] or ""})
        for r in c.execute("SELECT id, name, kind, building FROM locations WHERE name LIKE ? OR building LIKE ? LIMIT 10", (like, like)):
            results.append({"type": "location", "id": r["id"], "title": r["name"], "subtitle": r["building"] or r["kind"] or ""})
        for r in c.execute("SELECT id, name, designation, specialization FROM faculty WHERE name LIKE ? OR designation LIKE ? OR specialization LIKE ? LIMIT 10", (like, like, like)):
            results.append({"type": "faculty", "id": r["id"], "title": r["name"], "subtitle": r["designation"] or r["specialization"] or ""})
        for r in c.execute("SELECT id, name, short FROM departments WHERE name LIKE ? OR short LIKE ? LIMIT 10", (like, like)):
            results.append({"type": "department", "id": r["id"], "title": r["name"], "subtitle": r["short"] or ""})
        for r in c.execute("SELECT id, title, body FROM announcements WHERE title LIKE ? OR body LIKE ? LIMIT 10", (like, like)):
            results.append({"type": "announcement", "id": r["id"], "title": r["title"], "subtitle": (r["body"] or "")[:80]})
    return {"results": results}


# ---------- account management ----------

@app.post("/api/forgot-password")
def forgot_password(email: str = Query(...)):
    import secrets as _s
    from datetime import timedelta
    em = email.strip().lower()
    with conn() as c:
        u = c.execute("SELECT id FROM users WHERE email = ?", (em,)).fetchone()
        if not u:
            return {"ok": True}  # don't leak existence
        token = _s.token_urlsafe(32)
        c.execute(
            "INSERT INTO password_resets (token, user_id, expires_at) VALUES (?,?,?)",
            (token, u["id"], iso(utcnow() + timedelta(minutes=30))),
        )
    return {"ok": True, "reset_token": token}  # in production, email this instead


@app.post("/api/reset-password")
def reset_password(token: str = Query(...), new_password: str = Query(...)):
    from datetime import datetime, timezone
    if len(new_password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    with conn() as c:
        row = c.execute("SELECT user_id, expires_at, used FROM password_resets WHERE token = ?", (token,)).fetchone()
        if not row or row["used"]:
            raise HTTPException(400, "Invalid or used reset token")
        if datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00")) < datetime.now(timezone.utc):
            raise HTTPException(400, "Reset token expired")
        h, s = hash_password(new_password)
        c.execute("UPDATE users SET password_hash = ?, salt = ?, must_change_password = 0 WHERE id = ?", (h, s, row["user_id"]))
        c.execute("UPDATE password_resets SET used = 1 WHERE token = ?", (token,))
        c.execute("DELETE FROM sessions WHERE user_id = ?", (row["user_id"],))
    return {"ok": True}


@app.post("/api/me/logout-all")
def logout_all(user=Depends(require_ready)):
    with conn() as c:
        c.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
    return {"ok": True}


@app.put("/api/admin/users/{user_id}/status")
def set_user_status(user_id: int, status: str = Query(...), admin=Depends(require_admin)):
    if status not in ("active", "suspended"):
        raise HTTPException(400, "Invalid status")
    with conn() as c:
        if not c.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            raise HTTPException(404, "User not found")
        c.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
        _audit(c, admin, "set_status", "user", user_id, status)
    return {"ok": True}


# ---------- rewards admin ----------

@app.get("/api/admin/reward-rules")
def admin_reward_rules(admin=Depends(require_admin)):
    with conn() as c:
        rows = c.execute("SELECT * FROM reward_rules ORDER BY activity_code").fetchall()
    return [dict(r) for r in rows]


class RewardRuleIn(BaseModel):
    credits: int | None = None
    tokens: int | None = None
    enabled: bool | None = None
    daily_limit: int | None = None
    cooldown_minutes: int | None = None
    description: str | None = None


@app.put("/api/admin/reward-rules/{activity_code}")
def update_reward_rule(activity_code: str, body: RewardRuleIn, admin=Depends(require_admin)):
    with conn() as c:
        rule = c.execute("SELECT * FROM reward_rules WHERE activity_code = ?", (activity_code,)).fetchone()
        if not rule:
            raise HTTPException(404, "Rule not found")
        fields = {}
        if body.credits is not None: fields["credits"] = body.credits
        if body.tokens is not None: fields["tokens"] = body.tokens
        if body.enabled is not None: fields["enabled"] = 1 if body.enabled else 0
        if body.daily_limit is not None: fields["daily_limit"] = body.daily_limit
        if body.cooldown_minutes is not None: fields["cooldown_minutes"] = body.cooldown_minutes
        if body.description is not None: fields["description"] = body.description
        if not fields:
            return {"ok": True}
        sets = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [activity_code]
        c.execute(f"UPDATE reward_rules SET {sets}, updated_at = ? WHERE activity_code = ?", (*vals[:-1], iso(utcnow()), activity_code))
        _audit(c, admin, "update_reward_rule", "reward_rule", None, f"{activity_code}: {fields}")
    return {"ok": True}


class ManualAwardIn(BaseModel):
    user_id: int
    amount: int
    activity: str = "MANUAL_ADJUSTMENT"
    description: str = "Manual admin adjustment"


@app.post("/api/admin/credits/award")
def admin_award_credits(body: ManualAwardIn, admin=Depends(require_admin)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM users WHERE id = ?", (body.user_id,)).fetchone():
            raise HTTPException(404, "User not found")
        ensure_wallet(c, body.user_id)
        c.execute(
            """INSERT INTO credit_transactions (user_id, transaction_type, activity, amount, status, description, admin_id)
               VALUES (?,?,?,?,?,?,?)""",
            (body.user_id, "CREDIT", body.activity, body.amount, "APPROVED", body.description, admin["id"]),
        )
        c.execute("UPDATE student_wallets SET credits_balance = credits_balance + ?, updated_at = ? WHERE user_id = ?",
                  (body.amount, iso(utcnow()), body.user_id))
        _audit(c, admin, "manual_credit", "user", body.user_id, f"{body.amount} SP: {body.description}")
    return {"ok": True}


@app.post("/api/admin/credits/reverse/{transaction_id}")
def admin_reverse_credit(transaction_id: int, reason: str = Query(...), admin=Depends(require_admin)):
    with conn() as c:
        ok = reverse_credit(c, transaction_id, reason, admin["id"])
        if not ok:
            raise HTTPException(400, "Cannot reverse")
        _audit(c, admin, "reverse_credit", "credit_transaction", transaction_id, reason)
    return {"ok": True}


@app.get("/api/admin/credit-transactions")
def admin_credit_transactions(user_id: int | None = None, limit: int = Query(default=100, le=500), admin=Depends(require_admin)):
    with conn() as c:
        if user_id:
            rows = c.execute("SELECT * FROM credit_transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?", (user_id, limit)).fetchall()
        else:
            rows = c.execute("SELECT * FROM credit_transactions ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/admin/analytics")
def admin_analytics(admin=Depends(require_admin)):
    with conn() as c:
        total_credits = c.execute("SELECT COALESCE(SUM(amount),0) FROM credit_transactions WHERE status='APPROVED'").fetchone()[0]
        total_tokens = c.execute("SELECT COALESCE(SUM(amount),0) FROM token_transactions WHERE status='APPROVED'").fetchone()[0]
        users = c.execute("SELECT COUNT(*) FROM users WHERE role != 'super_admin'").fetchone()[0]
        reports = c.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
        accepted = c.execute("SELECT COUNT(*) FROM reports WHERE status='Accepted'").fetchone()[0]
        confirmations = c.execute("SELECT COUNT(*) FROM report_verifications").fetchone()[0]
        suspicious = c.execute("SELECT COUNT(*) FROM suspicious_activities WHERE reviewed=0").fetchone()[0]
        top = c.execute(
            """SELECT u.id, u.name, COALESCE(SUM(ct.amount),0) AS pts
               FROM users u LEFT JOIN credit_transactions ct ON ct.user_id=u.id AND ct.status='APPROVED'
               GROUP BY u.id ORDER BY pts DESC LIMIT 5"""
        ).fetchall()
    return {
        "total_credits": int(total_credits or 0),
        "total_tokens": int(total_tokens or 0),
        "users": int(users or 0),
        "reports": int(reports or 0),
        "accepted_reports": int(accepted or 0),
        "confirmations": int(confirmations or 0),
        "open_suspicious": int(suspicious or 0),
        "top_users": [{"id": r["id"], "name": r["name"], "credits": int(r["pts"] or 0)} for r in top],
    }


@app.get("/api/admin/suspicious")
def admin_suspicious(admin=Depends(require_admin)):
    with conn() as c:
        rows = c.execute("SELECT * FROM suspicious_activities ORDER BY created_at DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


@app.put("/api/admin/suspicious/{sid}/review")
def review_suspicious(sid: int, reviewed: bool = True, admin=Depends(require_admin)):
    with conn() as c:
        c.execute("UPDATE suspicious_activities SET reviewed = ?, reviewer_id = ? WHERE id = ?",
                  (1 if reviewed else 0, admin["id"], sid))
    return {"ok": True}


@app.get("/api/leaderboard/v2")
def leaderboard_v2_endpoint(period: str = Query(default="all"), department_id: int | None = None, limit: int = Query(default=20, le=100)):
    with conn() as c:
        return leaderboard_v2(c, period, limit, department_id)


# ---------- events (Spider Connect) ----------

@app.get("/api/events")
def list_events():
    with conn() as c:
        rows = c.execute("SELECT e.*, d.name AS department, d.short AS department_short, u.name AS author FROM events e LEFT JOIN departments d ON d.id=e.department_id LEFT JOIN users u ON u.id=e.created_by ORDER BY e.start_at, e.id DESC").fetchall()
    return [dict(r) for r in rows]


@app.get("/api/events/{event_id}")
def get_event(event_id: int):
    with conn() as c:
        row = c.execute("SELECT e.*, d.name AS department FROM events e LEFT JOIN departments d ON d.id=e.department_id WHERE e.id = ?", (event_id,)).fetchone()
        if not row: raise HTTPException(404, "Event not found")
        reg_count = c.execute("SELECT COUNT(*) FROM event_registrations WHERE event_id = ?", (event_id,)).fetchone()[0]
        d = dict(row); d["registrations"] = reg_count
    return d


@app.post("/api/admin/events")
def create_event(body: EventIn, user=Depends(require_admin)):
    with conn() as c:
        cur = c.execute(
            "INSERT INTO events (title, description, department_id, location, start_at, end_at, image_url, results, created_by) VALUES (?,?,?,?,?,?,?,?,?)",
            (body.title.strip(), (body.description or "").strip() or None, body.department_id, (body.location or "").strip() or None,
             body.start_at, body.end_at, (body.image_url or "").strip() or None, (body.results or "").strip() or None, user["id"]),
        )
        row = c.execute("SELECT * FROM events WHERE id = ?", (cur.lastrowid,)).fetchone()
        _audit(c, user, "create", "event", cur.lastrowid, body.title.strip())
    return dict(row)


@app.put("/api/admin/events/{event_id}")
def update_event(event_id: int, body: EventIn, user=Depends(require_admin)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM events WHERE id = ?", (event_id,)).fetchone():
            raise HTTPException(404, "Event not found")
        c.execute(
            "UPDATE events SET title=?, description=?, department_id=?, location=?, start_at=?, end_at=?, image_url=?, results=? WHERE id=?",
            (body.title.strip(), (body.description or "").strip() or None, body.department_id, (body.location or "").strip() or None,
             body.start_at, body.end_at, (body.image_url or "").strip() or None, (body.results or "").strip() or None, event_id),
        )
        row = c.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        _audit(c, user, "update", "event", event_id, body.title.strip())
    return dict(row)


@app.delete("/api/admin/events/{event_id}")
def delete_event(event_id: int, user=Depends(require_admin)):
    with conn() as c:
        cur = c.execute("DELETE FROM events WHERE id = ?", (event_id,))
        if cur.rowcount == 0: raise HTTPException(404, "Event not found")
        _audit(c, user, "delete", "event", event_id, None)
    return {"ok": True}


@app.post("/api/events/{event_id}/register")
def register_event(event_id: int, user=Depends(require_ready)):
    with conn() as c:
        if not c.execute("SELECT 1 FROM events WHERE id = ?", (event_id,)).fetchone():
            raise HTTPException(404, "Event not found")
        try:
            c.execute("INSERT INTO event_registrations (event_id, user_id) VALUES (?,?)", (event_id, user["id"]))
        except Exception:
            raise HTTPException(409, "Already registered")
        award_credit(c, user["id"], "EVENT_PARTICIPATION", None, event_id, f"Registered for event #{event_id}")
    return {"ok": True}


@app.delete("/api/events/{event_id}/register")
def unregister_event(event_id: int, user=Depends(require_ready)):
    with conn() as c:
        c.execute("DELETE FROM event_registrations WHERE event_id = ? AND user_id = ?", (event_id, user["id"]))
    return {"ok": True}


@app.get("/api/events/{event_id}/registrations")
def event_registrations(event_id: int, user=Depends(require_admin)):
    with conn() as c:
        rows = c.execute("SELECT er.*, u.name, u.email FROM event_registrations er JOIN users u ON u.id=er.user_id WHERE er.event_id = ? ORDER BY er.registered_at", (event_id,)).fetchall()
    return [dict(r) for r in rows]


# ---------- emergency contacts ----------

@app.get("/api/emergency")
def emergency_info():
    with conn() as c:
        rows = c.execute("SELECT * FROM emergency_contacts ORDER BY sort_order").fetchall()
    return [dict(r) for r in rows]


@app.get("/api/me/badges")
def my_badges(user=Depends(current_user)):
    with conn() as c:
        rows = c.execute("SELECT b.code, b.name, b.description, b.icon, ub.awarded_at FROM user_badges ub JOIN badges b ON b.id=ub.badge_id WHERE ub.user_id = ? ORDER BY ub.awarded_at DESC", (user["id"],)).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/badges")
def list_badges():
    with conn() as c:
        rows = c.execute("SELECT * FROM badges ORDER BY id").fetchall()
    return [dict(r) for r in rows]


# ---------- complaints / maintenance ----------

@app.post("/api/complaints")
def submit_complaint(body: ComplaintIn, user=Depends(require_ready)):
    with conn() as c:
        cur = c.execute(
            "INSERT INTO complaints (user_id, title, description, category, location_id) VALUES (?,?,?,?,?)",
            (user["id"], body.title.strip(), (body.description or "").strip() or None, body.category, body.location_id),
        )
        row = c.execute("SELECT * FROM complaints WHERE id = ?", (cur.lastrowid,)).fetchone()
        _audit(c, user, "submit", "complaint", cur.lastrowid, body.title.strip())
    return dict(row)


@app.get("/api/complaints")
def list_complaints(user=Depends(require_ready)):
    is_admin = user["role"] in ("dept_admin", "super_admin", "campus_editor")
    with conn() as c:
        if is_admin:
            rows = c.execute("SELECT c.*, u.name AS author, l.name AS location_name FROM complaints c JOIN users u ON u.id=c.user_id LEFT JOIN locations l ON l.id=c.location_id ORDER BY c.id DESC").fetchall()
        else:
            rows = c.execute("SELECT c.*, u.name AS author, l.name AS location_name FROM complaints c JOIN users u ON u.id=c.user_id LEFT JOIN locations l ON l.id=c.location_id WHERE c.user_id = ? ORDER BY c.id DESC", (user["id"],)).fetchall()
    return [dict(r) for r in rows]


@app.put("/api/admin/complaints/{complaint_id}/status")
def update_complaint_status(complaint_id: int, status: str = Query(...), note: str | None = Query(default=None), admin=Depends(require_admin)):
    allowed = ("Submitted", "Under Review", "Assigned", "In Progress", "Resolved")
    if status not in allowed:
        raise HTTPException(400, "Invalid status")
    with conn() as c:
        if not c.execute("SELECT 1 FROM complaints WHERE id = ?", (complaint_id,)).fetchone():
            raise HTTPException(404, "Complaint not found")
        c.execute("UPDATE complaints SET status = ?, updated_at = datetime('now') WHERE id = ?", (status, complaint_id))
        _audit(c, admin, "status", "complaint", complaint_id, status)
        if status == "Resolved":
            row = c.execute("SELECT user_id FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
            if row:
                award_credit(c, row["user_id"], "FACILITY_ISSUE_ACCEPTED", None, complaint_id, f"Resolved complaint #{complaint_id}")
    return {"ok": True, "status": status}


# ---------- campus updates (approval workflow) ----------

@app.post("/api/campus-updates")
def submit_campus_update(body: CampusUpdateIn, user=Depends(require_ready)):
    with conn() as c:
        cur = c.execute(
            "INSERT INTO campus_updates (user_id, title, body, entity, entity_id, status) VALUES (?,?,?,?,?, 'pending')",
            (user["id"], body.title.strip(), (body.body or "").strip() or None, body.entity, body.entity_id),
        )
        row = c.execute("SELECT * FROM campus_updates WHERE id = ?", (cur.lastrowid,)).fetchone()
        _audit(c, user, "submit", "campus_update", cur.lastrowid, body.title.strip())
    return dict(row)


@app.get("/api/campus-updates")
def list_campus_updates(status: str | None = Query(default=None), user=Depends(require_ready)):
    # Students see only their own; editors/admins see all (optionally filtered)
    is_editor = user["role"] in ("campus_editor", "dept_admin", "super_admin")
    with conn() as c:
        if is_editor:
            if status:
                rows = c.execute("SELECT cu.*, u.name AS author FROM campus_updates cu JOIN users u ON u.id=cu.user_id WHERE cu.status = ? ORDER BY cu.id DESC", (status,)).fetchall()
            else:
                rows = c.execute("SELECT cu.*, u.name AS author FROM campus_updates cu JOIN users u ON u.id=cu.user_id ORDER BY cu.id DESC").fetchall()
        else:
            rows = c.execute("SELECT cu.*, u.name AS author FROM campus_updates cu JOIN users u ON u.id=cu.user_id WHERE cu.user_id = ? ORDER BY cu.id DESC", (user["id"],)).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/campus-updates/{update_id}/review")
def review_campus_update(update_id: int, status: str = Query(...), note: str | None = Query(default=None), user=Depends(require_ready)):
    if user["role"] not in ("campus_editor", "dept_admin", "super_admin"):
        raise HTTPException(403, "Editor access required")
    if status not in ("approved", "rejected"):
        raise HTTPException(400, "status must be approved or rejected")
    with conn() as c:
        if not c.execute("SELECT 1 FROM campus_updates WHERE id = ?", (update_id,)).fetchone():
            raise HTTPException(404, "Update not found")
        c.execute(
            "UPDATE campus_updates SET status = ?, reviewer_id = ?, review_note = ?, reviewed_at = datetime('now') WHERE id = ?",
            (status, user["id"], (note or "").strip() or None, update_id),
        )
        _audit(c, user, status, "campus_update", update_id, note)
        if status == "approved":
            row = c.execute("SELECT user_id FROM campus_updates WHERE id = ?", (update_id,)).fetchone()
            if row:
                award_credit(c, row["user_id"], "CAMPUS_SUGGESTION", None, update_id, f"Approved campus update #{update_id}")
    return {"ok": True, "status": status}


# ---------- leaderboard ----------

@app.get("/api/leaderboard")
def leaderboard_api(since: str | None = Query(default=None), limit: int = Query(default=20)):
    since_dt = None
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
        except ValueError:
            pass
    with conn() as c:
        return leaderboard(c, since_dt, limit)


@app.get("/api/faculty/{faculty_id}/availability")
def faculty_availability(faculty_id: int):
    with conn() as c:
        return availability_for(c, faculty_id)


@app.get("/api/me/points")
def my_points(user=Depends(current_user)):
    with conn() as c:
        bal = wallet_balances(c, user["id"])
        pts = bal["credits"]
        # rank by credits
        better = c.execute(
            """SELECT COUNT(*) FROM student_wallets WHERE credits_balance > ?""", (pts,)
        ).fetchone()[0]
        rank = better + 1 if pts > 0 else None
        since = utcnow() - timedelta(days=30)
        recent = c.execute(
            "SELECT COALESCE(SUM(amount),0) FROM credit_transactions WHERE user_id = ? AND status='APPROVED' AND created_at >= ?",
            (user["id"], iso(since)),
        ).fetchone()[0]
        us = user_stats(c, user["id"], _confidence)
        ubs = badges_for(c, user["id"], _confidence)
        lvl = level_for_credits(pts)
    return {
        "points": pts,
        "credits": pts,
        "tokens": bal["tokens"],
        "reputation": bal["reputation"],
        "level": lvl,
        "rank": rank,
        "recent_30d": int(recent or 0),
        "badges": ubs,
        "stats": us,
    }


@app.get("/api/me/wallet")
def my_wallet(user=Depends(current_user)):
    with conn() as c:
        ensure_wallet(c, user["id"])
        bal = wallet_balances(c, user["id"])
        lvl = level_for_credits(bal["credits"])
    return {"credits": bal["credits"], "tokens": bal["tokens"], "reputation": bal["reputation"], "level": lvl}


@app.get("/api/me/credit-history")
def my_credit_history(limit: int = Query(default=50, le=200), user=Depends(current_user)):
    with conn() as c:
        return credit_history(c, user["id"], limit)


@app.get("/api/me/token-history")
def my_token_history(limit: int = Query(default=50, le=200), user=Depends(current_user)):
    with conn() as c:
        return token_history(c, user["id"], limit)


def _period_key(ch_type: str) -> str:
    now = utcnow()
    if ch_type == "daily":
        return now.date().isoformat()
    iso = now.isocalendar()
    return f"{iso.year}-W{iso.week}"


def _challenge_progress(c, user_id: int, code: str, ch_type: str) -> int:
    now = utcnow()
    if ch_type == "daily":
        since = now.replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        since = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    if code == "DAILY_REPORTER" or code == "WEEKLY_CONTRIBUTOR":
        return c.execute(
            "SELECT COUNT(*) FROM reports WHERE user_id = ? AND submitted_at >= ?",
            (user_id, iso(since)),
        ).fetchone()[0]
    if code == "WEEKLY_VERIFIER":
        return c.execute(
            "SELECT COUNT(*) FROM report_verifications WHERE verifier_user_id = ? AND created_at >= ?",
            (user_id, iso(since)),
        ).fetchone()[0]
    return 0


@app.get("/api/me/challenges")
def my_challenges(user=Depends(current_user)):
    with conn() as c:
        challenges = c.execute("SELECT * FROM reward_challenges WHERE active = 1").fetchall()
        out = []
        for ch in challenges:
            pk = _period_key(ch["challenge_type"])
            claimed = c.execute(
                "SELECT 1 FROM reward_challenge_claims WHERE challenge_id = ? AND user_id = ? AND period_key = ?",
                (ch["id"], user["id"], pk),
            ).fetchone()
            progress = _challenge_progress(c, user["id"], ch["code"], ch["challenge_type"])
            target = 5 if ch["code"] == "WEEKLY_CONTRIBUTOR" else (3 if ch["code"] == "WEEKLY_VERIFIER" else 1)
            out.append({
                "code": ch["code"],
                "title": ch["title"],
                "type": ch["challenge_type"],
                "requirement": ch["requirement"],
                "reward_credits": ch["reward_credits"],
                "progress": int(progress),
                "target": target,
                "claimed": bool(claimed),
                "period_key": pk,
            })
    return out


@app.post("/api/me/challenges/{code}/claim")
def claim_challenge(code: str, user=Depends(current_user)):
    with conn() as c:
        ch = c.execute("SELECT * FROM reward_challenges WHERE code = ? AND active = 1", (code,)).fetchone()
        if not ch:
            raise HTTPException(404, "Challenge not found")
        pk = _period_key(ch["challenge_type"])
        if c.execute(
            "SELECT 1 FROM reward_challenge_claims WHERE challenge_id = ? AND user_id = ? AND period_key = ?",
            (ch["id"], user["id"], pk),
        ).fetchone():
            raise HTTPException(409, "Already claimed this period")
        progress = _challenge_progress(c, user["id"], ch["code"], ch["challenge_type"])
        target = 5 if ch["code"] == "WEEKLY_CONTRIBUTOR" else (3 if ch["code"] == "WEEKLY_VERIFIER" else 1)
        if progress < target:
            raise HTTPException(400, "Challenge not completed yet")
        try:
            c.execute(
                "INSERT INTO reward_challenge_claims (challenge_id, user_id, period_key) VALUES (?,?,?)",
                (ch["id"], user["id"], pk),
            )
        except Exception:
            raise HTTPException(409, "Already claimed this period")
        amt, reason = award_credit(c, user["id"], "WEEKLY_CHALLENGE", ch["reward_credits"], None,
                                   f"Challenge {code} ({pk})")
    return {"ok": True, "credits_awarded": amt, "reason": reason}


# ---------- notifications (student-facing) ----------

@app.get("/api/me/notifications")
def list_notifications(user=Depends(current_user)):
    with conn() as c:
        rows = c.execute(
            "SELECT id, kind, title, body, link, read, created_at FROM notifications WHERE user_id = ? ORDER BY created_at DESC",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/me/notifications/{nid}/read")
def mark_notification_read(nid: int, user=Depends(current_user)):
    with conn() as c:
        c.execute("UPDATE notifications SET read = 1 WHERE id = ? AND user_id = ?", (nid, user["id"]))
    return {"ok": True}


@app.post("/api/me/notifications/read-all")
def mark_all_notifications_read(user=Depends(current_user)):
    with conn() as c:
        c.execute("UPDATE notifications SET read = 1 WHERE user_id = ?", (user["id"],))
    return {"ok": True}


@app.post("/api/admin/notifications/broadcast")
def broadcast_notification(title: str = Query(...), body: str | None = Query(default=None), kind: str = Query(default="info"), link: str | None = Query(default=None), admin=Depends(require_admin)):
    with conn() as c:
        users = c.execute("SELECT id FROM users").fetchall()
        for u in users:
            c.execute(
                "INSERT INTO notifications (user_id, kind, title, body, link) VALUES (?,?,?,?,?)",
                (u["id"], kind, title.strip(), (body or "").strip() or None, link),
            )
        _audit(c, admin, "broadcast", "notification", None, title.strip())
    return {"ok": True, "recipients": len(users)}


# ---------- assistant / eye-contact / last-sighting per building ----------

class AssistantQ(BaseModel):
    kind: str = Field(default="last", pattern="^(last|by_day)$")


class AssistantAskIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@app.post("/api/assistant/ask")
def assistant_ask(body: AssistantAskIn, user=Depends(current_user)):
    q = body.question.strip().lower()
    answer_parts = []
    links = []
    with conn() as c:
        # buildings / locations
        if any(w in q for w in ("where", "find", "locate", "location")):
            for r in c.execute("SELECT id, name, building FROM locations WHERE name LIKE ? OR building LIKE ? LIMIT 5", (f"%{q.split()[-1]}%", f"%{q.split()[-1]}%")):
                pass
        # keyword search across entities
        tokens = [t for t in q.replace("?", "").split() if len(t) > 2]
        # locations
        locs = []
        for t in tokens:
            for r in c.execute("SELECT id, name, kind, building FROM locations WHERE name LIKE ? OR building LIKE ? LIMIT 5", (f"%{t}%", f"%{t}%")):
                locs.append(r)
        if locs:
            seen = set()
            for r in locs:
                if r["id"] in seen: continue
                seen.add(r["id"])
                answer_parts.append(f"Location: {r['name']} ({r['kind']})" + (f" in {r['building']}" if r['building'] else ""))
                links.append({"type": "location", "id": r["id"], "title": r["name"]})
        # buildings
        blds = []
        for t in tokens:
            for r in c.execute("SELECT id, name, short, description, labs, classrooms, facilities FROM buildings WHERE name LIKE ? OR short LIKE ? OR description LIKE ? OR labs LIKE ? OR classrooms LIKE ? LIMIT 5", (f"%{t}%",)*5):
                blds.append(r)
        if blds:
            seen = set()
            for r in blds:
                if r["id"] in seen: continue
                seen.add(r["id"])
                info = r["name"]
                if r["labs"]: info += f" | Labs: {r['labs']}"
                if r["classrooms"]: info += f" | Rooms: {r['classrooms']}"
                if r["facilities"]: info += f" | Facilities: {r['facilities']}"
                answer_parts.append("Building: " + info)
                links.append({"type": "building", "id": r["id"], "title": r["name"]})
        # faculty
        facs = []
        for t in tokens:
            for r in c.execute("SELECT id, name, designation, specialization FROM faculty WHERE name LIKE ? OR designation LIKE ? OR specialization LIKE ? LIMIT 5", (f"%{t}%",)*3):
                facs.append(r)
        if facs:
            seen = set()
            for r in facs:
                if r["id"] in seen: continue
                seen.add(r["id"])
                answer_parts.append(f"Faculty: {r['name']} — {r['designation']}" + (f" ({r['specialization']})" if r['specialization'] else ""))
                links.append({"type": "faculty", "id": r["id"], "title": r["name"]})
        # departments
        depts = []
        for t in tokens:
            for r in c.execute("SELECT id, name, short FROM departments WHERE name LIKE ? OR short LIKE ? LIMIT 5", (f"%{t}%",)*2):
                depts.append(r)
        if depts:
            seen = set()
            for r in depts:
                if r["id"] in seen: continue
                seen.add(r["id"])
                answer_parts.append(f"Department: {r['name']} ({r['short']})")
        # announcements
        anns = []
        for t in tokens:
            for r in c.execute("SELECT id, title, body FROM announcements WHERE title LIKE ? OR body LIKE ? LIMIT 5", (f"%{t}%",)*2):
                anns.append(r)
        if anns:
            seen = set()
            for r in anns:
                if r["id"] in seen: continue
                seen.add(r["id"])
                answer_parts.append(f"Announcement: {r['title']} — {(r['body'] or '')[:120]}")
    if not answer_parts:
        answer = "I couldn't find matching campus information. Try searching for a building, room, faculty, department, or announcement keyword."
    else:
        answer = "\n".join(answer_parts)
    return {"answer": answer, "links": links}


@app.get("/api/me/assistant")
def assistant_view(user=Depends(current_user), kind: str = Query(default="last", pattern="^(last|by_day)$")):
    """Small helper the assistant panel shows: who's around, when last seen, campus help queue."""
    with conn() as c:
        # Get last confidence status per faculty this user has reported
        q = """SELECT r.faculty_id, r.location_id, r.submitted_at
               FROM reports r WHERE r.user_id = ? AND r.flagged = 0"""
        total_pts = points_total(c, user["id"])
        my_watches = c.execute("SELECT kind, target_id FROM watchlist WHERE user_id = ?", (user["id"],)).fetchall()
        watches = [{"kind": r["kind"], "target_id": r["target_id"]} for r in my_watches]
    return {
        "points": total_pts,
        "watches": watches,
        "kind": kind,
        "notes": [
            f"You have {total_pts} points across reports, badges, help & connect requests.",
            "Use the side panels for Lost & Found, Connect, and Help tickets.",
        ],
    }


# ---------- frontend ----------

class UploadIn(BaseModel):
    filename: str = Field(min_length=1, max_length=120)
    data: str = Field(min_length=1)  # base64-encoded file contents


@app.post("/api/admin/upload")
def upload_image(body: UploadIn, user=Depends(require_admin)):
    import base64
    ext = os.path.splitext(body.filename)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
        raise HTTPException(400, "Unsupported image type")
    os.makedirs(os.path.join(STATIC_DIR, "uploads"), exist_ok=True)
    name = f"{secrets.token_hex(8)}{ext}"
    path = os.path.join(STATIC_DIR, "uploads", name)
    try:
        raw = base64.b64decode(body.data, validate=True)
    except Exception:
        raise HTTPException(400, "Invalid base64 data")
    with open(path, "wb") as f:
        f.write(raw)
    return {"url": f"/static/uploads/{name}"}


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")