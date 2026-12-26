"""Shared HotAPI async media client for video and image generation tools."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
from abc import abstractmethod
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, urlparse

import requests
from jsonschema import Draft202012Validator

from tools.base_tool import (
    BaseTool,
    ResourceProfile,
    ResumeSupport,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)
from tools.provider_jobs import download, poll, request_json, save_job
from tools.provider_pricing import PriceQuoteRequired

DEFAULT_BASE_URL = "https://api.hotapi.ai"
_CREDITS_PER_USD = 1000.0
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_CONTROL_KEYS = frozenset(
    {
        "model",
        "operation",
        "generation_mode",
        "provider_params",
        "idempotency_key",
        "resume_job",
        "job_path",
        "output_path",
        "poll_timeout",
        "poll_interval",
        "image_url",
        "image_path",
        "image_urls",
        "image_paths",
        "last_frame_path",
        "video_path",
        "duration",
    }
)


def _resolve_base_url() -> str:
    raw = (os.environ.get("HOTAPI_BASE_URL") or DEFAULT_BASE_URL).strip().rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme == "https" and parsed.netloc:
        return raw
    if parsed.scheme == "http" and (parsed.hostname or "") in _LOOPBACK_HOSTS:
        return raw
    raise ValueError(
        f"HOTAPI_BASE_URL must use https:// (or loopback http://), got {raw!r}"
    )


def _compute_idempotency_key(
    tool_name: str, endpoint: str, payload: dict[str, Any]
) -> str:
    canonical = json.dumps(
        {"tool": tool_name, "endpoint": endpoint, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]
    return f"om-{digest}"


def _upload_local_file(
    path_str: str, headers: dict[str, str], base_url: str
) -> str:
    path = Path(path_str)
    if not path.is_file():
        raise FileNotFoundError(f"Input media file not found: {path}")
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    with open(path, "rb") as handle:
        response = requests.post(
            f"{base_url}/v1/uploads",
            headers=headers,
            files={"file": (path.name, handle, mime)},
            timeout=60,
        )
    response.raise_for_status()
    data = response.json()
    url = data.get("url")
    if not isinstance(url, str) or not url:
        raise ValueError("HotAPI upload response did not include a media URL")
    return url


def _extract_output_urls(output: Any) -> list[str]:
    if not isinstance(output, dict):
        if isinstance(output, str) and output:
            return [output]
        return []

    urls: list[str] = []

    def _add(item: Any) -> None:
        if isinstance(item, str) and item and item not in urls:
            urls.append(item)
        elif isinstance(item, dict):
            candidate = item.get("url")
            if isinstance(candidate, str) and candidate and candidate not in urls:
                urls.append(candidate)

    for key in ("video_url", "image_url", "url"):
        _add(output.get(key))
    for key in ("video_urls", "image_urls", "images", "urls"):
        val = output.get(key)
        if isinstance(val, list):
            for entry in val:
                _add(entry)

    assets = output.get("assets")
    if isinstance(assets, list):
        primary = [
            a
            for a in assets
            if not (isinstance(a, dict) and a.get("role") == "last_frame")
        ]
        secondary = [
            a
            for a in assets
            if isinstance(a, dict) and a.get("role") == "last_frame"
        ]
        for entry in primary if primary else secondary:
            _add(entry)
        if not urls:
            for entry in secondary:
                _add(entry)

    return urls


def _credits_to_usd(task: dict[str, Any]) -> float | None:
    for field in ("actual_credits_cost", "estimated_credits_cost"):
        raw = task.get(field)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            return round(float(raw) / _CREDITS_PER_USD, 6)
    return None


class HotapiMedia(BaseTool):
    """Abstract base tool for HotAPI asynchronous video and image endpoints."""

    provider = "hotapi"
    credential = "HOTAPI_API_KEY"
    dependencies = ["env:HOTAPI_API_KEY"]
    install_instructions = (
        "Set HOTAPI_API_KEY (create a key at https://hotapi.ai/dashboard/api-keys)."
    )
    tier = ToolTier.GENERATE
    runtime = ToolRuntime.API
    stability = ToolStability.BETA
    resource_profile = ResourceProfile(network_required=True)
    resume_support = ResumeSupport.FROM_CHECKPOINT
    side_effects = [
        "submits a paid generation job",
        "writes media and optional resume checkpoint",
    ]

    @property
    @abstractmethod
    def catalog_file(self) -> str:
        """Checked-in JSON Schema contract filename under tools/provider_contracts/."""

    @property
    @abstractmethod
    def models(self) -> dict[str, dict[str, str]]:
        """Mapping from model name to {operation: endpoint_path}."""

    def __init__(self) -> None:
        contract_path = (
            Path(__file__).parent / "provider_contracts" / self.catalog_file
        )
        self.contracts: dict[str, dict[str, Any]] = json.loads(
            contract_path.read_text(encoding="utf-8")
        )
        props: dict[str, Any] = {}
        for endpoint in self.endpoints:
            schema_props = self.contracts[endpoint]["input_schema"].get(
                "properties", {}
            )
            for name, spec in schema_props.items():
                props.setdefault(
                    name, {"description": spec.get("description", name)}
                )
        props.update(
            {
                "model": {
                    "type": "string",
                    "enum": list(self.models),
                    "default": next(iter(self.models)),
                },
                "operation": {"type": "string"},
                "generation_mode": {"type": "string"},
                "duration": {"type": "number"},
                "aspect_ratio": {"type": "string"},
                "image_url": {"type": "string"},
                "image_path": {"type": "string"},
                "image_urls": {"type": "array", "items": {"type": "string"}},
                "image_paths": {"type": "array", "items": {"type": "string"}},
                "last_frame_url": {"type": "string"},
                "last_frame_path": {"type": "string"},
                "video_url": {"type": "string"},
                "video_path": {"type": "string"},
                "reference_image_urls": {
                    "type": "array",
                    "items": {"type": "string"},
                },
                "provider_params": {"type": "object"},
                "idempotency_key": {"type": "string"},
                "resume_job": {"type": "object"},
                "job_path": {"type": "string"},
                "output_path": {"type": "string"},
                "poll_timeout": {"type": "number", "exclusiveMinimum": 0},
                "poll_interval": {"type": "number", "exclusiveMinimum": 0},
            }
        )
        self.input_schema = {"type": "object", "properties": props}
        self.idempotency_key_fields = sorted(
            set(props)
            - {
                "resume_job",
                "job_path",
                "output_path",
                "poll_timeout",
                "poll_interval",
                "idempotency_key",
            }
        )

    @property
    def endpoints(self) -> set[str]:
        return {
            endpoint
            for routes in self.models.values()
            for endpoint in routes.values()
        }

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["hosting_provider"] = self.provider
        info["model_catalog"] = {
            model: {
                "routes": routes,
                "verified_on": max(
                    self.contracts[e].get("verified_on", "2026-12-26")
                    for e in routes.values()
                ),
                "pricing_status": "quote_required",
            }
            for model, routes in self.models.items()
        }
        return info

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        raise PriceQuoteRequired(
            "Check current per-model rates at https://api.hotapi.ai/v1/models "
            "(1,000 credits = $1.00)."
        )

    def _select_operation(
        self, inputs: dict[str, Any], routes: dict[str, str]
    ) -> str:
        raw_op = inputs.get("generation_mode") or inputs.get("operation")
        has_images = any(
            inputs.get(k)
            for k in ("image_url", "image_path", "image_urls", "image_paths")
        )
        has_video = bool(inputs.get("video_url") or inputs.get("video_path"))

        if not raw_op:
            if self.capability == "video_generation":
                if has_video:
                    for candidate in ("video_to_video", "video_upscale"):
                        if candidate in routes:
                            return candidate
                if has_images and "image_to_video" in routes:
                    return "image_to_video"
            elif self.capability == "image_generation":
                if has_images and "image_to_image" in routes:
                    return "image_to_image"
            return next(iter(routes))

        op = str(raw_op)
        if op == "generate":
            if self.capability == "video_generation" and "text_to_video" in routes:
                return "text_to_video"
            if self.capability == "image_generation":
                if has_images and "image_to_image" in routes:
                    return "image_to_image"
                if "text_to_image" in routes:
                    return "text_to_image"
            return next(iter(routes))
        if op == "edit":
            if "image_to_image" in routes:
                return "image_to_image"
            if "video_to_video" in routes:
                return "video_to_video"
        if op == "upscale" and "video_upscale" in routes:
            return "video_upscale"
        return op

    def build_request(
        self,
        inputs: dict[str, Any],
        *,
        upload_fn: Callable[[str], str] | None = None,
    ) -> tuple[str, str, str, dict[str, Any]]:
        model = str(inputs.get("model") or next(iter(self.models)))
        routes = self.models.get(model)
        if not routes:
            raise ValueError(
                f"Unknown HotAPI model {model!r}; expected one of {sorted(self.models)}"
            )
        operation = self._select_operation(inputs, routes)
        endpoint = routes.get(operation)
        if not endpoint:
            raise ValueError(
                f"Model {model!r} does not support operation {operation!r}; "
                f"available: {sorted(routes)}"
            )

        schema = self.contracts[endpoint]["input_schema"]
        props = schema.get("properties", {})
        payload: dict[str, Any] = {}

        provider_params = inputs.get("provider_params")
        if provider_params is not None:
            if not isinstance(provider_params, dict):
                raise ValueError("provider_params must be a JSON object")
            payload.update(provider_params)

        for key, value in inputs.items():
            if key in _CONTROL_KEYS or value is None:
                continue
            if key in props:
                payload[key] = value

        if (
            "duration_seconds" in props
            and "duration_seconds" not in payload
            and inputs.get("duration") is not None
        ):
            payload["duration_seconds"] = int(inputs["duration"])

        if (
            "ratio" in props
            and "aspect_ratio" not in props
            and "ratio" not in payload
            and inputs.get("aspect_ratio") is not None
        ):
            payload["ratio"] = inputs["aspect_ratio"]

        def _upload(local_path: str) -> str:
            if upload_fn is None:
                raise ValueError(
                    f"Cannot upload local file {local_path!r} without an upload handler"
                )
            return upload_fn(local_path)

        if inputs.get("video_path"):
            if "video_url" not in props:
                raise ValueError(f"{endpoint} does not accept a video input")
            if payload.get("video_url"):
                raise ValueError("Specify video_url or video_path, not both")
            payload["video_url"] = _upload(str(inputs["video_path"]))

        if inputs.get("last_frame_path"):
            if "last_frame_url" not in props:
                raise ValueError(f"{endpoint} does not accept last_frame_path")
            if payload.get("last_frame_url"):
                raise ValueError("Specify last_frame_url or last_frame_path, not both")
            payload["last_frame_url"] = _upload(str(inputs["last_frame_path"]))

        refs: list[str] = []
        if inputs.get("image_url"):
            refs.append(str(inputs["image_url"]))
        if inputs.get("image_urls"):
            refs.extend(str(u) for u in inputs["image_urls"])
        if inputs.get("image_path"):
            refs.append(_upload(str(inputs["image_path"])))
        if inputs.get("image_paths"):
            refs.extend(_upload(str(p)) for p in inputs["image_paths"])

        if refs:
            if "reference_image_urls" in props:
                existing = list(payload.get("reference_image_urls") or [])
                payload["reference_image_urls"] = existing + refs
            elif "image" in props:
                image_schema = props["image"]
                allows_array = image_schema.get("type") == "array" or any(
                    isinstance(opt, dict) and opt.get("type") == "array"
                    for opt in image_schema.get("anyOf", [])
                )
                if payload.get("image"):
                    raise ValueError("Specify the source image only once")
                if allows_array and len(refs) > 1:
                    payload["image"] = refs
                elif len(refs) == 1:
                    payload["image"] = refs[0]
                else:
                    raise ValueError(f"{endpoint} takes a single source image")
            elif "image_url" in props:
                if payload.get("image_url"):
                    raise ValueError("Specify the source image only once")
                if len(refs) != 1:
                    raise ValueError(f"{endpoint} takes a single source image")
                payload["image_url"] = refs[0]
            else:
                raise ValueError(f"{endpoint} does not accept source images")

        Draft202012Validator(schema).validate(payload)
        return model, operation, endpoint, payload

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        job: dict[str, Any] = dict(inputs.get("resume_job") or {})
        key = (os.environ.get(self.credential) or "").strip()
        if not key:
            return ToolResult(
                success=False,
                error=f"{self.credential} is not set.",
                cost_usd=0.0,
            )

        try:
            base_url = _resolve_base_url()
            headers = {"Authorization": f"Bearer {key}"}

            if not job:
                model, operation, endpoint, payload = self.build_request(
                    inputs,
                    upload_fn=lambda p: _upload_local_file(p, headers, base_url),
                )
                idem_key = str(
                    inputs.get("idempotency_key")
                    or _compute_idempotency_key(self.name, endpoint, payload)
                )
                submitted = request_json(
                    "POST",
                    f"{base_url}/v1/{endpoint}",
                    headers={**headers, "Idempotency-Key": idem_key},
                    json=payload,
                )
                task_id = str(submitted["id"])
                job = {
                    "id": task_id,
                    "task_id": task_id,
                    "model": model,
                    "operation": operation,
                    "endpoint": endpoint,
                    "tool": self.name,
                    "idempotency_key": idem_key,
                    "output_format": payload.get("output_format"),
                }
                save_job(inputs.get("job_path"), job)
            else:
                task_id = str(job.get("task_id") or job.get("id") or "").strip()
                if not task_id:
                    raise ValueError("resume_job must include task_id or id")
                if job.get("tool") != self.name or self.models.get(
                    job.get("model", ""), {}
                ).get(job.get("operation")) != job.get("endpoint"):
                    raise ValueError("Resume job does not match this tool and route")
                job.setdefault("id", task_id)
                job.setdefault("task_id", task_id)

            poll_url = f"{base_url}/v1/tasks/{quote(task_id, safe='')}"

            def _fetch() -> dict[str, Any]:
                response = request_json("GET", poll_url, headers=headers)
                if str(response.get("status", "")).lower() == "expired":
                    return {
                        **response,
                        "status": "failed",
                        "error": response.get("error") or {"message": "Task expired"},
                    }
                return response

            result = poll(
                _fetch,
                timeout=float(inputs.get("poll_timeout", 900)),
                interval=float(inputs.get("poll_interval", 2)),
            )

            urls = _extract_output_urls(result.get("output"))
            if not urls:
                raise ValueError("Completed HotAPI task returned no media URL")

            default_ext = (
                job.get("output_format") or "mp4"
                if self.capability == "video_generation"
                else job.get("output_format") or "png"
            )
            output_path = Path(
                inputs.get("output_path") or f"{self.name}.{default_ext}"
            )
            outputs = [
                download(
                    url,
                    (
                        output_path
                        if i == 0
                        else output_path.with_name(
                            f"{output_path.stem}_{i + 1}{output_path.suffix}"
                        )
                    ),
                )
                for i, url in enumerate(urls)
            ]

            job["status"] = result.get("status")
            save_job(inputs.get("job_path"), job)

            cost_usd = _credits_to_usd(result)
            return ToolResult(
                success=True,
                data={
                    "provider": self.provider,
                    "model": job["model"],
                    "operation": job["operation"],
                    "output": outputs[0],
                    "outputs": outputs,
                    "resume_job": job,
                    "task_id": task_id,
                    "cost_status": "billed" if cost_usd is not None else "unquoted",
                    "provider_result": result,
                },
                artifacts=outputs,
                cost_usd=cost_usd,
                model=job["model"],
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=str(exc),
                data={"resume_job": job} if job else {},
                cost_usd=0.0,
            )
