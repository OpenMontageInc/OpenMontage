"""Focused tests for the free Edge TTS tool.

No live calls: the edge_tts module is replaced by a fake. Covers registry
discovery, status, and execute() with and without subtitle output.
"""

import sys
import types
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tools.base_tool import ToolStatus
from tools.tool_registry import ToolRegistry
from tools.audio.edge_tts import EdgeTTS


class _FakeCommunicate:
    calls = []

    def __init__(self, **kwargs):
        _FakeCommunicate.calls.append(kwargs)

    async def save(self, path):
        Path(path).write_bytes(b"mp3")

    async def stream(self):
        yield {"type": "audio", "data": b"mp3"}
        yield {"type": "WordBoundary", "offset": 0, "duration": 5_000_000, "text": "Xin"}


class _FakeSubMaker:
    def __init__(self):
        self.words = []

    def feed(self, chunk):
        self.words.append(chunk["text"])

    def get_srt(self):
        return "1\n00:00:00,000 --> 00:00:00,500\n" + " ".join(self.words) + "\n"


@pytest.fixture
def fake_edge(monkeypatch):
    _FakeCommunicate.calls = []
    module = types.SimpleNamespace(Communicate=_FakeCommunicate, SubMaker=_FakeSubMaker)
    monkeypatch.setitem(sys.modules, "edge_tts", module)
    return module


def test_registry_discovers_edge_tts():
    registry = ToolRegistry()
    registry.discover()
    assert "edge_tts" in [t.name for t in registry.get_by_capability("tts")]


def test_status_unavailable_without_package(monkeypatch):
    monkeypatch.setitem(sys.modules, "edge_tts", None)
    assert EdgeTTS().get_status() == ToolStatus.UNAVAILABLE
    assert EdgeTTS().estimate_cost({"text": "hi"}) == 0.0


def test_execute_passes_voice_and_rate(fake_edge, tmp_path):
    out = tmp_path / "a.mp3"
    result = EdgeTTS().execute(
        {"text": "Xin chào", "voice": "vi-VN-HoaiMyNeural", "rate": "+10%", "output_path": str(out)}
    )
    assert result.success, result.error
    assert out.read_bytes() == b"mp3"
    call = _FakeCommunicate.calls[-1]
    assert call["voice"] == "vi-VN-HoaiMyNeural"
    assert call["rate"] == "+10%"
    assert result.data["voice"] == "vi-VN-HoaiMyNeural"


def test_execute_writes_subtitles(fake_edge, tmp_path):
    out, srt = tmp_path / "a.mp3", tmp_path / "a.srt"
    result = EdgeTTS().execute({"text": "Xin", "output_path": str(out), "subtitle_path": str(srt)})
    assert result.success, result.error
    assert out.read_bytes() == b"mp3"
    assert "Xin" in srt.read_text(encoding="utf-8")
    assert result.artifacts == [str(out), str(srt)]
