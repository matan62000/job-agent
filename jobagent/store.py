"""Remember handled jobs: why each was rejected, and whether the user applied."""
import sqlite3

from .models import Decision, Job

APPLIED, SKIPPED, INTERVIEW, DECLINED = "applied", "skipped", "interview", "declined"


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, title TEXT, company TEXT,"
                " location TEXT, verdict TEXT, reason TEXT, seen_at TEXT DEFAULT CURRENT_TIMESTAMP)")
            columns = {row[1] for row in self.db.execute("PRAGMA table_info(jobs)")}
            # Added after the first version.
            for column in ("link", "status", "status_at", "applied_at", "reminded_at"):
                if column not in columns:
                    self.db.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")
            if "applied_at" not in columns:
                self.db.execute("UPDATE jobs SET applied_at = status_at WHERE status = ?", (APPLIED,))
            self.db.execute("CREATE TABLE IF NOT EXISTS summaries (sent_at TEXT)")

    def is_new(self, job: Job) -> bool:
        """Also catch the same job from another source or reposted within 30 days."""
        return self.db.execute(
            "SELECT 1 FROM jobs WHERE id = ? OR (? != '' AND lower(company) = ? AND lower(title) = ?"
            " AND seen_at > datetime('now', '-30 days'))",
            (job.id, job.key[0], *job.key)).fetchone() is None

    def save(self, job: Job, decision: Decision) -> None:
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO jobs (id, title, company, location, link, verdict, reason)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (job.id, job.title, job.company, job.location, job.link,
                 decision.verdict.name, decision.reason))

    def rejected(self) -> list[tuple[Job, str]]:
        rows = self.db.execute(
            "SELECT id, title, company, location, reason FROM jobs"
            " WHERE verdict = 'REJECT' ORDER BY reason, title")
        return [(Job(*row[:4]), row[4]) for row in rows]

    def set_status(self, job_id: str, status: str) -> bool:
        """Return False if the job is not known."""
        with self.db:
            # The first application date is kept; "skipped" clears it.
            return self.db.execute(
                "UPDATE jobs SET status = :s, status_at = datetime('now', 'localtime'), applied_at ="
                " CASE WHEN :s = 'skipped' THEN NULL ELSE coalesce(applied_at, datetime('now', 'localtime')) END"
                " WHERE id = :id", {"s": status, "id": job_id}).rowcount == 1

    def applications(self) -> list[tuple[Job, str, str]]:
        """Jobs applied to, newest first, with the date and the current status."""
        rows = self.db.execute(
            "SELECT id, title, company, location, link, date(applied_at), status FROM jobs"
            " WHERE applied_at IS NOT NULL ORDER BY applied_at DESC")
        return [(Job(*row[:4], row[4] or ""), row[5], row[6]) for row in rows]

    def due_reminders(self, days: int) -> list[Job]:
        rows = self.db.execute(
            "SELECT id, title, company, location, link FROM jobs WHERE status = ? AND reminded_at IS NULL"
            " AND applied_at <= datetime('now', 'localtime', ?) ORDER BY applied_at", (APPLIED, f"-{days} days"))
        return [Job(*row[:4], row[4] or "") for row in rows]

    def mark_reminded(self, job_id: str) -> None:
        with self.db:
            self.db.execute("UPDATE jobs SET reminded_at = datetime('now', 'localtime') WHERE id = ?", (job_id,))

    def week(self) -> dict[str, int]:
        """Counts for the last 7 days; `waiting` counts all open applications."""
        row = self.db.execute(
            "SELECT count(*) FILTER (WHERE seen_at > datetime('now', '-7 days')),"
            " count(*) FILTER (WHERE seen_at > datetime('now', '-7 days') AND verdict != 'REJECT'),"
            " count(*) FILTER (WHERE applied_at > datetime('now', 'localtime', '-7 days')),"
            " count(*) FILTER (WHERE status = ? AND status_at > datetime('now', 'localtime', '-7 days')),"
            " count(*) FILTER (WHERE status = ? AND status_at > datetime('now', 'localtime', '-7 days')),"
            " count(*) FILTER (WHERE status = ?) FROM jobs", (INTERVIEW, DECLINED, APPLIED)).fetchone()
        return dict(zip(("checked", "shown", "applied", "interview", "declined", "waiting"), row))

    def summary_due(self) -> bool:
        """True a week after the last summary. The first call only starts the clock."""
        row = self.db.execute("SELECT max(sent_at) <= datetime('now', '-7 days') FROM summaries").fetchone()
        if row[0] is None:
            self.mark_summary()
        return bool(row[0])

    def mark_summary(self) -> None:
        with self.db:
            self.db.execute("INSERT INTO summaries (sent_at) VALUES (datetime('now'))")
