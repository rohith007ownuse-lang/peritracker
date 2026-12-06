"""Spider Points, badges and watcher alerts.

Reports earn points; corroborated sightings earn a bonus; lost & found and
campus help postings earn a little too. Points are a ledger (never mutated) so
a user's rank and history stay honest.
"""
from datetime import datetime, timedelta, timezone

REPORT_POINTS = 10
VERIFY_BONUS = 20
LOST_POINTS = 3
HELP_POINTS = 2
CONNECT_POINTS = 2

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
