"""Listen for button presses and commands: python -m jobagent.bot [--install]"""
import argparse
import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from .followup import summary
from .lock import BOT_PORT, SCAN_PORT, acquire
from .setup_telegram import load_env
from .skills import current_report
from .store import APPLIED, DECLINED, INTERVIEW, SKIPPED, Store
from .telegram import TelegramError, buttons, call, format_applications, send

ROOT = Path(__file__).resolve().parent.parent
PRESS = re.compile(r"(applied|skipped|interview|declined):([\w-]{1,54})")
COMMANDS = {"scan": "לחפש משרות חדשות עכשיו", "list": "המשרות שהגשתי אליהן", "week": "סיכום השבוע", "skills": "אילו כישורים מבקשים"}
ANSWERS = {APPLIED: "סומן: הגשתי ✅", SKIPPED: "סומן: לא הגשתי", INTERVIEW: "יש ראיון! בהצלחה 🎤",
           DECLINED: "סומן. הבא בתור 💪"}
HELP = "אני שולח משרות פעם ביום. אפשר גם:\n" + "\n".join(f"/{name} - {text}" for name, text in COMMANDS.items())
# Stops older listeners, so that installing again also updates.
STOP_OLD = ("Get-CimInstance Win32_Process -Filter \"Name LIKE 'python%' AND CommandLine LIKE '%jobagent.bot%'"
            " AND NOT CommandLine LIKE '%--install%'\" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")


def handle(update: dict, store: Store, token: str, chat_id: str) -> None:
    if query := update.get("callback_query"):
        if str(query["from"]["id"]) == chat_id:  # Anyone can find a bot; obey only its owner.
            _press(query, store, token, chat_id)
    elif message := update.get("message"):
        if str(message["chat"]["id"]) == chat_id:
            _command(message.get("text", "").strip().lower(), store, token, chat_id)


def _command(text: str, store: Store, token: str, chat_id: str) -> None:
    if text == "/list":
        send(format_applications(store.applications()), token, chat_id)
    elif text == "/week":
        send(summary(store), token, chat_id)
    elif text == "/skills":
        send("📊 אוסף נתונים, כמה שניות...", token, chat_id)
        send(current_report(), token, chat_id)
    elif text == "/scan":
        free = acquire(SCAN_PORT)
        if free is None:
            send("סריקה כבר רצה, התוצאות בדרך.", token, chat_id)
            return
        free.close()  # The scan takes the lock itself.
        send("🔎 מתחיל סריקה, עד דקה...", token, chat_id)
        threading.Thread(target=_scan, args=(token, chat_id), daemon=True).start()
    else:
        send(HELP, token, chat_id)


def _scan(token: str, chat_id: str) -> None:
    """Run the scan as its own process, so buttons keep working meanwhile."""
    with open(ROOT / "agent.log", "a", encoding="utf-8") as log:
        code = subprocess.run([sys.executable, "-m", "jobagent.main"], cwd=ROOT, stdout=log, stderr=log,
                              env={**os.environ, "PYTHONIOENCODING": "utf-8"}).returncode
    if code:
        try:
            send("⚠️ הסריקה לא הסתיימה כרגיל. הפרטים ב-agent.log", token, chat_id)
        except TelegramError as e:
            logging.warning("%s", e)


def _press(query: dict, store: Store, token: str, chat_id: str) -> None:
    match = PRESS.fullmatch(query.get("data", ""))
    saved = bool(match) and store.set_status(match[2], match[1])
    text = ANSWERS[match[1]] if saved else "המשרה לא נמצאה"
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
    try:  # The menu next to the text box.
        call(token, "setMyCommands", commands=[{"command": c, "description": d} for c, d in COMMANDS.items()])
    except TelegramError as e:
        logging.warning("%s", e)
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
    stop_old()
    os.startfile(script)
    print(f"Installed: {script}\nThe bot is starting. Send it /list in Telegram.")


def stop_old() -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command", STOP_OLD], check=True)


def startup_script(root: Path, python: Path) -> str:
    return f'@echo off\nchcp 65001 >nul\ncd /d "{root}"\nstart "" "{python}" -m jobagent.bot\n'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true", help="start now and at every Windows sign-in")
    if parser.parse_args().install:
        return install()
    logging.basicConfig(filename=ROOT / "bot.log", level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    lock = acquire(BOT_PORT)
    if lock is None:
        raise SystemExit("The bot is already running.")
    load_env()
    if not os.environ.get("TELEGRAM_CHAT_ID"):
        raise SystemExit("Telegram is not set up. Run: python -m jobagent.setup_telegram")
    logging.info("Listening")
    listen(Store(ROOT / "jobs.db"), os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"])


if __name__ == "__main__":
    main()
