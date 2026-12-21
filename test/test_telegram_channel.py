"""send_channel_sync: posting trade updates to a Telegram channel (fork-only, 2026-11-29)."""

import pytest

tas = pytest.importorskip("services.telegram_alert_service")


class _Resp:
    def __init__(self, status_code, text="", message_id=None):
        self.status_code = status_code
        self.text = text
        self._message_id = message_id

    def json(self):
        if self._message_id is None:
            return {"ok": True, "result": {}}
        return {"ok": True, "result": {"message_id": self._message_id}}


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
    client = _Client(_Resp(200, message_id=41))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "-1001234567890")
    assert service.send_channel_sync("Sold ABC") == 41
    assert client.payloads[0]["chat_id"] == "-1001234567890"
    assert client.payloads[0]["text"] == "Sold ABC"


def test_no_channel_configured_sends_nothing(service, monkeypatch):
    client = _Client()
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.delenv("TELEGRAM_CHANNEL_ID", raising=False)
    assert service.send_channel_sync("x") is None
    assert client.payloads == []


def test_markdown_error_retries_as_plain_text(service, monkeypatch):
    # Symbols like NIFTY_01DEC carry underscores that break Markdown.
    client = _Client(_Resp(400, "Bad Request: can't parse entities"), _Resp(200, message_id=7))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "@skyshield_trades")
    assert service.send_channel_sync("a_b") == 7
    assert "parse_mode" in client.payloads[0]
    assert "parse_mode" not in client.payloads[1]


def test_failure_is_not_queued_for_a_user(service, monkeypatch):
    # The retry queue is keyed by user id; a channel post must never land there.
    client = _Client(_Resp(403, "Forbidden: bot is not a member of the channel chat"))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "-100999")
    queued = []
    monkeypatch.setattr(tas, "add_notification", lambda *a, **k: queued.append(a))
    assert service.send_channel_sync("x") is None
    assert queued == []


def test_reply_target_is_sent_and_a_missing_target_does_not_fail_the_post(service, monkeypatch):
    client = _Client(_Resp(200, message_id=52))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "-100999")
    assert service.send_channel_sync("Sold ABC", reply_to_message_id=41) == 52
    assert client.payloads[0]["reply_parameters"] == {
        "message_id": 41,
        "allow_sending_without_reply": True,
    }


def test_reply_target_survives_the_markdown_retry(service, monkeypatch):
    client = _Client(_Resp(400, "Bad Request: can't parse entities"), _Resp(200, message_id=9))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "-100999")
    assert service.send_channel_sync("a_b", reply_to_message_id=5) == 9
    assert "parse_mode" not in client.payloads[1]
    assert client.payloads[1]["reply_parameters"]["message_id"] == 5


def test_no_reply_field_without_a_target_and_junk_targets_are_ignored(service, monkeypatch):
    client = _Client(_Resp(200, message_id=1), _Resp(200, message_id=2), _Resp(200, message_id=3))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "-100999")
    service.send_channel_sync("x")
    service.send_channel_sync("x", reply_to_message_id=True)
    service.send_channel_sync("x", reply_to_message_id="41")
    assert all("reply_parameters" not in p for p in client.payloads)


def test_a_posted_message_without_an_id_still_counts_as_posted(service, monkeypatch):
    client = _Client(_Resp(200))
    monkeypatch.setattr(tas, "_http_client", client)
    monkeypatch.setenv("TELEGRAM_CHANNEL_ID", "-100999")
    assert service.send_channel_sync("x") == 0
