"""Judge the seniority of a job from the text of its description."""
import re

from .models import Decision, Verdict

# One mention is common in cyber jobs; more means guards and cameras.
PHYSICAL = re.compile(r"physical security|cctv", re.I)
OPTIONAL = re.compile(r"advantage|nice to have|preferred|a plus|bonus|יתרון", re.I)
EXPERIENCE = re.compile(r"experience|ניסיון|נסיון", re.I)
YEARS = re.compile(
    r"(?<![\d.])(\d{1,2})\s*\+?\s*(?:(?:-|–|to|עד)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?|שנים|שנות|שנה)", re.I)
WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
         "seven": "7", "eight": "8", "nine": "9", "ten": "10"}
# Not just "junior": "mentor junior engineers" describes a senior job.
ENTRY = re.compile(
    r"entry[- ]level|no (?:prior |previous )?experience (?:is )?(?:required|needed|necessary)"
    r"|recent graduate|new grad|junior (?:position|role)|ללא ניסיון|לא נדרש ניסיון", re.I)


# Comeet boards state the level separately; see boards.py.
STATED = re.compile(r"^Experience level: (.*)")
STATED_ENTRY = re.compile(r"junior|entry|student|intern\b|ג'וניור|סטודנט|מתמחה", re.I)
STATED_SENIOR = re.compile(r"senior|manage|director|lead|expert|principal|סניור|בכיר|מנהל|מנג", re.I)


def required_years(text: str) -> int | None:
    """Return the highest number of years required, ignoring optional lines."""
    text = re.sub(r"\b(" + "|".join(WORDS) + r")\b(?=\s*(?:\(\d+\)\s*)?\+?\s*(?:years?|yrs?))",
                  lambda m: WORDS[m.group(1).lower()], text, flags=re.I)
    text = re.sub(r"(\d+)\s*\(\d+\)", r"\1", text)  # "three (3) years"
    text = text.replace("שנתיים", "2 שנים")
    found = []
    for line in re.split(r"[\n;•]|\.\s", text):
        if OPTIONAL.search(line):
            continue
        # "5+ years of building products" is a requirement too, if the line opens with it.
        part = line if EXPERIENCE.search(line) else line.strip(" -*·\t")[:25]
        # Above 15 it is usually the company describing itself.
        found += [int(n) for n in YEARS.findall(part) if int(n) <= 15]
    return max(found, default=None)


def assess(description: str | None, max_years: int) -> Decision:
    if not description:
        return Decision(Verdict.UNKNOWN, "רמה לא צוינה ולא נמצא תיאור")
    if len(PHYSICAL.findall(description)) > 1:
        return Decision(Verdict.REJECT, "לפי התיאור זו אבטחה פיזית ולא סייבר")
    stated = STATED.match(description)
    level = stated[1] if stated else ""
    if STATED_SENIOR.search(level) and not STATED_ENTRY.search(level):
        return Decision(Verdict.REJECT, f"הרמה שצוינה: {level}")
    years = required_years(description)
    if years is not None and years > max_years:
        return Decision(Verdict.REJECT, f"לפי התיאור נדרשות {years} שנות ניסיון")
    if years is not None:
        return Decision(Verdict.MAYBE, f"לפי התיאור נדרש ניסיון של {years} שנים. לברר: היקף משרה")
    if ENTRY.search(description) or STATED_ENTRY.search(level):
        return Decision(Verdict.MAYBE, "לפי התיאור מתאים למתחילים. לברר: היקף משרה")
    return Decision(Verdict.UNKNOWN, "נמצא תיאור, אבל בלי דרישת ניסיון ברורה")
