"""Hosted lip sync through the sync. API (api.sync.so), defaulting to sync-3.

sync-3 is the successor to Wav2Lip from the same researchers. It lip-syncs an
existing video, or a still image, to new speech: close-ups, profile angles,
occluded mouths and long takes included. ``lipsync-2-pro`` and ``lipsync-2``
remain available as cheaper per-second options.

The API is asynchronous: submit ``POST /v2/generate``, poll
``GET /v2/generate/{id}``, download ``outputUrl``. Local files are uploaded to
sync. through its presigned asset flow (``POST /v2/assets/upload``, ``PUT``,
``POST /v2/assets``); nothing is sent to any other host.

Every submission carries an ``Idempotency-Key`` that is saved with the job
before the request is sent. A retry with the same key and body replays the
original generation instead of starting a second paid one, so a submit whose
outcome is unknown (timeout, 5xx) is resumed with ``resume_job``, never
resubmitted with a fresh key.

This tool coexists with the local Wav2Lip ``lip_sync`` tool and the Kling
``kling_lip_sync`` tool under the ``avatar`` capability; it never replaces them
silently.
"""

from __future__ import annotations

import mimetypes
import os
import time
import uuid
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
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)
from tools.provider_jobs import download, poll, save_job
from tools.provider_pricing import PriceQuoteRequired

DEFAULT_BASE_URL = "https://api.sync.so/v2"
DEFAULT_MODEL = "sync-3"
MODELS = ("sync-3", "lipsync-2-pro", "lipsync-2")
# Image (still photo) inputs are accepted by sync-3 only.
IMAGE_MODELS = {"sync-3"}
SYNC_MODES = ("bounce", "loop", "cut_off", "silence", "remap")
# sync-3 handles expressiveness, occlusion and hard frames itself; the API
# documents these options as "omit for sync-3", and reasoning_enabled=true on
# sync-3 returns HTTP 400. Reject them locally instead of paying for a 400.
SYNC3_UNSUPPORTED_OPTIONS = ("temperature", "occlusion_detection_enabled", "reasoning_enabled")

_FINAL_FAILURES = {"FAILED", "REJECTED", "NO_OP"}

_CODE_HINTS = {
    "concurrency_limit_reached": (
        "The plan's limit on simultaneous generations is reached. Wait retryAfterSeconds or for a "
        "running job to finish, then resume with the same resume_job (same idempotency key)."
    ),
    "insufficient_credits": "Add credits at https://sync.so/billing, then submit again.",
    "generation_plan_duration_exceeded": (
        "The clip is longer than the plan allows; shorten it or upgrade at https://sync.so/billing."
    ),
    "free_tier_generations_exhausted": "Free generations are used up; choose a plan at https://sync.so/billing.",
    "plan_feature_unavailable": "This model or option needs a higher plan; see https://sync.so/billing.",
    "IDEMPOTENCY_KEY_CONFLICT": (
        "The idempotency key was already used with different inputs. Resume with the original "
        "request, or start a new job for genuinely new inputs."
    ),
}
_PLAN_CODES = {
    "insufficient_credits",
    "generation_plan_duration_exceeded",
    "free_tier_generations_exhausted",
    "plan_feature_unavailable",
}


