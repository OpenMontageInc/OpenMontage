"""Kling video generation via fal.ai API.

Best for cinematic B-roll with high visual fidelity and fluid motion.
"""

from __future__ import annotations

import os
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
    ToolStatus,
    ToolTier,
)


# Per-variant contract, checked against fal's live OpenAPI on 2026-12-18
# (v3/pro re-checked 2026-12-19):
#   https://fal.ai/api/openapi/queue/openapi.json?endpoint_id=fal-ai/kling-video/<variant>/<op>
# - v3 image-to-video takes the start frame as ``start_image_url``; v2.1 still
#   takes ``image_url``.
# - v3 has ``generate_audio`` and fal defaults it to true (billed higher);
#   v2.1 has no audio.
# - v3 accepts durations "3".."15"; v2.1 only "5"/"10".
# - ``aspect_ratio`` exists only on text-to-video endpoints.
# - v2.1 pro/standard have no text-to-video endpoint (404).
#
# Prices are USD per second of output, from each model page's pricing note on
# fal.ai, checked 2026-12-18. fal's /v1/models/pricing API returns one flat
# unit_price per endpoint ($0.14/s for both v3 standard and v3 pro), which
# cannot express the audio on/off split and matches no tier, so it is not used.
# Re-verify both sources when refreshing this table.
_V3_DURATIONS = tuple(str(s) for s in range(3, 16))
_V21_DURATIONS = ("5", "10")

VARIANTS: dict[str, dict[str, Any]] = {
    "v3/standard": {
        "operations": ("text_to_video", "image_to_video"),
        "image_field": "start_image_url",
        "durations": _V3_DURATIONS,
        "audio": True,
        "usd_per_second": {"audio_off": 0.084, "audio_on": 0.126},
    },
    "v3/pro": {
        "operations": ("text_to_video", "image_to_video"),
        "image_field": "start_image_url",
        "durations": _V3_DURATIONS,
        "audio": True,
        "usd_per_second": {"audio_off": 0.112, "audio_on": 0.168},
    },
    "v2.1/master": {
        "operations": ("text_to_video", "image_to_video"),
        "image_field": "image_url",
        "durations": _V21_DURATIONS,
        "audio": False,
        "usd_per_second": {"audio_off": 0.28},
    },
    "v2.1/pro": {
        "operations": ("image_to_video",),
        "image_field": "image_url",
        "durations": _V21_DURATIONS,
        "audio": False,
        "usd_per_second": {"audio_off": 0.098},
    },
    "v2.1/standard": {
        "operations": ("image_to_video",),
        "image_field": "image_url",
        "durations": _V21_DURATIONS,
        "audio": False,
        "usd_per_second": {"audio_off": 0.056},
    },
}


