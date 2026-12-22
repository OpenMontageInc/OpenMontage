"""ImagineArt image generation (imagineart-2.0)."""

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

_ASPECT_RATIOS = ["1:1", "9:16", "16:9", "4:3", "3:4", "2:3", "3:2", "21:9", "4:5", "5:4"]


class ImagineArtImage(BaseTool):
    name = "imagineart_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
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
    fallback = "image_selector"
    fallback_tools = ["image_selector"]
    agent_skills = ["media-use"]

    capabilities = ["text_to_image"]
    supports = {"offline": False, "cloud_generation": True}
    best_for = ["text-to-image generation through the ImagineArt API"]
    not_good_for = ["offline generation", "image editing"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "minLength": 1},
            "model": {
                "type": "string",
                "enum": ["imagineart-2.0"],
                "default": "imagineart-2.0",
            },
            "aspect_ratio": {"type": "string", "enum": _ASPECT_RATIOS},
            "output_path": {"type": "string"},
            "poll_timeout": {"type": "number", "exclusiveMinimum": 0},
            "poll_interval": {"type": "number", "exclusiveMinimum": 0},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=100, network_required=True
    )
    # A paid submission is never retried automatically.
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = ["prompt", "model", "aspect_ratio"]
    side_effects = ["submits a paid ImagineArt job", "writes image file to output_path"]
    user_visible_verification = ["Inspect the generated image for prompt adherence"]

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
                error="ImagineArt image generation is unavailable. "
                + self.install_instructions,
            )
        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            return ToolResult(success=False, error="prompt is required")
        model = inputs.get("model", "imagineart-2.0")
        if model != "imagineart-2.0":
            return ToolResult(success=False, error=f"Unsupported model: {model}")
        payload: dict[str, Any] = {"model": model, "prompt": prompt}
        aspect_ratio = inputs.get("aspect_ratio")
        if aspect_ratio:
            if aspect_ratio not in _ASPECT_RATIOS:
                return ToolResult(
                    success=False, error=f"Unsupported aspect_ratio: {aspect_ratio}"
                )
            payload["aspect_ratio"] = aspect_ratio
        start = time.time()
        try:
            result = generate(
                kind="image",
                payload=payload,
                output_path=inputs.get("output_path") or "imagineart_image.png",
                poll_timeout=inputs.get("poll_timeout", 600),
                poll_interval=inputs.get("poll_interval", 3),
            )
        except Exception as exc:
            return ToolResult(
                success=False, error=f"ImagineArt image generation failed: {exc}"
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
