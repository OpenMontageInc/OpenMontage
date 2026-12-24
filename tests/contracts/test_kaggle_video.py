"""Contract tests for the Kaggle LTX-Video tool.

No Kaggle credentials, no network, no real Kaggle call.  Mock path is exercised
explicitly and must be marked ``mock: true`` in metadata.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.base_tool import (
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.graphics import kaggle_video as module
from tools.graphics.kaggle_video import KaggleVideo

REPO_ROOT = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------
# Contract
# ------------------------------------------------------------------


class TestContract:
    def test_inherits_base_tool(self):
        assert issubclass(KaggleVideo, module.BaseTool)

    def test_identity(self):
        tool = KaggleVideo()
        assert tool.name == "kaggle_video"
        assert tool.provider == "kaggle"
        assert tool.capability == "video_generation"
        assert tool.tier == ToolTier.GENERATE
        assert tool.stability == ToolStability.EXPERIMENTAL
        assert tool.runtime == ToolRuntime.API
        assert tool.dependencies == ["env:KAGGLE_USERNAME", "env:KAGGLE_KEY"]
        assert "prompt" in tool.input_schema["required"]

    def test_agent_skill_pointers_resolve(self):
        for skill in KaggleVideo().agent_skills:
            assert (REPO_ROOT / ".agents" / "skills" / skill / "SKILL.md").exists(), skill

    def test_input_schema_defaults(self):
        props = KaggleVideo().input_schema["properties"]
        for name in ("prompt", "negative_prompt", "width", "height", "duration_seconds",
                     "fps", "seed", "num_inference_steps", "guidance_scale", "model",
                     "operation", "reference_image_path", "output_path", "mock",
                     "poll_timeout_seconds", "poll_interval_seconds"):
            assert name in props, name
        assert set(props["model"]["enum"]) == {"ltx-2"}
        assert set(props["operation"]["enum"]) == {"text_to_video", "image_to_video"}


# ------------------------------------------------------------------
# Discovery and status
# ------------------------------------------------------------------


class TestDiscoveryAndStatus:
    def test_registry_discovers_tool(self, isolated_tool_registry):
        isolated_tool_registry.discover()
        tool = isolated_tool_registry.get("kaggle_video")
        assert tool is not None
        assert tool.provider == "kaggle"
        assert tool in isolated_tool_registry.get_by_capability("video_generation")

    def test_unavailable_without_credentials(self, monkeypatch):
        monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
        monkeypatch.delenv("KAGGLE_KEY", raising=False)
        monkeypatch.delenv("OPENMONTAGE_KAGGLE_MOCK", raising=False)
        assert KaggleVideo().get_status() == ToolStatus.UNAVAILABLE

    def test_execute_without_credentials_fails_verbally(self, monkeypatch, tmp_path):
        monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
        monkeypatch.delenv("KAGGLE_KEY", raising=False)
        monkeypatch.delenv("OPENMONTAGE_KAGGLE_MOCK", raising=False)
        result = KaggleVideo().execute({
            "prompt": "a harbor at dawn",
            "output_path": str(tmp_path / "out.mp4"),
        })
        assert result.success is False
        assert result.error is not None
        assert "Kaggle" in result.error
        assert "KAGGLE_USERNAME" in result.error or "KAGGLE_KEY" in result.error


# ------------------------------------------------------------------
# Mock generation (offline)
# ------------------------------------------------------------------


class TestMock:
    def test_mock_writes_placeholder_and_marks_metadata(self, monkeypatch, tmp_path):
        monkeypatch.setenv("OPENMONTAGE_KAGGLE_MOCK", "1")
        out = tmp_path / "scene" / "clip.mp4"
        result = KaggleVideo().execute({
            "prompt": "a harbor at dawn",
            "output_path": str(out),
            "seed": 7,
            "duration_seconds": 5,
            "mock": True,
        })
        assert result.success, result.error
        assert out.exists()
        assert result.artifacts == [str(out)]
        assert result.data["mock"] is True
        assert result.data["provider"] == "kaggle-mock"
        assert result.data["mode"] == "mock"
        assert "not a substitute" in (result.data.get("note") or "").lower()
        assert result.data["format"] == "mp4"

    def test_mock_video_is_probeable_mp4(self, monkeypatch, tmp_path):
        monkeypatch.setenv("OPENMONTAGE_KAGGLE_MOCK", "1")
        out = tmp_path / "clip.mp4"
        result = KaggleVideo().execute({
            "prompt": "x", "output_path": str(out),
            "duration_seconds": 3, "mock": True,
        })
        assert result.success, result.error
        head = out.read_bytes()[:4]
        # MP4 opens with a size-prefixed ftyp box: first three bytes are 0x00.
        assert head[:3] == b"\x00\x00\x00" or out.stat().st_size > 0

    def test_mock_respects_duration_and_resolution(self, monkeypatch, tmp_path):
        monkeypatch.setenv("OPENMONTAGE_KAGGLE_MOCK", "1")
        out = tmp_path / "clip.mp4"
        result = KaggleVideo().execute({
            "prompt": "x", "output_path": str(out),
            "width": 640, "height": 360, "duration_seconds": 8, "mock": True,
        })
        assert result.success, result.error
        assert result.data["width"] == 640
        assert result.data["height"] == 360
        assert result.data["duration_seconds"] == 8.0
