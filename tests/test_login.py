import sys

import pytest
from google.auth.exceptions import RefreshError

from jobagent import gmail_source, main


class Expired:
    valid, expired, refresh_token = False, True, "x"

    def refresh(self, _):
        raise RefreshError("invalid_grant")


@pytest.mark.parametrize("flags, messages", [([], 1), (["--dry-run"], 0)])
def test_expired_login_is_reported(monkeypatch, tmp_path, flags, messages):
    (tmp_path / "token.json").write_text("{}")
    (tmp_path / "config.toml").write_text('[gmail]\nquery = "q"\n[filters]\n')
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "load_env", lambda: None)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setattr(gmail_source.Credentials, "from_authorized_user_file", lambda *_: Expired())
    sent = []
    monkeypatch.setattr(main, "send", lambda *a: sent.append(a))
    monkeypatch.setattr(sys, "argv", ["main", *flags])
    with pytest.raises(SystemExit, match="--login"):
        main.main()
    assert sum("--login" in text for text, *_ in sent) == messages


def test_login_saves_token(monkeypatch, tmp_path):
    class Flow:
        def run_local_server(self, port):
            return type("C", (), {"to_json": lambda self: "NEW"})()

    monkeypatch.setattr(gmail_source.InstalledAppFlow, "from_client_secrets_file", lambda *_: Flow())
    gmail_source.login(tmp_path)
    assert (tmp_path / "token.json").read_text() == "NEW"
