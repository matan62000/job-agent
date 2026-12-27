"""Remember handled jobs: why each was rejected, and whether the user applied."""
import sqlite3

from .models import Decision, Job

APPLIED, SKIPPED = "applied", "skipped"


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, title TEXT, company TEXT,"
                " location TEXT, verdict TEXT, reason TEXT, seen_at TEXT DEFAULT CURRENT_TIMESTAMP)")
            columns = {row[1] for row in self.db.execute("PRAGMA table_info(jobs)")}
            for column in ("link", "status", "status_at"):  # Added after the first version.
                if column not in columns:
                    self.db.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")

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
            return self.db.execute(
                "UPDATE jobs SET status = ?, status_at = datetime('now', 'localtime') WHERE id = ?",
                (status, job_id)).rowcount == 1

    def applications(self) -> list[tuple[Job, str]]:
        """Jobs applied to, newest first, with the date."""
        rows = self.db.execute(
            "SELECT id, title, company, location, link, date(status_at) FROM jobs"
            " WHERE status = ? ORDER BY status_at DESC", (APPLIED,))
        return [(Job(*row[:4], row[4] or ""), row[5]) for row in rows]
