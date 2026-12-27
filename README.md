# Job Agent

[![tests](https://github.com/matan62000/job-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/matan62000/job-agent/actions/workflows/tests.yml)

A personal agent that looks for junior and student jobs in cybersecurity and software, and sends them to Telegram.

- Reads **LinkedIn job alert emails** from Gmail with read-only access. It never logs in to or scrapes LinkedIn.
- Reads **company job boards** that are published as structured data: Greenhouse, Lever, Ashby, Comeet
  and Elbit's career site. Sites that block automated access are left alone.
- Filters by field, level and location. When a title states no level, it looks for the years of experience in the description.
- Suggests which resume to send, by the keywords in `config.toml`.
- Sends each new job once, with buttons to track applications. It never applies on your behalf.
- Reminds you once, a week after applying, if no answer was recorded.

```
Gmail alerts ----+
                 +--> filter --> read description --> SQLite --> Telegram <--> buttons, commands
Company boards --+
```

| Mark | Meaning |
|---|---|
| 🟢 | Field, level and location match |
| 🟡 | Promising, but something needs checking, such as working hours |
| ⚪ | The required level could not be determined |

## Setup (Python 3.11+)

    pip install -r requirements.txt
    python -m jobagent.main --html tests/sample_alert.html --dry-run    # demo, needs no accounts

**Gmail:** create a Google Cloud project, enable the Gmail API, add yourself as a test user, create an OAuth
client of type "Desktop app" and save it here as `credentials.json`. Then run `python -m jobagent.main --login`.
In "Testing" mode Google ends the approval after 7 days; the agent reports it in Telegram.

**Telegram:** create a bot with @BotFather, send it a message and run `python -m jobagent.setup_telegram`.

**Companies, keywords and towns:** edit `config.toml`.

## Use

| Command | What it does |
|---|---|
| `python -m jobagent.main` | Check for new jobs and send them |
| `python -m jobagent.main --show-rejected` | Print everything, with the reason for each rejection; sends nothing |
| `python -m jobagent.bot --install` | Windows: listen for buttons now and at every sign-in |
| `python -m jobagent.bot` | Listen for buttons in this window |
| `python -m pytest` | Run the tests, without network access |

Run `jobagent.main` once a day with Task Scheduler or cron.

In Telegram:

| Command | What it does |
|---|---|
| `/scan` | Look for new jobs now |
| `/list` | Show the jobs you applied to |
| `/week` | Summary of the last 7 days; also sent once a week |
| `/skills` | Show how often each skill appears in the job descriptions |

## Security

- `credentials.json`, `token.json`, `.env` and `jobs.db` are ignored by git and must stay private.
- The Telegram token is kept out of error messages, and the bot obeys only its owner's chat.
- LinkedIn links are rebuilt from the numeric job ID, so a spoofed email cannot insert its own link.

Built with AI assistance.

## Copyright

© 2026 Matan Buhbut. All rights reserved.
