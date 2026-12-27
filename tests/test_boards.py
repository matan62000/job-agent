import json

import pytest
import requests

from jobagent import boards, descriptions
from jobagent.main import decide
from jobagent.models import Job, Verdict
from tests.test_filters import RULES

BODY = "5+ years of experience"
TITLE = "Penetration Tester"
REPLIES = {
    "greenhouse": {"jobs": [
        {"id": 1, "title": TITLE, "location": {"name": "London"}, "absolute_url": "u", "content": "wrong one"},
        {"id": 2, "title": TITLE, "location": {"name": "Remote, Poland; Tel Aviv"}, "absolute_url": "u",
         "content": f"&lt;p&gt;{BODY}&lt;/p&gt;"}]},
    "lever": [{"id": "2", "text": TITLE, "categories": {"location": "Israel"}, "hostedUrl": "u",
               "lists": [{"text": "Requirements", "content": f"<li>{BODY}</li>"}]}],
    "ashby": {"jobs": [{"id": "2", "title": TITLE, "location": "Israel", "jobUrl": "u", "descriptionPlain": BODY}]},
}


class Reply:
    def __init__(self, data):
        self.ok, self.data = data is not None, data
        self.text = data if isinstance(data, str) else ""

    def json(self):
        return self.data


@pytest.fixture(autouse=True)
def clear_cache():
    descriptions._board_jobs.cache_clear()


@pytest.mark.parametrize("system", REPLIES)
def test_board_and_description(monkeypatch, system):
    monkeypatch.setattr(requests, "get", lambda url, **_: Reply(REPLIES[system] if system in url else None))
    [job] = boards.fetch_board(system, "demo", "Demo")
    assert (job.id, job.url) == (f"{system}-2", "u") and BODY in job.description
    assert "Poland" not in job.location

    linkedin = Job("1", TITLE, "Demo Ltd.", "Tel Aviv-Yafo (Hybrid)")
    decision = decide(linkedin, RULES, descriptions.find_description)
    assert decision.verdict is Verdict.REJECT and "5" in decision.reason


def test_comeet(monkeypatch):
    position = {"uid": "2E.57C", "name": "SOC Analyst", "location": {"country": "IL", "city": "Tel Aviv"},
                "url_comeet_hosted_page": "u", "employment_type": "Part-time", "experience_level": "Entry-level",
                "custom_fields": {"details": [{"name": "Requirements", "value": "<p>Splunk</p>"}]}}
    abroad = {**position, "uid": "1", "location": {"country": "US", "city": "Boston"}}
    remote = {**position, "uid": "2", "location": {"country": "IL", "city": None}, "workplace_type": "Remote",
              "experience_level": "Senior", "custom_fields": None}
    page = f"<script>COMPANY_POSITIONS_DATA = {json.dumps([position, abroad, remote])}; other = 1;</script>"
    monkeypatch.setattr(requests, "get", lambda url, **_: Reply(page))
    local, remote = boards.fetch_board("comeet", "demo/1A.001", "Demo")
    assert (local.id, local.location, local.employment) == ("comeet-2E_57C", "Tel Aviv, Israel", "Part-time")
    assert "Splunk" in local.description and remote.location == "Israel (Remote)"
    assert decide(local, RULES, descriptions.find_description).verdict is Verdict.MAYBE
    assert decide(remote, RULES, descriptions.find_description).verdict is Verdict.REJECT


def test_elbit(monkeypatch):
    data = [{"jobId": i, "jobTitle": title, "area": area, "description": "&lt;p&gt;text&lt;/p&gt;"}
            for i, title, area in [(1, "R&D Student", "Center"), (2, "Software Student", "North"),
                                   (3, "סטודנט.ית הגנת הסייבר", None)]]
    monkeypatch.setattr(requests, "get", lambda url, **_: Reply(data))
    jobs = boards.fetch_board("elbit", "jobs.json", "Elbit")
    assert jobs[0].url.endswith("/job/?jid=1")
    assert [decide(job, RULES, None).verdict for job in jobs] == [Verdict.MAYBE, Verdict.REJECT, Verdict.MAYBE]


def test_broken_boards_are_reported(monkeypatch):
    def get(url, **_):
        if "down" in url:
            raise requests.ConnectionError
        return Reply(REPLIES["lever"] if "good" in url else {"unexpected": 1})

    monkeypatch.setattr(requests, "get", get)
    jobs, failed = boards.fetch_companies({"A": "lever/good", "B": "lever/down", "C": "ashby/odd", "D": "comeet/odd"})
    assert [job.company for job in jobs] == ["A"] and failed == ["B", "C", "D"]
    assert decide(Job("1", TITLE, "Down", "Tel Aviv"), RULES, descriptions.find_description).verdict is Verdict.UNKNOWN


def test_configured_companies_are_valid():
    import tomllib
    from tests.test_filters import CONFIG
    for address in tomllib.loads(CONFIG.read_text(encoding="utf-8"))["companies"].values():
        assert address.split("/", 1)[0] in boards.SYSTEMS
