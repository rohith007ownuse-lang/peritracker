"""Spider Points, badges and watcher alerts.

Reports earn points; corroborated sightings earn a bonus; lost & found and
campus help postings earn a little too. Points are a ledger (never mutated) so
a user's rank and history stay honest.
"""
from datetime import datetime, timedelta, timezone

REPORT_FIRST_POINTS = 10   # first reporter of a faculty sighting
REPORT_CONFIRM_POINTS = 5  # subsequent corroborating reporters
REPORT_POINTS = REPORT_FIRST_POINTS
VERIFY_BONUS = 20
LOST_POINTS = 3
HELP_POINTS = 2
CONNECT_POINTS = 2

# Student levels based on lifetime net earned credits (Spider Credits)
LEVELS = [
    (1, "New Spider", 0, 49),
    (2, "Junior Spider", 50, 149),
    (3, "Campus Explorer", 150, 349),
    (4, "Spider Scout", 350, 699),
    (5, "Campus Guardian", 700, 1199),
    (6, "Master Spider", 1200, 1999),
    (7, "Elite Spider", 2000, None),
]


def level_for_credits(credits: int) -> dict:
    for level, name, lo, hi in LEVELS:
        if hi is None or credits <= hi:
            if credits >= lo:
                return {"level": level, "name": name, "min": lo, "max": hi}
    return {"level": 7, "name": "Elite Spider", "min": 2000, "max": None}

BADGES = [
    ("first-signal", "First Signal", "File your first sighting", 1, "reports"),
    ("scout", "Scout", "10 sightings filed", 10, "reports"),
    ("pathfinder", "Pathfinder", "30 sightings filed", 30, "reports"),
    ("oracle", "Oracle", "5 reports that reached HIGH confidence", 5, "high_reports"),
    ("neighbour", "Good Neighbour", "Post something to Lost & Found", 1, "lost_items"),
    ("helper", "Helper", "Ask Campus Help a question", 1, "help_tickets"),
    ("connector", "Connector", "Get a faculty meeting accepted", 1, "accepted_meets"),
    ("regular", "Regular", "Report on 3 different days", 3, "active_days"),
]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def award(c, user_id: int, kind: str, points: int, note: str | None = None) -> int:
    c.execute(
        "INSERT INTO points (user_id, kind, points, note) VALUES (?,?,?,?)",
        (user_id, kind, max(1, int(points)), note),
    )
    return points_total(c, user_id)


def points_total(c, user_id: int) -> int:
    row = c.execute("SELECT COALESCE(SUM(points), 0) FROM points WHERE user_id = ?", (user_id,)).fetchone()
    return int(row[0])


def points_since(c, user_id: int, since: datetime) -> int:
    row = c.execute(
        "SELECT COALESCE(SUM(points), 0) FROM points WHERE user_id = ? AND created_at >= ?",
        (user_id, _iso(since)),
    ).fetchone()
    return int(row[0])


def leaderboard(c, since: datetime | None = None, limit: int = 20) -> list[dict]:
    where = "WHERE u.role != 'super_admin'"
    args: list = []
    if since is not None:
        where += " AND p.created_at >= ?"
        args.append(_iso(since))
    rows = c.execute(
        f"""SELECT u.id, u.name, u.role, SUM(p.points) AS pts,
                   COUNT(DISTINCT date(p.created_at)) AS active_days,
                   (SELECT COUNT(*) FROM reports r WHERE r.user_id = u.id) AS reports
            FROM points p JOIN users u ON u.id = p.user_id
            {where}
            GROUP BY u.id ORDER BY pts DESC, reports DESC LIMIT ?""",
        (*args, limit),
    ).fetchall()
    out = []
    for i, r in enumerate(rows, start=1):
        out.append({
            "rank": i,
            "user_id": r["id"],
            "name": r["name"],
            "role": r["role"],
            "points": int(r["pts"] or 0),
            "active_days": int(r["active_days"] or 0),
            "reports": int(r["reports"] or 0),
        })
    return out


