"""Opt-in lxmone.xyz video generation adapter (Protocol A).

Submits asynchronous jobs to ``POST /v1/videos`` using the ``seconds`` duration
key and polls ``GET /v1/videos/{task_id}``. Strictly opt-in: unavailable unless
``LXMONE_API_KEY`` is configured.
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from tools import lxmone_client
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
from tools.provider_pricing import PriceQuoteRequired

_DEFAULT_MODEL = "seedance-2.6"

VIDEO_MODELS: dict[str, dict[str, Any]] = {
    "seedance-2.6": {
        "operations": ("text_to_video", "image_to_video", "reference_to_video"),
        "default_seconds": 5,
        "min_seconds": 1,
        "max_seconds": 15,
        "doc_url": "https://lxmone.xyz/models/seedance-2-6-api",
    },
    "seedance-2.6-flash": {
        "operations": ("text_to_video", "image_to_video", "reference_to_video"),
        "default_seconds": 5,
        "min_seconds": 1,
        "max_seconds": 15,
        "doc_url": "https://lxmone.xyz/docs/",
    },
    "wan3.0-fixed": {
        "operations": ("text_to_video", "image_to_video"),
        "default_seconds": 5,
        "min_seconds": 1,
        "max_seconds": 15,
        "doc_url": "https://lxmone.xyz/docs/",
    },
    "kling-4.5-preview": {
        "operations": ("text_to_video", "image_to_video"),
        "default_seconds": 5,
        "min_seconds": 1,
        "max_seconds": 15,
        "doc_url": "https://lxmone.xyz/docs/",
    },
    "minimax-h3-30s": {
        "operations": ("text_to_video", "image_to_video"),
        "default_seconds": 6,
        "min_seconds": 1,
        "max_seconds": 30,
        "doc_url": "https://lxmone.xyz/docs/",
    },
}

_ALL_OPERATIONS = ("text_to_video", "image_to_video", "reference_to_video")


def _resolve_media_ref(value: str) -> str:
    text = str(value).strip()
    if text.startswith("data:"):
        return text
    parsed = urlparse(text)
    if parsed.scheme in {"https", "http"} and parsed.netloc:
        if parsed.scheme != "https":
            raise ValueError("Remote reference media URLs must use https://")
        return text
    return lxmone_client.local_image_to_data_uri(text)


def _coerce_seconds(raw: Any, spec: dict[str, Any]) -> int:
    if raw is None or raw == "":
        return int(spec["default_seconds"])
    if isinstance(raw, bool):
        raise ValueError("seconds must be an integer, not a boolean")
    try:
        seconds = int(str(raw).strip().rstrip("sS"))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid video duration/seconds value: {raw!r}") from exc
    min_s = int(spec["min_seconds"])
    max_s = int(spec["max_seconds"])
    if seconds < min_s or seconds > max_s:
        raise ValueError(
            f"seconds={seconds} is out of range ({min_s}-{max_s}) for this model"
        )
    return seconds


class LxmoneVideo(BaseTool):
    """Generate videos via lxmone.xyz OpenAI-compatible Protocol A endpoints."""

    name = "lxmone_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "lxmone"
    hosting_provider = "lxmone"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.ASYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    resume_support = ResumeSupport.FROM_CHECKPOINT

    dependencies = [f"env:{lxmone_client.ENV_API_KEY}"]
    install_instructions = lxmone_client.INSTALL_INSTRUCTIONS
    agent_skills = ["provider-model-refresh", "ai-video-gen"]

    capabilities = list(_ALL_OPERATIONS)
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "reference_to_video": True,
        "aspect_ratio": True,
        "custom_duration": True,
        "resumable_jobs": True,
        "multi_model_gateway": True,
    }
    models = {
        model_id: {op: "/videos" for op in spec["operations"]}
        for model_id, spec in VIDEO_MODELS.items()
    }
    best_for = [
        "opt-in lxmone.xyz Protocol A video generation across Seedance 2.6, Wan 3.0, Kling 4.5 Preview, and MiniMax H3",
    ]
    not_good_for = ["offline generation", "unquoted batch generation"]
    fallback_tools: list[str] = []

    input_schema = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Text prompt describing the video."},
            "model": {
                "type": "string",
                "enum": list(VIDEO_MODELS),
                "default": _DEFAULT_MODEL,
                "description": "Exact lxmone.xyz video model ID.",
            },
            "operation": {
                "type": "string",
                "enum": list(_ALL_OPERATIONS),
                "description": "Video generation mode (inferred from image inputs if omitted).",
            },
            "seconds": {
                "type": "integer",
                "minimum": 1,
                "maximum": 30,
                "description": "Output clip length in seconds (Protocol A key).",
            },
            "duration": {
                "description": "Alias for seconds (accepted from video_selector).",
            },
            "aspect_ratio": {
                "type": "string",
                "enum": ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"],
                "description": "Optional output aspect ratio.",
            },
            "resolution": {
                "type": "string",
                "enum": ["480p", "720p", "1080p"],
                "description": "Optional output resolution tier.",
            },
            "size": {
                "type": "string",
                "description": "Optional explicit WxH size string (e.g. 1280x720).",
            },
            "seed": {"type": "integer", "description": "Optional random seed."},
            "generate_audio": {
                "type": "boolean",
                "description": "Optional native audio toggle when supported by the selected model.",
            },
            "negative_prompt": {"type": "string"},
            "image_url": {"type": "string", "description": "HTTPS first-frame image URL."},
            "image_path": {"type": "string", "description": "Local first-frame image path."},
            "reference_image_url": {"type": "string"},
            "reference_image_path": {"type": "string"},
            "end_image_url": {"type": "string", "description": "Optional HTTPS last-frame image URL."},
            "last_image_url": {"type": "string"},
            "last_image_path": {"type": "string"},
            "reference_image_urls": {
                "type": "array",
                "items": {"type": "string"},
                "description": "HTTPS reference image URLs for reference_to_video.",
            },
            "reference_image_paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Local reference image paths for reference_to_video.",
            },
            "idempotency_key": {
                "type": "string",
                "description": "Optional Idempotency-Key header value; generated automatically if omitted.",
            },
            "external_task_id": {
                "type": "string",
                "description": "Optional caller idempotency identifier used as Idempotency-Key.",
            },
            "base_url": {
                "type": "string",
                "description": "Optional override for LXMONE_BASE_URL (must be https://).",
            },
            "resume_job": {
                "type": "object",
                "description": "Saved job metadata from a prior timeout; polls without resubmitting.",
            },
            "job_path": {
                "type": "string",
                "description": "Optional path to persist resume_job checkpoint JSON after submit.",
            },
            "poll_timeout": {
                "type": "number",
                "exclusiveMinimum": 0,
                "default": 600.0,
            },
            "poll_interval": {
                "type": "number",
                "exclusiveMinimum": 0,
                "default": 3.0,
            },
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=500, network_required=True
    )
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = sorted(
        set(input_schema["properties"])
        - {
            "resume_job",
            "job_path",
            "output_path",
            "poll_timeout",
            "poll_interval",
            "idempotency_key",
            "external_task_id",
            "base_url",
        }
    )
    side_effects = [
        "submits a single-attempt paid video job to lxmone.xyz",
        "writes video file to output_path and optional resume checkpoint to job_path",
    ]
    user_visible_verification = [
        "Inspect the generated MP4 clip for prompt fidelity and motion quality"
    ]

    def get_status(self) -> ToolStatus:
        return (
            ToolStatus.AVAILABLE
            if lxmone_client.get_api_key()
            else ToolStatus.UNAVAILABLE
        )

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["hosting_provider"] = self.hosting_provider
        info["model_catalog"] = {
            model_id: {
                "operations": list(spec["operations"]),
                "protocol": "protocol_a",
                "default_seconds": spec["default_seconds"],
                "min_seconds": spec["min_seconds"],
                "max_seconds": spec["max_seconds"],
                "doc_url": spec["doc_url"],
                "pricing_status": "quote_required",
            }
            for model_id, spec in VIDEO_MODELS.items()
        }
        return info

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        raise PriceQuoteRequired(
            "Obtain a current price quote from https://lxmone.xyz/docs/ for the selected model and duration"
        )

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 120.0

    def is_operation_available(self, operation: str) -> bool:
        return operation in _ALL_OPERATIONS

    def build_request(
        self, inputs: dict[str, Any]
    ) -> tuple[str, str, dict[str, Any]]:
        """Validate inputs and construct the Protocol A POST /v1/videos payload."""
        model = str(inputs.get("model") or _DEFAULT_MODEL).strip()
        if model not in VIDEO_MODELS:
            raise ValueError(
                f"Unsupported lxmone.xyz video model {model!r}; supported: {list(VIDEO_MODELS)}"
            )
        spec = VIDEO_MODELS[model]

        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required for lxmone_video generation")

        single_image = (
            inputs.get("image_url")
            or inputs.get("reference_image_url")
            or inputs.get("image_path")
            or inputs.get("reference_image_path")
        )
        end_image = (
            inputs.get("end_image_url")
            or inputs.get("last_image_url")
            or inputs.get("last_image_path")
        )
        ref_images = list(inputs.get("reference_image_urls") or []) + list(
            inputs.get("reference_image_paths") or []
        )

        raw_op = inputs.get("operation")
        if raw_op:
            operation = str(raw_op).strip()
            if operation == "generate":
                operation = "text_to_video"
        elif ref_images:
            operation = "reference_to_video"
        elif single_image:
            operation = "image_to_video"
        else:
            operation = "text_to_video"

        if operation not in spec["operations"]:
            raise ValueError(
                f"Model {model!r} does not support operation {operation!r}; "
                f"supported: {list(spec['operations'])}"
            )

        if operation == "text_to_video" and (single_image or end_image or ref_images):
            raise ValueError(
                "text_to_video does not accept image inputs; use image_to_video or reference_to_video"
            )

        raw_seconds = (
            inputs["seconds"]
            if "seconds" in inputs and inputs["seconds"] is not None
            else inputs.get("duration")
        )
        seconds = _coerce_seconds(raw_seconds, spec)

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "seconds": seconds,
        }

        for optional_key in (
            "aspect_ratio",
            "resolution",
            "size",
            "seed",
            "generate_audio",
            "negative_prompt",
        ):
            if inputs.get(optional_key) is not None:
                payload[optional_key] = inputs[optional_key]

        if operation == "image_to_video":
            if not single_image:
                raise ValueError(
                    "image_to_video requires image_url, image_path, reference_image_url, or reference_image_path"
                )
            payload["image_url"] = _resolve_media_ref(str(single_image))
            if end_image:
                payload["end_image_url"] = _resolve_media_ref(str(end_image))
        elif operation == "reference_to_video":
            combined = list(ref_images)
            if single_image:
                combined.insert(0, str(single_image))
            if not combined:
                raise ValueError(
                    "reference_to_video requires reference_image_urls or reference_image_paths"
                )
            payload["reference_image_urls"] = [
                _resolve_media_ref(str(item)) for item in combined
            ]

        return model, operation, payload

    def _validate_resume_job(self, job: Any) -> dict[str, Any]:
        if not isinstance(job, dict):
            raise ValueError("resume_job must be a dict")
        if job.get("tool") != self.name:
            raise ValueError(
                f"resume_job tool mismatch: expected {self.name!r}, got {job.get('tool')!r}"
            )
        task_id = lxmone_client.validate_task_id(job.get("id"))
        model = str(job.get("model") or _DEFAULT_MODEL)
        if model not in VIDEO_MODELS:
            raise ValueError(f"resume_job references unknown model {model!r}")
        operation = str(job.get("operation") or "text_to_video")
        if operation not in VIDEO_MODELS[model]["operations"]:
            raise ValueError(
                f"resume_job references unsupported operation {operation!r} for {model!r}"
            )
        normalized = dict(job)
        normalized["id"] = task_id
        normalized["model"] = model
        normalized["operation"] = operation
        return normalized

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        api_key = lxmone_client.get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error=f"{lxmone_client.ENV_API_KEY} not set. {self.install_instructions}",
            )

        started = time.time()
        job: dict[str, Any] = {}
        try:
            poll_timeout = float(inputs.get("poll_timeout", 600.0))
            poll_interval = float(inputs.get("poll_interval", 3.0))
            if poll_timeout <= 0 or poll_interval <= 0:
                raise ValueError("poll_timeout and poll_interval must be positive")

            if inputs.get("resume_job") is not None:
                job = self._validate_resume_job(inputs["resume_job"])
                base_url = lxmone_client.get_base_url(
                    job.get("base_url") or inputs.get("base_url")
                )
                model = job["model"]
                operation = job["operation"]
                task_id = job["id"]
                idempotency_key = str(job.get("idempotency_key") or "")
            else:
                base_url = lxmone_client.get_base_url(inputs.get("base_url"))
                model, operation, payload = self.build_request(inputs)
                idempotency_key = str(
                    inputs.get("idempotency_key")
                    or inputs.get("external_task_id")
                    or uuid.uuid4()
                )
                submitted = lxmone_client.submit_billable_post(
                    f"{base_url}/videos",
                    payload,
                    api_key,
                    idempotency_key=idempotency_key,
                )
                raw_id = submitted.get("id") or submitted.get("task_id")
                submit_status = str(
                    submitted.get("status") or submitted.get("state") or ""
                ).strip().lower()
                if submit_status in lxmone_client.TERMINAL_FAILURE:
                    task_ref = str(raw_id or "unknown")
                    detail = submitted.get("error") or submitted.get("message") or "no detail"
                    return ToolResult(
                        success=False,
                        error=(
                            f"lxmone.xyz video task {task_ref} halted immediately with "
                            f"status '{submit_status}': {detail}. Do not resubmit automatically."
                        ),
                        data={
                            "provider": self.provider,
                            "hosting_provider": self.hosting_provider,
                            "model": model,
                            "task_id": raw_id,
                            "status": submit_status,
                            "idempotency_key": idempotency_key,
                        },
                        duration_seconds=round(time.time() - started, 2),
                        model=model,
                    )

                task_id = lxmone_client.validate_task_id(raw_id)
                job = {
                    "id": task_id,
                    "model": model,
                    "operation": operation,
                    "tool": self.name,
                    "base_url": base_url,
                    "idempotency_key": idempotency_key,
                }
                lxmone_client.save_checkpoint(inputs.get("job_path"), job)

            final_data = lxmone_client.poll_video_task(
                base_url,
                task_id,
                api_key,
                timeout=poll_timeout,
                interval=poll_interval,
            )
            video_url = lxmone_client.extract_video_url(final_data)
            if not video_url:
                return ToolResult(
                    success=False,
                    error=(
                        f"lxmone.xyz video task {task_id} completed without a downloadable video URL"
                    ),
                    data={
                        "provider": self.provider,
                        "hosting_provider": self.hosting_provider,
                        "model": model,
                        "task_id": task_id,
                        "resume_job": job,
                    },
                    duration_seconds=round(time.time() - started, 2),
                    model=model,
                )

            output_path = Path(inputs.get("output_path") or f"lxmone_{task_id}.mp4")
            written = lxmone_client.download_media(
                video_url,
                output_path,
                max_bytes=lxmone_client.MAX_VIDEO_DOWNLOAD_BYTES,
            )
        except lxmone_client.LxmoneTimeoutError as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                data={
                    "provider": self.provider,
                    "hosting_provider": self.hosting_provider,
                    "model": job.get("model"),
                    "task_id": exc.task_id,
                    "status": exc.last_status,
                    "resume_job": job,
                    "job_path": inputs.get("job_path"),
                },
                duration_seconds=round(time.time() - started, 2),
                model=job.get("model"),
            )
        except lxmone_client.LxmoneTerminalError as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                data={
                    "provider": self.provider,
                    "hosting_provider": self.hosting_provider,
                    "model": job.get("model"),
                    "task_id": exc.task_id,
                    "status": exc.status,
                    "resume_job": job,
                },
                duration_seconds=round(time.time() - started, 2),
                model=job.get("model"),
            )
        except Exception as exc:  # noqa: BLE001
            data: dict[str, Any] = {
                "provider": self.provider,
                "hosting_provider": self.hosting_provider,
            }
            if job:
                data["resume_job"] = job
                data["task_id"] = job.get("id")
            return ToolResult(
                success=False,
                error=f"lxmone.xyz video generation failed: {exc}",
                data=data,
                duration_seconds=round(time.time() - started, 2),
                model=job.get("model"),
            )

        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "hosting_provider": self.hosting_provider,
                "model": model,
                "operation": operation,
                "task_id": task_id,
                "idempotency_key": idempotency_key,
                "resume_job": job,
                "output": str(written),
                "output_path": str(written),
                "source_url": video_url,
                "usage": final_data.get("usage"),
                "cost_status": "usage_reported_unpriced",
            },
            artifacts=[str(written)],
            cost_usd=None,
            duration_seconds=round(time.time() - started, 2),
            model=model,
        )
