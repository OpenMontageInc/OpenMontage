"""OpenAI shuts down its Speech API models on 2027-01-06 (issue #984)."""

from datetime import date

import pytest

from tools.audio.openai_tts import OpenAITTS
from tools.base_tool import ToolResult, ToolStatus
from tools.tool_registry import registry

SHUTDOWN = date(2027, 1, 6)


@pytest.fixture(autouse=True)
def openai_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)


@pytest.fixture
def api_calls(monkeypatch):
    calls = []

    def fake_generate(self, inputs):
        calls.append(inputs)
        return ToolResult(success=True, data={})

    monkeypatch.setattr(OpenAITTS, "_generate", fake_generate)
    return calls


def _set_today(monkeypatch, today):
    monkeypatch.setattr(
        OpenAITTS, "_today", staticmethod(lambda: today), raising=False
    )


def test_available_until_the_day_before_shutdown(monkeypatch, api_calls):
    _set_today(monkeypatch, date(2027, 1, 5))

    assert OpenAITTS().get_status() == ToolStatus.AVAILABLE
    assert OpenAITTS().execute({"text": "hi"}).success
    assert len(api_calls) == 1


@pytest.mark.parametrize(
    "model",
    [
        None,
        "tts-1",
        "tts-1-hd",
        "gpt-4o-mini-tts",
        "gpt-4o-mini-tts-2025-03-20",
        "gpt-4o-mini-tts-2025-12-15",
    ],
)
def test_retired_models_fail_without_an_api_call(monkeypatch, api_calls, model):
    _set_today(monkeypatch, SHUTDOWN)
    inputs = {"text": "hi", **({"model": model} if model else {})}

    result = OpenAITTS().execute(inputs)

    assert not result.success
    assert "2027-01-06" in result.error
    assert api_calls == []


def test_selector_stops_offering_openai_after_shutdown(monkeypatch, api_calls):
    _set_today(monkeypatch, SHUTDOWN)
    registry.discover()

    assert registry._tools["openai_tts"].get_status() == ToolStatus.UNAVAILABLE
    result = registry._tools["tts_selector"].execute(
        {"text": "hi", "allowed_providers": ["openai"]}
    )

    assert result.error == "No TTS provider available."
    assert api_calls == []


def test_custom_base_url_keeps_working_after_shutdown(monkeypatch, api_calls):
    _set_today(monkeypatch, SHUTDOWN)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:8080/v1")

    assert OpenAITTS().get_status() == ToolStatus.AVAILABLE
    assert OpenAITTS().execute({"text": "hi"}).success
    assert len(api_calls) == 1