def rank_of(c, user_id: int) -> int | None:
    total = points_total(c, user_id)
    if total <= 0:
        return None
    better = c.execute(
        """SELECT COUNT(*) FROM (
               SELECT user_id, SUM(points) AS pts FROM points GROUP BY user_id HAVING pts > ?
           )""",
        (total,),
    ).fetchone()[0]
    return int(better) + 1


def user_stats(c, user_id: int, confidence_fn) -> dict:
    reports = c.execute("SELECT COUNT(*) FROM reports WHERE user_id = ?", (user_id,)).fetchone()[0]
    active_days = c.execute(
        "SELECT COUNT(DISTINCT date(submitted_at)) FROM reports WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    lost_items = c.execute("SELECT COUNT(*) FROM lost_found WHERE user_id = ?", (user_id,)).fetchone()[0]
    help_tickets = c.execute("SELECT COUNT(*) FROM help_tickets WHERE user_id = ?", (user_id,)).fetchone()[0]
    accepted_meets = c.execute(
        "SELECT COUNT(*) FROM connect_requests WHERE student_id = ? AND status IN ('accepted','done')",
        (user_id,),
    ).fetchone()[0]

    # A report counts as "verified" when the faculty member's current weighted
    # consensus is HIGH and this user reported that same location.
    high_reports = 0
    rows = c.execute(
        """SELECT DISTINCT r.faculty_id, r.location_id FROM reports r
           WHERE r.user_id = ? AND r.flagged = 0""",
        (user_id,),
    ).fetchall()
    for r in rows:
        conf = confidence_fn(c, r["faculty_id"])
        if conf.get("status") == "HIGH" and conf.get("location_id") == r["location_id"]:
            high_reports += 1

    return {
        "reports": int(reports),
        "active_days": int(active_days),
        "lost_items": int(lost_items),
        "help_tickets": int(help_tickets),
        "accepted_meets": int(accepted_meets),
        "high_reports": int(high_reports),
    }


def badges_for(c, user_id: int, confidence_fn) -> list[dict]:
    stats = user_stats(c, user_id, confidence_fn)
    out = []
    for badge_id, name, desc, target, key in BADGES:
        value = min(stats.get(key, 0), target)
        out.append({
            "id": badge_id,
            "name": name,
            "desc": desc,
            "earned": stats.get(key, 0) >= target,
            "progress": value,
            "target": target,
        })
    return out


def notify(c, user_id: int, kind: str, title: str, body: str | None = None,
           link: str | None = None) -> None:
    c.execute(
        "INSERT INTO notifications (user_id, kind, title, body, link) VALUES (?,?,?,?,?)",
        (user_id, kind, title, body, link),
    )


def notify_watchers(c, faculty_id: int, conf: dict, exclude_user_id: int | None = None) -> int:
    """Tell students watching this faculty member (or their department) about a sighting.

    Only confirmed-ish sightings (MEDIUM/HIGH) are pushed, and the same alert is
    not repeated for the same person within 20 minutes.
    """
    if not conf or not conf.get("location_id") or conf.get("status") == "UNCONFIRMED":
        return 0
    fac = c.execute(
        "SELECT name, department_id FROM faculty WHERE id = ?", (faculty_id,)
    ).fetchone()
    if not fac:
        return 0
    watchers = c.execute(
        """SELECT DISTINCT w.user_id FROM watchlist w
           WHERE (w.kind = 'faculty' AND w.target_id = ?)
              OR (w.kind = 'department' AND w.target_id = ?)""",
        (faculty_id, fac["department_id"]),
    ).fetchall()
    title = f"{fac['name']} spotted at {conf['location_name']}"
    reason = conf["reasons"][0] if conf.get("reasons") else ""
    body = f"{conf['status']} confidence · {reason}"
    since = _iso(datetime.now(timezone.utc) - timedelta(minutes=20))
    sent = 0
    for w in watchers:
        uid = w["user_id"]
        if uid == exclude_user_id:
            continue
        recent = c.execute(
            """SELECT 1 FROM notifications
               WHERE user_id = ? AND kind = 'sighting' AND title = ? AND created_at >= ?""",
            (uid, title, since),
        ).fetchone()
        if recent:
            continue
        notify(c, uid, "sighting", title, body, "map")
        sent += 1
    return sent


def _utcnow():
    return datetime.now(timezone.utc)


def ensure_wallet(c, user_id: int) -> None:
    c.execute("INSERT OR IGNORE INTO student_wallets (user_id) VALUES (?)", (user_id,))


def wallet_balances(c, user_id: int) -> dict:
    ensure_wallet(c, user_id)
    row = c.execute(
        "SELECT credits_balance, tokens_balance, reputation FROM student_wallets WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return {
        "credits": int(row["credits_balance"] or 0),
        "tokens": int(row["tokens_balance"] or 0),
        "reputation": int(row["reputation"] or 0),
    }


def _rule(c, activity_code: str):
    return c.execute("SELECT * FROM reward_rules WHERE activity_code = ?", (activity_code,)).fetchone()


def award_credit(c, user_id: int, activity: str, amount: int | None = None,
                 reference_id: int | None = None, description: str | None = None,
                 admin_id: int | None = None, daily_limit: int | None = None,
                 cooldown_minutes: int | None = None) -> tuple[int, str]:
    """Award Spider Credits. Returns (amount_awarded, reason)."""
    ensure_wallet(c, user_id)
    rule = _rule(c, activity)
    enabled = True
    if rule is not None:
        if not rule["enabled"]:
            return 0, "disabled"
        if amount is None:
            amount = int(rule["credits"] or 0)
        if daily_limit is None:
            daily_limit = rule["daily_limit"]
        if cooldown_minutes is None:
            cooldown_minutes = rule["cooldown_minutes"]
    if amount is None or amount <= 0:
        return 0, "no-amount"
    if daily_limit is not None:
        since = _utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        earned = c.execute(
            "SELECT COALESCE(SUM(amount),0) FROM credit_transactions WHERE user_id=? AND activity=? AND status='APPROVED' AND created_at >= ?",
            (user_id, activity, _iso(since)),
        ).fetchone()[0]
        if int(earned or 0) + amount > int(daily_limit):
            return 0, "daily-cap"
    if cooldown_minutes:
        last = c.execute(
            "SELECT created_at FROM credit_transactions WHERE user_id=? AND activity=? ORDER BY created_at DESC LIMIT 1",
            (user_id, activity),
        ).fetchone()
        if last:
            try:
                last_dt = datetime.fromisoformat(last["created_at"])
                if (_utcnow() - last_dt).total_seconds() < cooldown_minutes * 60:
                    return 0, "cooldown"
            except Exception:
                pass
    if reference_id is not None:
        dup = c.execute(
            "SELECT 1 FROM credit_transactions WHERE user_id=? AND activity=? AND reference_id=?",
            (user_id, activity, reference_id),
        ).fetchone()
        if dup:
            return 0, "duplicate"
    try:
        c.execute(
            """INSERT INTO credit_transactions
               (user_id, transaction_type, activity, reference_id, amount, status, description, admin_id)
               VALUES (?,?,?,?,?,?,?,?)""",
            (user_id, "CREDIT", activity, reference_id, amount, "APPROVED", description, admin_id),
        )
    except Exception:
        return 0, "duplicate"
    c.execute(
        "UPDATE student_wallets SET credits_balance = credits_balance + ?, updated_at = ? WHERE user_id = ?",
        (amount, _iso(_utcnow()), user_id),
    )
    return amount, "ok"


def award_token(c, user_id: int, activity: str, amount: int | None = None,
                reference_id: int | None = None, description: str | None = None,
                admin_id: int | None = None) -> tuple[int, str]:
    ensure_wallet(c, user_id)
    rule = _rule(c, activity)
    if rule is not None and not rule["enabled"]:
        return 0, "disabled"
    if amount is None:
        amount = int((rule["tokens"] if rule is not None else 0) or 0)
    if amount <= 0:
        return 0, "no-amount"
    if reference_id is not None:
        dup = c.execute(
            "SELECT 1 FROM token_transactions WHERE user_id=? AND activity=? AND reference_id=?",
            (user_id, activity, reference_id),
        ).fetchone()
        if dup:
            return 0, "duplicate"
    try:
        c.execute(
            """INSERT INTO token_transactions
               (user_id, transaction_type, activity, reference_id, amount, status, description, admin_id)
               VALUES (?,?,?,?,?,?,?,?)""",
            (user_id, "CREDIT", activity, reference_id, amount, "APPROVED", description, admin_id),
        )
    except Exception:
        return 0, "duplicate"
    c.execute(
        "UPDATE student_wallets SET tokens_balance = tokens_balance + ?, updated_at = ? WHERE user_id = ?",
        (amount, _iso(_utcnow()), user_id),
    )
    return amount, "ok"


def reverse_credit(c, transaction_id: int, reason: str, admin_id: int | None = None) -> bool:
    row = c.execute("SELECT * FROM credit_transactions WHERE id = ?", (transaction_id,)).fetchone()
    if not row or row["status"] != "APPROVED":
        return False
    amt = int(row["amount"])
    uid = row["user_id"]
    ensure_wallet(c, uid)
    c.execute(
        """INSERT INTO credit_transactions
           (user_id, transaction_type, activity, reference_id, amount, status, description, admin_id)
           VALUES (?,?,?,?,?,?,?,?)""",
        (uid, "REVERSAL", row["activity"], row["reference_id"], -amt, "APPROVED",
         f"Reversal of #{transaction_id}: {reason}", admin_id),
    )
    c.execute("UPDATE credit_transactions SET status = 'REVERSED' WHERE id = ?", (transaction_id,))
    c.execute("UPDATE student_wallets SET credits_balance = credits_balance - ?, updated_at = ? WHERE user_id = ?",
              (amt, _iso(_utcnow()), uid))
    return True


def credit_history(c, user_id: int, limit: int = 50) -> list[dict]:
    rows = c.execute(
        """SELECT id, transaction_type, activity, reference_id, amount, status, description, created_at
           FROM credit_transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?""",
        (user_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def token_history(c, user_id: int, limit: int = 50) -> list[dict]:
    rows = c.execute(
        """SELECT id, transaction_type, activity, reference_id, amount, status, description, created_at
           FROM token_transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT ?""",
        (user_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def update_reputation(c, user_id: int, delta: int) -> None:
    ensure_wallet(c, user_id)
    c.execute("UPDATE student_wallets SET reputation = reputation + ?, updated_at = ? WHERE user_id = ?",
              (delta, _iso(_utcnow()), user_id))
    c.execute("UPDATE users SET reputation = reputation + ? WHERE id = ?", (delta, user_id))


def leaderboard_v2(c, period: str = "all", limit: int = 20, department_id: int | None = None) -> list[dict]:
    """period: all | week | month"""
    where = "WHERE u.role != 'super_admin' AND u.status='active'"
    args: list = []
    if period == "week":
        since = _utcnow() - timedelta(days=7)
        where += " AND ct.created_at >= ?"
        args.append(_iso(since))
    elif period == "month":
        since = _utcnow() - timedelta(days=30)
        where += " AND ct.created_at >= ?"
        args.append(_iso(since))
    if department_id is not None:
        where += " AND u.department_id = ?"
        args.append(department_id)
    rows = c.execute(
        f"""SELECT u.id, u.name, u.role, u.department_id, u.hide_leaderboard,
                   COALESCE(SUM(ct.amount),0) AS pts,
                   (SELECT COUNT(*) FROM reports r WHERE r.user_id = u.id) AS reports
            FROM users u LEFT JOIN credit_transactions ct
              ON ct.user_id = u.id AND ct.status='APPROVED'
            {where}
            GROUP BY u.id ORDER BY pts DESC, reports DESC LIMIT ?""",
        (*args, limit),
    ).fetchall()
    out = []
    for i, r in enumerate(rows, start=1):
        name = r["name"] if not r["hide_leaderboard"] else "Hidden Student"
        out.append({
            "rank": i,
            "user_id": r["id"],
            "name": name,
            "role": r["role"],
            "department_id": r["department_id"],
            "points": int(r["pts"] or 0),
            "reports": int(r["reports"] or 0),
            "level": level_for_credits(int(r["pts"] or 0)),
        })
    return out
