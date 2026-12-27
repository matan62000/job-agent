"""Count which skills employers ask for: python -m jobagent.skills"""
import re
import tomllib
from collections import Counter
from html import escape, unescape
from pathlib import Path

from .boards import fetch_companies
from .filters import find_keyword
from .models import Job

CONFIG = Path(__file__).resolve().parent.parent / "config.toml"
TOP = 12


def skills_in(text: str, skills: dict[str, list[str]]) -> set[str]:
    """Case matters here: 'React' is a skill, 'react to incidents' is not."""
    return {name for name, words in skills.items()
            if any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text) for word in words)}


def report(jobs: list[Job], config: dict) -> str:
    """Compare security and software jobs of every level, by share of descriptions."""
    rules, groups = config["filters"], {"סייבר": [], "פיתוח": []}
    for job in jobs:
        if not job.description:
            continue
        if find_keyword(job.title, rules["role_keywords"]):
            groups["סייבר"].append(job)
        elif find_keyword(job.title, rules["dev_keywords"]):
            groups["פיתוח"].append(job)

    text = "📊 <b>מה המעסיקים מבקשים</b>\nכל הרמות, רק מהחברות שברשימה"
    for name, group in groups.items():
        counts = Counter(skill for job in group for skill in skills_in(job.description, config["skills"]))
        text += f"\n\n<b>{name}</b> ({len(group)} משרות)"
        for skill, count in counts.most_common(TOP):
            text += f"\n{count / len(group):.0%} {escape(skill)}"
    return text


def current_report() -> str:
    config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    return report(fetch_companies(config["companies"])[0], config)


if __name__ == "__main__":
    print(unescape(re.sub(r"</?b>", "", current_report())))
