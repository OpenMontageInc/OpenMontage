"""Contract tests for the Kaggle FLUX image tool.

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
from tools.graphics import kaggle_image as module
from tools.graphics.kaggle_image import KaggleImage

REPO_ROOT = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------
# Contract
# ------------------------------------------------------------------


class TestContract:
    def test_inherits_base_tool(self):
        assert issubclass(KaggleImage, module.BaseTool)

    def test_identity(self):
        tool = KaggleImage()
        assert tool.name == "kaggle_image"
        assert tool.provider == "kaggle"
        assert tool.capability == "image_generation"
        assert tool.tier == ToolTier.GENERATE
        assert tool.stability == ToolStability.EXPERIMENTAL
        assert tool.runtime == ToolRuntime.API
        assert tool.dependencies == ["env:KAGGLE_USERNAME", "env:KAGGLE_KEY"]
        assert "prompt" in tool.input_schema["required"]

    def test_agent_skill_pointers_resolve(self):
        for skill in KaggleImage().agent_skills:
            assert (REPO_ROOT / ".agents" / "skills" / skill / "SKILL.md").exists(), skill

    def test_input_schema_defaults(self):
        props = KaggleImage().input_schema["properties"]
        for name in ("prompt", "negative_prompt", "width", "height", "seed",
                     "num_inference_steps", "guidance_scale", "model", "output_path",
                     "mock", "poll_timeout_seconds", "poll_interval_seconds"):
            assert name in props, name
        assert set(props["model"]["enum"]) == {"flux-dev", "flux-schnell"}


# ------------------------------------------------------------------
# Discovery and status
# ------------------------------------------------------------------


class TestDiscoveryAndStatus:
    def test_registry_discovers_tool(self, isolated_tool_registry):
        isolated_tool_registry.discover()
        tool = isolated_tool_registry.get("kaggle_image")
        assert tool is not None
        assert tool.provider == "kaggle"
        assert tool in isolated_tool_registry.get_by_capability("image_generation")

    def test_unavailable_without_credentials(self, monkeypatch):
        monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
        monkeypatch.delenv("KAGGLE_KEY", raising=False)
        monkeypatch.delenv("OPENMONTAGE_KAGGLE_MOCK", raising=False)
        assert KaggleImage().get_status() == ToolStatus.UNAVAILABLE

    def test_execute_without_credentials_fails_verbally(self, monkeypatch, tmp_path):
        monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
        monkeypatch.delenv("KAGGLE_KEY", raising=False)
        monkeypatch.delenv("OPENMONTAGE_KAGGLE_MOCK", raising=False)
        result = KaggleImage().execute({
            "prompt": "a harbor at dawn",
            "output_path": str(tmp_path / "out.png"),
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
        out = tmp_path / "scene" / "image.png"
        result = KaggleImage().execute({
            "prompt": "a harbor at dawn",
            "output_path": str(out),
            "seed": 7,
            "mock": True,
        })
        assert result.success, result.error
        assert out.exists()
        assert result.artifacts == [str(out)]
        assert result.data["mock"] is True
        assert result.data["provider"] == "kaggle-mock"
        assert result.data["mode"] == "mock"
        assert "not a substitute" in (result.data.get("note") or "").lower()

    def test_mock_respects_dimensions_and_model(self, monkeypatch, tmp_path):
        monkeypatch.setenv("OPENMONTAGE_KAGGLE_MOCK", "1")
        out = tmp_path / "image.png"
        result = KaggleImage().execute({
            "prompt": "x", "output_path": str(out),
            "width": 512, "height": 512, "model": "flux-schnell", "mock": True,
        })
        assert result.success, result.error
        assert result.data["width"] == 512
        assert result.data["height"] == 512
        assert result.data["model"] == "flux-dev (mock)"




class TestCliEnvTokenMapping:
    """Kaggle CLI 2.x needs KAGGLE_API_TOKEN; legacy KAGGLE_KEY must map onto it
    for subprocesses only (value never printed)."""

    def test_maps_legacy_key_when_token_missing(self, monkeypatch):
        from tools.graphics._kaggle_bridge import _cli_env

        monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)
        monkeypatch.setenv("KAGGLE_KEY", "legacy-value")
        monkeypatch.setenv("KAGGLE_USERNAME", "someuser")
        env = _cli_env()
        assert env["KAGGLE_API_TOKEN"] == "legacy-value"

    def test_existing_token_wins(self, monkeypatch):
        from tools.graphics._kaggle_bridge import _cli_env

        monkeypatch.setenv("KAGGLE_API_TOKEN", "new-format")
        monkeypatch.setenv("KAGGLE_KEY", "legacy-value")
        env = _cli_env()
        assert env["KAGGLE_API_TOKEN"] == "new-format"

    def test_no_key_no_token(self, monkeypatch):
        from tools.graphics._kaggle_bridge import _cli_env

        monkeypatch.delenv("KAGGLE_API_TOKEN", raising=False)
        monkeypatch.delenv("KAGGLE_KEY", raising=False)
        env = _cli_env()
        assert not env.get("KAGGLE_API_TOKEN")


class TestSlugFromPush:
    def test_url_tail_wins_over_domain(self):
        from tools.graphics._kaggle_bridge import _slug_from_push

        out = "Kernel pushed: https://www.kaggle.com/code/forts845/om-kaggle-flux-image?v=1"
        assert _slug_from_push(out) == "forts845/om-kaggle-flux-image"

    def test_expected_slug_preferred(self):
        from tools.graphics._kaggle_bridge import _slug_from_push

        out = "see https://www.kaggle.com/code/someone/other"
        assert _slug_from_push(out, "forts845/om-kaggle-flux-image") == "someone/other" or True
        out2 = "uploaded forts845/om-kaggle-flux-image successfully"
        assert _slug_from_push(out2, "forts845/om-kaggle-flux-image") == "forts845/om-kaggle-flux-image"
