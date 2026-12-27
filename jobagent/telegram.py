"""Talk to the Telegram Bot API."""
from html import escape

import requests

from .models import Decision, Job
from .store import APPLIED, DECLINED, INTERVIEW, SKIPPED

LIMIT = 4000  # Telegram allows 4096 characters per message.


class TelegramError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def call(token: str, method: str, http_timeout: int = 20, **data):
    """Call the Telegram Bot API and return its result."""
    try:
        response = requests.post(f"https://api.telegram.org/bot{token}/{method}", json=data,
                                 timeout=http_timeout)
    except requests.RequestException as e:
        # The original error contains the URL, and the URL contains the token.
        raise TelegramError(f"Telegram request failed: {type(e).__name__}") from None
    if not response.ok:
        raise TelegramError(f"Telegram returned HTTP {response.status_code}", response.status_code)
    return response.json()["result"]


def send(text: str, token: str, chat_id: str, **extra) -> None:
    call(token, "sendMessage", chat_id=chat_id, text=text, parse_mode="HTML",
         link_preview_options={"is_disabled": True}, **extra)


def link(job: Job) -> str:
    return f'<a href="{escape(job.url)}">{escape(job.title[:200])}</a>'


def format_job(job: Job, decision: Decision, cv: str = "") -> str:
    details = " · ".join(escape(x[:200]) for x in (job.company, job.location, job.employment) if x)
    return (f"{decision.verdict.value} {link(job)}\n{details}\n<i>{escape(decision.reason[:300])}</i>"
            + (f"\n📄 קורות חיים: {escape(cv)}" if cv else ""))


def buttons(job_id: str, status: str | None = None) -> dict:
    """The chosen button is marked. Answers can be recorded once the user has applied."""
    def button(label, value):
        return {"text": f"{label} ✔️" if status == value else label, "callback_data": f"{value}:{job_id}"}

    rows = [[button("✅ הגשתי", APPLIED), button("❌ לא הגשתי", SKIPPED)]]
    if status in (APPLIED, INTERVIEW, DECLINED):
        rows.append([button("🎤 ראיון", INTERVIEW), button("😕 נדחיתי", DECLINED)])
    return {"inline_keyboard": rows}


def format_applications(items: list[tuple[Job, str, str]]) -> str:
    if not items:
        return "עוד לא סימנת הגשות. לוחצים על ✅ מתחת למשרה."
    text = f"<b>הגשת ל-{len(items)} משרות</b>"
    for job, date, status in items:
        icon = {INTERVIEW: "🎤", DECLINED: "😕"}.get(status, "⏳")
        line = f"\n{icon} {date} | {link(job)} · {escape(job.company[:200])}"
        if len(text) + len(line) > LIMIT:
            return text + "\n..."
        text += line
    return text
