"""Find the description of a LinkedIn job on the company's own job board."""
import re
from functools import lru_cache

from .boards import fetch_board
from .models import Job

GUESSABLE = ("greenhouse", "lever", "ashby")  # Comeet addresses include a code.
SUFFIX = re.compile(r"\b(?:ltd|inc|group|israel)\b\.?", re.I)


def slugs(company: str) -> list[str]:
    """Guess the company's board name: 'Core Security' -> coresecurity, core-security."""
    name = SUFFIX.sub("", re.sub(r"\(.*?\)", "", company)).lower()
    words = re.findall(r"[a-z0-9]+", name)
    return list(dict.fromkeys(["".join(words), "-".join(words)])) if words else []


@lru_cache(maxsize=None)
def _board_jobs(company: str) -> tuple[Job, ...]:
    for slug in slugs(company):
        for system in GUESSABLE:
            if found := fetch_board(system, slug, company):
                return tuple(found)
    return ()


def find_description(job: Job) -> str | None:
    """The board name is a guess, so the title must match (and the job be in Israel)."""
    if job.description:
        return job.description
    title = re.findall(r"\w+", job.title.lower())
    return next((found.description for found in _board_jobs(job.company)
                 if re.findall(r"\w+", found.title.lower()) == title), None)
