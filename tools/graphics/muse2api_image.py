"""Muse2API image generation capability adapter."""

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
from tools.muse2api_client import generate_image


class Muse2ApiImageTool(BaseTool):
    """Generate still or reference-guided images via the local muse2api gateway."""

    name = "muse2api_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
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

    capabilities = ["generate_image", "text_to_image", "image_to_image"]
    supports = {
        "reference_image": True,
        "image_edit": True,
        "aspect_ratio": True,
    }
    best_for = [
        "local muse2api image generation and food photography stills",
        "reference-guided image consistency without per-call cloud billing",
    ]
    not_good_for = ["offline execution when muse2api server is stopped"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "description": "Image generation prompt"},
            "output_path": {
                "type": "string",
                "default": "muse2api_image.png",
                "description": "Destination file path for the generated image",
            },
            "aspect_ratio": {
                "type": "string",
                "default": "9:16",
                "description": "Target aspect ratio (e.g. 9:16, 16:9, 1:1)",
            },
            "reference_image": {
                "type": "string",
                "description": "Optional local path to a reference image",
            },
            "reference_image_path": {
                "type": "string",
                "description": "Alias for reference_image",
            },
            "image_path": {
                "type": "string",
                "description": "Alias for reference_image used by image_selector",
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
            "aspect_ratio": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=50, network_required=True
    )
    retry_policy = RetryPolicy(
        max_retries=4, backoff_seconds=1.0, retryable_errors=["rate_limit", "timeout"]
    )
    idempotency_key_fields = ["prompt", "aspect_ratio"]
    side_effects = ["writes image file to output_path", "calls local muse2api HTTP API"]
    user_visible_verification = ["Inspect generated image for framing and prompt match"]

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        prompt = inputs["prompt"]
        aspect_ratio = str(inputs.get("aspect_ratio") or "9:16")
        output_path = Path(inputs.get("output_path") or "muse2api_image.png")
        reference = (
            inputs.get("reference_image")
            or inputs.get("reference_image_path")
            or inputs.get("image_path")
        )

        try:
            saved = generate_image(
                prompt=prompt,
                output_path=output_path,
                aspect_ratio=aspect_ratio,
                reference_image=Path(reference) if reference else None,
                http_timeout=inputs.get("http_timeout"),
                poll_timeout=inputs.get("poll_timeout"),
                poll_interval=inputs.get("poll_interval"),
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=f"muse2api image generation failed: {exc}",
                duration_seconds=round(time.monotonic() - started, 2),
            )

        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "output": str(saved),
                "output_path": str(saved),
            },
            artifacts=[str(saved)],
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 2),
            model="muse2api",
        )
