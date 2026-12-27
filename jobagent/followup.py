"""Reminders and the weekly summary, based on what was marked with the buttons."""
from .store import Store
from .telegram import link

REMIND_AFTER_DAYS = 7


def summary(store: Store) -> str:
    week = store.week()
    text = (f"📅 <b>השבוע שלך</b>\n"
            f"נבדקו {week['checked']} משרות, {week['shown']} עברו את הסינון\n"
            f"הגשות: {week['applied']} | ראיונות: {week['interview']} | דחיות: {week['declined']}\n"
            f"ממתינות לתשובה: {week['waiting']}")
    if week["shown"] and not week["applied"]:
        text += "\n\nיש משרות ועוד לא סימנת הגשה השבוע. אחת היום? 💪"
    return text


def follow_up(store: Store, notify, ask) -> None:
    """Send what is due. Each item is marked only after it was sent."""
    for job in store.due_reminders(REMIND_AFTER_DAYS):
        ask(f"⏰ עבר שבוע מאז שהגשת ל-{link(job)}. ענו לך? אם לא, שווה לשלוח הודעה קצרה.", job)
        store.mark_reminded(job.id)
    if store.summary_due():
        notify(summary(store))
        store.mark_summary()