class KlingVideo(BaseTool):
    name = "kling_video"
    version = "0.3.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "kling"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = []
    install_instructions = (
        "Set FAL_KEY to your fal.ai API key.\n"
        "  Get one at https://fal.ai/dashboard/keys"
    )
    agent_skills = ["ai-video-gen"]

    capabilities = ["text_to_video", "image_to_video"]
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "native_audio": True,
        "cinematic_quality": True,
    }
    best_for = [
        "cinematic B-roll with highest visual fidelity",
        "fluid motion and camera direction",
        "professional video clips",
    ]
    not_good_for = ["budget-constrained projects", "offline generation", "quick iteration"]
    fallback_tools = ["minimax_video", "veo_video", "wan_video"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string"},
            "operation": {
                "type": "string",
                "enum": ["text_to_video", "image_to_video"],
                "default": "text_to_video",
            },
            "model_variant": {
                "type": "string",
                "enum": list(VARIANTS),
                "default": "v3/standard",
                "description": "v2.1/pro and v2.1/standard support image_to_video only",
            },
            "duration": {
                "type": "string",
                "enum": list(_V3_DURATIONS),
                "default": "5",
                "description": "Duration in seconds. v3: 3-15; v2.1 variants: 5 or 10 only",
            },
            "aspect_ratio": {
                "type": "string",
                "enum": ["16:9", "9:16", "1:1"],
                "default": "16:9",
                "description": "text_to_video only; image_to_video follows the source image",
            },
            "generate_audio": {
                "type": "boolean",
                "default": False,
                "description": (
                    "Native audio (v3 only). Off by default: fal defaults it to on "
                    "and bills audio-on clips at a higher per-second rate"
                ),
            },
            "image_url": {
                "type": "string",
                "description": (
                    "Start frame for image_to_video (sent as start_image_url on v3, "
                    "image_url on v2.1)"
                ),
            },
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=500, network_required=True
    )
    retry_policy = RetryPolicy(max_retries=2, retryable_errors=["rate_limit", "timeout"])
    idempotency_key_fields = [
        "prompt",
        "model_variant",
        "operation",
        "duration",
        "aspect_ratio",
        "image_url",
        "generate_audio",
    ]
    side_effects = ["writes video file to output_path", "calls fal.ai API"]
    user_visible_verification = ["Watch generated clip for motion coherence and visual quality"]

    def _get_api_key(self) -> str | None:
        return os.environ.get("FAL_KEY") or os.environ.get("FAL_AI_API_KEY")

    def get_status(self) -> ToolStatus:
        if self._get_api_key():
            return ToolStatus.AVAILABLE
        return ToolStatus.UNAVAILABLE

    @staticmethod
    def _variant(inputs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        variant = inputs.get("model_variant", "v3/standard")
        if variant not in VARIANTS:
            raise ValueError(
                f"Unknown model_variant {variant!r}; expected one of {list(VARIANTS)}"
            )
        return variant, VARIANTS[variant]

    @staticmethod
    def _duration(inputs: dict[str, Any], spec: dict[str, Any], variant: str) -> str:
        raw = inputs.get("duration") or "5"
        # Callers such as video_selector may pass 8 or 8.0; fal wants "8".
        if isinstance(raw, float) and raw.is_integer():
            raw = int(raw)
        duration = str(raw)
        if duration not in spec["durations"]:
            raise ValueError(
                f"duration {duration!r} is not supported by kling-video/{variant}; "
                f"allowed: {', '.join(spec['durations'])}"
            )
        return duration

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        variant, spec = self._variant(inputs)
        seconds = int(self._duration(inputs, spec, variant))
        tier = "audio_on" if spec["audio"] and inputs.get("generate_audio") else "audio_off"
        return round(spec["usd_per_second"][tier] * seconds, 4)

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 60.0  # ~1 minute typical

    def build_payload(self, inputs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """Return (fal endpoint id, request body) without touching the network."""
        operation = inputs.get("operation", "text_to_video")
        variant, spec = self._variant(inputs)
        if operation not in spec["operations"]:
            raise ValueError(
                f"kling-video/{variant} does not support {operation}; "
                f"supported: {', '.join(spec['operations'])}"
            )
        # fal.ai uses hyphens in endpoint paths (text-to-video, not text_to_video)
        endpoint = f"fal-ai/kling-video/{variant}/{operation.replace('_', '-')}"

        payload: dict[str, Any] = {
            "prompt": inputs["prompt"],
            "duration": self._duration(inputs, spec, variant),
        }
        if operation == "text_to_video":
            if inputs.get("aspect_ratio"):
                payload["aspect_ratio"] = inputs["aspect_ratio"]
        else:
            if not inputs.get("image_url"):
                raise ValueError("image_to_video requires image_url (the start frame)")
            payload[spec["image_field"]] = inputs["image_url"]

        generate_audio = bool(inputs.get("generate_audio", False))
        if spec["audio"]:
            # Always explicit: fal's server-side default is true.
            payload["generate_audio"] = generate_audio
        elif generate_audio:
            raise ValueError(f"kling-video/{variant} has no native audio")
        return endpoint, payload

    def dry_run(self, inputs: dict[str, Any]) -> dict[str, Any]:
        report = super().dry_run(inputs)
        endpoint, payload = self.build_payload(inputs)
        report.update(endpoint=endpoint, payload=payload)
        return report

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        api_key = self._get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error="FAL_KEY not set. " + self.install_instructions,
            )

        import requests

        start = time.time()
        operation = inputs.get("operation", "text_to_video")
        try:
            endpoint, payload = self.build_payload(inputs)
        except ValueError as e:
            return ToolResult(success=False, error=f"Invalid Kling request: {e}")

        headers = {
            "Authorization": f"Key {api_key}",
            "Content-Type": "application/json",
        }

        try:
            # Submit to queue API (async) — sync endpoint times out for video gen
            submit_resp = requests.post(
                f"https://queue.fal.run/{endpoint}",
                headers=headers,
                json=payload,
                timeout=30,
            )
            submit_resp.raise_for_status()
            queue_data = submit_resp.json()
            status_url = queue_data["status_url"]
            response_url = queue_data["response_url"]

            # Poll until complete
            while True:
                time.sleep(5)
                status_resp = requests.get(status_url, headers=headers, timeout=15)
                status_resp.raise_for_status()
                status = status_resp.json().get("status", "UNKNOWN")
                if status == "COMPLETED":
                    break
                if status in ("FAILED", "CANCELLED"):
                    return ToolResult(
                        success=False,
                        error=f"Kling video generation {status.lower()}",
                    )

            # Fetch result
            result_resp = requests.get(response_url, headers=headers, timeout=30)
            result_resp.raise_for_status()
            data = result_resp.json()

            video_url = data["video"]["url"]
            video_response = requests.get(video_url, timeout=120)
            video_response.raise_for_status()

            output_path = Path(inputs.get("output_path", "kling_output.mp4"))
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(video_response.content)

        except Exception as e:
            return ToolResult(success=False, error=f"Kling video generation failed: {e}")

        from tools.video._shared import probe_output

        probed = probe_output(output_path)
        return ToolResult(
            success=True,
            data={
                "provider": "kling",
                "model": endpoint,
                "prompt": inputs["prompt"],
                "operation": operation,
                "duration": payload["duration"],
                "generate_audio": payload.get("generate_audio", False),
                "aspect_ratio": payload.get("aspect_ratio"),
                "output": str(output_path),
                "output_path": str(output_path),
                "format": "mp4",
                **probed,
            },
            artifacts=[str(output_path)],
            cost_usd=self.estimate_cost(inputs),
            duration_seconds=round(time.time() - start, 2),
            model=endpoint,
        )
