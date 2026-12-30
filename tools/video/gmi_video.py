"""GMI Cloud text-to-video through its asynchronous inference request queue.

One GMI_API_KEY reaches several hosted model families. Every model shares the
same submit/poll contract but names its parameters differently, so the catalog
below records each model's documented field names and limits:

    POST /requests              {"model", "payload"} -> {"request_id", "status"}
    GET  /requests/{request_id} -> {"status", "outcome": {"video_url" | "media_urls"}}

Contracts: https://docs.gmicloud.ai/model-quickstarts (video), read 2026-12-30.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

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

_REQUESTS_URL = "https://console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests"
_DEFAULT_MODEL = "kling-3.0-turbo-t2v"
_DEFAULT_RESOLUTION = "720p"
_POLL_INTERVAL = 5.0
_POLL_TIMEOUT = 1200.0
_MAX_POLL_ERRORS = 5

# `fields` maps OpenMontage input names to the model's own payload keys.
# `rates` is USD per second by resolution; None where GMI's rate is unverified.
_CATALOG: dict[str, dict[str, Any]] = {
    "kling-3.0-turbo-t2v": {
        "family": "Kling 3.0 Turbo",
        "fields": {"duration": "duration", "aspect_ratio": "aspect_ratio", "resolution": "resolution"},
        "durations": tuple(range(3, 16)),
        "default_duration": 5,
        "duration_type": str,
        "aspect_ratios": ("16:9", "9:16", "1:1"),
        "resolutions": {"720p": "720p", "1080p": "1080p"},
        "rates": {"720p": 0.112, "1080p": 0.14},
    },
    "wan3.0-video": {
        "family": "Wan 3.0",
        "fields": {"duration": "duration", "aspect_ratio": "ratio", "resolution": "resolution"},
        "durations": tuple(range(2, 31)),
        "default_duration": 5,
        "duration_type": int,
        "aspect_ratios": ("16:9", "9:16", "1:1", "4:3", "3:4"),
        "resolutions": {"480p": "480P", "720p": "720P", "1080p": "1080P"},
        "rates": {"480p": 0.05, "720p": 0.10, "1080p": 0.20},
    },
    "veo-3.1-generate-001": {
        "family": "Veo 3.1",
        "fields": {"duration": "durationSeconds", "aspect_ratio": "aspectRatio", "resolution": "resolution"},
        "durations": (4, 6, 8),
        "default_duration": 6,
        "duration_type": int,
        "aspect_ratios": ("16:9", "9:16"),
        "resolutions": {"720p": "720p", "1080p": "1080p", "4k": "4k"},
        "rates": None,
    },
    "dreamina-seedance-2-6-261215": {
        "family": "Seedance 2.6",
        "fields": {"duration": "duration", "aspect_ratio": "ratio", "resolution": "resolution"},
        "durations": tuple(range(4, 31)),
        "default_duration": 5,
        "duration_type": int,
        "aspect_ratios": ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9"),
        "resolutions": {"720p": "720p", "1080p": "1080p", "4k": "4k"},
        "rates": None,
    },
}


class _GmiError(RuntimeError):
    """A GMI Cloud failure whose message is safe to show the user."""


def _json_object(response: Any, action: str, key: str) -> dict[str, Any]:
    if response.status_code >= 400:
        detail = str(response.text or "")[:300].replace(key, "[redacted]")
        raise _GmiError(f"{action} failed with HTTP {response.status_code}: {detail}")
    try:
        body = response.json()
    except ValueError as exc:
        raise _GmiError(f"{action} returned a non-JSON response") from exc
    if not isinstance(body, dict):
        raise _GmiError(f"{action} returned an unexpected response")
    return body


def _video_url(outcome: Any) -> str | None:
    """Models return either `video_url` or `media_urls: [{"id", "url"}]`."""
    if not isinstance(outcome, dict):
        return None
    media = outcome.get("media_urls")
    first = media[0] if isinstance(media, list) and media else None
    url = outcome.get("video_url") or (first.get("url") if isinstance(first, dict) else first)
    return url if isinstance(url, str) and url.startswith("https://") else None


class GmiVideo(BaseTool):
    name = "gmi_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "gmicloud"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["env:GMI_API_KEY"]
    install_instructions = (
        "Set GMI_API_KEY to your GMI Cloud API key.\n"
        "  Get one at https://console.gmicloud.ai"
    )
    agent_skills = ["ai-video-gen"]

    capabilities = ["text_to_video"]
    # Selectors read this to keep image-led and edit requests away from this tool.
    routes = {model: {"text_to_video": model} for model in _CATALOG}
    supports = {"text_to_video": True, "aspect_ratio": True, "multi_model_gateway": True}
    best_for = ["one-key access to Kling, Wan, Veo and Seedance text-to-video on GMI Cloud"]
    not_good_for = ["offline generation", "local reference images or video editing"]
    fallback_tools = ["atlas_video", "kling_video", "veo_video"]

    input_schema = {
        "type": "object",
        "anyOf": [{"required": ["prompt"]}, {"required": ["resume_job"]}],
        "properties": {
            "prompt": {"type": "string"},
            "model": {
                "type": "string",
                "default": _DEFAULT_MODEL,
                "description": (
                    "GMI Cloud model ID. Cataloged: " + ", ".join(_CATALOG) + ". "
                    "Any other ID is sent as is, with its parameters in `payload`."
                ),
            },
            "operation": {"type": "string", "enum": ["text_to_video"], "default": "text_to_video"},
            "duration": {
                "type": ["integer", "string"],
                "description": "Whole seconds. Allowed values depend on the model; see model_catalog.",
            },
            "aspect_ratio": {"type": "string", "default": "16:9"},
            "resolution": {
                "type": "string",
                "enum": ["480p", "720p", "1080p", "4k"],
                "default": _DEFAULT_RESOLUTION,
            },
            "payload": {
                "type": "object",
                "description": "Extra model-native parameters, e.g. {\"negative_prompt\": \"blurry\"}.",
            },
            "resume_job": {
                "type": "object",
                "description": "resume_job from an earlier result; polls that job without resubmitting.",
            },
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(network_required=True)
    # A resubmitted request is a second paid job, so never retry execute().
    retry_policy = RetryPolicy(max_retries=0)
    resume_support = ResumeSupport.FROM_CHECKPOINT
    idempotency_key_fields = [
        "prompt", "model", "duration", "aspect_ratio", "resolution", "payload", "resume_job",
    ]
    side_effects = ["calls the paid GMI Cloud API", "writes video file to output_path"]
    user_visible_verification = ["Watch the generated clip for prompt adherence and motion quality"]

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["model_catalog"] = {
            model: {
                "family": spec["family"],
                "operation": "text_to_video",
                "durations": list(spec["durations"]),
                "aspect_ratios": list(spec["aspect_ratios"]),
                "resolutions": list(spec["resolutions"]),
                "cost_per_second": spec["rates"],
            }
            for model, spec in _CATALOG.items()
        }
        return info

    @staticmethod
    def _settings(inputs: dict[str, Any], model: str) -> dict[str, Any]:
        """Validate the shared controls against one cataloged model."""
        spec = _CATALOG[model]
        raw = inputs.get("duration") or spec["default_duration"]
        try:
            duration = int(raw)
        except (TypeError, ValueError):
            duration = None
        if duration not in spec["durations"] or str(duration) != str(raw).strip():
            raise ValueError(f"{model} does not support duration {raw!r}; use one of {list(spec['durations'])}")
        aspect_ratio = inputs.get("aspect_ratio") or "16:9"
        if aspect_ratio not in spec["aspect_ratios"]:
            raise ValueError(
                f"{model} does not support aspect_ratio {aspect_ratio!r}; use one of {list(spec['aspect_ratios'])}"
            )
        resolution = str(inputs.get("resolution") or _DEFAULT_RESOLUTION).lower()
        if resolution not in spec["resolutions"]:
            raise ValueError(
                f"{model} does not support resolution {resolution!r}; use one of {list(spec['resolutions'])}"
            )
        return {"duration": duration, "aspect_ratio": aspect_ratio, "resolution": resolution}

    @classmethod
    def _build_payload(cls, inputs: dict[str, Any], model: str) -> dict[str, Any]:
        prompt = inputs.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt is required")
        extra = inputs.get("payload") or {}
        if not isinstance(extra, dict):
            raise ValueError("payload must be an object")
        if "prompt" in extra:
            raise ValueError("Pass prompt as a top-level input, not in payload")

        spec = _CATALOG.get(model)
        if spec is None:
            named = [name for name in ("duration", "aspect_ratio", "resolution") if inputs.get(name)]
            if named:
                raise ValueError(
                    f"{model} is not in the GMI catalog, so {', '.join(named)} cannot be mapped; "
                    "pass the model's own parameter names in payload"
                )
            return {**extra, "prompt": prompt}

        clashes = [name for name, native in spec["fields"].items() if native in extra]
        if clashes:
            raise ValueError(f"Pass {', '.join(clashes)} as top-level inputs, not in payload")
        settings = cls._settings(inputs, model)
        native = {
            "duration": spec["duration_type"](settings["duration"]),
            "aspect_ratio": settings["aspect_ratio"],
            "resolution": spec["resolutions"][settings["resolution"]],
        }
        return {**extra, "prompt": prompt, **{spec["fields"][name]: value for name, value in native.items()}}

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if inputs.get("resume_job"):
            return 0.0  # already submitted; polling is free
        model = inputs.get("model") or _DEFAULT_MODEL
        rates = _CATALOG.get(model, {}).get("rates")
        if not rates:
            from tools.provider_pricing import PriceQuoteRequired

            raise PriceQuoteRequired(f"Check the current GMI Cloud price for {model}")
        settings = self._settings(inputs, model)
        return round(rates[settings["resolution"]] * settings["duration"], 4)

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        key = os.environ.get("GMI_API_KEY", "").strip()
        if not key:
            return ToolResult(success=False, error="GMI_API_KEY not set. " + self.install_instructions)

        import requests

        started = time.monotonic()
        job = inputs.get("resume_job")
        data: dict[str, Any] = {"provider": self.provider}
        try:
            if job:
                if not isinstance(job, dict) or job.get("tool") != self.name or not job.get("request_id"):
                    raise ValueError("resume_job does not belong to gmi_video")
            else:
                operation = inputs.get("operation") or "text_to_video"
                if operation != "text_to_video":
                    raise ValueError(f"operation {operation!r} is not supported; use text_to_video")
                model = inputs.get("model") or _DEFAULT_MODEL
                payload = self._build_payload(inputs, model)
            output_path = Path(inputs.get("output_path") or "gmi_video.mp4")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if not job:
                job = {
                    "tool": self.name,
                    "request_id": self._submit(model, payload, key),
                    "model": model,
                    "prompt": inputs["prompt"],
                }
                job["estimated_cost_usd"] = self.dry_run(inputs)["estimated_cost_usd"]
            data.update(resume_job=job, request_id=job["request_id"])
            url = self._poll(job["request_id"], key, data)
            # The result URL is pre-signed storage: never send it the API key.
            video = requests.get(url, timeout=300)
            if video.status_code >= 400 or not video.content:
                raise _GmiError(f"Downloading the video failed (HTTP {video.status_code})")
            output_path.write_bytes(video.content)
        except (_GmiError, ValueError, OSError) as exc:
            # requests exceptions subclass OSError; their text can carry signed URLs.
            detail = type(exc).__name__ if isinstance(exc, requests.RequestException) else exc
            hint = (
                f" Job {data['request_id']} is already submitted; pass resume_job to continue without paying again."
                if data.get("resume_job") else ""
            )
            return ToolResult(
                success=False, data=data, error=f"GMI Cloud video generation failed: {detail}.{hint}"
            )

        from tools.video._shared import probe_output

        del data["resume_job"]
        cost = job.get("estimated_cost_usd")
        data.update(
            model=job.get("model"),
            prompt=job.get("prompt"),
            operation="text_to_video",
            output=str(output_path),
            output_path=str(output_path),
            format=output_path.suffix.lstrip("."),
            cost_status="unavailable" if cost is None else "estimated",
            **probe_output(output_path),
        )
        return ToolResult(
            success=True,
            data=data,
            artifacts=[str(output_path)],
            cost_usd=cost,
            duration_seconds=round(time.monotonic() - started, 2),
            model=job.get("model"),
        )

    @staticmethod
    def _submit(model: str, payload: dict[str, Any], key: str) -> str:
        import requests

        unknown = "the job may still have been accepted, so check the GMI Cloud console before resubmitting"
        try:
            response = requests.post(
                _REQUESTS_URL,
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "payload": payload},
                timeout=60,
            )
        except requests.RequestException as exc:
            raise _GmiError(f"Submission failed ({type(exc).__name__}); {unknown}") from exc
        request_id = _json_object(response, "Submission", key).get("request_id")
        if not isinstance(request_id, str) or not request_id:
            raise _GmiError(f"Submission returned no request_id; {unknown}")
        return request_id

    @staticmethod
    def _poll(request_id: str, key: str, data: dict[str, Any]) -> str:
        """Wait for the job and return its video URL.

        Drops ``resume_job`` from ``data`` once the job has ended without a video,
        because there is nothing left to resume.
        """
        import requests

        url = f"{_REQUESTS_URL}/{quote(request_id, safe='')}"
        deadline = time.monotonic() + _POLL_TIMEOUT
        errors = 0
        while time.monotonic() < deadline:
            try:
                response = requests.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=30)
                problem = f"HTTP {response.status_code}"
                transient = response.status_code == 429 or response.status_code >= 500
            except requests.RequestException as exc:
                problem, transient = type(exc).__name__, True
            if transient:
                errors += 1
                if errors >= _MAX_POLL_ERRORS:
                    raise _GmiError(f"Polling failed {errors} times in a row ({problem})")
                time.sleep(_POLL_INTERVAL)
                continue

            errors = 0
            job = _json_object(response, "Polling", key)
            status = str(job.get("status", "")).lower()
            if status == "success":
                video_url = _video_url(job.get("outcome"))
                if not video_url:
                    raise _GmiError("The job succeeded but returned no video URL")
                return video_url
            if status in {"failed", "cancelled"}:
                data.pop("resume_job", None)
                detail = str(job.get("error") or job.get("logs") or "no detail given")[:300]
                raise _GmiError(f"Request {request_id} {status}: {detail}")
            time.sleep(_POLL_INTERVAL)
        raise _GmiError(f"The job did not finish within {_POLL_TIMEOUT:.0f}s")
