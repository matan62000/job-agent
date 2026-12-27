"""Listen for button presses and commands: python -m jobagent.bot [--install]"""
import argparse
import logging
import os
import re
import socket
import sys
import time
from pathlib import Path

from .setup_telegram import load_env
from .store import APPLIED, Store
from .telegram import TelegramError, buttons, call, format_applications, send

ROOT = Path(__file__).resolve().parent.parent
LOCK_PORT = 47811
PRESS = re.compile(r"(applied|skipped):([\w-]{1,54})")
HELP = "אני שולח משרות פעם ביום.\n/list מציג את המשרות שהגשת אליהן."


def handle(update: dict, store: Store, token: str, chat_id: str) -> None:
    if query := update.get("callback_query"):
        if str(query["from"]["id"]) == chat_id:  # Anyone can find a bot; obey only its owner.
            _press(query, store, token, chat_id)
    elif message := update.get("message"):
        if str(message["chat"]["id"]) == chat_id:
            is_list = message.get("text", "").strip().lower() == "/list"
            send(format_applications(store.applications()) if is_list else HELP, token, chat_id)


def _press(query: dict, store: Store, token: str, chat_id: str) -> None:
    match = PRESS.fullmatch(query.get("data", ""))
    saved = bool(match) and store.set_status(match[2], match[1])
    text = "המשרה לא נמצאה" if not saved else "סומן: הגשתי ✅" if match[1] == APPLIED else "סומן: לא הגשתי"
    try:
        call(token, "answerCallbackQuery", callback_query_id=query["id"], text=text)
    except TelegramError:
        pass  # Presses made while the computer was off are too old to answer, but are saved.
    if saved and "message" in query:
        try:
            call(token, "editMessageReplyMarkup", chat_id=chat_id,
                 message_id=query["message"]["message_id"], reply_markup=buttons(match[2], match[1]))
        except TelegramError:
            pass  # Pressing the marked button again changes nothing, which Telegram rejects.


def listen(store: Store, token: str, chat_id: str) -> None:
    offset = 0
    while True:
        try:
            # Telegram holds the request until something happens, up to `timeout` seconds.
            updates = call(token, "getUpdates", http_timeout=70, timeout=50, offset=offset)
        except TelegramError as e:
            logging.warning("%s; retrying", e)
            time.sleep(30)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            try:
                handle(update, store, token, chat_id)
            except Exception:
                logging.exception("Could not handle an update")


def install() -> None:
    """Start the listener now and whenever the user signs in to Windows."""
    if sys.platform != "win32":
        raise SystemExit("--install supports Windows only. Run: python -m jobagent.bot")
    windowless = Path(sys.executable).with_name("pythonw.exe")
    python = windowless if windowless.exists() else Path(sys.executable)
    script = Path(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup\job-agent-bot.bat")
    script.write_text(startup_script(ROOT, python), encoding="utf-8")
    os.startfile(script)
    print(f"Installed: {script}\nThe bot is starting. Send it /list in Telegram.")


def startup_script(root: Path, python: Path) -> str:
    return f'@echo off\nchcp 65001 >nul\ncd /d "{root}"\nstart "" "{python}" -m jobagent.bot\n'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true", help="start now and at every Windows sign-in")
    if parser.parse_args().install:
        return install()
    logging.basicConfig(filename=ROOT / "bot.log", level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))  # Only one listener may run at a time.
    except OSError:
        raise SystemExit("The bot is already running.")
    load_env()
    if not os.environ.get("TELEGRAM_CHAT_ID"):
        raise SystemExit("Telegram is not set up. Run: python -m jobagent.setup_telegram")
    logging.info("Listening")
    listen(Store(ROOT / "jobs.db"), os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"])


if __name__ == "__main__":
    main()
