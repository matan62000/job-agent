import pytest

from jobagent.levels import assess
from jobagent.main import decide
from jobagent.models import Job, Verdict
from tests.test_filters import RULES


@pytest.mark.parametrize("text, expected", [
    ("1-2 years of experience in security", Verdict.MAYBE),
    ("At least two years of experience", Verdict.MAYBE),
    ("5+ years of experience in penetration testing", Verdict.REJECT),
    ("Three (3) years of hands-on experience", Verdict.REJECT),
    ("3 to 5 years' experience", Verdict.REJECT),
    ("2 years of Python experience\n6 years of security experience", Verdict.REJECT),
    ("1 year of experience\n5 years of cloud experience - an advantage", Verdict.MAYBE),
    ("ניסיון של שנתיים לפחות", Verdict.MAYBE),
    ("לפחות 4 שנות ניסיון בסייבר", Verdict.REJECT),
    ("No prior experience required", Verdict.MAYBE),
    ("- 5+ years of building security products", Verdict.REJECT),
    ("1-3 years of experience in physical security\nCCTV systems", Verdict.REJECT),
    ("1 year of experience\nNetwork and physical security", Verdict.MAYBE),
    ("Mentor junior engineers", Verdict.UNKNOWN),
    ("Our company was founded 5 years ago", Verdict.UNKNOWN),
    ("We bring 25 years of experience", Verdict.UNKNOWN),
    ("", Verdict.UNKNOWN),
    (None, Verdict.UNKNOWN),
])
def test_assess(text, expected):
    assert assess(text, 2).verdict is expected


@pytest.mark.parametrize("title, description, expected", [
    ("Python Developer", None, Verdict.UNKNOWN),
    ("C++ Software Engineer", None, Verdict.UNKNOWN),
    ("Assembly Developer", None, Verdict.UNKNOWN),
    ("Reverse Engineer", None, Verdict.UNKNOWN),
    ("Assembly Technician", None, Verdict.REJECT),
    ("Backend Engineer", None, Verdict.REJECT),
    ("Backend Engineer", "1 year of experience", Verdict.MAYBE),
    ("Python Developer", "5 years of experience", Verdict.REJECT),
    ("Security Software Engineer", None, Verdict.UNKNOWN),
])
def test_software_jobs_without_level(title, description, expected):
    job = Job("1", title, "Demo", "Tel Aviv-Yafo")
    assert decide(job, RULES, lambda _: description).verdict is expected
