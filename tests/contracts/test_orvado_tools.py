"""Contract, catalog, routing, and validation tests for the Orvado gateway."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

from tools import orvado_client
from tools.base_tool import (
    BaseTool,
    ExecutionMode,
    ResumeSupport,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.graphics.image_selector import ImageSelector
from tools.graphics.orvado_image import OrvadoImage
from tools.orvado_models import IMAGE_MODELS, VIDEO_MODELS
from tools.provider_pricing import PriceQuoteRequired
from tools.provider_routing import filter_explicit_route
from tools.video.orvado_video import OrvadoVideo
from tools.video.video_selector import VideoSelector

TOOLS = [OrvadoImage, OrvadoVideo]
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


@pytest.fixture(autouse=True)
def _clear_orvado_env(monkeypatch):
    for key in orvado_client.ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv(orvado_client.BASE_URL_ENV_KEY, raising=False)


@pytest.mark.parametrize("cls", TOOLS, ids=lambda cls: cls.name)
class TestOrvadoContract:
    def test_contract_identity(self, cls):
        tool = cls()
        assert issubclass(cls, BaseTool)
        assert tool.provider == "orvado"
        assert tool.hosting_provider == "orvado"
        assert tool.tier == ToolTier.GENERATE
        assert tool.stability == ToolStability.BETA
        assert tool.runtime == ToolRuntime.API
        assert tool.execution_mode == ExecutionMode.SYNC
        assert tool.retry_policy.max_retries == 0
        assert "prompt" in tool.input_schema["required"]
        assert "orvado" in tool.agent_skills
        assert "env:ORVADO_API_KEY" in tool.dependencies

    def test_status_with_and_without_key(self, cls, monkeypatch):
        assert cls().get_status() == ToolStatus.UNAVAILABLE
        monkeypatch.setenv("ORVADO_API_KEY", "   ")
        assert cls().get_status() == ToolStatus.UNAVAILABLE
        monkeypatch.setenv("ORVADO_API_KEY", "orvado-test-key")
        assert cls().get_status() == ToolStatus.AVAILABLE

    def test_no_key_fails_before_network(self, cls):
        result = cls().execute({"prompt": "test prompt"})
        assert result.success is False
        assert result.cost_usd == 0.0
        assert "ORVADO_API_KEY" in (result.error or "")

    def test_discovery_metadata_contains_catalog(self, cls):
        info = cls().get_info()
        assert info["model_catalog"]
        assert info["provider_matrix"]
        assert info["pricing_url"] == "https://orvado.dev/v1/pricing"

    def test_network_guard_blocks_paid_call(self, cls, monkeypatch, tmp_path):
        monkeypatch.setenv("ORVADO_API_KEY", "orvado-fake-key-must-not-hit-network")
        suffix = "mp4" if cls is OrvadoVideo else "png"
        result = cls().execute(
            {
                "prompt": "must never reach network",
                "output_path": str(tmp_path / f"blocked.{suffix}"),
            }
        )
        assert result.success is False
        assert result.cost_usd == 0.0


def test_orvado_video_supports_checkpoint_resume_and_omits_image_url_from_schema():
    tool = OrvadoVideo()
    assert tool.resume_support == ResumeSupport.FROM_CHECKPOINT
    # Advertising image_url would make video_selector attempt a fal upload for local frames.
    assert "image_url" not in tool.input_schema["properties"]
    assert "reference_image_url" in tool.input_schema["properties"]


def test_lazy_imports_requests(monkeypatch):
    for mod in (
        "tools.orvado_client",
        "tools.video.orvado_video",
        "tools.graphics.orvado_image",
    ):
        sys.modules.pop(mod, None)
    monkeypatch.setitem(sys.modules, "requests", None)
    importlib.import_module("tools.orvado_client")
    importlib.import_module("tools.video.orvado_video")
    importlib.import_module("tools.graphics.orvado_image")


def test_layer3_skill_exists_and_avoids_disallowed_claims():
    skill = PROJECT_ROOT / ".agents" / "skills" / "orvado" / "SKILL.md"
    assert skill.exists()
    content = skill.read_text(encoding="utf-8")
    assert "ORVADO_API_KEY" in content
    lowered = content.lower()
    assert "pay only for results" not in lowered
    assert "failed generations are free" not in lowered


def test_registry_discovers_orvado_tools_and_setup_offers(
    isolated_tool_registry, monkeypatch
):
    isolated_tool_registry.discover()
    assert isolated_tool_registry.get("orvado_video") is not None
    assert isolated_tool_registry.get("orvado_image") is not None

    summary_unset = isolated_tool_registry.provider_menu_summary()
    offer_tools = {o["tool"] for o in summary_unset["setup_offers"]}
    assert "orvado_video" in offer_tools
    assert "orvado_image" in offer_tools
    for cap in ("video_generation", "image_generation"):
        entry = next(
            c for c in summary_unset["capabilities"] if c["capability"] == cap
        )
        assert "orvado" in entry["unavailable_providers"]
        assert "orvado" not in entry["available_providers"]

    monkeypatch.setenv("ORVADO_API_KEY", "orvado-test-key")
    summary_set = isolated_tool_registry.provider_menu_summary()
    for cap in ("video_generation", "image_generation"):
        entry = next(c for c in summary_set["capabilities"] if c["capability"] == cap)
        assert "orvado" in entry["available_providers"]
        assert "orvado" not in entry["unavailable_providers"]


def test_selector_routing_for_orvado_video_and_image():
    video_selector = VideoSelector()
    video_providers = video_selector._providers()
    by_model = video_selector._filter_candidates(
        {"model": "kling-4.0", "operation": "text_to_video", "prompt": "p"},
        video_providers,
    )
    assert [t.name for t in by_model] == ["orvado_video"]

    by_host = filter_explicit_route(
        {"hosting_provider": "orvado", "operation": "reference_to_video"},
        video_providers,
    )
    assert [t.name for t in by_host] == ["orvado_video"]

    image_selector = ImageSelector()
    image_providers = image_selector._providers()
    by_image_model = image_selector._filter_candidates(
        {"model": "nano-banana-3", "prompt": "p"},
        image_providers,
    )
    assert [t.name for t in by_image_model] == ["orvado_image"]

    by_image_host = image_selector._filter_candidates(
        {"model": "gpt-image-2.6-sunburst", "hosting_provider": "orvado", "prompt": "p"},
        image_providers,
    )
    assert [t.name for t in by_image_host] == ["orvado_image"]


class TestVideoCatalogAndValidation:
    def test_live_video_catalog_count_and_models(self):
        assert len(VIDEO_MODELS) == 18
        for expected in (
            "kling-4.0",
            "kling-4.0-flash",
            "kling-4.5-preview",
            "kling-4.5-multi",
            "seedance-2.6",
            "seedance-2.6-flash",
            "seedance-2.5",
            "seedance-2.0",
            "magi-2",
            "runway-gen-4.5",
            "runway-gen-4-turbo",
        ):
            assert expected in VIDEO_MODELS

    def test_build_request_text_and_multimodal_payloads(self):
        tool = OrvadoVideo()
        model, op, body, has_vin = tool._build_request(
            {
                "prompt": "ocean waves at dawn",
                "model": "kling-4.0",
                "duration": 8,
                "resolution": "1080P",
                "aspect_ratio": "16:9",
            }
        )
        assert (model, op, has_vin) == ("kling-4.0", "text_to_video", False)
        assert body == {
            "model": "kling-4.0",
            "prompt": "ocean waves at dawn",
            "duration": 8,
            "resolution": "1080p",
            "aspect_ratio": "16:9",
        }

        model, op, body, has_vin = tool._build_request(
            {
                "prompt": "character walks through lantern alley",
                "model": "seedance-2.6",
                "duration": 5,
                "resolution": "4K",
                "aspect_ratio": "9:16",
                "generate_audio": False,
                "reference_image_url": "https://cdn.example.com/first.png",
                "last_image_url": "https://cdn.example.com/last.png",
                "reference_audio_urls": ["https://cdn.example.com/beat.mp3"],
            }
        )
        assert (model, op, has_vin) == ("seedance-2.6", "reference_to_video", False)
        assert body["generate_audio"] is False
        assert body["content"] == [
            {
                "type": "image_url",
                "image_url": {"url": "https://cdn.example.com/first.png"},
                "role": "first_frame",
            },
            {
                "type": "image_url",
                "image_url": {"url": "https://cdn.example.com/last.png"},
                "role": "last_frame",
            },
            {
                "type": "audio_url",
                "audio_url": {"url": "https://cdn.example.com/beat.mp3"},
                "role": "reference_audio",
            },
        ]

    @pytest.mark.parametrize(
        "inputs,match",
        [
            ({"prompt": "   "}, "non-empty prompt"),
            ({"prompt": "p", "model": "nonexistent-video"}, "Unsupported Orvado video model"),
            ({"prompt": "p", "model": "kling-4.0", "duration": 2}, "does not support duration"),
            ({"prompt": "p", "model": "kling-4.0", "resolution": "4k"}, "does not support resolution"),
            ({"prompt": "p", "model": "kling-4.0", "aspect_ratio": "4:3"}, "does not support aspect_ratio"),
            ({"prompt": "p", "model": "kling-4.0", "generate_audio": True}, "does not support generate_audio"),
            (
                {"prompt": "p", "model": "kling-4.0-flash", "reference_image_url": "https://x/a.png"},
                "does not support operation",
            ),
            ({"prompt": "p", "model": "runway-gen-4-turbo"}, "does not support operation"),
            (
                {
                    "prompt": "p",
                    "model": "seedance-2.6",
                    "reference_image_url": "https://x/a.png",
                    "reference_video_urls": ["https://x/v.mp4"],
                },
                "cannot combine input images and input videos",
            ),
            (
                {"prompt": "p", "model": "kling-4.0", "reference_image_url": "http://insecure.example/a.png"},
                "public https:// URL",
            ),
            (
                {"prompt": "p", "model": "kling-4.0", "reference_image_path": "/tmp/local.png"},
                "does not accept local file path",
            ),
            (
                {"prompt": "p", "model": "magi-2", "reference_audio_urls": ["https://x/a.mp3"]},
                "does not support audio reference",
            ),
        ],
    )
    def test_invalid_video_inputs_rejected_locally(self, inputs, match):
        with pytest.raises(ValueError, match=match):
            OrvadoVideo()._build_request(inputs)

    @pytest.mark.parametrize(
        "inputs,expected",
        [
            ({"model": "kling-4.0", "duration": 5, "resolution": "720p"}, 0.535),
            ({"model": "kling-4.0", "duration": 10, "resolution": "1080p"}, 1.5),
            ({"model": "seedance-2.6", "duration": 5, "resolution": "720p"}, 1.11),
            (
                {
                    "model": "seedance-2.6",
                    "duration": 5,
                    "resolution": "720p",
                    "reference_video_urls": ["https://x/ref.mp4"],
                },
                0.665,
            ),
            ({"model": "magi-2", "duration": 5, "resolution": "1080p"}, 0.36),
            (
                {
                    "model": "magi-2",
                    "duration": 5,
                    "resolution": "1080p",
                    "reference_video_urls": ["https://x/ref.mp4"],
                },
                0.4,
            ),
            ({"model": "runway-gen-4.5", "duration": 5}, 0.425),
            ({"resume_job": {"task_id": "at_123"}}, 0.0),
        ],
    )
    def test_verified_video_costs(self, inputs, expected):
        assert OrvadoVideo().estimate_cost(inputs) == pytest.approx(expected)


class TestImageCatalogAndValidation:
    def test_live_image_catalog_models(self):
        assert set(IMAGE_MODELS) == {
            "gpt-image-2.6-sunburst",
            "gpt-image-2.6-flare",
            "gpt-image-2.5-sunburst",
            "gpt-image-2.5-flare",
            "nano-banana-3",
            "nano-banana-pro",
            "nano-banana-2.1",
            "nano-banana-2",
            "nano-banana-2-lite",
        }

    def test_build_request_gpt_and_nano_banana(self):
        tool = OrvadoImage()
        model, mode, payload, sources = tool._build_request(
            {
                "prompt": "ceramic mug",
                "model": "gpt-image-2.6-sunburst",
                "n": 2,
                "size": "2048x2048",
                "quality": "high",
            }
        )
        assert (model, mode, sources) == ("gpt-image-2.6-sunburst", "generate", [])
        assert payload == {
            "model": "gpt-image-2.6-sunburst",
            "prompt": "ceramic mug",
            "n": 2,
            "response_format": "url",
            "size": "2048x2048",
            "quality": "high",
        }

        model, mode, payload, _ = tool._build_request(
            {
                "prompt": "glass bottle",
                "model": "nano-banana-3",
                "aspect_ratio": "16:9",
                "resolution": "2K",
                "output_format": "png",
            }
        )
        assert (model, mode) == ("nano-banana-3", "generate")
        assert payload == {
            "model": "nano-banana-3",
            "prompt": "glass bottle",
            "n": 1,
            "response_format": "url",
            "aspect_ratio": "16:9",
            "resolution": "2k",
            "output_format": "png",
        }

    def test_invalid_image_inputs_rejected_locally(self):
        tool = OrvadoImage()
        with pytest.raises(ValueError, match="non-empty prompt"):
            tool._build_request({"prompt": ""})
        with pytest.raises(ValueError, match="Unsupported Orvado image model"):
            tool._build_request({"prompt": "p", "model": "unknown-image"})
        with pytest.raises(ValueError, match="requires at least one reference image"):
            tool._build_request({"prompt": "p", "generation_mode": "edit"})
        with pytest.raises(ValueError, match="up to 4 reference images"):
            tool._build_request(
                {
                    "prompt": "p",
                    "image_urls": [f"https://x/{i}.png" for i in range(5)],
                }
            )
        with pytest.raises(ValueError, match="between 1 and 4"):
            tool._build_request({"prompt": "p", "n": 5})
        with pytest.raises(ValueError, match="does not support resolution"):
            tool._build_request(
                {"prompt": "p", "model": "nano-banana-2-lite", "resolution": "4k"}
            )
        with pytest.raises(ValueError, match="does not support quality"):
            tool._build_request(
                {"prompt": "p", "model": "gpt-image-2.6-sunburst", "quality": "ultra"}
            )

    @pytest.mark.parametrize(
        "inputs,expected",
        [
            ({"model": "gpt-image-2.6-sunburst"}, 0.02),
            ({"model": "gpt-image-2.6-sunburst", "size": "2048x2048", "quality": "high", "n": 2}, 0.13),
            ({"model": "nano-banana-3", "resolution": "1k"}, 0.025),
            ({"model": "nano-banana-3", "resolution": "2k"}, 0.03),
            ({"model": "nano-banana-3", "resolution": "4k"}, 0.0565),
            ({"model": "nano-banana-pro", "resolution": "2k"}, 0.06),
        ],
    )
    def test_verified_image_costs(self, inputs, expected):
        assert OrvadoImage().estimate_cost(inputs) == pytest.approx(expected)

    def test_token_billed_gpt_image_25_requires_quote(self):
        with pytest.raises(PriceQuoteRequired):
            OrvadoImage().estimate_cost({"model": "gpt-image-2.5-sunburst"})
