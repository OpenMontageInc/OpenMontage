"""Contract, routing, cost-estimation, validation, and cache tests for BeatAPI tools."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
import pytest

from tools import beatapi_client
from tools.base_tool import (
    BaseTool,
    ExecutionMode,
    ResumeSupport,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.graphics.beatapi_image import BeatAPIImage
from tools.graphics.image_selector import ImageSelector
from tools.provider_pricing import PriceQuoteRequired
from tools.video.beatapi_video import BeatAPIVideo
from tools.video.video_selector import VideoSelector

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
TOOLS = [BeatAPIImage, BeatAPIVideo]


@pytest.fixture(autouse=True)
def _clear_beatapi_env(monkeypatch):
    monkeypatch.delenv(beatapi_client.ENV_KEY, raising=False)
    monkeypatch.delenv(beatapi_client.BASE_URL_ENV, raising=False)


@pytest.mark.parametrize("cls", TOOLS, ids=lambda cls: cls.name)
class TestBeatAPIContract:
    def test_contract_identity(self, cls):
        tool = cls()
        assert issubclass(cls, BaseTool)
        assert tool.provider == "beatapi"
        assert tool.tier == ToolTier.GENERATE
        assert tool.stability == ToolStability.BETA
        assert tool.runtime == ToolRuntime.API
        assert tool.execution_mode == ExecutionMode.SYNC
        assert tool.resume_support == ResumeSupport.FROM_CHECKPOINT
        # Paid submission must never retry automatically.
        assert tool.retry_policy.max_retries == 0
        assert "env:BEATAPI_API_KEY" in tool.dependencies
        assert "beatapi" in tool.agent_skills
        assert "prompt" in tool.input_schema["properties"]
        assert "resume_job" in tool.input_schema["properties"]
        # Schema accepts either prompt-led calls or promptless resume_job calls.
        validator = Draft202012Validator(tool.input_schema)
        validator.validate({"prompt": "test prompt"})
        validator.validate({"resume_job": {"task_id": "task_1", "tool": tool.name}})
        assert "utm_" not in tool.install_instructions.lower()

    def test_status_tracks_env_key(self, cls, monkeypatch):
        assert cls().get_status() == ToolStatus.UNAVAILABLE
        monkeypatch.setenv("BEATAPI_API_KEY", "   ")
        assert cls().get_status() == ToolStatus.UNAVAILABLE
        monkeypatch.setenv("BEATAPI_API_KEY", "sk-beatapi-test")
        assert cls().get_status() == ToolStatus.AVAILABLE

    def test_no_key_fails_before_network(self, cls):
        result = cls().execute({"prompt": "a quiet coastal harbor at dawn"})
        assert not result.success
        assert result.cost_usd == 0.0
        assert "BEATAPI_API_KEY" in (result.error or "")

    def test_get_info_exposes_model_catalog_and_billing(self, cls):
        info = cls().get_info()
        assert info["hosting_provider"] == "beatapi"
        assert info["model_catalog"]
        assert info["provider_matrix"]
        assert info["billing"]["prepaid"] is True
        assert info["billing"]["free_tier"] is False
        assert info["billing"]["api_keys_url"] == "https://beatapi.io/dashboard/apikeys"
        assert info["billing"]["pricing_url"] == "https://beatapi.io/pricing"


def test_beatapi_skill_and_contract_file_integrity():
    skill_path = PROJECT_ROOT / ".agents" / "skills" / "beatapi" / "SKILL.md"
    assert skill_path.is_file()
    skill_text = skill_path.read_text(encoding="utf-8")
    assert "BEATAPI_API_KEY" in skill_text
    assert 'tool.get_info()["model_catalog"]' in skill_text
    assert "resume_job" in skill_text
    assert "projects/<project-id>/" in skill_text
    assert "https://beatapi.io/dashboard/apikeys" in skill_text
    assert "https://beatapi.io/pricing" in skill_text
    assert "utm_" not in skill_text.lower()
    assert "70+" not in skill_text

    contract = json.loads(beatapi_client.CONTRACT_PATH.read_text(encoding="utf-8"))
    assert set(contract["video_models"]) == {"muse-video-2", "seedance-2.6", "happywan"}
    assert set(contract["image_models"]) == {"muse-image-2", "nano-banana-3"}


def test_registry_discovers_beatapi_tools(isolated_tool_registry):
    isolated_tool_registry.discover()
    assert isolated_tool_registry.get("beatapi_video") is not None
    assert isolated_tool_registry.get("beatapi_image") is not None


def test_video_selector_pins_exact_beatapi_model_and_skips_fal_upload():
    tool = BeatAPIVideo()
    # Must NOT advertise `image_url` in input_schema, otherwise video_selector
    # uploads local frames to fal.ai before calling beatapi_video.
    assert "image_url" not in tool.input_schema["properties"]

    unrelated = type(
        "Unrelated",
        (),
        {
            "input_schema": {"properties": {"model": {"enum": ["other/model"]}}},
            "get_info": lambda self: {},
            "supports": {"text_to_video": True},
            "is_operation_available": lambda self, operation: True,
        },
    )()
    filtered = VideoSelector()._filter_candidates(
        {"model": "muse-video-2", "operation": "text_to_video"},
        [unrelated, tool],
    )
    assert filtered == [tool]


@pytest.mark.parametrize("field", ["model", "model_id", "model_name"])
def test_happywan_requires_explicit_beatapi_route(field, monkeypatch):
    from tools.video.happywan_fal_video import HappyWanFalVideo

    monkeypatch.setenv("FAL_KEY", "test")
    monkeypatch.setenv("BEATAPI_API_KEY", "test")
    selector = VideoSelector()
    gateway, fal = BeatAPIVideo(), HappyWanFalVideo()
    inputs = {field: "happywan", "prompt": "x"}
    candidates = [gateway, fal]
    assert selector._filter_candidates(inputs, candidates) == [fal]
    for pin in ({"hosting_provider": "beatapi"}, {"preferred_tool": "beatapi_video"}):
        assert selector._filter_candidates({**inputs, **pin}, candidates) == [gateway]
    for hint in ({"preferred_provider": "beatapi"}, {"allowed_providers": ["beatapi"]}):
        assert gateway in selector._filter_candidates({**inputs, **hint}, candidates)


def test_image_selector_pins_exact_beatapi_model():
    tool = BeatAPIImage()
    unrelated = type(
        "Unrelated",
        (),
        {
            "input_schema": {"properties": {"model": {"enum": ["other/image"]}}},
            "get_info": lambda self: {},
            "supports": {},
        },
    )()
    filtered = ImageSelector()._filter_candidates(
        {"model": "muse-image-2"},
        [unrelated, tool],
    )
    assert filtered == [tool]


class TestBeatAPIVideoValidationAndPricing:
    def test_muse_video_2_pricing_and_provider_params_override(self, monkeypatch, tmp_path):
        # Prove estimate_cost never uploads local files or hits network.
        def _boom(*args, **kwargs):
            raise AssertionError("Preflight estimate_cost must not upload files")

        monkeypatch.setattr(beatapi_client, "upload_file", _boom)
        local_img = tmp_path / "ref.png"
        local_img.write_bytes(b"\x89PNG\r\n\x1a\n")

        tool = BeatAPIVideo()
        assert tool.estimate_cost({"prompt": "rain alley", "model": "muse-video-2", "duration": 8}) == pytest.approx(0.08)
        # provider_params overrides duration -> estimate_cost MUST price the merged payload.
        assert tool.estimate_cost(
            {
                "prompt": "rain alley",
                "model": "muse-video-2",
                "duration": 4,
                "reference_image_paths": [str(local_img)],
                "provider_params": {"duration": 20},
            }
        ) == pytest.approx(0.20)
        # Multi-scene duration sum pricing.
        assert tool.estimate_cost(
            {
                "prompt": "two-shot montage",
                "model": "muse-video-2",
                "scenes": [
                    {"prompt": "shot 1", "duration": 6},
                    {"prompt": "shot 2", "duration": 14},
                ],
            }
        ) == pytest.approx(0.20)

    def test_seedance_26_and_happywan_pricing_including_reference_video_seconds(self):
        tool = BeatAPIVideo()
        # Seedance 2.6 without video refs
        assert tool.estimate_cost(
            {"prompt": "p", "model": "seedance-2.6", "duration": 8, "resolution": "720p"}
        ) == pytest.approx(1.570248)
        # provider_params bumps resolution to 4K -> must price 4K!
        assert tool.estimate_cost(
            {
                "prompt": "p",
                "model": "seedance-2.6",
                "duration": 8,
                "resolution": "720p",
                "provider_params": {"resolution": "4K"},
            }
        ) == pytest.approx(6.2532)
        # Seedance 2.6 with reference_videos missing reference_video_seconds -> PriceQuoteRequired
        with pytest.raises(PriceQuoteRequired, match="reference_video_seconds"):
            tool.estimate_cost(
                {
                    "prompt": "p",
                    "model": "seedance-2.6",
                    "duration": 8,
                    "resolution": "720p",
                    "reference_videos": ["https://files.example.com/in.mp4"],
                }
            )
        # Seedance 2.6 with 8s output + 8s ref video == published 1.88496
        assert tool.estimate_cost(
            {
                "prompt": "p",
                "model": "seedance-2.6",
                "duration": 8,
                "resolution": "720p",
                "reference_videos": ["https://files.example.com/in.mp4"],
                "reference_video_seconds": 8,
            }
        ) == pytest.approx(1.88496)

        # HappyWan 8s 720p without and with 8s ref video
        assert tool.estimate_cost(
            {"prompt": "p", "model": "happywan", "duration": 8, "resolution": "720p"}
        ) == pytest.approx(0.5648)
        assert tool.estimate_cost(
            {
                "prompt": "p",
                "model": "happywan",
                "duration": 8,
                "resolution": "720p",
                "reference_videos": ["https://files.example.com/in.mp4"],
                "reference_video_seconds": 8,
            }
        ) == pytest.approx(1.1296)

    def test_resume_job_estimate_cost_requires_no_prompt(self):
        tool = BeatAPIVideo()
        resume = {"id": "task_abc", "task_id": "task_abc", "tool": "beatapi_video", "estimated_cost_usd": 0.12}
        assert tool.estimate_cost({"resume_job": resume}) == pytest.approx(0.12)
        dry = tool.dry_run({"resume_job": resume})
        assert dry["estimated_cost_usd"] == pytest.approx(0.12)
        # Empty / None / invalid resume_job must fail closed, never fall back to prompt.
        with pytest.raises(ValueError, match="resume_job"):
            tool.estimate_cost({"resume_job": {}})
        with pytest.raises(ValueError, match="resume_job"):
            tool.estimate_cost({"prompt": "p", "resume_job": None})

    def test_model_aliases_and_duration_none_with_seconds(self):
        tool = BeatAPIVideo()
        # model_name and model_id aliases resolve to seedance-2.6 (not muse-video-2)
        assert tool.estimate_cost(
            {"prompt": "p", "model_name": "seedance-2.6", "duration": None, "seconds": 8, "resolution": "720p"}
        ) == pytest.approx(1.570248)
        assert tool.estimate_cost(
            {"prompt": "p", "model_id": "happywan", "duration": None, "seconds": 8, "resolution": "720p"}
        ) == pytest.approx(0.5648)
        with pytest.raises(ValueError, match="Conflicting model aliases"):
            tool.estimate_cost({"prompt": "p", "model": "muse-video-2", "model_name": "seedance-2.6"})

        # Cache key distinguishes model_name / model_id aliases.
        k1 = tool.cache_key({"prompt": "p", "model_name": "seedance-2.6", "seed": 1, "output_path": "a.mp4"})
        k2 = tool.cache_key({"prompt": "p", "model_name": "happywan", "seed": 1, "output_path": "a.mp4"})
        assert k1 != k2

    def test_happywan_edit_pricing_and_provider_params_guards(self):
        tool = BeatAPIVideo()
        # HappyWan video_edit bills output (ceil(ref)) + ref (ceil(ref)) at resolution rate.
        assert tool.estimate_cost(
            {
                "prompt": "change sky to sunset",
                "model": "happywan",
                "operation": "video_edit",
                "resolution": "720p",
                "reference_videos": ["https://files.example.com/in.mp4"],
                "reference_video_seconds": 8,
            }
        ) == pytest.approx(1.1296)
        # provider_params forcing task_type=edit without reference_videos must fail closed.
        with pytest.raises(ValueError, match="requires at least one entry in reference_videos"):
            tool.estimate_cost(
                {"prompt": "edit", "model": "happywan", "provider_params": {"task_type": "edit"}}
            )
        # HappyWan edit with explicit duration (even via provider_params) must fail closed.
        with pytest.raises(ValueError, match="does not accept an explicit duration"):
            tool.estimate_cost(
                {
                    "prompt": "edit",
                    "model": "happywan",
                    "operation": "video_edit",
                    "reference_videos": ["https://files.example.com/in.mp4"],
                    "reference_video_seconds": 8,
                    "provider_params": {"duration": 10},
                }
            )
        # Non-positive reference_video_seconds must fail closed.
        with pytest.raises(ValueError, match="positive number"):
            tool.estimate_cost(
                {
                    "prompt": "p",
                    "model": "seedance-2.6",
                    "duration": 8,
                    "resolution": "720p",
                    "reference_videos": ["https://files.example.com/in.mp4"],
                    "reference_video_seconds": 0,
                }
            )

    @pytest.mark.parametrize(
        "inputs,match",
        [
            ({"prompt": "p", "model": "muse-video-2", "duration": 3}, "4..30"),
            ({"prompt": "p", "model": "muse-video-2", "duration": 31}, "4..30"),
            ({"prompt": "p", "model": "muse-video-2", "duration": 5.5}, "whole integer"),
            ({"prompt": "p", "model": "muse-video-2", "resolution": "1080p"}, "720p"),
            ({"prompt": "p", "model": "muse-video-2", "aspect_ratio": "adaptive"}, "21:9"),
            ({"prompt": "p", "model": "muse-video-2", "operation": "image_to_video", "reference_image_url": "https://a.example/x.png"}, "seedance-2.6"),
            ({"prompt": "p", "model": "muse-video-2", "generate_audio": False, "audio_prompt": "jazz"}, "audio_prompt"),
            ({"prompt": "p", "model": "seedance-2.6", "resolution": "480p"}, "720p, 1080p, 4K"),
            ({"prompt": "p", "model": "seedance-2.6", "duration": 8, "provider_params": {"resolution": "8K"}}, "720p, 1080p, 4K"),
            ({"prompt": "p", "model": "happywan", "duration": 60}, "4..45"),
            ({"prompt": "p", "model": "happywan", "resolution": "4K"}, "480p, 720p, 1080p"),
            ({"prompt": "p", "model": "seedance-2.6", "reference_image_url": "https://a.example/1.png", "reference_images": ["https://a.example/2.png"]}, "cannot be combined"),
            ({"prompt": "p", "model": "unknown-model"}, "Unsupported BeatAPI video model"),
        ],
    )
    def test_fail_closed_before_pricing_no_silent_clamp(self, inputs, match):
        with pytest.raises(ValueError, match=match):
            BeatAPIVideo().estimate_cost(inputs)

    def test_cache_key_tracks_aliases_and_local_file_content(self, tmp_path):
        tool = BeatAPIVideo()
        img = tmp_path / "frame.png"
        img.write_bytes(b"frame-v1")

        k1 = tool.cache_key({"prompt": "p", "model": "seedance-2.6", "seconds": 5, "ratio": "16:9", "seed": 7, "reference_image_path": str(img), "output_path": "out.mp4"})
        k2 = tool.cache_key({"prompt": "p", "model": "seedance-2.6", "seconds": 10, "ratio": "16:9", "seed": 7, "reference_image_path": str(img), "output_path": "out.mp4"})
        assert k1 != k2

        img.write_bytes(b"frame-v2")
        k3 = tool.cache_key({"prompt": "p", "model": "seedance-2.6", "seconds": 5, "ratio": "16:9", "seed": 7, "reference_image_path": str(img), "output_path": "out.mp4"})
        assert k1 != k3


class TestBeatAPIImageValidationAndPricing:
    def test_image_pricing_and_provider_params_override(self, monkeypatch, tmp_path):
        def _boom(*args, **kwargs):
            raise AssertionError("Preflight estimate_cost must not upload files")

        monkeypatch.setattr(beatapi_client, "upload_file", _boom)
        src = tmp_path / "source.png"
        src.write_bytes(b"\x89PNG\r\n\x1a\n")

        tool = BeatAPIImage()
        assert tool.estimate_cost({"prompt": "coffee cup", "model": "muse-image-2"}) == pytest.approx(0.008)
        assert tool.estimate_cost({"prompt": "coffee cup", "model": "nano-banana-3", "resolution": "2K"}) == pytest.approx(0.034272)
        # provider_params overrides resolution to 8K -> must price 8K without uploading src!
        assert tool.estimate_cost(
            {
                "prompt": "coffee cup",
                "model": "nano-banana-3",
                "resolution": "1K",
                "image_path": str(src),
                "provider_params": {"resolution": "8K"},
            }
        ) == pytest.approx(0.231336)

    def test_image_resume_job_estimate_cost_without_prompt(self):
        tool = BeatAPIImage()
        resume = {"id": "task_img1", "task_id": "task_img1", "tool": "beatapi_image", "estimated_cost_usd": 0.008}
        assert tool.estimate_cost({"resume_job": resume}) == pytest.approx(0.008)
        with pytest.raises(ValueError, match="resume_job"):
            tool.estimate_cost({"resume_job": {}})
        with pytest.raises(ValueError, match="resume_job"):
            tool.estimate_cost({"prompt": "p", "resume_job": None})

    def test_image_model_aliases_and_decompose_price_quote_required(self):
        tool = BeatAPIImage()
        assert tool.estimate_cost({"prompt": "p", "model_name": "nano-banana-3", "resolution": "4K"}) == pytest.approx(0.077112)
        assert tool.estimate_cost({"prompt": "p", "model_id": "nano-banana-3", "resolution": "2K"}) == pytest.approx(0.034272)
        with pytest.raises(PriceQuoteRequired, match="layer decomposition"):
            tool.estimate_cost(
                {
                    "prompt": "split foreground",
                    "model": "nano-banana-3",
                    "generation_mode": "decompose",
                    "resolution": "1K",
                    "image_url": "https://a.example/x.png",
                }
            )
        k1 = tool.cache_key({"prompt": "p", "model_name": "muse-image-2", "output_path": "a.png"})
        k2 = tool.cache_key({"prompt": "p", "model_name": "nano-banana-3", "output_path": "a.png"})
        assert k1 != k2

    @pytest.mark.parametrize(
        "inputs,match",
        [
            ({"prompt": "p", "model": "muse-image-2", "resolution": "4K"}, "resolution is not supported"),
            ({"prompt": "p", "model": "muse-image-2", "aspect_ratio": "21:9"}, "auto, 1:1, 16:9, 9:16, 4:3, 3:4"),
            ({"prompt": "p", "model": "nano-banana-3", "resolution": "16K"}, "1K, 2K, 4K, 8K"),
            ({"prompt": "p", "model": "nano-banana-3", "background": "transparent", "output_format": "jpeg"}, "output_format='png'"),
            ({"prompt": "no prompt allowed", "model": "nano-banana-3", "generation_mode": "upscale", "resolution": "4K", "image_url": "https://a.example/x.png"}, "does not accept prompt"),
            ({"prompt": "", "model": "nano-banana-3", "generation_mode": "upscale", "resolution": "1K", "image_url": "https://a.example/x.png"}, "2K, 4K, 8K"),
            ({"prompt": "split", "model": "nano-banana-3", "generation_mode": "decompose", "resolution": "4K", "image_url": "https://a.example/x.png"}, "1K or 2K"),
            ({"prompt": "edit", "model": "muse-image-2", "generation_mode": "edit"}, "at least one source image"),
        ],
    )
    def test_image_fail_closed(self, inputs, match):
        with pytest.raises(ValueError, match=match):
            BeatAPIImage().estimate_cost(inputs)


def test_beatapi_modules_do_not_eagerly_import_requests_in_clean_subprocess():
    """True lazy-import check: importing BeatAPI client & tools keeps requests out of sys.modules."""
    code = (
        "import sys, tools.beatapi_client, tools.video.beatapi_video, tools.graphics.beatapi_image; "
        "assert 'requests' not in sys.modules, f'requests eagerly imported: {sys.modules.get(\"requests\")}'"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Subprocess failed: {proc.stderr or proc.stdout}"
