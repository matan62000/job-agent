"""Classify a job by its title and location."""
import re

from .models import Decision, Job, Verdict

# Too broad to judge the commute, so ask instead of rejecting.
BROAD_PLACES = {"", "israel", "ישראל", "center district", "south district"}


def find_keyword(text: str, keywords: list[str]) -> str | None:
    """Return the first keyword found in the text, or None."""
    text = text.lower()
    for keyword in keywords:
        if keyword.isascii():
            # Whole words only, so "soc" does not match "social".
            found = re.search(rf"(?<!\w){re.escape(keyword.lower())}(?!\w)", text)
        else:
            # Hebrew attaches prefixes to words: "סייבר" must match "לסייבר".
            found = keyword in text
        if found:
            return keyword
    return None


def place_of(location: str) -> str:
    """Keep the city and any "(Remote)" note.

    The district is dropped: "Herzliya, Tel Aviv District" is not Tel Aviv.
    """
    parts = [part.strip() for part in location.split(",")]
    # Company sites sometimes write "Israel, Tel Aviv".
    city = parts[1] if len(parts) > 1 and parts[0].lower() == "israel" else parts[0]
    notes = [note for note in re.findall(r"\(.*?\)", location) if note not in city]
    return " ".join([city, *notes]).strip()


def classify(job: Job, rules: dict) -> Decision:
    """`rules` is the [filters] section of config.toml."""
    if word := find_keyword(job.title, rules["reject_keywords"]):
        return Decision(Verdict.REJECT, f"תפקיד בכיר: {word}")
    if not find_keyword(job.title, rules["role_keywords"] + rules["dev_keywords"]):
        return Decision(Verdict.REJECT, "לא זוהה תחום סייבר או פיתוח בכותרת")

    student = find_keyword(job.title, rules["student_keywords"])
    junior = find_keyword(job.title, rules["junior_keywords"])

    place = place_of(job.location)
    known_place = re.sub(r"\(.*?\)", "", place).strip().lower() not in BROAD_PLACES
    good_place = find_keyword(place, rules["locations"])
    if known_place and not good_place:
        return Decision(Verdict.REJECT, f"מיקום לא מתאים: {place}")

    if not student and not junior:
        return Decision(Verdict.UNKNOWN, "רמה לא צוינה בכותרת")

    to_check = []
    if not good_place:
        to_check.append("מיקום")
    if not student and not find_keyword(job.title, rules["part_time_keywords"]):
        to_check.append("היקף משרה")
    if to_check:
        return Decision(Verdict.MAYBE, "לברר: " + ", ".join(to_check))
    return Decision(Verdict.MATCH, "רמה, תחום ומיקום מתאימים")
