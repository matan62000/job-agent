import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from jobagent import bot
from jobagent.models import Decision, Job, Verdict
from jobagent.store import Store
from jobagent.telegram import TelegramError, buttons


@pytest.fixture
def calls(monkeypatch):
    made = []

    def call(token, method, **data):
        made.append((method, data))
        if method == "answerCallbackQuery":
            raise TelegramError("query is too old", 400)

    monkeypatch.setattr(bot, "call", call)
    monkeypatch.setattr("jobagent.telegram.call", call)
    return made


@pytest.fixture
def store():
    store = Store(":memory:")
    store.save(Job("lever-a1", "SOC <Student>", "Demo", link="https://x.test/?a=1&b=2"), Decision(Verdict.MATCH, "r"))
    return store


def press(data, user=7):
    return {"callback_query": {"id": "q", "from": {"id": user}, "data": data, "message": {"message_id": 3}}}


def test_press_and_list(calls, store):
    data = buttons("lever-a1")["inline_keyboard"][0][0]["callback_data"]
    bot.handle(press(data), store, "t", "7")
    assert "✔️" in str(calls[-1][1]["reply_markup"]["inline_keyboard"][0][0])
    bot.handle({"message": {"chat": {"id": 7}, "text": "/list"}}, store, "t", "7")
    assert "SOC &lt;Student&gt;" in calls[-1][1]["text"] and "a=1&amp;b=2" in calls[-1][1]["text"]

    bot.handle(press("skipped:lever-a1"), store, "t", "7")  # Changed my mind.
    assert store.applications() == []


@pytest.mark.parametrize("update", [
    press("applied:lever-a1", user=8), {"message": {"chat": {"id": 8}, "text": "/list"}}, {"edited_message": {}}])
def test_strangers_are_ignored(calls, store, update):
    bot.handle(update, store, "t", "7")
    assert calls == [] and store.applications() == []


@pytest.mark.parametrize("data", ["applied:unknown", "drop:lever-a1", ""])
def test_bad_press_changes_nothing(calls, store, data):
    bot.handle(press(data), store, "t", "7")
    assert [method for method, _ in calls] == ["answerCallbackQuery"] and store.applications() == []


def test_old_database_is_upgraded(tmp_path):
    path = tmp_path / "jobs.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT,"
               " verdict TEXT, reason TEXT, seen_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    db.execute("INSERT INTO jobs (id, title, company) VALUES ('1', 'SOC Student', 'Demo')")
    db.commit()
    db.close()
    for _ in range(2):
        store = Store(path)
    assert store.set_status("1", "applied")
    assert store.applications()[0][0].url == "https://www.linkedin.com/jobs/view/1/"
    assert not store.is_new(Job("lever-9", "SOC student", "demo"))  # Same job on another site.
    assert store.is_new(Job("2", "SOC Student", "Other"))


def test_startup_script():
    script = bot.startup_script(Path("root dir"), Path("pythonw.exe"))
    assert 'cd /d "root dir"' in script and 'start "" "pythonw.exe" -m jobagent.bot' in script


def test_scan(monkeypatch, calls, store, tmp_path):
    started = []
    monkeypatch.setattr(bot, "ROOT", tmp_path)
    monkeypatch.setattr(bot.subprocess, "run", lambda *a, **_: started.append(a) or type("R", (), {"returncode": 1}))
    monkeypatch.setattr(bot.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda _: target(*args)})())
    scan = {"message": {"chat": {"id": 7}, "text": "/scan"}}
    bot.handle(scan, store, "t", "7")
    assert len(started) == 1 and "agent.log" in calls[-1][1]["text"]

    lock = bot.acquire(bot.SCAN_PORT)
    bot.handle(scan, store, "t", "7")
    lock.close()
    assert len(started) == 1 and "כבר רצה" in calls[-1][1]["text"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_installing_stops_the_old_listener():
    old = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "jobagent.bot"])
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        time.sleep(1)
        bot.stop_old()
        assert old.wait(10) != 0 and other.poll() is None
    finally:
        old.kill()
        other.kill()
