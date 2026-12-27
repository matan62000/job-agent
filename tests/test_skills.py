import tomllib

import pytest

from jobagent.filters import suggest_cv
from jobagent.models import Job
from jobagent.skills import report, skills_in
from tests.test_filters import CONFIG

SETTINGS = tomllib.loads(CONFIG.read_text(encoding="utf-8"))


@pytest.mark.parametrize("title, description, expected", [
    ("Cyber Analyst (Entry Level)", "", "SOC"),
    ("Junior Penetration Tester", "", "PT"),
    ("Security Researcher", "", "PT"),
    ("Junior Python Developer", "", "פיתוח"),
    ("Malware Analyst", "reverse engineering and vulnerability research", "PT"),
    ("Security Engineer", "SIEM monitoring and incident response", "SOC"),
    ("Cyber Student", "", ""),
])
def test_suggested_cv(title, description, expected):
    assert suggest_cv(Job("1", title, description=description), SETTINGS["cv"]) == expected


def test_skill_matching():
    text = "Python/Go, C++ and SQL. You react to incidents. JavaScript."
    assert skills_in(text, SETTINGS["skills"]) == {"Python", "Go", "C++", "SQL", "JavaScript / TypeScript"}


def test_report_counts_each_job_once():
    jobs = [Job("1", "SOC Analyst", description="Splunk Splunk MITRE ATT&CK"), Job("2", "Security Engineer", description="x"),
            Job("3", "Python Developer", description="Docker"), Job("4", "Accountant", description="Splunk"),
            Job("5", "SOC Analyst")]
    text = report(jobs, SETTINGS)
    assert "(2 משרות)" in text and "50% Splunk" in text and "ATT&amp;CK" in text and "100% Docker" in text
    assert report([], SETTINGS)
