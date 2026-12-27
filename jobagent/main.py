import argparse
import os
import time
import tomllib
from datetime import datetime
from pathlib import Path

from .boards import fetch_companies
from .descriptions import find_description
from .filters import classify, find_keyword, suggest_cv
from .followup import follow_up
from .levels import assess
from .lock import SCAN_PORT, acquire
from .linkedin_parser import parse_jobs
from .models import Decision, Job, Verdict
from .setup_telegram import load_env
from .store import APPLIED, Store
from .telegram import buttons, format_job, send

ROOT = Path(__file__).resolve().parent.parent
ORDER = [Verdict.MATCH, Verdict.MAYBE, Verdict.UNKNOWN]
EXPIRED = ("🔑 האישור ל-Gmail פג. במחשב, בתיקיית job-agent, להריץ:\n"
           "<code>py -m jobagent.main --login</code>")


def decide(job: Job, rules: dict, describe) -> Decision:
    decision = classify(job, rules)
    if decision.verdict is Verdict.UNKNOWN:  # The title was not enough.
        decision = assess(describe(job), rules["max_years"])
        wanted = rules["role_keywords"] + rules["preferred_dev"]
        if decision.verdict is Verdict.UNKNOWN and not find_keyword(job.title, wanted):
            return Decision(Verdict.REJECT, "פיתוח בלי רמה ידועה ובלי שפה מועדפת בכותרת")
    return decision


def quiet_message(emails: int | None, email_jobs: int, rejected: int) -> str:
    """Explain why there is nothing to show, so silence always means a fault."""
    if emails == 0:
        return "⚠️ רצתי, אבל לא נמצאו מיילים של התראות מלינקדאין. כדאי לבדוק שההתראות פעילות."
    if emails and not email_jobs:
        return "⚠️ רצתי, אבל לא הצלחתי לקרוא משרות מהמיילים. אולי לינקדאין שינו את המבנה."
    if rejected:
        return f"✅ רצתי, אין משרות חדשות מתאימות. נפסלו בסינון: {rejected}"
    return "✅ רצתי, אין משרות חדשות."


def process(emails: list[str] | None, company_jobs: list[Job], store: Store, rules: dict,
            notify, deliver, describe=find_description) -> int:
    """Handle new jobs and return how many there were. `emails` is None if Gmail was unavailable."""
    email_jobs = [job for html in emails or [] for job in parse_jobs(html)]
    unique = {}
    for job in company_jobs + email_jobs:  # The company's own post comes first: it has a description.
        unique.setdefault(job.key if job.company else job.id, job)
    items = [(job, decide(job, rules, describe)) for job in unique.values() if store.is_new(job)]

    shown = [item for item in items if item[1].verdict in ORDER]
    shown.sort(key=lambda item: ORDER.index(item[1].verdict))
    if shown:
        notify(f"<b>משרות חדשות: {len(shown)}</b>")
    else:
        notify(quiet_message(None if emails is None else len(emails), len(email_jobs), len(items)))
    for job, decision in shown:
        deliver(job, decision)
        store.save(job, decision)  # One by one, so a failure midway repeats nothing.
    for job, decision in items:
        store.save(job, decision)
    return len(items)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, help="read a saved email instead of Gmail and company sites")
    parser.add_argument("--dry-run", action="store_true", help="print only; send and save nothing")
    parser.add_argument("--show-rejected", action="store_true",
                        help="like --dry-run, and also list rejected jobs with the reason")
    parser.add_argument("--login", action="store_true", help="renew the Gmail approval and exit")
    args = parser.parse_args()
    if args.login:
        from .gmail_source import login
        login(ROOT)
        print("Gmail approval renewed.")
        return

    load_env()
    config = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    cvs = config.get("cv", {})
    if args.dry_run or args.show_rejected:
        store, notify = Store(":memory:"), print

        def deliver(job, decision):
            print(f"{decision.verdict.value} {job.title} | {job.company} | {job.location} -> {decision.reason}"
                  f" | CV: {suggest_cv(job, cvs) or '-'}\n   {job.url}")
    else:
        if not os.environ.get("TELEGRAM_CHAT_ID"):
            raise SystemExit("Telegram is not set up. Run: python -m jobagent.setup_telegram")
        lock = acquire(SCAN_PORT)  # Two scans at once would send every job twice.
        if lock is None:
            raise SystemExit("Another scan is already running.")
        store = Store(ROOT / "jobs.db")
        token, chat_id = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]

        def notify(text):
            send(text, token, chat_id)

        def deliver(job, decision):
            time.sleep(1.1)  # Telegram allows about one message per second in a chat.
            send(format_job(job, decision, suggest_cv(job, cvs)), token, chat_id,
                 reply_markup=buttons(job.id), disable_notification=True)

    company_jobs, failed = [], []
    if args.html:
        emails = [args.html.read_text(encoding="utf-8")]
    else:
        from .gmail_source import LoginExpired, fetch_emails
        company_jobs, failed = fetch_companies(config.get("companies", {}))
        try:
            emails = fetch_emails(ROOT, config["gmail"]["query"])
        except LoginExpired:
            emails = None  # Company sites still work without Gmail.
            notify(EXPIRED)

    count = process(emails, company_jobs, store, config["filters"], notify, deliver)
    if not (args.dry_run or args.show_rejected):
        follow_up(store, notify, lambda text, job: send(
            text, token, chat_id, reply_markup=buttons(job.id, APPLIED)))
    if args.show_rejected:
        for job, reason in store.rejected():
            print(f"🔴 {job.title} | {job.company} | {job.location} -> {reason}")
    if failed:
        print("Could not read: " + ", ".join(failed))
    print(f"{datetime.now():%Y-%m-%d %H:%M} | {len(emails or [])} emails,"
          f" {len(company_jobs)} company jobs, {count} new jobs")
    if emails is None:
        raise SystemExit("Gmail approval expired. Run: python -m jobagent.main --login")


if __name__ == "__main__":
    main()
