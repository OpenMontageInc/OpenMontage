"""Muse2API video generation capability adapter."""

from __future__ import annotations

import time
from pathlib import Path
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
    ToolTier,
)
from tools.muse2api_client import generate_video


class Muse2ApiVideoTool(BaseTool):
    """Generate text-to-video or image-to-video clips via the local muse2api gateway."""

    name = "muse2api_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "muse2api"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["env:MUSE2API_KEY"]
    install_instructions = (
        "Start muse2api (`python start_all.py` in moonreel-studio) and set "
        "MUSE2API_BASE_URL and MUSE2API_KEY in .env."
    )

    capabilities = ["text_to_video", "image_to_video"]
    supports = {
        "reference_image": True,
        "text_to_video": True,
        "image_to_video": True,
        "aspect_ratio": True,
    }
    best_for = [
        "local muse2api short video generation (1-10s)",
        "image-to-video cooking shots anchored on a reference frame",
    ]
    not_good_for = ["clips longer than 10 seconds in a single pass", "offline execution when muse2api is stopped"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "description": "Video generation prompt"},
            "output_path": {
                "type": "string",
                "default": "muse2api_video.mp4",
                "description": "Destination file path for the generated MP4 clip",
            },
            "duration": {
                "type": "integer",
                "minimum": 1,
                "maximum": 10,
                "default": 5,
                "description": "Clip duration in seconds (1-10)",
            },
            "duration_seconds": {
                "type": "number",
                "description": "Alias for duration",
            },
            "aspect_ratio": {
                "type": "string",
                "default": "9:16",
                "description": "Target aspect ratio (e.g. 9:16, 16:9, 1:1)",
            },
            "reference_image": {
                "type": "string",
                "description": "Optional local path to a reference frame image",
            },
            "reference_image_path": {
                "type": "string",
                "description": "Alias for reference_image used by video_selector",
            },
            "image_path": {
                "type": "string",
                "description": "Alias for reference_image",
            },
            "http_timeout": {"type": "integer"},
            "poll_timeout": {"type": "integer"},
            "poll_interval": {"type": "number"},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "provider": {"type": "string"},
            "output": {"type": "string"},
            "output_path": {"type": "string"},
            "duration": {"type": "integer"},
            "aspect_ratio": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=200, network_required=True
    )
    retry_policy = RetryPolicy(
        max_retries=4, backoff_seconds=1.0, retryable_errors=["rate_limit", "timeout"]
    )
    idempotency_key_fields = ["prompt", "duration", "aspect_ratio"]
    side_effects = ["writes video file to output_path", "calls local muse2api HTTP API"]
    user_visible_verification = ["Watch generated clip for motion coherence and framing"]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        prompt = inputs["prompt"]
        aspect_ratio = str(inputs.get("aspect_ratio") or "9:16")
        raw_duration = (
            inputs.get("duration")
            if inputs.get("duration") is not None
            else inputs.get("duration_seconds", 5)
        )
        duration = int(round(float(raw_duration)))
        output_path = Path(inputs.get("output_path") or "muse2api_video.mp4")
        reference = (
            inputs.get("reference_image")
            or inputs.get("reference_image_path")
            or inputs.get("image_path")
        )

        try:
            saved = generate_video(
                prompt=prompt,
                output_path=output_path,
                duration=duration,
                aspect_ratio=aspect_ratio,
                reference_image=Path(reference) if reference else None,
                http_timeout=inputs.get("http_timeout"),
                poll_timeout=inputs.get("poll_timeout"),
                poll_interval=inputs.get("poll_interval"),
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=f"muse2api video generation failed: {exc}",
                duration_seconds=round(time.monotonic() - started, 2),
            )

        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "prompt": prompt,
                "duration": duration,
                "aspect_ratio": aspect_ratio,
                "output": str(saved),
                "output_path": str(saved),
            },
            artifacts=[str(saved)],
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 2),
            model="muse2api",
        )
