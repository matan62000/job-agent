import pytest

from jobagent.followup import follow_up, summary
from jobagent.models import Decision, Job, Verdict
from jobagent.store import Store
from jobagent.telegram import buttons, format_applications


@pytest.fixture
def store():
    store = Store(":memory:")
    for i, verdict in enumerate([Verdict.MATCH, Verdict.MAYBE, Verdict.MAYBE, Verdict.REJECT]):
        store.save(Job(str(i), f"Job {i}", f"Company {i}"), Decision(verdict, "r"))
    return store


def age(store, job_id, days):
    store.db.execute("UPDATE jobs SET applied_at = datetime('now', 'localtime', ?) WHERE id = ?", (f"-{days} days", job_id))


def test_reminder_once_and_only_without_an_answer(store):
    for job_id, status, days in [("0", "applied", 8), ("1", "applied", 6), ("2", "interview", 8)]:
        store.set_status(job_id, status)
        age(store, job_id, days)
    asked = []
    for _ in range(2):
        follow_up(store, None, lambda text, job: asked.append(job.id))
    assert asked == ["0"]


def test_failed_reminder_is_retried(store):
    store.set_status("0", "applied")
    age(store, "0", 8)

    def fail(*_):
        raise RuntimeError

    with pytest.raises(RuntimeError):
        follow_up(store, None, fail)
    assert [job.id for job in store.due_reminders(7)] == ["0"]


def test_summary_is_weekly(store):
    sent = []
    follow_up(store, sent.append, None)
    assert sent == []  # The clock has just started.
    store.db.execute("UPDATE summaries SET sent_at = datetime('now', '-8 days')")
    for _ in range(2):
        follow_up(store, sent.append, None)
    assert len(sent) == 1


def test_summary_counts(store):
    assert "אחת היום" in summary(store)
    store.set_status("0", "applied")
    store.set_status("1", "applied")
    store.set_status("1", "interview")
    assert store.week() == {"checked": 4, "shown": 3, "applied": 2, "interview": 1, "declined": 0, "waiting": 1}
    assert "אחת היום" not in summary(store)


def test_answer_keeps_the_application_date(store):
    store.set_status("0", "applied")
    age(store, "0", 5)
    before = store.applications()[0][1]
    store.set_status("0", "declined")
    assert store.applications()[0][1:] == (before, "declined") and "😕" in format_applications(store.applications())


def test_answer_buttons_appear_after_applying():
    assert [len(buttons("1", s)["inline_keyboard"]) for s in (None, "skipped", "applied", "interview")] == [1, 1, 2, 2]
