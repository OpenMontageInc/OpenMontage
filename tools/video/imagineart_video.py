"""ImagineArt video generation (happy-wan)."""

from __future__ import annotations

import os
import time
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.imagineart_client import generate
from tools.provider_pricing import PriceQuoteRequired

_ASPECT_RATIOS = ["16:9", "4:3", "1:1", "3:4", "9:16", "21:9", "adaptive"]
_RESOLUTIONS = ["480P", "720P", "1080P"]


class ImagineArtVideo(BaseTool):
    name = "imagineart_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "imagineart"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["env:IMAGINE_API_KEY"]
    install_instructions = (
        "Set IMAGINE_API_KEY to your ImagineArt API key.\n"
        "  Get one at https://www.imagine.art"
    )
    fallback = "video_selector"
    fallback_tools = ["video_selector"]
    agent_skills = ["ai-video-gen", "create-video"]

    capabilities = ["text_to_video"]
    supports = {"offline": False, "cloud_generation": True, "native_audio": True}
    best_for = ["text-to-video clips through the ImagineArt API"]
    not_good_for = ["offline generation", "image-to-video"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "minLength": 1},
            "model": {
                "type": "string",
                "enum": ["happy-wan"],
                "default": "happy-wan",
            },
            "aspect_ratio": {"type": "string", "enum": _ASPECT_RATIOS},
            "resolution": {"type": "string", "enum": _RESOLUTIONS},
            "duration": {"type": "integer", "minimum": 1},
            "generate_audio": {"type": "boolean"},
            "output_path": {"type": "string"},
            "poll_timeout": {"type": "number", "exclusiveMinimum": 0},
            "poll_interval": {"type": "number", "exclusiveMinimum": 0},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=500, network_required=True
    )
    # A paid submission is never retried automatically.
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = [
        "prompt",
        "model",
        "aspect_ratio",
        "resolution",
        "duration",
        "generate_audio",
    ]
    side_effects = ["submits a paid ImagineArt job", "writes video file to output_path"]
    user_visible_verification = ["Watch the generated clip for motion and prompt adherence"]

    def get_status(self) -> ToolStatus:
        return (
            ToolStatus.AVAILABLE
            if os.environ.get("IMAGINE_API_KEY")
            else ToolStatus.UNAVAILABLE
        )

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        raise PriceQuoteRequired(
            "ImagineArt pricing is credit-based; check the current rate before submitting"
        )

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        if self.get_status() != ToolStatus.AVAILABLE:
            return ToolResult(
                success=False,
                error="ImagineArt video generation is unavailable. "
                + self.install_instructions,
            )
        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            return ToolResult(success=False, error="prompt is required")
        model = inputs.get("model", "happy-wan")
        if model != "happy-wan":
            return ToolResult(success=False, error=f"Unsupported model: {model}")
        payload: dict[str, Any] = {"model": model, "prompt": prompt}
        for field, allowed in (
            ("aspect_ratio", _ASPECT_RATIOS),
            ("resolution", _RESOLUTIONS),
        ):
            value = inputs.get(field)
            if value:
                if value not in allowed:
                    return ToolResult(
                        success=False, error=f"Unsupported {field}: {value}"
                    )
                payload[field] = value
        if inputs.get("duration") is not None:
            payload["duration"] = int(inputs["duration"])
        if inputs.get("generate_audio") is not None:
            payload["generate_audio"] = bool(inputs["generate_audio"])
        start = time.time()
        try:
            result = generate(
                kind="video",
                payload=payload,
                output_path=inputs.get("output_path") or "imagineart_video.mp4",
                poll_timeout=inputs.get("poll_timeout", 900),
                poll_interval=inputs.get("poll_interval", 5),
            )
        except Exception as exc:
            return ToolResult(
                success=False, error=f"ImagineArt video generation failed: {exc}"
            )
        return ToolResult(
            success=True,
            data={
                "output": result["output"],
                "provider": self.provider,
                "model": model,
                "generation_id": result["generation_id"],
                "cost_status": "unquoted",
            },
            artifacts=[result["output"]],
            model=model,
            cost_usd=None,
            duration_seconds=round(time.time() - start, 2),
        )
