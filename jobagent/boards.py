"""Read jobs from the public APIs of recruiting systems (Greenhouse, Lever, Ashby)."""
import re
from concurrent.futures import ThreadPoolExecutor
from html import unescape

import requests
from bs4 import BeautifulSoup

from .models import Job

ISRAEL = re.compile(r"\bisrael\b|\bisr\b|tel[ -]aviv", re.I)


def _text(html: str) -> str:
    return BeautifulSoup(unescape(html or ""), "html.parser").get_text("\n")


def _greenhouse(data):
    for p in data["jobs"]:
        yield p["id"], p["title"], (p.get("location") or {}).get("name"), p["absolute_url"], _text(p.get("content"))


def _lever(data):
    for p in data:
        lists = "\n".join(x.get("text", "") + "\n" + _text(x.get("content")) for x in p.get("lists", []))
        body = "\n".join([p.get("descriptionPlain") or "", lists, p.get("additionalPlain") or ""])
        yield p["id"], p["text"], (p.get("categories") or {}).get("location"), p["hostedUrl"], body


def _ashby(data):
    for p in data["jobs"]:
        yield p["id"], p["title"], p.get("location"), p["jobUrl"], p.get("descriptionPlain") or ""


SYSTEMS = {
    "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true", _greenhouse),
    "lever": ("https://api.lever.co/v0/postings/{}?mode=json", _lever),
    "ashby": ("https://api.ashbyhq.com/posting-api/job-board/{}", _ashby),
}


def israeli_location(location: str | None) -> str | None:
    """Pick the Israeli part of 'Remote, Poland; Remote, Israel'; None if there is none."""
    return next((part.strip() for part in (location or "").split(";") if ISRAEL.search(part)), None)


def fetch_board(system: str, slug: str, company: str) -> list[Job] | None:
    """Return the company's jobs in Israel, or None if the board could not be read."""
    url, read = SYSTEMS[system]
    try:
        response = requests.get(url.format(slug), timeout=15)
        if not response.ok:
            return None
        return [Job(f"{system}-{id_}", title.strip(), company, place, link, text)
                for id_, title, location, link, text in read(response.json())
                if (place := israeli_location(location))]
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        return None  # One broken board must not stop the daily run.


def fetch_companies(companies: dict[str, str]) -> tuple[list[Job], list[str]]:
    """`companies` maps a name to 'system/slug'. Return the jobs and the names that failed."""
    def fetch(item):
        company, address = item
        return company, fetch_board(*address.split("/", 1), company)

    jobs, failed = [], []
    with ThreadPoolExecutor(8) as pool:
        for company, found in pool.map(fetch, companies.items()):
            if found is None:
                failed.append(company)
            else:
                jobs += found
    return jobs, failed
