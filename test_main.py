"""Tests for main.py — the DNotifier client is mocked, no network is used."""

import pytest

import main
from main import Config, ask_ai, load_config, send_realtime


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in (
        "DNOTIFIER_APP_ID",
        "DNOTIFIER_SECRET",
        "DNOTIFIER_USER_ID",
        "DNOTIFIER_RECEIVER_ID",
        "DNOTIFIER_MESSAGE",
    ):
        monkeypatch.delenv(key, raising=False)


def test_load_config_missing_keys_raises():
    with pytest.raises(ValueError, match="DNOTIFIER_APP_ID"):
        load_config()


def test_load_config_reads_env(monkeypatch):
    monkeypatch.setenv("DNOTIFIER_APP_ID", "app-123")
    monkeypatch.setenv("DNOTIFIER_SECRET", "secret-123")
    monkeypatch.setenv("DNOTIFIER_USER_ID", "user-shaloom")
    config = load_config()
    assert config == Config(
        app_id="app-123",
        secret="secret-123",
        user_id="user-shaloom",
    )


class FakeNotifier:
    """Minimal stand-in for dnotifier.DNotifier."""

    def __init__(self, ai_enabled=True):
        self.ai_enabled = ai_enabled
        self.sent = []
        self.asked = []

    async def send(self, sender_id, data, receiver_id=None, **kwargs):
        self.sent.append({"sender_id": sender_id, "receiver_id": receiver_id, "data": data})

    async def send_ai(self, sender_id, message=None, **kwargs):
        self.asked.append({"sender_id": sender_id, "message": message})
        return {"data": {"content": "mock answer"}}


@pytest.mark.asyncio
async def test_send_realtime_calls_send_with_receiver():
    notifier = FakeNotifier()
    config = Config(app_id="a", secret="s", user_id="user-alice", receiver_id="user-bob")
    await send_realtime(notifier, config, "Hello!")
    assert notifier.sent == [
        {
            "sender_id": "user-alice",
            "receiver_id": "user-bob",
            "data": {"type": "text", "text": "Hello!"},
        }
    ]


@pytest.mark.asyncio
async def test_ask_ai_returns_response():
    notifier = FakeNotifier()
    config = Config(app_id="a", secret="s")
    response = await ask_ai(notifier, config, "Hi?")
    assert response == {"data": {"content": "mock answer"}}
    assert notifier.asked[0]["message"] == {"text": "Hi?"}


@pytest.mark.asyncio
async def test_ask_ai_requires_ai_enabled():
    notifier = FakeNotifier(ai_enabled=False)
    with pytest.raises(RuntimeError, match="AI is not enabled"):
        await ask_ai(notifier, Config(app_id="a", secret="s"), "Hi?")


@pytest.mark.asyncio
async def test_main_missing_config_returns_2(monkeypatch):
    assert await main.main([]) == 2
