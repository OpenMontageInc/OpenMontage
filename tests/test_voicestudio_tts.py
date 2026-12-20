"""Tests for tools/audio/tts_normalizer_vi.py and tools/audio/voicestudio_tts.py."""

from __future__ import annotations

import io
import json
import wave
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from tools.audio.tts_normalizer_vi import normalize_for_tts
from tools.audio.voicestudio_tts import VoiceStudioTTS
from tools.base_tool import ToolRuntime
from tools.tool_registry import ToolRegistry


def _make_wav_bytes(duration_sec: float = 0.25, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    n_frames = int(duration_sec * sample_rate)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return buf.getvalue()


class TestTTSNormalizerVi:
    def test_normalizes_percent_k_vnd(self) -> None:
        result = normalize_for_tts("Giảm 50% chỉ còn 100k VND")
        lowered = result.lower()
        assert "%" not in result
        assert "100k" not in lowered
        assert "vnd" not in lowered
        assert "năm mươi" in lowered
        assert "phần trăm" in lowered
        assert "một trăm" in lowered
        assert "nghìn" in lowered
        assert "đồng" in lowered

    def test_normalizes_units_and_numbers(self) -> None:
        result = normalize_for_tts("Thêm 250g bột và 15ml nước")
        lowered = result.lower()
        assert "250" not in result
        assert "15" not in result
        assert "gam" in lowered
        assert "mi li lít" in lowered or "mililít" in lowered

    def test_shorthand_currency_respects_word_boundary_before_d_words(self) -> None:
        assert normalize_for_tts("50k để mua") == "năm mươi nghìn để mua"
        assert normalize_for_tts("100k đi ăn") == "một trăm nghìn đi ăn"


class TestVoiceStudioTTSWireContract:
    def test_tool_contract_attributes(self) -> None:
        tool = VoiceStudioTTS()
        assert tool.name == "voicestudio_tts"
        assert tool.capability == "tts"
        assert tool.provider == "voicestudio"
        assert tool.runtime == ToolRuntime.LOCAL
        assert tool.agent_skills == []
        assert tool.estimate_cost({"text": "xin chào"}) == 0.0

    def test_get_profiles_sends_no_authorization_header(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured_headers: list[dict[str, Any]] = []

        def fake_get(url: str, **kwargs: Any) -> MagicMock:
            captured_headers.append(dict(kwargs.get("headers") or {}))
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = [
                {"id": "prof-1", "name": "Sample-Vi", "kind": "clone", "ref_text": "xin chào"}
            ]
            resp.raise_for_status.return_value = None
            return resp

        monkeypatch.setattr("tools.audio.voicestudio_tts.requests.get", fake_get)
        tool = VoiceStudioTTS(base_url="http://127.0.0.1:3900")
        ok, msg = tool.check_ready()
        assert ok is True
        assert msg == "ok"
        assert len(captured_headers) == 1
        assert "authorization" not in {k.lower() for k in captured_headers[0]}

    def test_rejects_design_profile_loudly(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_get(url: str, **kwargs: Any) -> MagicMock:
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = [
                {"id": "prof-design", "name": "DesignVoice", "kind": "design"}
            ]
            resp.raise_for_status.return_value = None
            return resp

        monkeypatch.setattr("tools.audio.voicestudio_tts.requests.get", fake_get)
        tool = VoiceStudioTTS(base_url="http://127.0.0.1:3900")
        with pytest.raises(ValueError, match="design"):
            tool.ensure_clone_voice_profile("DesignVoice")

    def test_auto_registers_missing_clone_profile_from_catalog(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        voices_dir = tmp_path / "voices"
        voices_dir.mkdir()
        ref_wav = voices_dir / "sample_vi_ref.wav"
        ref_wav.write_bytes(_make_wav_bytes())
        catalog = {
            "voices": {
                "Sample-Vi": {
                    "kind": "clone",
                    "ref_audio": "sample_vi_ref.wav",
                    "ref_text": "Xin chào mọi người",
                }
            }
        }
        (voices_dir / "voice_catalog.json").write_text(json.dumps(catalog), encoding="utf-8")

        def fake_get(url: str, **kwargs: Any) -> MagicMock:
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = []
            resp.raise_for_status.return_value = None
            return resp

        posted: dict[str, Any] = {}

        def fake_post(url: str, **kwargs: Any) -> MagicMock:
            posted["url"] = url
            posted["data"] = kwargs.get("data")
            posted["files"] = kwargs.get("files")
            posted["headers"] = dict(kwargs.get("headers") or {})
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = {"id": "prof-clone-42"}
            resp.raise_for_status.return_value = None
            return resp

        monkeypatch.setattr("tools.audio.voicestudio_tts.requests.get", fake_get)
        monkeypatch.setattr("tools.audio.voicestudio_tts.requests.post", fake_post)

        tool = VoiceStudioTTS(base_url="http://127.0.0.1:3900", voices_dir=voices_dir)
        profile_id = tool.ensure_clone_voice_profile("Sample-Vi")

        assert profile_id == "prof-clone-42"
        assert posted["url"] == "http://127.0.0.1:3900/profiles"
        assert posted["data"] == {
            "name": "Sample-Vi",
            "kind": "clone",
            "ref_text": "Xin chào mọi người",
        }
        assert "ref_audio" in posted["files"]
        assert "authorization" not in {k.lower() for k in posted["headers"]}

    def test_execute_posts_speech_validates_wav_and_flushes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        wav_bytes = _make_wav_bytes(0.5)
        calls: list[tuple[str, Any]] = []

        def fake_get(url: str, **kwargs: Any) -> MagicMock:
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = [
                {"id": "prof-qt", "name": "Quang-Toan", "kind": "clone", "ref_text": "Xin chào"}
            ]
            resp.raise_for_status.return_value = None
            return resp

        def fake_post(url: str, **kwargs: Any) -> MagicMock:
            calls.append((url, kwargs.get("json")))
            resp = MagicMock()
            resp.status_code = 200
            if url.endswith("/v1/audio/speech"):
                resp.content = wav_bytes
            else:
                resp.content = b"{}"
            resp.raise_for_status.return_value = None
            return resp

        monkeypatch.setattr("tools.audio.voicestudio_tts.requests.get", fake_get)
        monkeypatch.setattr("tools.audio.voicestudio_tts.requests.post", fake_post)

        out_path = tmp_path / "out" / "voice.wav"
        tool = VoiceStudioTTS(base_url="http://127.0.0.1:3900")
        result = tool.execute(
            {
                "text": "Giảm 50% ngay hôm nay",
                "output_path": str(out_path),
                "voice": "Quang-Toan",
                "language": "vi",
                "num_step": 32,
                "flush_after": True,
            }
        )

        assert result.success is True, result.error
        assert result.cost_usd == 0.0
        assert out_path.is_file()
        with wave.open(str(out_path), "rb") as wf:
            assert wf.getnframes() > 0

        speech_call = [c for c in calls if c[0].endswith("/v1/audio/speech")]
        assert len(speech_call) == 1
        payload = speech_call[0][1]
        assert payload == {
            "model": "omnivoice",
            "voice": "prof-qt",
            "input": normalize_for_tts("Giảm 50% ngay hôm nay"),
            "response_format": "wav",
            "language": "vi",
            "num_step": 32,
        }

        flush_calls = [c for c in calls if c[0].endswith("/system/flush-memory")]
        assert len(flush_calls) == 1
        assert result.data["metadata"]["device"] == "local_gpu_or_cpu"
        assert result.data["metadata"]["compute_duration_sec"] >= 0.0

    def test_port_3900_down_returns_5_step_blocker_without_auto_fallback(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import requests as req

        def fake_get(url: str, **kwargs: Any) -> MagicMock:
            raise req.ConnectionError("Connection refused on 127.0.0.1:3900")

        piper_called = False

        def forbid_piper(*args: Any, **kwargs: Any) -> None:
            nonlocal piper_called
            piper_called = True
            raise AssertionError("Must NEVER auto-call piper_tts")

        monkeypatch.setattr("tools.audio.voicestudio_tts.requests.get", fake_get)
        monkeypatch.setattr("tools.audio.piper_tts.PiperTTS.execute", forbid_piper)

        tool = VoiceStudioTTS(base_url="http://127.0.0.1:3900")
        result = tool.execute(
            {
                "text": "Xin chào",
                "output_path": str(tmp_path / "voice.wav"),
            }
        )

        assert result.success is False
        assert piper_called is False
        err = result.error or ""
        assert "VoiceStudio" in err
        assert "piper_tts" in err
        assert "1." in err and "2." in err and "3." in err and "4." in err and "5." in err

    def test_missing_output_path_returns_tool_result_failure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fake_get(url: str, **kwargs: Any) -> MagicMock:
            resp = MagicMock()
            resp.status_code = 200
            resp.json.return_value = [{"id": "prof-qt", "name": "Quang-Toan", "kind": "clone"}]
            resp.raise_for_status.return_value = None
            return resp

        monkeypatch.setattr("tools.audio.voicestudio_tts.requests.get", fake_get)
        tool = VoiceStudioTTS(base_url="http://127.0.0.1:3900")
        result = tool.execute({"text": "Xin chào"})
        assert result.success is False
        assert "output_path" in (result.error or "")

    def test_registry_discovers_voicestudio_tts_in_provider_menu(self) -> None:
        reg = ToolRegistry()
        reg.discover()
        tts_tools = reg.get_by_capability("tts")
        assert any(t.name == "voicestudio_tts" for t in tts_tools)
        menu = reg.provider_menu()
        assert "tts" in menu
        all_entries = menu["tts"]["available"] + menu["tts"]["unavailable"]
        assert any(entry["name"] == "voicestudio_tts" for entry in all_entries)
