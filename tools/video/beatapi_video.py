"""BeatAPI asynchronous multi-model video generation (`POST /v1/videos/tasks`).

Unlocks flagship high-value video models behind one ``BEATAPI_API_KEY``:
- ``muse-video-2`` ($0.01/s at 720p, 4-30s or stitched scenes up to 300s,
  native audio, up to 20 multimodal references, keyframes, edit/extend)
- ``seedance-2.6`` (4-30s, 720p/1080p/4K, first/last frame and multimodal
  references, edit/extend, native audio)
- ``happywan`` (4-45s, 480p/720p/1080p, first/last frame and up to 50 image /
  10 video / 10 audio references, edit/extend, native audio)

Safety & billing guarantees:
- Request schemas and rates are pinned in ``tools/provider_contracts/beatapi_models.json``
  from BeatAPI's live catalog (``GET /v1/media/models`` and ``GET /v1/pricing``).
- Paid submissions are never retried automatically (``RetryPolicy(max_retries=0)``).
- Accepted ``task_id`` values are persisted immediately into ``resume_job`` (and
  optional ``job_path``) so timed-out polls or interrupted downloads can recover
  via poll-only ``resume_job`` without double-charging.
- ``estimate_cost()`` validates and prices the effective merged payload
  (including ``provider_params``) without uploading local files.
"""

from __future__ import annotations

import math
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jsonschema import Draft202012Validator, ValidationError

from tools import beatapi_client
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

_DEFAULT_MODEL = "muse-video-2"
_OPERATIONS = (
    "text_to_video",
    "image_to_video",
    "first_last_frame_to_video",
    "reference_to_video",
    "video_edit",
    "video_extend",
)
_DRY_RUN_PLACEHOLDER = "https://dry-run.invalid/"


