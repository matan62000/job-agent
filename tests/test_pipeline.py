import base64
import tomllib
from pathlib import Path

import pytest
import requests

from jobagent import main, telegram
from jobagent.gmail_source import extract_html
from jobagent.linkedin_parser import parse_jobs
from jobagent.models import Decision, Job, Verdict
from jobagent.store import Store

HTML = (Path(__file__).parent / "sample_alert.html").read_text(encoding="utf-8")
CONFIG = Path(__file__).parent.parent / "config.toml"
RULES = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["filters"]


def test_parser():
    assert parse_jobs(HTML) == [
        Job("1001", "SOC Analyst Student", "Example Cyber", "Ashdod, Israel"),
        Job("1002", "Senior Security Manager", "Demo & Co", "Tel Aviv, Israel"),
        Job("1003", "סטודנט/ית לסייבר"),
    ]


def test_nested_mime():
    data = base64.urlsafe_b64encode("שלום".encode()).decode().rstrip("=")
    part = {"mimeType": "text/html", "body": {"data": data}}
    assert extract_html({"mimeType": "multipart/mixed", "parts": [{"parts": [part]}]}) == "שלום"


@pytest.fixture
def sent():
    return []


def run(emails, store, sent, company_jobs=(), deliver=None):
    return main.process(emails, list(company_jobs), store, RULES, sent.append,
                        deliver or (lambda job, _: sent.append(job)), describe=lambda _: None)


def test_duplicates_are_sent_once(sent):
    store = Store(":memory:")
    assert run([HTML, HTML], store, sent) == 3
    assert "2" in sent[0] and [job.id for job in sent[1:]] == ["1001", "1003"]
    sent.clear()
    assert run([HTML], store, sent) == 0
    assert sent == ["✅ רצתי, אין משרות חדשות."]


def test_company_site_wins_over_linkedin(sent):
    job = Job("lever-1", "SOC Analyst Student", "Example Cyber", "Israel", "https://x.test")
    run([HTML], Store(":memory:"), sent, [job])
    assert sorted(job.id for job in sent[1:]) == ["1003", "lever-1"]


@pytest.mark.parametrize("emails, expected", [
    ([], "לא נמצאו מיילים"),
    (["<p>new layout</p>"], "לא הצלחתי לקרוא"),
    (['<a href="https://www.linkedin.com/jobs/view/5/">Senior SOC Analyst</a>'], "נפסלו בסינון: 1"),
    (None, "אין משרות חדשות"),  # Gmail unavailable: reported separately.
])
def test_quiet_day_is_reported(sent, emails, expected):
    run(emails, Store(":memory:"), sent)
    assert len(sent) == 1 and expected in sent[0]


def test_failure_midway_repeats_nothing(sent):
    store = Store(":memory:")

    def fail_on_second(job, _):
        if job.id == "1003":
            raise RuntimeError
        sent.append(job)

    with pytest.raises(RuntimeError):
        run([HTML], store, sent, deliver=fail_on_second)
    sent.clear()
    run([HTML], store, sent)
    assert [job.id for job in sent[1:]] == ["1003"]


def test_message_is_escaped_and_short():
    job = Job("1", "<b>x" * 500, "a&b" * 500, link='https://x.test/"><script>')
    text = telegram.format_job(job, Decision(Verdict.MAYBE, "r" * 999))
    assert len(text) < 4096 and "<b>x" not in text and "<script>" not in text


def test_token_not_leaked(monkeypatch):
    def fail(url, **_):
        raise requests.ConnectionError(url)

    monkeypatch.setattr(requests, "post", fail)
    with pytest.raises(RuntimeError) as e:
        telegram.send("x", "SECRET", "1")
    assert "SECRET" not in str(e.value)
