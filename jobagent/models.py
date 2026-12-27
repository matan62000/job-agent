from dataclasses import dataclass, field
from enum import Enum


class Verdict(Enum):
    MATCH = "🟢"
    MAYBE = "🟡"
    UNKNOWN = "⚪"
    REJECT = "🔴"


@dataclass(frozen=True)
class Job:
    id: str
    title: str
    company: str = ""
    location: str = ""
    link: str = ""  # Empty for LinkedIn jobs.
    description: str = field(default="", compare=False, repr=False)
    employment: str = field(default="", compare=False)  # "Full Time Employee", if the site says so.

    @property
    def url(self) -> str:
        # LinkedIn links are built from the numeric ID, so a spoofed email cannot inject one.
        return self.link or f"https://www.linkedin.com/jobs/view/{self.id}/"

    @property
    def key(self) -> tuple[str, str]:
        """The same job on LinkedIn and on the company's site has the same key."""
        return self.company.strip().lower(), self.title.strip().lower()


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reason: str
