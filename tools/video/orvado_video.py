"""Orvado multi-model asynchronous video generation provider tool."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from tools import orvado_client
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
from tools.orvado_models import (
    PRICING_URL,
    PRICING_VERIFIED_ON,
    VIDEO_MODELS,
    VIDEO_ROUTES,
    estimate_video_cost,
)

_DEFAULT_MODEL = "kling-4.0"
_OPERATIONS = (
    "text_to_video",
    "image_to_video",
    "first_last_frame_to_video",
    "reference_to_video",
)
_LOCAL_PATH_FIELDS = (
    "reference_image_path",
    "image_path",
    "last_image_path",
    "end_image_path",
    "reference_image_paths",
    "reference_video_path",
    "reference_video_paths",
    "reference_audio_path",
    "reference_audio_paths",
)


def _save_checkpoint(job_path: str | None, data: dict[str, Any]) -> None:
    if not job_path:
        return
    target = Path(job_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".part")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp.replace(target)


def _parse_duration(value: Any, default: int) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ValueError(f"duration must be an integer number of seconds, got {value!r}")
    if isinstance(value, (int, float)):
        if float(value) != int(value):
            raise ValueError(f"duration must be a whole number of seconds, got {value!r}")
        return int(value)
    text = str(value).strip().lower().rstrip("s")
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(f"duration must be a whole number of seconds, got {value!r}") from exc


class OrvadoVideo(BaseTool):
    name = "orvado_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "orvado"
    hosting_provider = "orvado"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    resume_support = ResumeSupport.FROM_CHECKPOINT

    dependencies = ["env:ORVADO_API_KEY"]
    install_instructions = orvado_client.INSTALL_INSTRUCTIONS
    agent_skills = ["orvado", "ai-video-gen"]

    capabilities = list(_OPERATIONS)
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "first_last_frame_to_video": True,
        "reference_to_video": True,
        "first_last_frame": True,
        "mixed_media_references": True,
        "native_audio": True,
        "custom_duration": True,
        "aspect_ratio": True,
        "multi_model_gateway": True,
    }
    provider_matrix = {
        model_id: dict(routes) for model_id, routes in VIDEO_ROUTES.items()
    }
    best_for = [
        "Kling 4.0/4.5, Seedance 2.0/2.5/2.6, MAGI-2, and Runway Gen-4.5 video under one ORVADO_API_KEY",
        "text-to-video, first/last-frame image-to-video, and multimodal reference-to-video",
        "idempotent async submissions with resumable task polling",
    ]
    not_good_for = [
        "offline generation",
        "local file uploads for video inputs (Orvado async video requires public https:// URLs)",
    ]
    fallback_tools = ["atlas_video", "kling_video", "seedance_video", "runway_video"]
    quality_score = 0.86

    # Deliberately expose reference_image_url rather than image_url in the schema so
    # video_selector does not attempt to upload local files through fal.ai first.
    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "minLength": 1},
            "model": {
                "type": "string",
                "default": _DEFAULT_MODEL,
                "enum": sorted(VIDEO_MODELS),
                "description": (
                    "Exact live Orvado video model id (see get_info()['model_catalog'])."
                ),
            },
            "operation": {
                "type": "string",
                "enum": list(_OPERATIONS),
                "description": (
                    "Inferred when omitted from provided frame/reference URLs; "
                    "defaults to text_to_video."
                ),
            },
            "duration": {
                "type": ["integer", "string"],
                "default": 5,
                "description": "Clip length in whole seconds within the model's supported range.",
            },
            "resolution": {
                "type": "string",
                "description": "Target output resolution (e.g. 480p, 720p, 1080p, 4k).",
            },
            "aspect_ratio": {
                "type": "string",
                "description": "Output aspect ratio (e.g. 16:9, 9:16, 1:1, 4:3, 3:4, 21:9).",
            },
            "generate_audio": {
                "type": "boolean",
                "description": "Enable or disable native audio on models that support audio.",
            },
            "reference_image_url": {
                "type": "string",
                "description": "Public https:// URL of the first frame for image_to_video.",
            },
            "last_image_url": {
                "type": "string",
                "description": "Public https:// URL of the ending frame for first/last-frame video.",
            },
            "end_image_url": {
                "type": "string",
                "description": "Alias for last_image_url.",
            },
            "reference_image_urls": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Public https:// image reference URLs for reference_to_video.",
            },
            "reference_video_urls": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Public https:// reference video URLs (Seedance 2.6, MAGI-2).",
            },
            "reference_audio_urls": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Public https:// reference audio URLs (Seedance 2.6).",
            },
            "external_task_id": {
                "type": "string",
                "description": "Optional caller-supplied Idempotency-Key header value.",
            },
            "idempotency_key": {
                "type": "string",
                "description": "Optional explicit Idempotency-Key header value.",
            },
            "poll_interval": {"type": "number", "default": 5.0},
            "poll_timeout": {"type": "number", "default": 600.0},
            "resume_job": {
                "type": "object",
                "description": "Previously returned resume_job payload to resume polling without resubmitting.",
            },
            "job_path": {
                "type": "string",
                "description": "Optional JSON file path to persist resumable job metadata.",
            },
            "dry_run": {
                "type": "boolean",
                "default": False,
                "description": "Validate parameters and return estimated cost without calling the API.",
            },
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, disk_mb=500, network_required=True
    )
    # Paid submission: never retry automatically.
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = [
        "prompt",
        "model",
        "operation",
        "duration",
        "resolution",
        "aspect_ratio",
        "generate_audio",
        "reference_image_url",
        "last_image_url",
        "end_image_url",
        "reference_image_urls",
        "reference_video_urls",
        "reference_audio_urls",
        "resume_job",
    ]
    side_effects = [
        "submits an Orvado async video generation task",
        "writes video file to output_path",
    ]
    user_visible_verification = [
        "Watch the generated clip for prompt fidelity, motion coherence, and audio sync"
    ]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if orvado_client.get_api_key() else ToolStatus.UNAVAILABLE

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["pricing_url"] = PRICING_URL
        info["pricing_verified_on"] = PRICING_VERIFIED_ON
        info["model_catalog"] = {
            model_id: {
                "vendor": spec["vendor"],
                "family": spec["family"],
                "operations": list(spec["operations"]),
                "durations": list(spec["durations"]),
                "default_duration": spec["default_duration"],
                "resolutions": list(spec["resolutions"]),
                "default_resolution": spec["default_resolution"],
                "resolution_prices_usd": dict(spec["resolution_prices_usd"]),
                "supports_audio": spec["supports_audio"],
                "max_input_images": spec["max_input_images"],
                "image_roles": list(spec["image_roles"]),
                "supports_video_ref": spec["supports_video_ref"],
                "supports_audio_ref": spec["supports_audio_ref"],
            }
            for model_id, spec in VIDEO_MODELS.items()
        }
        return info

    def is_operation_available(self, operation: str) -> bool:
        return operation in _OPERATIONS

    @staticmethod
    def _reject_local_paths(inputs: dict[str, Any]) -> None:
        for field in _LOCAL_PATH_FIELDS:
            value = inputs.get(field)
            if value:
                raise ValueError(
                    f"Orvado video generation does not accept local file path {field!r}; "
                    "pass a public https:// URL instead."
                )

    @staticmethod
    def _collect_media(
        inputs: dict[str, Any],
    ) -> tuple[list[tuple[str, str]], list[str], list[str]]:
        images: list[tuple[str, str]] = []
        first_frame = inputs.get("reference_image_url") or inputs.get("image_url")
        last_frame = inputs.get("last_image_url") or inputs.get("end_image_url")
        if first_frame:
            images.append(("first_frame", str(first_frame)))
        if last_frame:
            images.append(("last_frame", str(last_frame)))
        for index, raw_url in enumerate(inputs.get("reference_image_urls") or []):
            if not images and index == 0 and inputs.get("operation") == "image_to_video":
                role = "first_frame"
            else:
                role = "reference_image"
            images.append((role, str(raw_url)))

        videos = [str(u) for u in (inputs.get("reference_video_urls") or []) if u]
        if inputs.get("reference_video_url") and str(inputs["reference_video_url"]) not in videos:
            videos.insert(0, str(inputs["reference_video_url"]))

        audios = [str(u) for u in (inputs.get("reference_audio_urls") or []) if u]
        return images, videos, audios

    @staticmethod
    def _infer_operation(
        inputs: dict[str, Any],
        images: list[tuple[str, str]],
        videos: list[str],
        audios: list[str],
    ) -> str:
        explicit = inputs.get("operation")
        if explicit:
            op = str(explicit)
            if op not in _OPERATIONS:
                raise ValueError(
                    f"Unsupported Orvado video operation {op!r}; choose one of {list(_OPERATIONS)}."
                )
            return op
        if videos or audios or any(role == "reference_image" for role, _ in images):
            return "reference_to_video"
        roles = {role for role, _ in images}
        if "first_frame" in roles and "last_frame" in roles:
            return "first_last_frame_to_video"
        if images:
            return "image_to_video"
        return "text_to_video"

    def _build_request(self, inputs: dict[str, Any]) -> tuple[str, str, dict[str, Any], bool]:
        self._reject_local_paths(inputs)
        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("Orvado video generation requires a non-empty prompt.")

        model = str(inputs.get("model") or _DEFAULT_MODEL).strip()
        spec = VIDEO_MODELS.get(model)
        if spec is None:
            raise ValueError(
                f"Unsupported Orvado video model id {model!r}. "
                f"Supported models: {', '.join(sorted(VIDEO_MODELS))}."
            )

        images, videos, audios = self._collect_media(inputs)
        operation = self._infer_operation(inputs, images, videos, audios)

        if operation not in spec["operations"]:
            raise ValueError(
                f"Orvado model {model!r} does not support operation {operation!r}. "
                f"Supported operations: {list(spec['operations'])}."
            )

        if images and videos:
            raise ValueError(
                "Orvado video generation cannot combine input images and input videos."
            )

        if operation == "image_to_video" and not images:
            raise ValueError(
                f"Orvado {operation} requires reference_image_url (public https:// URL)."
            )
        if operation == "first_last_frame_to_video":
            roles = {role for role, _ in images}
            if "first_frame" not in roles or "last_frame" not in roles:
                raise ValueError(
                    "Orvado first_last_frame_to_video requires both reference_image_url and last_image_url."
                )
        if operation == "reference_to_video" and not (images or videos or audios):
            raise ValueError(
                "Orvado reference_to_video requires at least one reference_image_urls, "
                "reference_video_urls, or reference_audio_urls entry."
            )

        max_images = int(spec["max_input_images"])
        if len(images) > max_images:
            if max_images == 0:
                raise ValueError(f"Orvado {model} does not support input images.")
            raise ValueError(
                f"Orvado {model} supports at most {max_images} input image"
                f"{'' if max_images == 1 else 's'}."
            )

        max_videos = 1 if spec["supports_video_ref"] else 0
        if len(videos) > max_videos:
            if max_videos == 0:
                raise ValueError(f"Orvado {model} does not support video reference inputs.")
            raise ValueError(f"Orvado {model} supports at most 1 input video.")

        max_audios = 1 if spec["supports_audio_ref"] else 0
        if len(audios) > max_audios:
            if max_audios == 0:
                raise ValueError(f"Orvado {model} does not support audio reference inputs.")
            raise ValueError(f"Orvado {model} supports at most 1 input audio reference.")

        content: list[dict[str, Any]] = []
        allowed_roles = spec["image_roles"]
        for role, raw_url in images:
            if role not in allowed_roles:
                raise ValueError(
                    f"Orvado {model} does not support input image role {role!r}. "
                    f"Supported roles: {list(allowed_roles)}."
                )
            url = orvado_client.require_https_url(raw_url, "image-to-video input")
            content.append({"type": "image_url", "image_url": {"url": url}, "role": role})
        for raw_url in videos:
            url = orvado_client.require_https_url(raw_url, "video reference input")
            content.append({"type": "video_url", "video_url": {"url": url}, "role": "reference_video"})
        for raw_url in audios:
            url = orvado_client.require_https_url(raw_url, "audio reference input")
            content.append({"type": "audio_url", "audio_url": {"url": url}, "role": "reference_audio"})

        duration = _parse_duration(inputs.get("duration"), int(spec["default_duration"]))
        if duration not in spec["durations"]:
            raise ValueError(
                f"Orvado {model} does not support duration={duration}. "
                f"Supported durations: {list(spec['durations'])}."
            )

        raw_resolution = inputs.get("resolution")
        resolution = (
            str(raw_resolution).strip().lower()
            if raw_resolution is not None and str(raw_resolution).strip()
            else str(spec["default_resolution"])
        )
        if resolution not in spec["resolutions"]:
            raise ValueError(
                f"Orvado {model} does not support resolution={raw_resolution!r}. "
                f"Supported resolutions: {list(spec['resolutions'])}."
            )

        allowed_ratios = (
            spec["image_aspect_ratios"] if (images or videos) else spec["text_aspect_ratios"]
        )
        raw_ratio = inputs.get("aspect_ratio")
        aspect_ratio: str | None = None
        if raw_ratio is not None and str(raw_ratio).strip():
            aspect_ratio = str(raw_ratio).strip()
            if allowed_ratios and aspect_ratio not in allowed_ratios:
                raise ValueError(
                    f"Orvado {model} does not support aspect_ratio={aspect_ratio!r}. "
                    f"Supported aspect ratios: {list(allowed_ratios)}."
                )
        elif not (images or videos) and allowed_ratios:
            aspect_ratio = (
                spec["default_aspect_ratio"]
                if spec["default_aspect_ratio"] in allowed_ratios
                else allowed_ratios[0]
            )

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "duration": duration,
            "resolution": resolution,
        }
        if aspect_ratio is not None:
            payload["aspect_ratio"] = aspect_ratio

        if inputs.get("generate_audio") is not None:
            if not isinstance(inputs["generate_audio"], bool):
                raise ValueError("generate_audio must be a boolean.")
            if not spec["supports_audio"]:
                raise ValueError(
                    f"Orvado {model} does not support generate_audio."
                )
            payload["generate_audio"] = inputs["generate_audio"]

        if content:
            payload["content"] = content

        return model, operation, payload, bool(videos)

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if isinstance(inputs.get("resume_job"), dict):
            return 0.0
        model = str(inputs.get("model") or _DEFAULT_MODEL).strip()
        spec = VIDEO_MODELS.get(model)
        if spec is None:
            raise ValueError(
                f"Unsupported Orvado video model id {model!r}. "
                f"Supported models: {', '.join(sorted(VIDEO_MODELS))}."
            )
        duration = _parse_duration(inputs.get("duration"), int(spec["default_duration"]))
        resolution = str(inputs.get("resolution") or spec["default_resolution"]).strip().lower()
        has_video_ref = bool(
            inputs.get("reference_video_urls") or inputs.get("reference_video_url")
        )
        return estimate_video_cost(
            model,
            duration,
            resolution,
            has_video_ref=has_video_ref,
        )

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 120.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        resume_job = inputs.get("resume_job")
        job_path = inputs.get("job_path")
        output_path = Path(inputs.get("output_path") or "orvado_video.mp4")

        if inputs.get("dry_run"):
            try:
                model, operation, payload, has_video_ref = self._build_request(inputs)
                estimated = estimate_video_cost(
                    model,
                    int(payload["duration"]),
                    str(payload["resolution"]),
                    has_video_ref=has_video_ref,
                )
            except ValueError as exc:
                return ToolResult(
                    success=False,
                    error=f"Orvado video validation failed: {exc}",
                    cost_usd=0.0,
                )
            return ToolResult(
                success=True,
                data={
                    "dry_run": True,
                    "provider": "orvado",
                    "model": model,
                    "operation": operation,
                    "request_params": payload,
                    "estimated_cost_usd": estimated,
                    "cost_status": "estimated",
                    "status": self.get_status().value,
                    "would_execute": True,
                },
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model,
            )

        api_key = orvado_client.get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error="ORVADO_API_KEY not set. " + self.install_instructions,
                cost_usd=0.0,
            )

        poll_interval = float(inputs.get("poll_interval", 5.0))
        poll_timeout = float(inputs.get("poll_timeout", 600.0))

        task_id: str | None = None
        idempotency_key: str | None = None
        payload: dict[str, Any] = {}
        model = str(inputs.get("model") or _DEFAULT_MODEL)
        operation = str(inputs.get("operation") or "text_to_video")
        estimated_cost: float | None = None
        checkpoint: dict[str, Any] = {}

        try:
            if isinstance(resume_job, dict):
                task_id = str(resume_job.get("task_id") or resume_job.get("id") or "").strip()
                if not task_id:
                    raise ValueError("resume_job must include 'task_id' (or 'id').")
                model = str(resume_job.get("model") or model)
                operation = str(resume_job.get("operation") or operation)
                idempotency_key = (
                    str(resume_job.get("idempotency_key"))
                    if resume_job.get("idempotency_key")
                    else None
                )
                if isinstance(resume_job.get("request_params"), dict):
                    payload = dict(resume_job["request_params"])
                if resume_job.get("estimated_cost_usd") is not None:
                    estimated_cost = float(resume_job["estimated_cost_usd"])
                checkpoint = {
                    "tool": self.name,
                    "provider": self.provider,
                    "task_id": task_id,
                    "id": task_id,
                    "model": model,
                    "operation": operation,
                    "idempotency_key": idempotency_key,
                    "estimated_cost_usd": estimated_cost,
                    "request_params": payload,
                }
                _save_checkpoint(job_path, checkpoint)
                completed = orvado_client.poll_video_task(
                    task_id,
                    api_key,
                    interval=poll_interval,
                    timeout=poll_timeout,
                )
            else:
                model, operation, payload, has_video_ref = self._build_request(inputs)
                estimated_cost = estimate_video_cost(
                    model,
                    int(payload["duration"]),
                    str(payload["resolution"]),
                    has_video_ref=has_video_ref,
                )
                caller_idem = inputs.get("idempotency_key") or inputs.get("external_task_id")
                submitted, idempotency_key = orvado_client.submit_video(
                    payload,
                    api_key,
                    idempotency_key=str(caller_idem) if caller_idem else None,
                )
                task_id = str(submitted["id"]).strip()
                checkpoint = {
                    "tool": self.name,
                    "provider": self.provider,
                    "task_id": task_id,
                    "id": task_id,
                    "model": model,
                    "operation": operation,
                    "idempotency_key": idempotency_key,
                    "estimated_cost_usd": estimated_cost,
                    "request_params": payload,
                }
                _save_checkpoint(job_path, checkpoint)

                if orvado_client.read_task_status(submitted, task_id=task_id) == "completed":
                    orvado_client.extract_video_urls(submitted, task_id=task_id)
                    completed = submitted
                else:
                    completed = orvado_client.poll_video_task(
                        task_id,
                        api_key,
                        interval=poll_interval,
                        timeout=poll_timeout,
                    )

            output_urls = orvado_client.extract_video_urls(completed, task_id=task_id)
            orvado_client.download_to_path(output_urls[0], output_path)
        except orvado_client.OrvadoTimeoutError as exc:
            _save_checkpoint(job_path, checkpoint)
            return ToolResult(
                success=False,
                error=str(exc),
                data={
                    "provider": self.provider,
                    "model": model,
                    "operation": operation,
                    "task_id": task_id,
                    "resume_job": checkpoint,
                    **({"job_path": str(job_path)} if job_path else {}),
                },
                cost_usd=None,
                duration_seconds=round(time.time() - started, 2),
                model=model,
            )
        except (orvado_client.OrvadoError, ValueError, KeyError) as exc:
            return ToolResult(
                success=False,
                error=f"Orvado video generation failed: {exc}",
                data=({"task_id": task_id, "resume_job": checkpoint} if task_id else {}),
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model,
            )
        except Exception as exc:  # noqa: BLE001
            return ToolResult(
                success=False,
                error=f"Orvado video generation failed: {exc}",
                data=({"task_id": task_id, "resume_job": checkpoint} if task_id else {}),
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model,
            )

        from tools.video._shared import probe_output

        probed = probe_output(output_path)
        resolved_model = str(completed.get("model") or model)
        billing_status = completed.get("billing_status")
        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "model": resolved_model,
                "prompt": inputs.get("prompt", payload.get("prompt", "")),
                "operation": operation,
                "task_id": task_id,
                "idempotency_key": idempotency_key,
                **({"billing_status": billing_status} if billing_status else {}),
                "output": str(output_path),
                "output_path": str(output_path),
                "source_url": output_urls[0],
                "source_urls": output_urls,
                "format": output_path.suffix.lstrip(".") or "mp4",
                "request_params": payload,
                "resume_job": checkpoint,
                **({"job_path": str(job_path)} if job_path else {}),
                "cost_status": "estimated" if estimated_cost is not None else "unquoted",
                **probed,
            },
            artifacts=[str(output_path)],
            cost_usd=estimated_cost,
            duration_seconds=round(time.time() - started, 2),
            model=resolved_model,
        )
