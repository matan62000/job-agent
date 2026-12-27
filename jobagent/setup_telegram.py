"""One-time setup: python -m jobagent.setup_telegram"""
import os
import re
from getpass import getpass
from pathlib import Path

from .telegram import call, send

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_env(path: Path = ENV_FILE) -> None:
    """Load KEY=VALUE lines; real environment variables win."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and value:
                os.environ.setdefault(key.strip(), value.strip())


def latest_private_chat(updates: list[dict]) -> dict | None:
    chats = [u["message"]["chat"] for u in updates if "message" in u]
    return next((c for c in reversed(chats) if c["type"] == "private"), None)


def main() -> None:
    token = getpass("Paste the bot token (nothing will be shown), then press Enter: ").strip()
    if not re.fullmatch(r"\d+:[\w-]+", token):
        raise SystemExit("That does not look like a bot token. Run again and paste with a right click.")
    chat = latest_private_chat(call(token, "getUpdates"))
    if chat is None:
        raise SystemExit("No message found. Open your bot in Telegram, send it 'hi', and run again.")
    # Anyone can message a bot, so confirm who will receive the digest.
    if input(f"Send the digest to {chat.get('first_name', 'unknown')}? [y/n] ").strip().lower() != "y":
        raise SystemExit("Cancelled. Send your bot a new message and run again.")
    send("🎉 הסוכן מחובר!", token, str(chat["id"]))
    fd = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"TELEGRAM_BOT_TOKEN={token}\nTELEGRAM_CHAT_ID={chat['id']}\n")
    print("Done. Check Telegram for the test message.")


if __name__ == "__main__":
    main()
