"""Rules for classify(), checked against the real config.toml."""
import tomllib
from pathlib import Path

import pytest

from jobagent.filters import classify
from jobagent.models import Job, Verdict

CONFIG = Path(__file__).parent.parent / "config.toml"
RULES = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["filters"]


@pytest.mark.parametrize("title, location, expected", [
    ("SOC Analyst Student", "Ashdod, Israel", Verdict.MATCH),
    ("סטודנט/ית לסייבר", "תל אביב", Verdict.MATCH),
    ("Junior SOC Analyst (Part-Time)", "Tel Aviv, Israel", Verdict.MATCH),
    ("Junior Penetration Tester", "Tel Aviv, Israel", Verdict.MAYBE),  # hours unknown
    ("Entry-Level Security Researcher", "Ashdod, Israel", Verdict.MAYBE),
    ("ג'וניור סייבר", "תל אביב", Verdict.MAYBE),
    ("Security Researcher", "Tel Aviv, Israel", Verdict.UNKNOWN),  # level not stated
    ("Part-Time SOC Analyst", "Tel Aviv, Israel", Verdict.UNKNOWN),  # level not stated
    ("Junior Marketing Analyst", "Tel Aviv, Israel", Verdict.REJECT),
    ("Cyber Security Student", "", Verdict.MAYBE),               # location unknown
    ("Cyber Security Student", "Israel", Verdict.MAYBE),         # country only
    ("Cyber Security Student", "Israel (Remote)", Verdict.MATCH),
    ("Cyber Security Student", "Haifa, Israel (Remote)", Verdict.MATCH),
    ("Cyber Security Student", "Tel Aviv-Yafo, Tel Aviv District, Israel (Hybrid)", Verdict.MATCH),
    ("Cyber Security Student", "Herzliya, Tel Aviv District, Israel", Verdict.REJECT),
    ("Junior Malware Analyst", "Center District, Israel (Hybrid)", Verdict.MAYBE),
    ("Cybersecurity Student", "Tel Aviv-Yafo (Hybrid)", Verdict.MATCH),
    ("Student Vulnerability Researcher", "Tel Aviv-Yafo (Hybrid)", Verdict.MATCH),
    ("Junior GRC Security Lead", "Tel Aviv-Yafo", Verdict.REJECT),
    ("Software Engineer Student", "Tel Aviv-Yafo (Hybrid)", Verdict.MATCH),
    ("Junior Python Developer", "Ashdod, Israel", Verdict.MAYBE),
    ("מפתח/ת תוכנה - סטודנט/ית", "תל אביב", Verdict.MATCH),
    ("C/C++ Student", "Ashdod, Israel", Verdict.MATCH),
    ("Junior C++ Developer", "Tel Aviv-Yafo", Verdict.MAYBE),
    ("סטודנט/ית לתכנות באסמבלי", "תל אביב", Verdict.MATCH),
    ("Junior Assembly Technician", "Ashdod, Israel", Verdict.REJECT),
    ("Senior Python Developer", "Tel Aviv, Israel", Verdict.REJECT),
    ("Junior Business Development", "Tel Aviv, Israel", Verdict.REJECT),
    ("Security Student", "Tel-Aviv, Israel", Verdict.MATCH),
    ("Security Student", "Israel, Tel Aviv", Verdict.MATCH),
    ("Security Student", "Israel, Haifa", Verdict.REJECT),
    ("Software Architect, Security", "Tel Aviv", Verdict.REJECT),
    ("Cyber Startup Business Development Student", "Tel Aviv", Verdict.REJECT),
    ("Senior SOC Analyst", "Tel Aviv, Israel", Verdict.REJECT),
    ("Cyber Security Student", "Haifa, Israel", Verdict.REJECT),
    ("Marketing Student", "Tel Aviv, Israel", Verdict.REJECT),
    ("Social Media Student", "Tel Aviv, Israel", Verdict.REJECT),
])
def test_classify(title, location, expected):
    decision = classify(Job("1", title, "Company", location), RULES)
    assert decision.verdict is expected
    assert decision.reason
