"""Turn a LinkedIn job alert email (HTML) into Job objects."""
import re

from bs4 import BeautifulSoup

from .models import Job

JOB_LINK = re.compile(r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#]*-)?(\d+)")


def parse_jobs(html: str) -> list[Job]:
    soup = BeautifulSoup(html, "html.parser")
    links: dict[str, list] = {}
    for a in soup.find_all("a", href=True):
        if m := JOB_LINK.search(a["href"]):
            links.setdefault(m.group(1), []).append(a)

    jobs = []
    for job_id, anchors in links.items():
        # Logo links have no text; the first link with text is the title.
        title_link = next((a for a in anchors if a.get_text(strip=True)), None)
        if title_link is None:
            continue
        title = next(title_link.stripped_strings)
        company, location = _details(title_link, title, job_id)
        jobs.append(Job(job_id, title, company, location))
    return jobs


def _details(link, title: str, job_id: str) -> tuple[str, str]:
    """Look outward from the title for 'Company · Location'."""
    for node in [link, *link.parents]:
        ids = {m.group(1) for a in node.find_all("a", href=True)
               if (m := JOB_LINK.search(a["href"]))}
        if ids - {job_id}:
            break  # This container also holds another job.
        for text in node.stripped_strings:
            if text != title and "·" in text:
                company, location = text.split("·", 1)
                return company.strip(), location.strip()
    return "", ""
