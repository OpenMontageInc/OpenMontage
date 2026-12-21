"""BeatAPI asynchronous multi-model image generation and editing (`POST /v1/images/tasks`).

Unlocks flagship high-value image models behind one ``BEATAPI_API_KEY``:
- ``muse-image-2`` ($0.008/image flat, text-to-image and up to 10-image editing)
- ``nano-banana-3`` (1K/2K/4K/8K token-billed generation, up to 14-image editing,
  transparent PNG backgrounds, lossless upscale, and RGBA layer decomposition)

Safety & billing guarantees:
- Request schemas and rates are pinned in ``tools/provider_contracts/beatapi_models.json``.
- Paid submissions are never retried automatically (``RetryPolicy(max_retries=0)``).
- Accepted ``task_id`` values are persisted immediately into ``resume_job`` (and
  optional ``job_path``) so timed-out polls or interrupted downloads recover via
  poll-only ``resume_job`` without double-charging.
- ``estimate_cost()`` validates and prices the effective merged payload
  (including ``provider_params``) without uploading local files.
"""

from __future__ import annotations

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

_DEFAULT_MODEL = "muse-image-2"
_GENERATION_MODES = ("generate", "edit", "upscale", "decompose")
_DRY_RUN_PLACEHOLDER = "https://dry-run.invalid/"
_MIME_TO_EXT = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def _validate_https_url(value: str, label: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(
            f"{label} must be a public https:// URL (got {value!r}); pass local files via image_path/image_paths"
        )
    return value


class BeatAPIImage(BaseTool):
    name = "beatapi_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "beatapi"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    resume_support = ResumeSupport.FROM_CHECKPOINT

    dependencies = ["env:BEATAPI_API_KEY"]
    install_instructions = beatapi_client.INSTALL_INSTRUCTIONS
    agent_skills = ["beatapi"]
    quality_score = 0.88

    capabilities = ["generate_image", "text_to_image", "image_edit", "upscale", "layer_decomposition"]
    supports = {
        "aspect_ratio": True,
        "image_edit": True,
        "multiple_reference_images": True,
        "upscale": True,
        "layer_decomposition": True,
        "transparent_background": True,
        "multi_model_gateway": True,
    }
    models = {
        "muse-image-2": {
            "generate": "/v1/images/tasks",
            "edit": "/v1/images/tasks",
        },
        "nano-banana-3": {
            "generate": "/v1/images/tasks",
            "edit": "/v1/images/tasks",
            "upscale": "/v1/images/tasks",
            "decompose": "/v1/images/tasks",
        },
    }
    provider_matrix = {
        model_id: dict(routes) for model_id, routes in models.items()
    }
    best_for = [
        "Muse Image 2 low-cost ($0.008/image) text-to-image and up to 10-image editing",
        "Nano Banana 3 1K-8K image generation, 14-image editing, transparent PNG, upscale, and layer decomposition",
        "single BEATAPI_API_KEY workflow alongside BeatAPI video models with poll-only resume",
    ]
    not_good_for = [
        "offline generation",
        "free-tier generation (BeatAPI image models require prepaid USD balance)",
    ]
    fallback_tools = ["flux_image", "google_imagen", "openai_image", "recraft_image"]

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=250, network_required=True
    )
    # Paid submission: never retried automatically.
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = [
        "model",
        "model_id",
        "model_name",
        "generation_mode",
        "prompt",
        "aspect_ratio",
        "ratio",
        "resolution",
        "output_format",
        "background",
        "upscale",
        "layers",
        "images",
        "image_url",
        "image_path",
        "image_urls",
        "image_paths",
        "documents",
        "videos",
        "provider_params",
        "resume_job",
    ]
    side_effects = [
        "submits a paid BeatAPI image generation task",
        "uploads local source images to BeatAPI /v1/files when provided",
        "writes image file(s) to output_path and an optional job checkpoint to job_path",
    ]
    user_visible_verification = [
        "Inspect generated image(s) for prompt fidelity, framing, transparency, and edit consistency",
        "Verify settled cost in data.usage against the preflight estimate",
    ]

    input_schema = {
        "type": "object",
        "anyOf": [
            {"required": ["prompt"]},
            {"required": ["resume_job"]},
            {"required": ["upscale"]},
            {"required": ["layers"]},
            {
                "properties": {"generation_mode": {"enum": ["upscale", "decompose"]}},
                "required": ["generation_mode"],
            },
        ],
        "properties": {
            "prompt": {"type": "string", "maxLength": 5000},
            "model": {
                "type": "string",
                "enum": ["muse-image-2", "nano-banana-3"],
                "default": _DEFAULT_MODEL,
                "description": "Exact BeatAPI image model id. Inspect get_info()['model_catalog'] for supported parameters and rates.",
            },
            "model_id": {"type": "string", "description": "Alias for model."},
            "model_name": {"type": "string", "description": "Alias for model."},
            "generation_mode": {
                "type": "string",
                "enum": list(_GENERATION_MODES),
                "default": "generate",
                "description": "generate, edit, upscale (nano-banana-3), or decompose (nano-banana-3 layers=true).",
            },
            "aspect_ratio": {"type": "string", "description": "Exact aspect ratio enum for the selected model."},
            "ratio": {"type": "string", "description": "Alias for aspect_ratio."},
            "resolution": {"type": "string", "description": "Resolution tier for nano-banana-3 (1K, 2K, 4K, 8K)."},
            "output_format": {"type": "string", "enum": ["png", "jpeg"]},
            "background": {"type": "string", "enum": ["auto", "opaque", "transparent"]},
            "upscale": {"type": "boolean"},
            "layers": {"type": "boolean"},
            "images": {"type": "array", "items": {"type": "string"}},
            "image_url": {"type": "string"},
            "image_path": {"type": "string"},
            "image_urls": {"type": "array", "items": {"type": "string"}},
            "image_paths": {"type": "array", "items": {"type": "string"}},
            "documents": {"type": "array", "items": {"type": "string"}},
            "videos": {"type": "array", "items": {"type": "string"}},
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
            "poll_timeout": {"type": "number", "exclusiveMinimum": 0, "default": 600.0},
            "poll_interval": {"type": "number", "exclusiveMinimum": 0, "default": 3.0},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "provider": {"type": "string"},
            "model": {"type": "string"},
            "generation_mode": {"type": "string"},
            "task_id": {"type": "string"},
            "request_id": {"type": ["string", "null"]},
            "output": {"type": "string"},
            "output_path": {"type": "string"},
            "outputs": {"type": "array", "items": {"type": "string"}},
            "source_url": {"type": "string"},
            "source_urls": {"type": "array", "items": {"type": "string"}},
            "request": {"type": "object"},
            "usage": {"type": ["object", "null"]},
            "cost_status": {"type": "string", "enum": ["settled", "estimated", "unavailable"]},
            "estimated_cost_usd": {"type": ["number", "null"]},
            "resume_job": {"type": "object"},
        },
    }

    def __init__(self) -> None:
        self.contract = beatapi_client.load_contract()
        self._image_models: dict[str, dict[str, Any]] = self.contract["image_models"]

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
                "default_aspect_ratio": spec["default_aspect_ratio"],
                "aspect_ratios": list(spec["input_schema"]["properties"]["aspect_ratio"]["enum"]),
                "resolutions": (
                    list(spec["input_schema"]["properties"]["resolution"]["enum"])
                    if "resolution" in spec["input_schema"]["properties"]
                    else None
                ),
                "max_images": spec["input_schema"]["properties"]["images"]["maxItems"],
                "verified_on": spec["verified_on"],
                "pricing": spec["pricing"],
            }
            for model_id, spec in self._image_models.items()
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
            raise ValueError("resume_job must be an object containing task_id and tool='beatapi_image'")
        task_id = str(raw_resume.get("task_id") or raw_resume.get("id") or "").strip()
        if raw_resume.get("tool") != self.name or not task_id:
            raise ValueError(
                "resume_job is invalid: must include tool='beatapi_image' and a non-empty task_id"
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
        return self._estimate_payload_cost(model_id, payload)

    def _estimate_payload_cost(self, model_id: str, payload: dict[str, Any]) -> float:
        spec = self._image_models[model_id]
        if model_id == "nano-banana-3" and payload.get("layers") is True:
            raise PriceQuoteRequired(
                "nano-banana-3 layer decomposition (layers=true) bills per output layer "
                "(typically 3-6 layers); exact cost depends on delivered layer count and is "
                "settled in data.usage.credits_settled"
            )
        rates = spec["pricing"]["usd_per_image"]
        if "default" in rates:
            return round(float(rates["default"]), 6)
        resolution = str(payload.get("resolution") or spec["default_resolution"])
        if resolution not in rates:
            raise PriceQuoteRequired(
                f"No published BeatAPI rate for {model_id} at resolution={resolution!r}; "
                f"supported resolutions: {list(rates)}"
            )
        return round(float(rates[resolution]), 6)

    @staticmethod
    def _default_extension(task_data: dict[str, Any], request: dict[str, Any]) -> str:
        output = task_data.get("output")
        if isinstance(output, dict):
            media = output.get("media")
            if isinstance(media, list):
                for item in media:
                    if isinstance(item, dict) and (not item.get("type") or item.get("type") == "image"):
                        mime = str(item.get("mime_type") or "").split(";", 1)[0].strip().lower()
                        if mime in _MIME_TO_EXT:
                            return _MIME_TO_EXT[mime]
                        break
        fmt = str(request.get("output_format") or "").strip().lower()
        if fmt == "jpeg":
            return "jpg"
        if fmt == "png":
            return "png"
        if (
            request.get("model") == "nano-banana-3"
            and request.get("resolution") == "8K"
            and request.get("background") != "transparent"
        ):
            return "jpg"
        return "png"

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 25.0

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
                mode, model_id, dry_payload = self._build_request({**inputs, "dry_run": True}, api_key=None)
                estimate = self._estimate_payload_cost(model_id, dry_payload)

                if inputs.get("dry_run"):
                    return ToolResult(
                        success=True,
                        data={
                            "provider": self.provider,
                            "model": model_id,
                            "generation_mode": mode,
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

                mode, model_id, payload = self._build_request(inputs, api_key=api_key)
                estimate = self._estimate_payload_cost(model_id, payload)

                idempotency_key = str(uuid.uuid4())
                submitted = beatapi_client.create_task(
                    "/v1/images/tasks",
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
                    "generation_mode": mode,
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
                    timeout=float(inputs.get("poll_timeout", 600.0)),
                    interval=float(inputs.get("poll_interval", 3.0)),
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

            urls = beatapi_client.extract_media_urls(task_data, preferred_type="image")
            if not urls:
                raise beatapi_client.BeatAPIError(
                    f"Completed BeatAPI task {task_id} returned no image URL",
                    task_id=task_id,
                    request_id=task_data.get("request_id"),
                )

            request = job.get("request") or {}
            default_ext = self._default_extension(task_data, request)
            requested = Path(inputs.get("output_path") or f"beatapi_{task_id}.{default_ext}")
            artifacts: list[str] = []
            for idx, img_url in enumerate(urls):
                target = (
                    requested
                    if idx == 0
                    else requested.with_name(f"{requested.stem}_{idx + 1}{requested.suffix}")
                )
                artifacts.append(beatapi_client.download_output(img_url, target))

            cost_usd, cost_status, usage = beatapi_client.extract_settled_cost(
                task_data, job.get("estimated_cost_usd")
            )
            return ToolResult(
                success=True,
                data={
                    "provider": self.provider,
                    "model": model_id,
                    "generation_mode": job.get("generation_mode"),
                    "task_id": task_id,
                    "request_id": task_data.get("request_id") or job.get("request_id"),
                    "output": artifacts[0],
                    "output_path": artifacts[0],
                    "outputs": artifacts,
                    "source_url": urls[0],
                    "source_urls": urls,
                    "request": request,
                    "usage": usage,
                    "cost_status": cost_status,
                    "estimated_cost_usd": job.get("estimated_cost_usd"),
                    "resume_job": job,
                },
                artifacts=artifacts,
                cost_usd=cost_usd,
                duration_seconds=round(time.time() - started, 2),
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
                error=f"BeatAPI image generation failed: {beatapi_client.redact_secret(exc, api_key)}",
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
        if model_id not in self._image_models:
            raise ValueError(
                f"Unsupported BeatAPI image model {model_id!r}; "
                f"choose one of: {', '.join(self._image_models)}"
            )
        spec = self._image_models[model_id]
        props = spec["input_schema"]["properties"]
        uploading = bool(api_key) and not bool(inputs.get("dry_run"))

        mode = self._resolve_mode(inputs, spec)
        if mode not in spec["operations"]:
            raise ValueError(
                f"model {model_id!r} does not support generation_mode={mode!r}; "
                f"supported modes: {', '.join(spec['operations'])}"
            )

        payload: dict[str, Any] = {"model": model_id}

        prompt = str(inputs.get("prompt") or "").strip()
        if prompt:
            payload["prompt"] = prompt

        if mode == "upscale":
            payload["upscale"] = True
        elif inputs.get("upscale") is not None:
            if "upscale" not in props:
                raise ValueError(f"upscale is not supported for {model_id}")
            payload["upscale"] = bool(inputs["upscale"])

        if mode == "decompose":
            payload["layers"] = True
        elif inputs.get("layers") is not None:
            if "layers" not in props:
                raise ValueError(f"layers is not supported for {model_id}")
            payload["layers"] = bool(inputs["layers"])

        raw_ratio = inputs.get("aspect_ratio") if inputs.get("aspect_ratio") is not None else inputs.get("ratio")
        if raw_ratio is not None:
            allowed_ratios = list(props["aspect_ratio"]["enum"])
            ratio_str = str(raw_ratio).strip()
            if ratio_str not in allowed_ratios:
                raise ValueError(
                    f"aspect_ratio={raw_ratio!r} is not supported for {model_id}; "
                    f"allowed values: {', '.join(allowed_ratios)}"
                )
            payload["aspect_ratio"] = ratio_str

        if inputs.get("resolution") is not None:
            if "resolution" not in props:
                raise ValueError(f"resolution is not supported for {model_id}")
            allowed_res = list(props["resolution"]["enum"])
            res_str = str(inputs["resolution"]).strip()
            if res_str not in allowed_res:
                raise ValueError(
                    f"resolution={inputs['resolution']!r} is not supported for {model_id}; "
                    f"allowed values: {', '.join(allowed_res)}"
                )
            payload["resolution"] = res_str
        elif "resolution" in props and not payload.get("upscale"):
            payload["resolution"] = str(spec["default_resolution"])

        if inputs.get("output_format") is not None:
            if "output_format" not in props:
                raise ValueError(f"output_format is not supported for {model_id}")
            fmt = str(inputs["output_format"]).strip()
            allowed_fmt = list(props["output_format"]["enum"])
            if fmt not in allowed_fmt:
                raise ValueError(
                    f"output_format={inputs['output_format']!r} is not supported for {model_id}; "
                    f"allowed values: {', '.join(allowed_fmt)}"
                )
            payload["output_format"] = fmt

        if inputs.get("background") is not None:
            if "background" not in props:
                raise ValueError(f"background is not supported for {model_id}")
            bg = str(inputs["background"]).strip()
            allowed_bg = list(props["background"]["enum"])
            if bg not in allowed_bg:
                raise ValueError(
                    f"background={inputs['background']!r} is not supported for {model_id}; "
                    f"allowed values: {', '.join(allowed_bg)}"
                )
            payload["background"] = bg

        images = self._collect_images(inputs, api_key=api_key, uploading=uploading)
        if images:
            payload["images"] = images

        if inputs.get("documents"):
            if "documents" not in props:
                raise ValueError(f"documents are not supported for {model_id}")
            payload["documents"] = [
                _validate_https_url(str(u).strip(), "documents") for u in inputs["documents"]
            ]

        if inputs.get("videos"):
            if "videos" not in props:
                raise ValueError(f"videos are not supported for {model_id}")
            payload["videos"] = [
                _validate_https_url(str(u).strip(), "videos") for u in inputs["videos"]
            ]

        extra = inputs.get("provider_params")
        if extra is not None:
            if not isinstance(extra, dict):
                raise ValueError("provider_params must be a JSON object")
            if "model" in extra and str(extra["model"]) != model_id:
                raise ValueError(
                    f"provider_params.model ({extra['model']!r}) cannot override model ({model_id!r})"
                )
            payload.update(extra)

        self._validate_final_payload(model_id, mode, spec, payload)
        return mode, model_id, payload

    def _validate_final_payload(
        self,
        model_id: str,
        mode: str,
        spec: dict[str, Any],
        payload: dict[str, Any],
    ) -> None:
        schema = spec["input_schema"]
        props = schema["properties"]

        if "aspect_ratio" in payload and payload["aspect_ratio"] not in props["aspect_ratio"]["enum"]:
            raise ValueError(
                f"aspect_ratio={payload['aspect_ratio']!r} is not supported for {model_id}; "
                f"allowed values: {', '.join(props['aspect_ratio']['enum'])}"
            )
        if "resolution" in payload:
            if "resolution" not in props:
                raise ValueError(f"resolution is not supported for {model_id}")
            if payload["resolution"] not in props["resolution"]["enum"]:
                raise ValueError(
                    f"resolution={payload['resolution']!r} is not supported for {model_id}; "
                    f"allowed values: {', '.join(props['resolution']['enum'])}"
                )

        if mode == "edit" and not payload.get("images"):
            raise ValueError("generation_mode='edit' requires at least one source image")

        if model_id == "nano-banana-3":
            is_upscale = bool(payload.get("upscale"))
            is_layers = bool(payload.get("layers"))
            if is_upscale and is_layers:
                raise ValueError("nano-banana-3 cannot combine upscale=true with layers=true")
            if is_upscale:
                if payload.get("prompt"):
                    raise ValueError("nano-banana-3 upscale=true does not accept prompt")
                if len(payload.get("images") or []) != 1:
                    raise ValueError("nano-banana-3 upscale=true requires exactly 1 image in images")
                if payload.get("resolution") not in {"2K", "4K", "8K"}:
                    raise ValueError(
                        f"nano-banana-3 upscale=true requires resolution in 2K, 4K, 8K (got {payload.get('resolution')!r})"
                    )
                for forbidden in ("aspect_ratio", "documents", "videos"):
                    if payload.get(forbidden):
                        raise ValueError(f"nano-banana-3 upscale=true does not accept {forbidden}")
            elif is_layers:
                if len(payload.get("images") or []) != 1:
                    raise ValueError("nano-banana-3 layers=true requires exactly 1 image in images")
                if payload.get("resolution") and payload["resolution"] not in {"1K", "2K"}:
                    raise ValueError(
                        f"nano-banana-3 layers=true supports resolution 1K or 2K (got {payload['resolution']!r})"
                    )
                if payload.get("output_format") and payload["output_format"] != "png":
                    raise ValueError("nano-banana-3 layers=true requires output_format='png'")
                for forbidden in ("aspect_ratio", "background", "documents", "videos"):
                    if payload.get(forbidden):
                        raise ValueError(f"nano-banana-3 layers=true does not accept {forbidden}")
            else:
                if not str(payload.get("prompt") or "").strip():
                    raise ValueError("prompt is required for nano-banana-3 generate/edit")
                if payload.get("background") == "transparent" and payload.get("output_format") == "jpeg":
                    raise ValueError("nano-banana-3 background='transparent' requires output_format='png'")
        else:
            if not str(payload.get("prompt") or "").strip():
                raise ValueError(f"prompt is required for {model_id}")

        try:
            Draft202012Validator(schema).validate(payload)
        except ValidationError as exc:
            path_str = ".".join(str(p) for p in exc.absolute_path) or "payload"
            raise ValueError(f"Invalid {model_id} request at {path_str}: {exc.message}") from exc

    @staticmethod
    def _resolve_mode(inputs: dict[str, Any], spec: dict[str, Any]) -> str:
        raw = inputs.get("generation_mode")
        if raw:
            mode = str(raw).strip()
            if mode not in _GENERATION_MODES:
                raise ValueError(
                    f"generation_mode={raw!r} is invalid; allowed values: {', '.join(_GENERATION_MODES)}"
                )
            return mode
        if inputs.get("upscale"):
            return "upscale"
        if inputs.get("layers"):
            return "decompose"
        if any(inputs.get(k) for k in ("images", "image_url", "image_path", "image_urls", "image_paths")):
            return "edit"
        return "generate"

    @staticmethod
    def _local_files(inputs: dict[str, Any]) -> list[str]:
        files: list[str] = []
        if inputs.get("image_path"):
            files.append(str(inputs["image_path"]))
        files.extend(str(p) for p in (inputs.get("image_paths") or []))
        for entry in inputs.get("images") or []:
            s = str(entry)
            if not s.startswith(("http://", "https://")):
                files.append(s)
        return files

    @staticmethod
    def _collect_images(
        inputs: dict[str, Any],
        *,
        api_key: str | None,
        uploading: bool,
    ) -> list[str]:
        resolved: list[str] = []
        if inputs.get("images"):
            for entry in inputs["images"]:
                s = str(entry).strip()
                if s.startswith(("http://", "https://")):
                    resolved.append(_validate_https_url(s, "images"))
                else:
                    p = Path(s)
                    if uploading:
                        assert api_key is not None
                        resolved.append(beatapi_client.upload_file(p, api_key))
                    else:
                        resolved.append(f"{_DRY_RUN_PLACEHOLDER}{p.name}")
            return resolved

        urls = [str(u).strip() for u in (inputs.get("image_urls") or []) if u]
        if inputs.get("image_url"):
            urls.insert(0, str(inputs["image_url"]).strip())
        for u in urls:
            resolved.append(_validate_https_url(u, "image_url"))

        paths = [str(p) for p in (inputs.get("image_paths") or []) if p]
        if inputs.get("image_path"):
            paths.insert(0, str(inputs["image_path"]))
        for raw_p in paths:
            p = Path(raw_p)
            if uploading:
                assert api_key is not None
                resolved.append(beatapi_client.upload_file(p, api_key))
            else:
                resolved.append(f"{_DRY_RUN_PLACEHOLDER}{p.name}")
        return resolved
