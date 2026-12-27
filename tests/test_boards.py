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


def test_broken_boards_are_reported(monkeypatch):
    def get(url, **_):
        if "down" in url:
            raise requests.ConnectionError
        return Reply(REPLIES["lever"] if "good" in url else {"unexpected": 1})

    monkeypatch.setattr(requests, "get", get)
    jobs, failed = boards.fetch_companies({"A": "lever/good", "B": "lever/down", "C": "ashby/odd"})
    assert [job.company for job in jobs] == ["A"] and failed == ["B", "C"]
    assert decide(Job("1", TITLE, "Down", "Tel Aviv"), RULES, descriptions.find_description).verdict is Verdict.UNKNOWN


def test_configured_companies_are_valid():
    import tomllib
    from tests.test_filters import CONFIG
    for address in tomllib.loads(CONFIG.read_text(encoding="utf-8"))["companies"].values():
        assert address.split("/", 1)[0] in boards.SYSTEMS
