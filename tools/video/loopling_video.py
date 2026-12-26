"""Text- and image-to-video through the loopling API (https://loopling.ai/v1).

One key serves several video models; the request names the model. The API is
asynchronous: submit, poll ``/video/generations/{id}``, download. Local frames
are uploaded to loopling's own file endpoint, never to a third-party host.

Models are listed as ``loopling/<id>``, so a request that pins a bare model name
(``happywan``) keeps going to the provider it already goes to.

Limits and rates are pinned in ``tools/provider_contracts/loopling_video.json``
from the public ``GET /v1/models``.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import time
import uuid
from contextlib import suppress
from datetime import datetime
from decimal import ROUND_UP, Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from requests.exceptions import RequestException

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
    ToolTier,
)
from tools.provider_jobs import download, save_job

API_BASE = "https://loopling.ai/v1"
PREFIX = "loopling/"
DEFAULT_MODEL = "seedance-2.5"
CONTRACT = json.loads(
    (Path(__file__).resolve().parent.parent / "provider_contracts" / "loopling_video.json").read_text(
        encoding="utf-8"
    )
)
MODELS: dict[str, dict[str, Any]] = CONTRACT["models"]
# Names the integration a request came from. The API stores and echoes it, nothing more.
METADATA = {"client": "openmontage"}

FIRST_FRAME_URL_KEYS = ("reference_image_url", "image_url")
FIRST_FRAME_PATH_KEYS = ("reference_image_path", "image_path")
# Tools here name media inputs in many ways (end_image_url, refers, video_clips). One this tool does not
# know is refused before the paid call: dropped, it would be missing from a clip the user pays for.
MEDIA_KEY = re.compile(r"(^|_)(image|video|audio|clip|mask|element|reference|refer|(key)?frame)s?(_|$)")
UNSUPPORTED_KEYS = ("multi_prompt", "multi_shot", "negative_prompt")
UPLOAD_TYPES = {"image/jpeg", "image/png", "image/webp"}
UPLOAD_MAX_BYTES = 20 * 1024 * 1024

MIN_POLL_SECONDS = 5
# How long to wait when a generation carries no deadline of its own.
FALLBACK_WAIT_SECONDS = 3600
# Consecutive unanswered status reads before handing the job back for resume.
MAX_MISSED_READS = 6


class LooplingError(RuntimeError):
    """A refusal from the API, or a call whose outcome is not known."""

    def __init__(self, message: str, *, code: str | None = None, status: int | None = None,
                 retry_after: str | None = None, unknown: bool = False):
        super().__init__(message)
        self.code = code
        self.status = status
        self.retry_after = retry_after
        self.unknown = unknown  # the server may have acted on the request

    @property
    def temporary(self) -> bool:
        return self.unknown or self.status in {429, 502, 503}


def _whole(value: Any, name: str) -> int:
    text = str(value).strip().lower()
    if name == "duration" and text.endswith("s"):
        text = text[:-1]
    try:
        number = float(text)
        if number != int(number):
            raise ValueError
    except (ValueError, OverflowError):
        raise ValueError(f"{name} must be a whole number, got {value!r}") from None
    return int(number)


class LooplingVideo(BaseTool):
    name = "loopling_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "loopling"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.API
    resume_support = ResumeSupport.FROM_CHECKPOINT

    dependencies = ["env:LOOPLING_API_KEY"]
    install_instructions = (
        "Set LOOPLING_API_KEY to a loopling API key.\n"
        "  Create keys on https://loopling.ai/developers/keys. You need one completed top-up."
    )
    agent_skills = ["ai-video-gen"]
    # No measured quality yet. Scored under the experimental default so that adding this key
    # seldom changes what the selector picks today; ask for it with preferred_tool or model.
    quality_score = 0.2

    capabilities = ["text_to_video", "image_to_video"]
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "reference_to_video": False,
        "native_audio": True,
        "reference_image": True,
        "last_frame": True,
        "seed": True,
    }
    best_for = [
        "text-to-video and first/last-frame clips on several hosted models with one key",
    ]
    not_good_for = [
        "offline generation",
        "reference-to-video and video editing (not implemented in this tool)",
    ]
    fallback_tools = ["atlas_video", "seedance_video", "kling_video"]

    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=1000, network_required=True)
    # Paid submission: never retried automatically.
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = [
        "model", "model_id", "model_name", "operation", "prompt", "duration", "resolution", "aspect_ratio",
        "seed", "generate_audio", "reference_image_url", "image_url", "reference_image_path", "image_path",
        "last_image_url", "last_image_path", "resume_job",
    ]
    side_effects = [
        "submits a paid loopling generation",
        "uploads local frame images to loopling (kept 7 days from their last use)",
        "writes an MP4 and an optional job checkpoint",
    ]
    user_visible_verification = ["Watch the clip with sound for motion, prompt adherence and frame fidelity"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "minLength": 1},
            "operation": {
                "type": "string",
                "enum": ["text_to_video", "image_to_video"],
                "description": "Inferred when omitted: a first frame means image_to_video.",
            },
            "model": {
                "type": "string",
                "enum": [PREFIX + model for model in MODELS],
                "default": PREFIX + DEFAULT_MODEL,
                "description": "Limits per model are in get_info()['model_catalog'].",
            },
            "duration": {"type": ["integer", "string"], "default": 5, "description": "Whole seconds."},
            "resolution": {
                "type": "string",
                "enum": ["480p", "720p", "1080p", "2k", "4k"],
                "description": "Default 720p, or the model's lowest when it has no 720p.",
            },
            "aspect_ratio": {
                "type": "string",
                "description": "Omitted: 16:9 for text, the first frame's shape for image_to_video.",
            },
            "seed": {"type": "integer", "minimum": -1, "maximum": 2147483647},
            "generate_audio": {
                "type": "boolean",
                "description": "Default true. false is rejected on models that always generate sound.",
            },
            # image_url is accepted but not listed: listing it makes video_selector
            # upload local frames to fal before calling this tool.
            "reference_image_url": {"type": "string", "description": "First-frame image URL."},
            "reference_image_path": {
                "type": "string",
                "description": "Local first frame (JPEG, PNG or WebP, up to 20 MiB); uploaded to loopling.",
            },
            "last_image_url": {"type": "string", "description": "Last-frame image URL; needs a first frame."},
            "last_image_path": {"type": "string", "description": "Local last frame; uploaded to loopling."},
            "output_path": {"type": "string"},
            "job_path": {"type": "string", "description": "Where to save the job checkpoint for resume."},
            "resume_job": {
                "type": "object",
                "description": "Job metadata from an earlier call; continues it without a second paid generation.",
            },
            "poll_timeout": {
                "type": "number",
                "exclusiveMinimum": 0,
                "description": (
                    "Seconds to wait. Default: until the generation's own deadline, usually within an hour. "
                    "Stopping early does not stop or refund the generation."
                ),
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "provider": {"type": "string"},
            "model": {"type": "string"},
            "operation": {"type": "string"},
            "job_id": {"type": "string"},
            "output": {"type": "string"},
            "request": {"type": "object"},
            "charged_usd": {"type": ["number", "null"], "description": "What the API charged for the job."},
            "cost_status": {
                "type": "string",
                "enum": ["settled", "unavailable", "already_reported"],
                "description": "already_reported: an earlier failed download carried the charge, so cost_usd is null.",
            },
            "estimated_cost_usd": {"type": "number"},
            "resume_job": {"type": "object"},
        },
    }

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["hosting_provider"] = self.provider
        info["model_catalog"] = {
            PREFIX + model: {**spec, "verified_on": CONTRACT["verified_on"]} for model, spec in MODELS.items()
        }
        return info

    # ------------------------------------------------------------------
    # Estimates
    # ------------------------------------------------------------------

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        resume_job = inputs.get("resume_job")
        if isinstance(resume_job, dict) and resume_job:
            return float(resume_job.get("estimated_cost_usd") or 0.0)
        return self._estimate(self._build_request(inputs)[1])

    @staticmethod
    def _estimate(payload: dict[str, Any]) -> float:
        rate = MODELS[payload["model"]]["usd_per_second"][payload["resolution"]]
        # A clip is billed rounded up to the cent.
        return float((Decimal(str(rate)) * payload["duration"]).quantize(Decimal("0.01"), rounding=ROUND_UP))

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 60.0 + 15.0 * _whole(inputs.get("duration") or 5, "duration")

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        # What the job is known to have cost: nothing before the paid call, then unknown until the API says.
        cost: float | None = None if inputs.get("resume_job") else 0.0
        api_key = os.environ.get("LOOPLING_API_KEY")
        if not api_key:
            return self._failure("LOOPLING_API_KEY not set. " + self.install_instructions, started, cost=cost)
        headers = {"Authorization": f"Bearer {api_key}"}
        job: dict[str, Any] = {}

        try:
            # Checked first: a bad value must not surface after the paid call.
            limit = float(inputs["poll_timeout"]) if inputs.get("poll_timeout") is not None else None
            if limit is not None and not limit > 0:
                raise ValueError("poll_timeout must be positive")
            if inputs.get("resume_job"):
                job = self._check_job(inputs["resume_job"])
            else:
                operation, payload, uploads = self._build_request(inputs)
                for field, path in uploads.items():
                    payload[field] = self._upload(path, headers)
                job = {
                    "tool": self.name,
                    "id": None,
                    "operation": operation,
                    "request": payload,
                    "idempotency_key": str(uuid.uuid4()),
                    "estimated_cost_usd": self._estimate(payload),
                }

            state: dict[str, Any] = {}
            if not job["id"]:
                # Saved before the paid call: if its answer is lost, sending the same body
                # under the same key returns the first generation instead of a second one.
                save_job(inputs.get("job_path"), job)
                cost = None
                try:
                    state = self._request(
                        "POST", "/video/generations",
                        {**headers, "Idempotency-Key": job["idempotency_key"]}, json=job["request"],
                    )
                except LooplingError as exc:
                    if exc.unknown:
                        return self._failure(
                            f"loopling did not confirm the submission ({exc}). It may be running: continue "
                            "with resume_job, do not submit again.",
                            started, cost=cost, job=job, code="submission_unknown", retryable=True,
                        )
                    # A refused first attempt started nothing. A refused resume says nothing about
                    # the first attempt, so its job is kept.
                    if inputs.get("resume_job"):
                        return self._refusal(exc, started, cost=cost, job=job)
                    return self._refusal(exc, started, cost=0.0)
                job["id"] = state["id"]
                save_job(inputs.get("job_path"), job)

            try:
                state = self._wait(job["id"], headers, state, limit)
            except TimeoutError as exc:
                return self._failure(str(exc), started, cost=cost, job=job, retryable=True)
            charged = state.get("usd_payg_charged")
            cost = None if job.get("cost_reported") else charged

            if state["status"] != "succeeded":
                error = state.get("error") or {}
                return self._failure(
                    f"loopling generation {job['id']} {state['status']}: "
                    f"{error.get('message') or 'no detail'}",
                    started, cost=cost, job_id=job["id"], code=error.get("code"),
                    retryable=bool(error.get("retryable")), retry_after=error.get("retry_after_seconds"),
                )

            video = state.get("video") or {}
            try:
                if not video.get("url"):
                    raise ValueError("the API returned no link to it")
                artifact = download(video["url"], Path(inputs.get("output_path") or f"loopling_{job['id']}.mp4"))
            except Exception as exc:
                # This result carries the charge, so the resumed one must not count it again.
                if cost is not None:
                    job["cost_reported"] = True
                    with suppress(OSError):
                        save_job(inputs.get("job_path"), job)
                return self._failure(
                    f"loopling generation {job['id']} succeeded but its clip was not downloaded: {exc}",
                    started, cost=cost, job=job, retryable=isinstance(exc, OSError),
                )
            return ToolResult(
                success=True,
                data={
                    "provider": self.provider,
                    "model": PREFIX + job["request"]["model"],
                    "operation": job.get("operation"),
                    "job_id": job["id"],
                    "output": artifact,
                    "format": "mp4",
                    "request": job["request"],
                    "resolution": video.get("resolution"),
                    "aspect_ratio": video.get("aspect_ratio"),
                    "video_duration_seconds": video.get("duration_seconds"),
                    "charged_usd": charged,
                    "cost_status": (
                        "unavailable" if charged is None else "settled" if cost is not None else "already_reported"
                    ),
                    "estimated_cost_usd": job.get("estimated_cost_usd"),
                    "resume_job": job,
                },
                artifacts=[artifact],
                cost_usd=cost,
                duration_seconds=round(time.time() - started, 2),
                seed=state.get("seed"),
                model=PREFIX + job["request"]["model"],
            )
        except LooplingError as exc:
            return self._refusal(exc, started, cost=cost, job=job)
        except Exception as exc:  # invalid inputs and local file errors
            return self._failure(f"loopling video generation failed: {exc}", started, cost=cost, job=job)

    def _check_job(self, resume_job: Any) -> dict[str, Any]:
        job = dict(resume_job) if isinstance(resume_job, dict) else {}
        request = job.get("request")
        if (
            job.get("tool") != self.name
            or not isinstance(request, dict)
            or request.get("model") not in MODELS
            or not (job.get("id") or job.get("idempotency_key"))
        ):
            raise ValueError("resume_job does not belong to loopling_video")
        return {**job, "id": job.get("id")}

    def _wait(self, job_id: str, headers: dict[str, str], state: dict[str, Any], limit: float | None) -> dict[str, Any]:
        """Read the generation until it ends. Every read is a GET; nothing is submitted here."""
        begun = time.monotonic()
        missed = 0
        while state.get("status") not in {"succeeded", "failed", "cancelled"}:
            waited = time.monotonic() - begun
            if waited >= (limit if limit is not None else self._own_deadline(state)):
                raise TimeoutError(f"loopling generation {job_id} is still running; continue with resume_job")
            time.sleep(max(MIN_POLL_SECONDS, (state.get("estimated_seconds") or 0) / 10) if state else 0)
            try:
                state = self._request("GET", f"/video/generations/{quote(job_id, safe='')}", headers)
                missed = 0
            except LooplingError as exc:
                missed += 1
                if not exc.temporary:
                    raise
                if missed >= MAX_MISSED_READS:
                    raise TimeoutError(
                        f"Could not read loopling generation {job_id} ({exc}); continue with resume_job"
                    ) from exc
                time.sleep(MIN_POLL_SECONDS * missed)
        return state

    @staticmethod
    def _own_deadline(state: dict[str, Any]) -> float:
        """Seconds the service gives this generation; it ends by itself by then, and may move it later.

        Both times are the server's, so a wrong local clock does not cut the wait short.
        """
        try:
            created, deadline = (
                datetime.fromisoformat(state[key].replace("Z", "+00:00")) for key in ("created_at", "deadline_at")
            )
            return (deadline - created).total_seconds() + 60
        except (AttributeError, KeyError, TypeError, ValueError):
            return FALLBACK_WAIT_SECONDS

    # ------------------------------------------------------------------
    # Request building
    # ------------------------------------------------------------------

    def _build_request(self, inputs: dict[str, Any]) -> tuple[str, dict[str, Any], dict[str, Path]]:
        """Validate the inputs and return (operation, body, local files to upload). Makes no network call."""
        known = {*self.input_schema["properties"], *FIRST_FRAME_URL_KEYS, *FIRST_FRAME_PATH_KEYS}
        unsupported = [
            key for key, value in inputs.items()
            if value and key not in known
            # A number or a flag (num_frames, return_last_frame) is a setting, not media.
            and (key in UNSUPPORTED_KEYS or MEDIA_KEY.search(key) and not isinstance(value, (bool, int, float)))
        ]
        if unsupported:
            raise ValueError(
                "loopling_video takes a prompt, a first frame (reference_image_url or reference_image_path) "
                f"and a last frame (last_image_url or last_image_path); it does not take {', '.join(unsupported)}"
            )
        named = next((inputs[key] for key in ("model", "model_id", "model_name") if inputs.get(key)), DEFAULT_MODEL)
        model = str(named).removeprefix(PREFIX)
        if model not in MODELS:
            raise ValueError(f"Unknown model {named!r}. Available: {', '.join(PREFIX + m for m in MODELS)}")
        spec = MODELS[model]

        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required")
        if len(prompt) > spec["max_prompt_chars"]:
            raise ValueError(f"{model} takes a prompt of up to {spec['max_prompt_chars']} characters")

        rates = spec["usd_per_second"]
        resolution = str(inputs.get("resolution") or ("720p" if "720p" in rates else next(iter(rates)))).lower()
        if resolution not in rates:
            raise ValueError(f"{model} takes resolution {', '.join(rates)}")
        duration = _whole(inputs.get("duration") if inputs.get("duration") is not None else 5, "duration")
        shortest, longest = spec["duration"]
        if not shortest <= duration <= longest:
            raise ValueError(f"{model} takes a duration of {shortest} to {longest} seconds")
        payload: dict[str, Any] = {
            "model": model, "prompt": prompt, "resolution": resolution, "duration": duration,
            "metadata": dict(METADATA),
        }

        if inputs.get("aspect_ratio"):
            if inputs["aspect_ratio"] not in spec["aspect_ratios"]:
                raise ValueError(f"{model} takes aspect_ratio {', '.join(spec['aspect_ratios'])}")
            payload["aspect_ratio"] = inputs["aspect_ratio"]
        if inputs.get("seed") is not None:
            payload["seed"] = _whole(inputs["seed"], "seed")
        if inputs.get("generate_audio") is not None:
            if not isinstance(inputs["generate_audio"], bool):
                raise ValueError("generate_audio must be true or false")
            if not inputs["generate_audio"] and spec["always_has_sound"]:
                raise ValueError(f"{model} always generates sound; omit generate_audio or strip the audio in post")
            if not spec["always_has_sound"]:
                payload["generate_audio"] = inputs["generate_audio"]

        uploads: dict[str, Path] = {}
        for field, label, url_keys, path_keys in (
            ("first_frame_url", "first frame", FIRST_FRAME_URL_KEYS, FIRST_FRAME_PATH_KEYS),
            ("last_frame_url", "last frame", ("last_image_url",), ("last_image_path",)),
        ):
            urls = [str(inputs[key]) for key in url_keys if inputs.get(key)]
            paths = [Path(str(inputs[key])) for key in path_keys if inputs.get(key)]
            if len(urls) + len(paths) > 1:
                raise ValueError(f"Give the {label} once, as a URL or as a local path")
            if urls and not urls[0].startswith(("http://", "https://")):
                raise ValueError(f"The {label} must be an http(s) URL; pass a local file as a path")
            if urls:
                payload[field] = urls[0]
            elif paths:
                self._check_image(paths[0], label)
                uploads[field] = paths[0]

        first = "first_frame_url" in payload or "first_frame_url" in uploads
        last = "last_frame_url" in payload or "last_frame_url" in uploads
        operation = inputs.get("operation") or ("image_to_video" if first or last else "text_to_video")
        if operation not in self.capabilities:
            raise ValueError(f"operation must be one of: {', '.join(self.capabilities)}")
        if operation == "text_to_video" and (first or last):
            raise ValueError("text_to_video does not take frames; use image_to_video")
        if operation == "image_to_video" and not first:
            raise ValueError("image_to_video needs a first frame")
        if first and not spec["first_frame"]:
            raise ValueError(f"{model} does not take a first frame")
        if last and not spec["last_frame"]:
            raise ValueError(f"{model} does not take a last frame")
        return operation, payload, uploads

    @staticmethod
    def _check_image(path: Path, label: str) -> None:
        if not path.is_file():
            raise ValueError(f"The {label} was not found: {path}")
        if mimetypes.guess_type(path.name)[0] not in UPLOAD_TYPES:
            raise ValueError(f"The {label} must be a JPEG, PNG or WebP image: {path.name}")
        if path.stat().st_size > UPLOAD_MAX_BYTES:
            raise ValueError(f"The {label} is over 20 MiB: {path.name}")

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------

    def _upload(self, path: Path, headers: dict[str, str]) -> str:
        with path.open("rb") as handle:
            files = {"file": (path.name, handle, mimetypes.guess_type(path.name)[0])}
            return self._request("POST", "/files", headers, files=files, timeout=300)["id"]

    @staticmethod
    def _request(
        method: str, path: str, headers: dict[str, str], *, timeout: int = 60, **kwargs: Any
    ) -> dict[str, Any]:
        try:
            response = requests.request(method, API_BASE + path, headers=headers, timeout=timeout, **kwargs)
        except RequestException as exc:
            raise LooplingError(f"no answer: {type(exc).__name__}", unknown=True) from exc
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.status_code < 400 and isinstance(body, dict) and body.get("id"):
            return body
        error = body.get("error") if isinstance(body, dict) else None
        if response.status_code < 400 or response.status_code == 500 or not isinstance(error, dict):
            raise LooplingError(f"HTTP {response.status_code}", status=response.status_code, unknown=True)
        message = str(error.get("message") or f"HTTP {response.status_code}")
        if error.get("top_up_url"):
            message += f" Add funds: {error['top_up_url']}"
        raise LooplingError(
            message, code=error.get("code"), status=response.status_code,
            retry_after=response.headers.get("Retry-After"),
        )

    # ------------------------------------------------------------------
    # Failures
    # ------------------------------------------------------------------

    def _refusal(self, exc: LooplingError, started: float, *, cost: float | None,
                 job: dict[str, Any] | None = None) -> ToolResult:
        label = f" ({exc.code})" if exc.code else ""
        return self._failure(
            f"loopling API error{label}: {exc}", started,
            cost=cost, job=job, code=exc.code, retryable=exc.temporary, retry_after=exc.retry_after,
        )

    def _failure(self, message: str, started: float, *, cost: float | None, job: dict[str, Any] | None = None,
                 job_id: str | None = None, code: str | None = None, retryable: bool = False,
                 retry_after: Any = None) -> ToolResult:
        data: dict[str, Any] = {"provider": self.provider, "retryable": retryable}
        if code:
            data["error_code"] = code
        if retry_after is not None:
            data["retry_after"] = retry_after
        if job:
            data["resume_job"] = job
            job_id = job["id"]
        if job_id:
            data["job_id"] = job_id
        return ToolResult(
            success=False, error=message, data=data, cost_usd=cost,
            duration_seconds=round(time.time() - started, 2),
        )