class SyncAPIError(RuntimeError):
    """A request-level error returned by the sync. API."""

    def __init__(self, message: str, *, status: int | None = None, code: str | None = None,
                 retry_after: Any = None, generation_id: str | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after
        self.generation_id = generation_id


class SyncLipSync(BaseTool):
    name = "sync_lipsync"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "avatar"
    provider = "sync"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    resume_support = ResumeSupport.FROM_CHECKPOINT

    dependencies = ["env:SYNC_API_KEY"]
    install_instructions = (
        "Set SYNC_API_KEY to a sync. API key.\n"
        "  1. Sign in at https://sync.so and open https://sync.so/settings/api-keys.\n"
        "  2. Create a key and add SYNC_API_KEY=... to .env.\n"
        "  Optional: SYNC_API_BASE_URL overrides https://api.sync.so/v2.\n"
        "  Docs: https://sync.so/docs"
    )
    agent_skills = ["sync-lipsync"]

    capabilities = [
        "lip_sync",
        "audio_video_alignment",
        "dubbing_support",
        "image_to_talking_video",
    ]
    supports = {
        "lip_sync": True,
        "video_input": True,
        "image_input": True,
        "active_speaker_detection": True,
        "sync_mode": True,
        "long_takes": True,
        "profile_angles": True,
        "occlusion_handling": True,
    }
    models = {model: {"lip_sync": "/v2/generate"} for model in MODELS}
    best_for = [
        "dubbing and localization: matching an existing speaker's lips to translated audio",
        "replacing or re-recording dialogue in real footage without a reshoot",
        "close-ups, profile angles and partly occluded mouths where Wav2Lip blurs",
        "making a still portrait speak (sync-3 image input)",
        "no local GPU available",
    ]
    not_good_for = [
        "offline generation",
        "generating speech (bring audio from tts_selector first)",
        "videos without a visible face",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "video_path": {"type": "string", "description": "Local source video with a visible face"},
            "video_url": {"type": "string", "description": "Public HTTPS URL of the source video"},
            "image_path": {"type": "string", "description": "Local still image to animate (sync-3 only)"},
            "image_url": {"type": "string", "description": "Public HTTPS URL of a still image (sync-3 only)"},
            "audio_path": {"type": "string", "description": "Local speech audio to sync the lips to"},
            "audio_url": {"type": "string", "description": "Public HTTPS URL of the speech audio"},
            "model": {
                "type": "string",
                "enum": list(MODELS),
                "default": DEFAULT_MODEL,
                "description": (
                    "sync-3 (default, most capable, accepts images), lipsync-2-pro or lipsync-2 "
                    "(cheaper per second, video only)"
                ),
            },
            "sync_mode": {
                "type": "string",
                "enum": list(SYNC_MODES),
                "default": "bounce",
                "description": "How to reconcile audio and video of different lengths",
            },
            "active_speaker_detection": {
                "type": "object",
                "description": (
                    "Pick the speaker in multi-face video, e.g. {\"auto_detect\": true} or "
                    "{\"frame_number\": 0, \"coordinates\": [x, y]}. Not supported for images."
                ),
            },
            "options": {
                "type": "object",
                "description": "Extra native generation options passed through to the API",
            },
            "output_path": {"type": "string", "description": "Output video path (defaults to {stem}_sync.mp4)"},
            "duration_seconds": {
                "type": "number",
                "exclusiveMinimum": 0,
                "description": "Billable speech length for dry_run quotes when the audio is a URL",
            },
            "dry_run": {
                "type": "boolean",
                "description": "Return a free price quote from the API without uploading or generating",
            },
            "resume_job": {"type": "object", "description": "Job record returned by an earlier call"},
            "job_path": {"type": "string", "description": "Where to save the job record before submitting"},
            "poll_timeout": {"type": "number", "exclusiveMinimum": 0},
            "poll_interval": {"type": "number", "exclusiveMinimum": 0},
        },
    }

    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=500, network_required=True)
    idempotency_key_fields = [
        "video_path",
        "video_url",
        "image_path",
        "image_url",
        "audio_path",
        "audio_url",
        "model",
        "sync_mode",
        "active_speaker_detection",
        "options",
    ]
    side_effects = [
        "uploads local video, image and audio inputs to sync. asset storage",
        "submits a paid sync. lipsync generation",
        "writes lip-synced video to output_path and an optional job checkpoint",
    ]
    user_visible_verification = [
        "Watch the output to confirm the lips match the new audio",
        "In multi-face shots, confirm the intended speaker was synced",
        "Check teeth, chin and blending around the mouth for artifacts",
    ]

    # ------------------------------------------------------------------
    # Metadata and estimates
    # ------------------------------------------------------------------

    @staticmethod
    def base_url() -> str:
        return os.environ.get("SYNC_API_BASE_URL", DEFAULT_BASE_URL).rstrip("/")

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["hosting_provider"] = self.provider
        info["default_model"] = DEFAULT_MODEL
        info["model_catalog"] = {
            model: {
                "routes": {"lip_sync": "/v2/generate"},
                "image_input": model in IMAGE_MODELS,
                "pricing_status": "quote_required",
            }
            for model in MODELS
        }
        info["billing"] = {
            "model": "bring_your_own_key",
            "pricing": "per output second, varies by plan; quote with dry_run",
            "dashboard": "https://sync.so/billing",
        }
        return info

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        resume_job = inputs.get("resume_job")
        if isinstance(resume_job, dict) and resume_job.get("idempotency_key"):
            # Resuming replays or polls the original job; it never starts new paid work.
            return float(resume_job.get("quoted_cost_usd") or 0.0)
        raise PriceQuoteRequired(
            "sync. pricing is per output second and depends on the plan; "
            "call with dry_run=true for a free quote from POST /v2/generations/estimate"
        )

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        seconds = self._speech_seconds(inputs) or 10.0
        return 30.0 + 6.0 * seconds

    # ------------------------------------------------------------------
    # Request building
    # ------------------------------------------------------------------

    def build_request(self, inputs: dict[str, Any], *, uploader=None) -> dict[str, Any]:
        """Validate inputs and build the POST /v2/generate body.

        ``uploader(path, kind)`` turns a local file into a sync. asset id. When
        it is None (dry runs, tests), local files are represented by placeholder
        asset ids and nothing is uploaded.
        """
        model = inputs.get("model", DEFAULT_MODEL)
        if model not in MODELS:
            raise ValueError(f"Unsupported sync. model {model!r}; choose one of {', '.join(MODELS)}")

        visuals = [k for k in ("video_path", "video_url", "image_path", "image_url") if inputs.get(k)]
        if len(visuals) != 1:
            raise ValueError("Provide exactly one of video_path, video_url, image_path, image_url")
        speech = [k for k in ("audio_path", "audio_url") if inputs.get(k)]
        if len(speech) != 1:
            raise ValueError("Provide exactly one of audio_path, audio_url")

        visual_key, speech_key = visuals[0], speech[0]
        is_image = visual_key.startswith("image_")
        if is_image and model not in IMAGE_MODELS:
            raise ValueError(f"Image input requires sync-3; {model} accepts video only")

        sync_mode = inputs.get("sync_mode", "bounce")
        if sync_mode not in SYNC_MODES:
            raise ValueError(f"sync_mode must be one of {', '.join(SYNC_MODES)}")

        if not isinstance(inputs.get("options") or {}, dict):
            raise ValueError("options must be an object")
        options: dict[str, Any] = dict(inputs.get("options") or {})
        if model == "sync-3":
            unsupported = [k for k in SYNC3_UNSUPPORTED_OPTIONS if k in options]
            if unsupported:
                raise ValueError(
                    f"sync-3 manages {', '.join(unsupported)} itself; omit these options "
                    "(they apply to lipsync-2 / lipsync-2-pro only)"
                )
        if not is_image:
            options["sync_mode"] = sync_mode
        if inputs.get("active_speaker_detection") is not None:
            if is_image:
                raise ValueError("active_speaker_detection is not supported for image inputs")
            if not isinstance(inputs["active_speaker_detection"], dict):
                raise ValueError("active_speaker_detection must be an object")
            options["active_speaker_detection"] = inputs["active_speaker_detection"]

        visual_type = "image" if is_image else "video"
        body: dict[str, Any] = {
            "model": model,
            "input": [
                self._media_input(visual_type, inputs, visual_key, uploader),
                self._media_input("audio", inputs, speech_key, uploader),
            ],
        }
        if options:
            body["options"] = options
        return body

    @staticmethod
    def _media_input(kind: str, inputs: dict[str, Any], key: str, uploader) -> dict[str, Any]:
        value = str(inputs[key])
        if key.endswith("_url"):
            if not value.startswith("https://"):
                raise ValueError(f"{key} must be a public HTTPS URL")
            return {"type": kind, "url": value}
        path = Path(value).expanduser()
        if not path.is_file():
            raise ValueError(f"{key} not found: {path}")
        asset_id = uploader(path, kind) if uploader else f"local:{path.name}"
        return {"type": kind, "assetId": asset_id}

    @staticmethod
    def _speech_seconds(inputs: dict[str, Any]) -> float | None:
        if inputs.get("duration_seconds"):
            return float(inputs["duration_seconds"])
        if inputs.get("audio_path"):
            from tools.analysis.audio_probe import probe_duration

            return probe_duration(inputs["audio_path"])
        return None

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------

    @staticmethod
    def _headers(api_key: str) -> dict[str, str]:
        return {"x-api-key": api_key}

    def _request(self, method: str, path: str, *, api_key: str, **kwargs: Any) -> dict[str, Any]:
        headers = {**self._headers(api_key), **kwargs.pop("headers", {})}
        response = requests.request(method, self.base_url() + path, headers=headers, timeout=60, **kwargs)
        if response.status_code >= 400:
            try:
                body = response.json()
            except ValueError:
                body = {}
            body = body if isinstance(body, dict) else {}
            code = body.get("errorCode") or body.get("code")
            message = body.get("message") or body.get("error") or response.text[:300] or response.reason
            raise SyncAPIError(
                str(message),
                status=response.status_code,
                code=code,
                retry_after=body.get("retryAfterSeconds") or response.headers.get("Retry-After"),
                generation_id=body.get("generationId"),
            )
        return response.json() if response.content else {}

    def _upload(self, path: Path, kind: str, api_key: str) -> str:
        """Upload a local file through sync.'s presigned flow and return its asset id."""
        content_type = mimetypes.guess_type(path.name)[0] or {
            "video": "video/mp4",
            "image": "image/png",
            "audio": "audio/wav",
        }[kind]
        target = self._request(
            "POST",
            "/assets/upload",
            api_key=api_key,
            json={"fileName": path.name, "contentType": content_type, "size": path.stat().st_size},
        )
        with path.open("rb") as handle:
            # The presigned URL carries its own authorization; never send the API key to it.
            put = requests.put(target["uploadUrl"], data=handle, headers={"Content-Type": content_type}, timeout=600)
        put.raise_for_status()
        asset = self._request(
            "POST", "/assets", api_key=api_key, json={"url": target["url"], "type": kind.upper()}
        )
        return asset["id"]

    def _quote(self, model: str, seconds: float, api_key: str) -> dict[str, Any]:
        return self._request(
            "POST", "/generations/estimate", api_key=api_key, json={"model": model, "duration": seconds}
        )

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        api_key = os.environ.get("SYNC_API_KEY", "").strip()
        if not api_key:
            return ToolResult(success=False, error="SYNC_API_KEY not set. " + self.install_instructions)
        job = dict(inputs.get("resume_job") or {})

        try:
            if job and (job.get("tool") != self.name or not job.get("idempotency_key")):
                raise ValueError("resume_job does not belong to sync_lipsync")

            if not job:
                if inputs.get("dry_run"):
                    return self._dry_run_result(inputs, api_key, started)
                body = self.build_request(inputs, uploader=lambda p, k: self._upload(p, k, api_key))
                job = {
                    "tool": self.name,
                    "model": body["model"],
                    "request": body,
                    "idempotency_key": str(uuid.uuid4()),
                    "output_path": str(self._default_output(inputs)),
                }
                # Persist the key before submitting so an unknown outcome is resumed, not resubmitted.
                save_job(inputs.get("job_path"), job)

            if not job.get("id"):
                submitted = self._request(
                    "POST",
                    "/generate",
                    api_key=api_key,
                    headers={"Content-Type": "application/json", "Idempotency-Key": job["idempotency_key"]},
                    json=job["request"],
                )
                job["id"] = submitted["id"]
                job["submitted_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                save_job(inputs.get("job_path"), job)

            generation_path = "/generate/" + quote(str(job["id"]), safe="")

            def fetch() -> dict[str, Any]:
                record = self._request("GET", generation_path, api_key=api_key, params={"wait": "true", "timeout": 10})
                status = str(record.get("status", "")).upper()
                # provider_jobs.poll only knows generic terminal states.
                return {**record, "sync_status": status, "status": "failed" if status in _FINAL_FAILURES else status}

            try:
                result = poll(
                    fetch,
                    timeout=float(inputs.get("poll_timeout", 1200)),
                    interval=float(inputs.get("poll_interval", 2)),
                )
            except TimeoutError as exc:
                return self._failure(
                    f"sync. generation {job['id']} is still running after poll_timeout. {exc}",
                    job=job, started=started, retryable=True,
                )
            except RuntimeError:
                final = fetch()
                status = final.get("sync_status")
                code = final.get("errorCode") or status.lower()
                detail = final.get("error") or "no detail"
                if status == "NO_OP":
                    message = (
                        f"sync. generation {job['id']} finished without lip sync (NO_OP, {code}): {detail}. "
                        "Nothing was lipsynced and lipsync was not charged; check that a face is visible."
                    )
                else:
                    message = f"sync. generation {job['id']} {status.lower()} ({code}): {detail}"
                return self._failure(message, job=job, started=started, code=code, retryable=False)

            output_url = result.get("outputUrl")
            if not output_url:
                raise ValueError(f"Completed generation {job['id']} returned no outputUrl")
            output_path = Path(inputs.get("output_path") or job["output_path"])
            artifact = download(output_url, output_path)
            request = job.get("request") or {}
            return ToolResult(
                success=True,
                data={
                    "provider": self.provider,
                    "model": job["model"],
                    "generation_id": job["id"],
                    "output": artifact,
                    "output_url": output_url,
                    "output_duration": result.get("outputDuration"),
                    "inputs": request.get("input"),
                    "options": request.get("options"),
                    "cost_status": "unquoted",
                    "resume_job": job,
                },
                artifacts=[artifact],
                cost_usd=None,
                duration_seconds=round(time.time() - started, 2),
                model=job["model"],
            )
        except SyncAPIError as exc:
            hint = _CODE_HINTS.get(exc.code or "", "")
            message = f"sync. API error ({exc.code or exc.status}): {exc}. {hint}".strip()
            if exc.retry_after:
                message += f" Retry after {exc.retry_after}s."
            if exc.code == "DUPLICATE_SUBMISSION" and exc.generation_id:
                job["id"] = exc.generation_id
                save_job(inputs.get("job_path"), job)
                message += f" Resume with resume_job to poll generation {exc.generation_id}."
            unknown_outcome = exc.status is not None and exc.status >= 500
            retryable = unknown_outcome or exc.code in {"concurrency_limit_reached", "DUPLICATE_SUBMISSION"}
            return self._failure(message, job=job, started=started, code=exc.code, retryable=retryable)
        except RequestException as exc:
            # Transport failure: the submit may or may not have started. Resuming replays the
            # same idempotency key, so it can never create a second paid generation.
            return self._failure(f"sync. request failed: {exc}", job=job, started=started, retryable=True)
        except Exception as exc:  # validation, upload and download errors
            return self._failure(f"sync. lipsync failed: {exc}", job=job, started=started)

    def _dry_run_result(self, inputs: dict[str, Any], api_key: str, started: float) -> ToolResult:
        body = self.build_request(inputs)  # placeholders only; nothing is uploaded
        seconds = self._speech_seconds(inputs)
        quote_data: dict[str, Any] | None = None
        if seconds:
            quote_data = self._quote(body["model"], seconds, api_key)
        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "model": body["model"],
                "dry_run": True,
                "request": body,
                "billable_seconds": seconds,
                "quoted_cost_usd": (quote_data or {}).get("estimatedGenerationCost"),
                "quote": quote_data,
                "cost_status": "quoted" if quote_data else "quote_required",
                "quote_reason": None if quote_data else "pass duration_seconds to quote a remote audio_url",
            },
            cost_usd=0.0,
            duration_seconds=round(time.time() - started, 2),
            model=body["model"],
        )

    @staticmethod
    def _default_output(inputs: dict[str, Any]) -> Path:
        if inputs.get("output_path"):
            return Path(inputs["output_path"])
        source = inputs.get("video_path") or inputs.get("image_path")
        if source:
            return Path(source).with_name(f"{Path(source).stem}_sync.mp4")
        return Path(f"sync_lipsync_{uuid.uuid4().hex[:8]}.mp4")

    def _failure(self, message: str, *, job: dict[str, Any], started: float, code: str | None = None,
                 retryable: bool = False) -> ToolResult:
        data: dict[str, Any] = {"provider": self.provider, "retryable": retryable}
        if code:
            data["error_code"] = code
        if code in _PLAN_CODES:
            data["needs_user_action"] = True
        if job:
            data["resume_job"] = job
            if job.get("id"):
                data["generation_id"] = job["id"]
        return ToolResult(
            success=False,
            error=message,
            data=data,
            cost_usd=0.0,
            duration_seconds=round(time.time() - started, 2),
            model=job.get("model") if job else None,
        )
