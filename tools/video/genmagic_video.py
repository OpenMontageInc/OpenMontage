"""GenMagic multi-model asynchronous video generation tool."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from tools import genmagic_client
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ResumeSupport,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)

DEFAULT_VIDEO_MODEL = "google/veo-3.1-lite"

SUPPORTED_VIDEO_MODELS = (
    "google/veo-3.1-lite",
    "google/veo-3.1",
    "alibaba/wan-3.0",
    "alibaba/happywan",
    "bytedance/seedance-2.6",
    "bytedance/seedance-2.0-mini",
    "meta/muse-video-2",
    "google/gemini-omni-1.2-flash",
)


class GenMagicVideo(BaseTool):
    name = "genmagic_video"
    version = "1.0.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "genmagic"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    resume_support = ResumeSupport.FROM_CHECKPOINT

    dependencies = ["env:GENMAGIC_API_KEY"]
    install_instructions = genmagic_client.INSTALL_INSTRUCTIONS
    agent_skills: list[str] = []

    capabilities = ["text_to_video", "image_to_video"]
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "first_last_frame": True,
        "native_audio": True,
        "custom_duration": True,
        "aspect_ratio": True,
        "multi_model_gateway": True,
    }
    best_for = [
        "Running Veo 3.1, Wan 3.0, Seedance 2.6, HappyWan, and Muse Video 2 from one pay-as-you-go key",
        "Resumable async video generation where failed renders are not billed",
    ]
    not_good_for = ["offline generation"]
    fallback_tools = ["veo_video", "seedance_video", "kling_video", "minimax_video"]
    quality_score = 0.87

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string"},
            "model": {"type": "string", "default": DEFAULT_VIDEO_MODEL},
            "duration": {"type": "integer", "minimum": 2, "maximum": 45},
            "aspect_ratio": {"type": "string", "enum": ["16:9", "9:16", "1:1", "4:3", "3:4"]},
            "resolution": {"type": "string", "enum": ["480p", "720p", "1080p"]},
            "generate_audio": {"type": "boolean"},
            "image_url": {"type": "string"},
            "image_path": {"type": "string"},
            "last_image_url": {"type": "string"},
            "last_image_path": {"type": "string"},
            "resume_job": {"type": "object"},
            "job_path": {"type": "string"},
            "poll_interval": {"type": "number", "default": 5.0},
            "poll_timeout": {"type": "number", "default": 900.0},
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256, disk_mb=300, network_required=True)
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["prompt", "model", "duration", "aspect_ratio", "resolution"]
    side_effects = ["submits a paid GenMagic video job", "writes video file to output_path"]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if genmagic_client.get_api_key() else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        duration = int(inputs.get("duration") or 6)
        return round(duration * 0.08, 4)

    def _build_payload(self, inputs: dict[str, Any]) -> dict[str, Any]:
        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required")
        model = str(inputs.get("model") or DEFAULT_VIDEO_MODEL).strip()
        payload: dict[str, Any] = {"prompt": prompt, "model": model}
        for key in ("duration", "aspect_ratio", "resolution", "generate_audio"):
            if inputs.get(key) is not None:
                payload[key] = inputs[key]

        opening = inputs.get("image_url") or inputs.get("image_path")
        if opening:
            payload["image"] = genmagic_client.encode_media_reference(str(opening))
        closing = inputs.get("last_image_url") or inputs.get("last_image_path")
        if closing:
            payload["last_frame"] = genmagic_client.encode_media_reference(str(closing))
        return payload

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        api_key = genmagic_client.get_api_key()
        if not api_key:
            return ToolResult(success=False, error="GENMAGIC_API_KEY not set. " + self.install_instructions)

        started = time.time()
        resume = dict(inputs.get("resume_job") or {})
        job_id = str(resume.get("job_id") or "").strip()
        model = str(resume.get("model") or inputs.get("model") or DEFAULT_VIDEO_MODEL).strip()

        try:
            if not job_id:
                payload = self._build_payload(inputs)
                model = payload["model"]
                created, _ = genmagic_client.post_json("/videos", payload, api_key, timeout=60.0)
                job_id = str(created.get("id") or "").strip()
                if not job_id:
                    raise genmagic_client.GenMagicError("GenMagic did not return a video job id")
                model = str(created.get("model") or model)
                if inputs.get("job_path"):
                    jp = Path(str(inputs["job_path"]))
                    jp.parent.mkdir(parents=True, exist_ok=True)
                    jp.write_text(
                        json.dumps({"job_id": job_id, "model": model}, indent=2),
                        encoding="utf-8",
                    )

            polled, headers = genmagic_client.poll_video(
                job_id,
                api_key,
                interval=float(inputs.get("poll_interval", 5.0)),
                timeout=float(inputs.get("poll_timeout", 900.0)),
            )
            output_path = Path(inputs.get("output_path") or "genmagic_video.mp4")
            genmagic_client.download_file(str(polled["url"]), output_path)
            cost_cents = polled.get("cost_cents")
            if isinstance(cost_cents, (int, float)):
                cost_usd = round(float(cost_cents) / 100.0, 6)
            else:
                cost_usd = genmagic_client.cost_usd_from_headers(headers)
        except Exception as exc:  # noqa: BLE001
            return ToolResult(
                success=False,
                error=f"GenMagic video generation failed: {exc}",
                data={"resume_job": {"job_id": job_id, "model": model}} if job_id else {},
                cost_usd=0.0,
            )

        return ToolResult(
            success=True,
            data={
                "provider": "genmagic",
                "model": str(polled.get("model") or model),
                "prompt": inputs.get("prompt", ""),
                "job_id": job_id,
                "source_url": polled["url"],
                "output": str(output_path),
                "output_path": str(output_path),
            },
            artifacts=[str(output_path)],
            cost_usd=cost_usd if cost_usd is not None else self.estimate_cost(inputs),
            duration_seconds=round(time.time() - started, 2),
            model=str(polled.get("model") or model),
        )
