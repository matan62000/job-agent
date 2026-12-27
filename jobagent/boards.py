"""Read jobs that companies publish as structured data on public job boards."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from html import unescape

import requests
from bs4 import BeautifulSoup

from .models import Job

ISRAEL = re.compile(r"\bisrael\b|\bisr\b|tel[ -]aviv", re.I)


def _text(html: str | None) -> str:
    return BeautifulSoup(unescape(html or ""), "html.parser").get_text("\n")


# Each reader yields: id, title, location, link, description, employment type.

def _greenhouse(response):
    for p in response.json()["jobs"]:
        yield p["id"], p["title"], (p.get("location") or {}).get("name"), p["absolute_url"], _text(p.get("content")), ""


def _lever(response):
    for p in response.json():
        lists = "\n".join(x.get("text", "") + "\n" + _text(x.get("content")) for x in p.get("lists", []))
        body = "\n".join([p.get("descriptionPlain") or "", lists, p.get("additionalPlain") or ""])
        categories = p.get("categories") or {}
        yield p["id"], p["text"], categories.get("location"), p["hostedUrl"], body, categories.get("commitment")


def _ashby(response):
    for p in response.json()["jobs"]:
        yield p["id"], p["title"], p.get("location"), p["jobUrl"], p.get("descriptionPlain"), p.get("employmentType")


def _comeet(response):
    """The public page holds its positions as JSON inside a script."""
    start = re.search(r"COMPANY_POSITIONS_DATA\s*=\s*", response.text).end()
    for p in json.JSONDecoder().raw_decode(response.text, start)[0]:
        place = p.get("location") or {}
        country = "Israel" if place.get("country") == "IL" else place.get("country") or ""
        remote = " (Remote)" if p.get("workplace_type") == "Remote" else ""
        details = (p.get("custom_fields") or {}).get("details") or []
        body = "\n".join([f"Experience level: {p.get('experience_level')}",
                          *(f"{d.get('name')}\n{_text(d.get('value'))}" for d in details)])
        city = place.get("city") or ""
        yield (p["uid"], p["name"], (f"{city}, " if city else "") + country + remote,
               p["url_comeet_hosted_page"], body, p.get("employment_type"))


def _elbit(response):
    """Elbit's own site publishes all its jobs in one file. It names an area, not a town."""
    for p in response.json():
        body = "\n".join(_text(p.get(key)) for key in ("description", "requirements", "skills"))
        yield (p["jobId"], p["jobTitle"], f"{p.get('area') or 'Israel'}, Israel",
               f"https://elbitsystemscareer.com/job/?jid={p['jobId']}", body, "")


SYSTEMS = {
    "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true", _greenhouse),
    "lever": ("https://api.lever.co/v0/postings/{}?mode=json", _lever),
    "ashby": ("https://api.ashbyhq.com/posting-api/job-board/{}", _ashby),
    "comeet": ("https://www.comeet.com/jobs/{}", _comeet),
    "elbit": ("https://elbitsystemscareer.com/cron/{}", _elbit),
}


def israeli_location(location: str | None) -> str | None:
    """Pick the Israeli part of 'Remote, Poland; Remote, Israel'; None if there is none."""
    return next((part.strip() for part in (location or "").split(";") if ISRAEL.search(part)), None)


def fetch_board(system: str, slug: str, company: str) -> list[Job] | None:
    """Return the company's jobs in Israel, or None if the board could not be read."""
    url, read = SYSTEMS[system]
    try:
        response = requests.get(url.format(slug), timeout=20)
        if not response.ok:
            return None
        return [Job(f"{system}-{str(id_).replace('.', '_')}", title.strip(), company, place, link, text or "", hours or "")
                for id_, title, location, link, text, hours in read(response)
                if (place := israeli_location(location))]
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        return None  # One broken board must not stop the daily run.


def fetch_companies(companies: dict[str, str]) -> tuple[list[Job], list[str]]:
    """`companies` maps a name to 'system/board'. Return the jobs and the names that failed."""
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