def _validate_https_url(value: str, label: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(
            f"{label} must be a public https:// URL (got {value!r}); pass local files via *_path inputs"
        )
    return value


class BeatAPIVideo(BaseTool):
    name = "beatapi_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "beatapi"
    explicit_provider_models = {"happywan"}  # Bare HappyWan routes to fal.
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.API
    resume_support = ResumeSupport.FROM_CHECKPOINT

    dependencies = ["env:BEATAPI_API_KEY"]
    install_instructions = beatapi_client.INSTALL_INSTRUCTIONS
    agent_skills = ["beatapi", "ai-video-gen"]
    quality_score = 0.88

    capabilities = list(_OPERATIONS)
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "first_last_frame_to_video": True,
        "reference_to_video": True,
        "video_edit": True,
        "video_extend": True,
        "first_last_frame": True,
        "mixed_media_references": True,
        "native_audio": True,
        "custom_duration": True,
        "aspect_ratio": True,
        "seed": True,
        "multi_model_gateway": True,
    }
    models = {
        "muse-video-2": {
            "text_to_video": "/v1/videos/tasks",
            "reference_to_video": "/v1/videos/tasks",
            "video_edit": "/v1/videos/tasks",
            "video_extend": "/v1/videos/tasks",
        },
        "seedance-2.6": {op: "/v1/videos/tasks" for op in _OPERATIONS},
        "happywan": {op: "/v1/videos/tasks" for op in _OPERATIONS},
    }
    provider_matrix = {
        model_id: dict(routes) for model_id, routes in models.items()
    }
    best_for = [
        "Muse Video 2 high-value 720p video with native audio ($0.01/sec), scenes, keyframes, and up to 20 references",
        "Seedance 2.6 up to 4K first/last-frame, multimodal reference, edit, and extend workflows",
        "HappyWan 4-45s clips with up to 50 image / 10 video / 10 audio references at 480p-1080p",
        "single BEATAPI_API_KEY multi-model gateway with strict pre-billing validation and poll-only resume",
    ]
    not_good_for = [
        "offline generation",
        "free-tier generation (BeatAPI video models require prepaid USD balance)",
    ]
    fallback_tools = ["seedance_video", "kling_video", "minimax_video", "veo_video"]

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=1500, network_required=True
    )
    # Paid submission: never retried automatically.
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = [
        "model",
        "model_id",
        "model_name",
        "operation",
        "generation_mode",
        "prompt",
        "duration",
        "seconds",
        "resolution",
        "aspect_ratio",
        "ratio",
        "seed",
        "generate_audio",
        "audio_prompt",
        "task_type",
        "keyframes",
        "scenes",
        "image_url",
        "image_path",
        "reference_image_url",
        "reference_image_path",
        "first_frame_image",
        "last_frame_image_url",
        "last_frame_image_path",
        "last_frame_image",
        "last_image_url",
        "last_image_path",
        "end_image_url",
        "reference_images",
        "reference_videos",
        "reference_audios",
        "reference_image_urls",
        "reference_video_urls",
        "reference_audio_urls",
        "reference_image_paths",
        "reference_video_paths",
        "reference_audio_paths",
        "video_url",
        "video_path",
        "reference_video_url",
        "reference_video_path",
        "reference_video_seconds",
        "provider_params",
        "resume_job",
    ]
    side_effects = [
        "submits a paid BeatAPI video generation task",
        "uploads local reference/frame files to BeatAPI /v1/files when provided",
        "writes an MP4 file to output_path and an optional job checkpoint to job_path",
    ]
    user_visible_verification = [
        "Inspect the generated clip for prompt fidelity, motion coherence, and synchronized audio",
        "Verify settled cost in data.usage against the preflight estimate",
    ]

    # Note: intentionally omit `image_url` from input_schema properties so
    # video_selector does not auto-upload local frames to fal.ai before calling
    # beatapi_video (BeatAPI uploads local files natively via POST /v1/files).
    input_schema = {
        "type": "object",
        "anyOf": [
            {"required": ["prompt"]},
            {"required": ["resume_job"]},
        ],
        "properties": {
            "prompt": {"type": "string", "minLength": 1, "maxLength": 20000},
            "model": {
                "type": "string",
                "enum": ["muse-video-2", "seedance-2.6", "happywan"],
                "default": _DEFAULT_MODEL,
                "description": "Exact BeatAPI video model id. Inspect get_info()['model_catalog'] for supported parameters and rates.",
            },
            "model_id": {"type": "string", "description": "Alias for model."},
            "model_name": {"type": "string", "description": "Alias for model."},
            "operation": {
                "type": "string",
                "enum": list(_OPERATIONS) + ["generate"],
                "description": "Inferred from inputs when omitted.",
            },
            "duration": {
                "type": ["integer", "string"],
                "description": "Whole seconds within the selected model's allowed range (fail-closed, never clamped).",
            },
            "seconds": {"type": ["integer", "string"], "description": "Alias for duration."},
            "resolution": {
                "type": "string",
                "description": "Exact resolution enum for the selected model (e.g. 720p, 1080p, 4K, 480p).",
            },
            "aspect_ratio": {
                "type": "string",
                "description": "Exact aspect ratio enum for the selected model.",
            },
            "ratio": {"type": "string", "description": "Alias for aspect_ratio."},
            "seed": {"type": "integer"},
            "generate_audio": {"type": "boolean"},
            "audio_prompt": {"type": "string", "maxLength": 2000},
            "task_type": {"type": "string", "enum": ["auto", "reference", "edit", "extend"]},
            "keyframes": {"type": "array", "items": {"type": "object"}},
            "scenes": {"type": "array", "items": {"type": "object"}},
            "reference_image_url": {"type": "string", "description": "First-frame HTTPS image URL (seedance-2.6 / happywan)."},
            "reference_image_path": {"type": "string", "description": "Local first-frame image; uploaded natively to BeatAPI /v1/files."},
            "first_frame_image": {"type": "string", "description": "Alias for reference_image_url."},
            "last_frame_image_url": {"type": "string", "description": "Last-frame HTTPS image URL."},
            "last_frame_image_path": {"type": "string", "description": "Local last-frame image; uploaded natively to BeatAPI /v1/files."},
            "last_frame_image": {"type": "string", "description": "Alias for last_frame_image_url."},
            "last_image_url": {"type": "string", "description": "Alias for last_frame_image_url."},
            "last_image_path": {"type": "string", "description": "Alias for last_frame_image_path."},
            "end_image_url": {"type": "string", "description": "Alias for last_frame_image_url."},
            "reference_images": {"type": "array", "items": {"type": "string"}},
            "reference_videos": {"type": "array", "items": {"type": "string"}},
            "reference_audios": {"type": "array", "items": {"type": "string"}},
            "reference_image_urls": {"type": "array", "items": {"type": "string"}},
            "reference_video_urls": {"type": "array", "items": {"type": "string"}},
            "reference_audio_urls": {"type": "array", "items": {"type": "string"}},
            "reference_image_paths": {"type": "array", "items": {"type": "string"}},
            "reference_video_paths": {"type": "array", "items": {"type": "string"}},
            "reference_audio_paths": {"type": "array", "items": {"type": "string"}},
            "reference_video_url": {"type": "string", "description": "Single reference/source video HTTPS URL (for edit/extend)."},
            "reference_video_path": {"type": "string", "description": "Single local reference/source video path (for edit/extend)."},
            "reference_video_seconds": {
                "type": "number",
                "minimum": 0,
                "description": "Total seconds of supplied reference video(s). Required for preflight pricing on seedance-2.6 and happywan when reference_videos are provided.",
            },
            "provider_params": {
                "type": "object",
                "description": "Extra BeatAPI fields merged into the request before schema validation and cost estimation.",
            },
            "dry_run": {
                "type": "boolean",
                "default": False,
                "description": "Validate inputs and return estimated cost without uploading files or submitting a task.",
            },
            "output_path": {"type": "string"},
            "job_path": {"type": "string", "description": "Optional JSON file path to persist accepted task_id for resume."},
            "resume_job": {"type": "object", "description": "Job metadata from a timed-out or interrupted call; polls without resubmitting."},
            "poll_timeout": {"type": "number", "exclusiveMinimum": 0, "default": 900.0},
            "poll_interval": {"type": "number", "exclusiveMinimum": 0, "default": 5.0},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "provider": {"type": "string"},
            "model": {"type": "string"},
            "operation": {"type": "string"},
            "task_id": {"type": "string"},
            "request_id": {"type": ["string", "null"]},
            "output": {"type": "string"},
            "output_path": {"type": "string"},
            "source_url": {"type": "string"},
            "request": {"type": "object"},
            "usage": {"type": ["object", "null"]},
            "cost_status": {"type": "string", "enum": ["settled", "estimated", "unavailable"]},
            "estimated_cost_usd": {"type": ["number", "null"]},
            "resume_job": {"type": "object"},
        },
    }

    def __init__(self) -> None:
        self.contract = beatapi_client.load_contract()
        self._video_models: dict[str, dict[str, Any]] = self.contract["video_models"]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if beatapi_client.get_api_key() else ToolStatus.UNAVAILABLE

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["hosting_provider"] = self.provider
        info["model_catalog"] = {
            model_id: {
                "name": spec["name"],
                "operations": list(spec["operations"]),
                "input_modes": list(spec["input_modes"]),
                "default_duration": spec["default_duration"],
                "duration_range": [
                    spec["input_schema"]["properties"]["duration"]["minimum"],
                    spec["input_schema"]["properties"]["duration"]["maximum"],
                ],
                "default_resolution": spec["default_resolution"],
                "resolutions": list(spec["input_schema"]["properties"]["resolution"]["enum"]),
                "aspect_ratios": list(spec["input_schema"]["properties"]["aspect_ratio"]["enum"]),
                "verified_on": spec["verified_on"],
                "pricing": spec["pricing"],
            }
            for model_id, spec in self._video_models.items()
        }
        info["billing"] = {
            "model": "bring_your_own_key",
            "prepaid": True,
            "free_tier": False,
            "api_keys_url": self.contract["_about"]["api_keys_url"],
            "pricing_url": self.contract["_about"]["pricing_url"],
        }
        return info

    # ------------------------------------------------------------------
    # Cost & runtime estimation (preflight, zero uploads, zero network)
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_model_input(inputs: dict[str, Any]) -> str:
        candidates: list[tuple[str, str]] = []
        for key in ("model", "model_id", "model_name"):
            raw = inputs.get(key)
            if raw is not None and str(raw).strip():
                candidates.append((key, str(raw).strip()))
        if not candidates:
            return _DEFAULT_MODEL
        distinct = {val for _, val in candidates}
        if len(distinct) > 1:
            detail = ", ".join(f"{k}={v!r}" for k, v in candidates)
            raise ValueError(f"Conflicting model aliases provided: {detail}")
        return candidates[0][1]

    def _validate_resume_job(self, raw_resume: Any) -> dict[str, Any]:
        if not isinstance(raw_resume, dict):
            raise ValueError("resume_job must be an object containing task_id and tool='beatapi_video'")
        task_id = str(raw_resume.get("task_id") or raw_resume.get("id") or "").strip()
        if raw_resume.get("tool") != self.name or not task_id:
            raise ValueError(
                "resume_job is invalid: must include tool='beatapi_video' and a non-empty task_id"
            )
        job = dict(raw_resume)
        job["id"] = task_id
        job["task_id"] = task_id
        return job

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if "resume_job" in inputs:
            job = self._validate_resume_job(inputs["resume_job"])
            return round(float(job.get("estimated_cost_usd") or 0.0), 6)

        _, model_id, payload = self._build_request({**inputs, "dry_run": True}, api_key=None)
        return self._estimate_payload_cost(model_id, payload, inputs.get("reference_video_seconds"))

    @staticmethod
    def _parse_positive_ref_seconds(reference_video_seconds: Any, context: str) -> float:
        if reference_video_seconds is None:
            raise PriceQuoteRequired(context)
        if isinstance(reference_video_seconds, bool):
            raise ValueError("reference_video_seconds must be a positive number, got boolean")
        try:
            val = float(reference_video_seconds)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"reference_video_seconds must be a positive number, got {reference_video_seconds!r}") from exc
        if not math.isfinite(val) or val <= 0:
            raise ValueError(f"reference_video_seconds must be a positive number (> 0), got {reference_video_seconds!r}")
        return val

    def _estimate_payload_cost(
        self,
        model_id: str,
        payload: dict[str, Any],
        reference_video_seconds: Any,
    ) -> float:
        spec = self._video_models[model_id]
        pricing = spec["pricing"]
        resolution = str(payload.get("resolution") or spec["default_resolution"])
        rates = pricing["usd_per_output_second"]
        if resolution not in rates:
            raise PriceQuoteRequired(
                f"No published BeatAPI rate for {model_id} at resolution={resolution!r}; "
                f"supported resolutions: {list(rates)}"
            )

        if payload.get("scenes"):
            billable_output_seconds = sum(int(s["duration"]) for s in payload["scenes"])
        elif model_id == "happywan" and payload.get("task_type") == "edit":
            ref_val = self._parse_positive_ref_seconds(
                reference_video_seconds,
                "happywan video_edit keeps the reference video's duration; "
                "pass reference_video_seconds for an accurate preflight estimate",
            )
            billable_output_seconds = math.ceil(ref_val)
        else:
            raw_dur = payload.get("duration")
            if raw_dur is None:
                if payload.get("task_type") == "edit":
                    ref_val = self._parse_positive_ref_seconds(
                        reference_video_seconds,
                        f"{model_id} video_edit keeps the reference video's duration; "
                        "pass reference_video_seconds for an accurate preflight estimate",
                    )
                    billable_output_seconds = math.ceil(ref_val)
                else:
                    billable_output_seconds = int(spec["default_duration"])
            else:
                billable_output_seconds = int(raw_dur)

        has_ref_videos = bool(payload.get("reference_videos"))
        ref_rates = pricing.get("usd_per_reference_video_second")

        if has_ref_videos and ref_rates:
            ref_secs_val = self._parse_positive_ref_seconds(
                reference_video_seconds,
                f"{model_id} bills reference video input seconds alongside output seconds; "
                "pass reference_video_seconds for an accurate preflight estimate",
            )
            ref_billable = (
                math.ceil(ref_secs_val)
                if pricing["billing_mode"] == "per_output_plus_reference_video_second"
                else ref_secs_val
            )
            v2v_out_rates = pricing.get("usd_per_v2v_output_second") or rates
            cost = (
                float(v2v_out_rates[resolution]) * billable_output_seconds
                + float(ref_rates[resolution]) * ref_billable
            )
            return round(cost, 6)

        return round(float(rates[resolution]) * billable_output_seconds, 6)

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        try:
            model_id = self._resolve_model_input(inputs)
        except ValueError:
            model_id = _DEFAULT_MODEL
        spec = self._video_models.get(model_id)
        default_dur = spec["default_duration"] if spec else 10
        raw_dur = inputs.get("duration") if inputs.get("duration") is not None else inputs.get("seconds")
        if raw_dur is None:
            raw_dur = default_dur
        try:
            dur = max(1, int(raw_dur))
        except (TypeError, ValueError):
            dur = default_dur
        return float(60 + dur * 8)

    def is_operation_available(self, operation: str) -> bool:
        return operation in _OPERATIONS

    # ------------------------------------------------------------------
    # Execution with poll-only resume
    # ------------------------------------------------------------------

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        api_key = beatapi_client.get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error="BEATAPI_API_KEY not set. " + self.install_instructions,
                cost_usd=0.0,
            )

        has_explicit_resume = "resume_job" in inputs
        job: dict[str, Any] = {}
        try:
            model_id = (
                str(inputs["resume_job"].get("model"))
                if has_explicit_resume and isinstance(inputs["resume_job"], dict) and inputs["resume_job"].get("model")
                else self._resolve_model_input(inputs)
            )
        except ValueError:
            model_id = _DEFAULT_MODEL

        try:
            if has_explicit_resume:
                job = self._validate_resume_job(inputs["resume_job"])
                model_id = str(job.get("model") or model_id)
            else:
                # Validate and price BEFORE uploading any local files or submitting a paid task.
                operation, model_id, dry_payload = self._build_request({**inputs, "dry_run": True}, api_key=None)
                estimate = self._estimate_payload_cost(
                    model_id, dry_payload, inputs.get("reference_video_seconds")
                )

                if inputs.get("dry_run"):
                    return ToolResult(
                        success=True,
                        data={
                            "provider": self.provider,
                            "model": model_id,
                            "operation": operation,
                            "dry_run": True,
                            "request": dry_payload,
                            "local_files": self._local_files(inputs),
                            "estimated_cost_usd": estimate,
                            "cost_status": "estimated",
                        },
                        cost_usd=0.0,
                        duration_seconds=round(time.time() - started, 2),
                        model=model_id,
                    )

                operation, model_id, payload = self._build_request(inputs, api_key=api_key)
                estimate = self._estimate_payload_cost(
                    model_id, payload, inputs.get("reference_video_seconds")
                )

                idempotency_key = str(uuid.uuid4())
                submitted = beatapi_client.create_task(
                    "/v1/videos/tasks",
                    payload,
                    api_key,
                    idempotency_key=idempotency_key,
                )
                task_id = str(submitted["id"])
                job = {
                    "id": task_id,
                    "task_id": task_id,
                    "tool": self.name,
                    "provider": self.provider,
                    "model": model_id,
                    "operation": operation,
                    "request": payload,
                    "request_id": submitted.get("request_id"),
                    "idempotency_key": idempotency_key,
                    "estimated_cost_usd": estimate,
                    "submitted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
                from tools.provider_jobs import save_job

                save_job(inputs.get("job_path"), job)

            task_id = str(job["task_id"])

            try:
                task_data = beatapi_client.poll_task(
                    task_id,
                    api_key,
                    timeout=float(inputs.get("poll_timeout", 900.0)),
                    interval=float(inputs.get("poll_interval", 5.0)),
                )
            except TimeoutError as exc:
                return ToolResult(
                    success=False,
                    error=beatapi_client.redact_secret(str(exc), api_key),
                    data={
                        "provider": self.provider,
                        "model": model_id,
                        "task_id": task_id,
                        "resume_job": job,
                        "retryable": True,
                    },
                    cost_usd=0.0,
                    duration_seconds=round(time.time() - started, 2),
                    model=model_id,
                )

            urls = beatapi_client.extract_media_urls(task_data, preferred_type="video")
            if not urls:
                raise beatapi_client.BeatAPIError(
                    f"Completed BeatAPI task {task_id} returned no video URL",
                    task_id=task_id,
                    request_id=task_data.get("request_id"),
                )
            video_url = urls[0]
            output_path = Path(inputs.get("output_path") or f"beatapi_{task_id}.mp4")
            artifact = beatapi_client.download_output(video_url, output_path)

            from tools.video._shared import probe_output

            probed = probe_output(Path(artifact))
            cost_usd, cost_status, usage = beatapi_client.extract_settled_cost(
                task_data, job.get("estimated_cost_usd")
            )
            request = job.get("request") or {}
            return ToolResult(
                success=True,
                data={
                    "provider": self.provider,
                    "model": model_id,
                    "operation": job.get("operation"),
                    "task_id": task_id,
                    "request_id": task_data.get("request_id") or job.get("request_id"),
                    "output": artifact,
                    "output_path": artifact,
                    "source_url": video_url,
                    "format": Path(artifact).suffix.lstrip(".") or "mp4",
                    "request": request,
                    "usage": usage,
                    "cost_status": cost_status,
                    "estimated_cost_usd": job.get("estimated_cost_usd"),
                    "resume_job": job,
                    **probed,
                },
                artifacts=[artifact],
                cost_usd=cost_usd,
                duration_seconds=round(time.time() - started, 2),
                seed=request.get("seed"),
                model=model_id,
            )

        except PriceQuoteRequired as exc:
            return ToolResult(
                success=False,
                error=beatapi_client.redact_secret(str(exc), api_key),
                data={
                    "provider": self.provider,
                    "model": model_id,
                    "code": "price_quote_required",
                    "retryable": False,
                },
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model_id,
            )
        except beatapi_client.BeatAPIUncertainSubmissionError as exc:
            err_data: dict[str, Any] = {
                "provider": self.provider,
                "model": model_id,
                "code": exc.code,
                "outcome_unknown": True,
                "retryable": False,
                "idempotency_key": exc.idempotency_key,
            }
            if exc.status is not None:
                err_data["status"] = exc.status
            if exc.request_id:
                err_data["request_id"] = exc.request_id
            return ToolResult(
                success=False,
                error=beatapi_client.redact_secret(str(exc), api_key),
                data=err_data,
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model_id,
            )
        except beatapi_client.BeatAPIError as exc:
            data: dict[str, Any] = {
                "provider": self.provider,
                "model": model_id,
                "code": exc.code,
                "retryable": exc.retryable,
            }
            if exc.request_id:
                data["request_id"] = exc.request_id
            if exc.retry_after:
                data["retry_after"] = exc.retry_after
            if exc.idempotency_key:
                data["idempotency_key"] = exc.idempotency_key
            fail_cost_usd = 0.0
            if exc.usage:
                data["usage"] = exc.usage
                fail_cost_usd, fail_cost_status, _ = beatapi_client.extract_settled_cost(
                    {"usage": exc.usage}, 0.0
                )
                data["cost_status"] = fail_cost_status
            if job.get("task_id"):
                data["task_id"] = job["task_id"]
                data["resume_job"] = job
            return ToolResult(
                success=False,
                error=beatapi_client.redact_secret(str(exc), api_key),
                data=data,
                cost_usd=fail_cost_usd,
                duration_seconds=round(time.time() - started, 2),
                model=model_id,
            )
        except Exception as exc:  # noqa: BLE001
            data = {"provider": self.provider, "model": model_id}
            if job.get("task_id"):
                data["task_id"] = job["task_id"]
                data["resume_job"] = job
                data["retryable"] = True
            return ToolResult(
                success=False,
                error=f"BeatAPI video generation failed: {beatapi_client.redact_secret(exc, api_key)}",
                data=data,
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model_id,
            )

    # ------------------------------------------------------------------
    # Strict fail-closed request builder
    # ------------------------------------------------------------------

    def _build_request(
        self,
        inputs: dict[str, Any],
        *,
        api_key: str | None,
    ) -> tuple[str, str, dict[str, Any]]:
        model_id = self._resolve_model_input(inputs)
        if model_id not in self._video_models:
            raise ValueError(
                f"Unsupported BeatAPI video model {model_id!r}; "
                f"choose one of: {', '.join(self._video_models)}"
            )
        spec = self._video_models[model_id]
        props = spec["input_schema"]["properties"]
        uploading = bool(api_key) and not bool(inputs.get("dry_run"))

        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required")
        max_prompt = int(props["prompt"]["maxLength"])
        if len(prompt) > max_prompt:
            raise ValueError(f"prompt length {len(prompt)} exceeds {model_id} maximum of {max_prompt} characters")

        operation = self._resolve_operation(inputs, spec)
        if operation not in spec["operations"]:
            if model_id == "muse-video-2" and operation in {"image_to_video", "first_last_frame_to_video"}:
                raise ValueError(
                    f"model 'muse-video-2' does not support operation={operation!r} (no first/last frame inputs); "
                    f"pass model='seedance-2.6' or model='happywan' for frame conditioning, or use "
                    f"operation='reference_to_video' with reference_images "
                    f"(supported operations for muse-video-2: {', '.join(spec['operations'])})"
                )
            raise ValueError(
                f"model {model_id!r} does not support operation={operation!r}; "
                f"supported operations: {', '.join(spec['operations'])}"
            )

        payload: dict[str, Any] = {"model": model_id, "prompt": prompt}

        # Duration (fail-closed, never clamped; handle explicit duration=None cleanly)
        raw_duration = inputs.get("duration") if inputs.get("duration") is not None else inputs.get("seconds")
        extra_preview = inputs.get("provider_params") if isinstance(inputs.get("provider_params"), dict) else {}
        effective_edit = operation == "video_edit" or str(extra_preview.get("task_type") or "").strip().lower() == "edit"
        if raw_duration is not None:
            payload["duration"] = self._validate_duration(raw_duration, model_id, props["duration"])
        elif not effective_edit and not inputs.get("scenes") and not extra_preview.get("scenes"):
            payload["duration"] = int(spec["default_duration"])

        # Resolution (fail-closed, exact enum match)
        allowed_res = list(props["resolution"]["enum"])
        raw_res = inputs.get("resolution")
        if raw_res is not None:
            res_str = str(raw_res).strip()
            if res_str not in allowed_res:
                raise ValueError(
                    f"resolution={raw_res!r} is not supported for {model_id}; "
                    f"allowed values: {', '.join(allowed_res)}"
                )
            payload["resolution"] = res_str
        else:
            payload["resolution"] = str(spec["default_resolution"])

        # Aspect ratio (fail-closed, exact enum match)
        allowed_ratios = list(props["aspect_ratio"]["enum"])
        raw_ratio = inputs.get("aspect_ratio") if inputs.get("aspect_ratio") is not None else inputs.get("ratio")
        if raw_ratio is not None:
            ratio_str = str(raw_ratio).strip()
            if ratio_str not in allowed_ratios:
                raise ValueError(
                    f"aspect_ratio={raw_ratio!r} is not supported for {model_id}; "
                    f"allowed values: {', '.join(allowed_ratios)}"
                )
            payload["aspect_ratio"] = ratio_str
        elif spec.get("default_aspect_ratio") and operation not in {"video_edit", "video_extend"}:
            payload["aspect_ratio"] = str(spec["default_aspect_ratio"])

        if inputs.get("generate_audio") is not None:
            if not isinstance(inputs["generate_audio"], bool):
                raise ValueError("generate_audio must be a boolean")
            payload["generate_audio"] = inputs["generate_audio"]

        if inputs.get("audio_prompt") is not None:
            if "audio_prompt" not in props:
                raise ValueError(f"audio_prompt is not supported for {model_id}")
            payload["audio_prompt"] = str(inputs["audio_prompt"]).strip()

        if inputs.get("seed") is not None:
            if "seed" not in props:
                raise ValueError(f"seed is not supported for {model_id}")
            seed_val = self._parse_exact_int(inputs["seed"], "seed")
            min_s = int(props["seed"]["minimum"])
            max_s = int(props["seed"]["maximum"])
            if not (min_s <= seed_val <= max_s):
                raise ValueError(f"seed={seed_val} out of range for {model_id}; allowed: {min_s}..{max_s}")
            payload["seed"] = seed_val

        if inputs.get("keyframes") is not None:
            if not spec["supports_keyframes"]:
                raise ValueError(f"keyframes are not supported for {model_id}")
            payload["keyframes"] = inputs["keyframes"]

        if inputs.get("scenes") is not None:
            if not spec["supports_scenes"]:
                raise ValueError(f"scenes are not supported for {model_id}")
            payload["scenes"] = inputs["scenes"]

        # Media inputs: frames vs references
        first_frame = self._resolve_single_media(
            url=inputs.get("reference_image_url") or inputs.get("image_url") or inputs.get("first_frame_image"),
            path=inputs.get("reference_image_path") or inputs.get("image_path"),
            api_key=api_key,
            uploading=uploading,
            label="first frame",
        )
        last_frame = self._resolve_single_media(
            url=inputs.get("last_frame_image_url") or inputs.get("last_frame_image") or inputs.get("last_image_url") or inputs.get("end_image_url"),
            path=inputs.get("last_frame_image_path") or inputs.get("last_image_path"),
            api_key=api_key,
            uploading=uploading,
            label="last frame",
        )
        ref_images = self._collect_media_list(
            inputs,
            ("reference_images", "reference_image_urls"),
            ("reference_image_paths",),
            api_key=api_key,
            uploading=uploading,
            label="reference_images",
        )
        ref_videos = self._collect_media_list(
            inputs,
            ("reference_videos", "reference_video_urls", "reference_video_url", "video_url"),
            ("reference_video_paths", "reference_video_path", "video_path"),
            api_key=api_key,
            uploading=uploading,
            label="reference_videos",
        )
        ref_audios = self._collect_media_list(
            inputs,
            ("reference_audios", "reference_audio_urls"),
            ("reference_audio_paths",),
            api_key=api_key,
            uploading=uploading,
            label="reference_audios",
        )

        has_frames = bool(first_frame or last_frame)
        has_refs = bool(ref_images or ref_videos or ref_audios)

        if has_frames and has_refs:
            raise ValueError("images (first/last frames) cannot be combined with reference_* inputs")

        if operation == "text_to_video":
            if has_frames:
                raise ValueError("text_to_video does not take frame inputs; use image_to_video or first_last_frame_to_video")
            if has_refs:
                raise ValueError("text_to_video does not take reference inputs; use reference_to_video")
        elif operation == "image_to_video":
            if not first_frame:
                raise ValueError("image_to_video requires reference_image_url or reference_image_path")
            frames = [first_frame] + ([last_frame] if last_frame else [])
            payload["images"] = frames
        elif operation == "first_last_frame_to_video":
            if not (first_frame and last_frame):
                raise ValueError("first_last_frame_to_video requires both a first frame and a last frame")
            payload["images"] = [first_frame, last_frame]
        elif operation == "reference_to_video":
            if not has_refs:
                raise ValueError("reference_to_video requires at least one reference_images, reference_videos, or reference_audios entry")
            if ref_images:
                payload["reference_images"] = ref_images
            if ref_videos:
                payload["reference_videos"] = ref_videos
            if ref_audios:
                payload["reference_audios"] = ref_audios
            payload["task_type"] = str(inputs.get("task_type") or "reference")
        elif operation in {"video_edit", "video_extend"}:
            if not ref_videos:
                raise ValueError(f"{operation} requires at least one reference video via reference_videos or reference_video_path/url")
            payload["reference_videos"] = ref_videos
            if ref_images:
                payload["reference_images"] = ref_images
            if ref_audios:
                payload["reference_audios"] = ref_audios
            payload["task_type"] = "edit" if operation == "video_edit" else "extend"

        if inputs.get("task_type") is not None:
            payload["task_type"] = str(inputs["task_type"]).strip()

        # Merge provider_params BEFORE final schema & rule validation and cost estimation!
        extra = inputs.get("provider_params")
        if extra is not None:
            if not isinstance(extra, dict):
                raise ValueError("provider_params must be a JSON object")
            if "model" in extra and str(extra["model"]) != model_id:
                raise ValueError(
                    f"provider_params.model ({extra['model']!r}) cannot override model ({model_id!r})"
                )
            payload.update(extra)

        self._validate_final_payload(model_id, spec, payload)
        return operation, model_id, payload

    def _validate_final_payload(
        self,
        model_id: str,
        spec: dict[str, Any],
        payload: dict[str, Any],
    ) -> None:
        schema = spec["input_schema"]
        props = schema["properties"]

        # Explicit fail-closed messages for common overrides via provider_params
        if "resolution" in payload and payload["resolution"] not in props["resolution"]["enum"]:
            raise ValueError(
                f"resolution={payload['resolution']!r} is not supported for {model_id}; "
                f"allowed values: {', '.join(props['resolution']['enum'])}"
            )
        if "aspect_ratio" in payload and payload["aspect_ratio"] not in props["aspect_ratio"]["enum"]:
            raise ValueError(
                f"aspect_ratio={payload['aspect_ratio']!r} is not supported for {model_id}; "
                f"allowed values: {', '.join(props['aspect_ratio']['enum'])}"
            )
        if "duration" in payload:
            payload["duration"] = self._validate_duration(payload["duration"], model_id, props["duration"])

        if payload.get("images") and any(
            payload.get(k) for k in ("reference_images", "reference_videos", "reference_audios")
        ):
            raise ValueError("images cannot be combined with reference inputs")

        if payload.get("generate_audio") is False and payload.get("audio_prompt"):
            raise ValueError("audio_prompt cannot be combined with generate_audio=false")

        if payload.get("task_type") in {"edit", "extend"} and not payload.get("reference_videos"):
            raise ValueError(
                f"{model_id} task_type={payload['task_type']!r} requires at least one entry in reference_videos"
            )

        if model_id == "muse-video-2":
            total_refs = (
                len(payload.get("reference_images") or [])
                + len(payload.get("reference_videos") or [])
                + len(payload.get("reference_audios") or [])
            )
            max_total = int(spec["max_total_references"])
            if total_refs > max_total:
                raise ValueError(f"muse-video-2 accepts at most {max_total} total references, got {total_refs}")
            if payload.get("keyframes") and (payload.get("scenes") or payload.get("task_type") == "extend"):
                raise ValueError("muse-video-2 keyframes cannot be combined with scenes or task_type='extend'")
            if payload.get("scenes"):
                if payload.get("task_type") in {"edit", "extend"}:
                    raise ValueError("muse-video-2 scenes work in generate mode only, not edit or extend")
                total_scene_secs = sum(int(s.get("duration", 0)) for s in payload["scenes"] if isinstance(s, dict))
                if total_scene_secs > 300:
                    raise ValueError(f"muse-video-2 scenes total duration ({total_scene_secs}s) exceeds 300s limit")

        if model_id == "happywan":
            if payload.get("reference_audios") and not (
                payload.get("reference_images") or payload.get("reference_videos")
            ):
                raise ValueError("happywan reference_audios requires at least one reference_images or reference_videos entry")
            if payload.get("aspect_ratio") == "adaptive" and not payload.get("reference_videos"):
                raise ValueError("happywan aspect_ratio='adaptive' requires reference_videos")
            if payload.get("task_type") == "edit":
                if "duration" in payload:
                    raise ValueError(
                        "happywan task_type='edit' keeps the reference video's duration and does not accept an explicit duration"
                    )
                if "aspect_ratio" in payload and payload["aspect_ratio"] != "adaptive":
                    raise ValueError(
                        "happywan task_type='edit' keeps the reference video's frame; omit aspect_ratio or pass 'adaptive'"
                    )
            if payload.get("task_type") == "extend":
                if "aspect_ratio" in payload and payload["aspect_ratio"] != "adaptive":
                    raise ValueError(
                        "happywan task_type='extend' keeps the reference video's frame; omit aspect_ratio or pass 'adaptive'"
                    )

        try:
            Draft202012Validator(schema).validate(payload)
        except ValidationError as exc:
            path_str = ".".join(str(p) for p in exc.absolute_path) or "payload"
            raise ValueError(f"Invalid {model_id} request at {path_str}: {exc.message}") from exc

    @staticmethod
    def _parse_exact_int(raw: Any, field_name: str) -> int:
        if isinstance(raw, bool):
            raise ValueError(f"{field_name} must be an integer, got boolean {raw!r}")
        if isinstance(raw, int):
            return raw
        text = str(raw).strip().lower()
        if field_name == "duration" and text.endswith("s"):
            text = text[:-1].strip()
        try:
            num = float(text)
        except ValueError as exc:
            raise ValueError(f"{field_name} must be a whole integer, got {raw!r}") from exc
        if not num.is_integer():
            raise ValueError(f"{field_name} must be a whole integer, got {raw!r}")
        return int(num)

    def _validate_duration(self, raw: Any, model_id: str, duration_schema: dict[str, Any]) -> int:
        val = self._parse_exact_int(raw, "duration")
        min_d = int(duration_schema["minimum"])
        max_d = int(duration_schema["maximum"])
        if not (min_d <= val <= max_d):
            raise ValueError(
                f"duration={val} is not supported for {model_id}; allowed range: {min_d}..{max_d} seconds"
            )
        return val

    def _resolve_operation(self, inputs: dict[str, Any], spec: dict[str, Any]) -> str:
        raw = inputs.get("operation") or inputs.get("generation_mode")
        if raw in (None, "", "generate"):
            task_type = str(inputs.get("task_type") or "").strip().lower()
            if task_type == "edit":
                return "video_edit"
            if task_type == "extend":
                return "video_extend"
            if self._has_reference_inputs(inputs):
                return "reference_to_video"
            has_first = bool(
                inputs.get("reference_image_url")
                or inputs.get("reference_image_path")
                or inputs.get("image_url")
                or inputs.get("image_path")
                or inputs.get("first_frame_image")
            )
            has_last = bool(
                inputs.get("last_frame_image_url")
                or inputs.get("last_frame_image_path")
                or inputs.get("last_frame_image")
                or inputs.get("last_image_url")
                or inputs.get("last_image_path")
                or inputs.get("end_image_url")
            )
            if has_first and has_last:
                return "first_last_frame_to_video"
            if has_first or has_last:
                return "image_to_video"
            return "text_to_video"
        op = str(raw).strip()
        if op not in _OPERATIONS:
            raise ValueError(f"operation={raw!r} is invalid; allowed values: {', '.join(_OPERATIONS)}")
        return op

    @staticmethod
    def _has_reference_inputs(inputs: dict[str, Any]) -> bool:
        return any(
            inputs.get(k)
            for k in (
                "reference_images",
                "reference_videos",
                "reference_audios",
                "reference_image_urls",
                "reference_video_urls",
                "reference_audio_urls",
                "reference_image_paths",
                "reference_video_paths",
                "reference_audio_paths",
                "reference_video_url",
                "reference_video_path",
                "video_url",
                "video_path",
            )
        )

    @staticmethod
    def _local_files(inputs: dict[str, Any]) -> list[str]:
        files: list[str] = []
        for k in (
            "reference_image_path",
            "image_path",
            "last_frame_image_path",
            "last_image_path",
            "reference_video_path",
            "video_path",
        ):
            if inputs.get(k):
                files.append(str(inputs[k]))
        for k in ("reference_image_paths", "reference_video_paths", "reference_audio_paths"):
            files.extend(str(p) for p in (inputs.get(k) or []))
        for k in ("reference_images", "reference_videos", "reference_audios"):
            for entry in inputs.get(k) or []:
                s = str(entry)
                if not s.startswith(("http://", "https://")):
                    files.append(s)
        return files

    @staticmethod
    def _resolve_single_media(
        *,
        url: Any,
        path: Any,
        api_key: str | None,
        uploading: bool,
        label: str,
    ) -> str | None:
        if url and path:
            raise ValueError(f"Specify {label} as either a URL or a local path, not both")
        if url:
            return _validate_https_url(str(url).strip(), label)
        if path:
            p = Path(str(path))
            if uploading:
                assert api_key is not None
                return beatapi_client.upload_file(p, api_key)
            return f"{_DRY_RUN_PLACEHOLDER}{p.name}"
        return None

    @staticmethod
    def _collect_media_list(
        inputs: dict[str, Any],
        url_keys: tuple[str, ...],
        path_keys: tuple[str, ...],
        *,
        api_key: str | None,
        uploading: bool,
        label: str,
    ) -> list[str]:
        resolved: list[str] = []
        for k in url_keys:
            val = inputs.get(k)
            if not val:
                continue
            entries = [val] if isinstance(val, str) else list(val)
            for item in entries:
                s = str(item).strip()
                if s.startswith(("http://", "https://")):
                    resolved.append(_validate_https_url(s, label))
                else:
                    p = Path(s)
                    if uploading:
                        assert api_key is not None
                        resolved.append(beatapi_client.upload_file(p, api_key))
                    else:
                        resolved.append(f"{_DRY_RUN_PLACEHOLDER}{p.name}")
        for k in path_keys:
            val = inputs.get(k)
            if not val:
                continue
            entries = [val] if isinstance(val, str) else list(val)
            for item in entries:
                p = Path(str(item))
                if uploading:
                    assert api_key is not None
                    resolved.append(beatapi_client.upload_file(p, api_key))
                else:
                    resolved.append(f"{_DRY_RUN_PLACEHOLDER}{p.name}")
        return resolved
