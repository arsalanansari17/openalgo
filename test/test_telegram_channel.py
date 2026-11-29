"""send_channel_sync: posting trade updates to a Telegram channel (fork-only, 2026-11-29)."""

import pytest

tas = pytest.importorskip("services.telegram_alert_service")


class _Resp:
    def __init__(self, status_code, text=""):
        self.status_code = status_code
        self.text = text


class _Client:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.payloads = []

    def post(self, url, json):
        self.payloads.append(dict(json))
        return self.responses.pop(0)


@pytest.fixture
def service(monkeypatch):
    svc = tas.TelegramAlertService()
    monkeypatch.setattr(svc, "_get_bot_token", lambda: "TOKEN")
    return svc


def test_posts_to_the_configured_channel(service, monkeypatch):
    client = _Client(_Resp(200))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "-1001234567890")
    assert service.send_channel_sync("Exited LAURUSLABS") is True
    assert client.payloads[0]["chat_id"] == "-1001234567890"
    assert client.payloads[0]["text"] == "Exited LAURUSLABS"


def test_no_channel_configured_sends_nothing(service, monkeypatch):
    client = _Client()
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.delenv("TELEGRAM_CHANNEL_ID", raising=False)
    assert service.send_channel_sync("x") is False
    assert client.payloads == []


def test_markdown_error_retries_as_plain_text(service, monkeypatch):
    # Symbols like NIFTY_01DEC carry underscores that break Markdown.
    client = _Client(_Resp(400, "Bad Request: can't parse entities"), _Resp(200))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "@skyshield_trades")
    assert service.send_channel_sync("a_b") is True
    assert "parse_mode" in client.payloads[0]
    assert "parse_mode" not in client.payloads[1]


def test_failure_is_not_queued_for_a_user(service, monkeypatch):
    # The retry queue is keyed by user id; a channel post must never land there.
    client = _Client(_Resp(403, "Forbidden: bot is not a member of the channel chat"))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "-100999")
    queued = []
    monkeypatch.setattr(tas, "add_notification", lambda *a, **k: queued.append(a))
    assert service.send_channel_sync("x") is False
    assert queued == []
