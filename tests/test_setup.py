import os

import pytest
import requests

from jobagent import setup_telegram as setup

UPDATES = [{"message": {"chat": {"id": 7, "type": "private", "first_name": "Me"}}},
           {"message": {"chat": {"id": -5, "type": "group"}}}, {"edited_message": {}}]


class Reply:
    ok = True

    def __init__(self, result):
        self.result = result

    def json(self):
        return {"ok": True, "result": self.result}


@pytest.mark.parametrize("answer, saved", [("y", True), ("n", False)])
def test_setup(monkeypatch, tmp_path, answer, saved):
    env, sent = tmp_path / ".env", []

    def post(url, json, **_):
        if url.endswith("getUpdates"):
            return Reply(UPDATES)
        sent.append(json["chat_id"])
        return Reply({})

    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(setup, "ENV_FILE", env)
    monkeypatch.setattr(setup, "getpass", lambda _: " 123:abc-DEF_ ")
    monkeypatch.setattr("builtins.input", lambda _: answer)
    if saved:
        setup.main()
        for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
            monkeypatch.setenv(key, "x")  # Restores the environment after the test.
            monkeypatch.delenv(key)
        setup.load_env(env)
        assert (os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]) == ("123:abc-DEF_", "7")
        assert sent == ["7"]
    else:
        with pytest.raises(SystemExit):
            setup.main()
        assert not env.exists() and not sent
