"""Shared ImagineArt generation client (submit, poll, download).

ImagineArt jobs are asynchronous: POST returns 202 with a generation id,
then GET /generations/{id}/status is polled until the job completes and
exposes signed, temporary output URLs. Unknown request fields are rejected
by the API, so callers must only send fields the selected model declares.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from tools.provider_jobs import download, poll, request_json

BASE_URL = "https://api.imagine.art/v1"
_DONE = {"completed", "succeeded", "success", "done"}
_FAILED = {"failed", "cancelled", "canceled", "error"}


def _headers() -> dict[str, str]:
    key = os.environ.get("IMAGINE_API_KEY", "").strip()
    if not key:
        raise ValueError("IMAGINE_API_KEY is not set")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _unwrap(body: Any) -> dict[str, Any]:
    """Return the inner data object when the API wraps it in {status, data}."""
    if isinstance(body, dict) and isinstance(body.get("data"), dict):
        return body["data"]
    return body if isinstance(body, dict) else {}


def _generation_id(data: dict[str, Any]) -> str:
    for field in ("id", "generation_id", "job_id"):
        value = data.get(field)
        if value:
            return str(value)
    raise ValueError(f"ImagineArt response carried no generation id: {data!r}")


def _output_urls(data: dict[str, Any]) -> list[str]:
    urls: list[str] = []

    def collect(value: Any) -> None:
        if isinstance(value, str) and value.startswith("https://"):
            urls.append(value)
        elif isinstance(value, list):
            for item in value:
                collect(item)
        elif isinstance(value, dict):
            for key in ("url", "output_url", "signed_url"):
                if isinstance(value.get(key), str):
                    collect(value[key])

    for field in ("output", "outputs", "output_url", "output_urls", "result", "results", "url", "urls"):
        if field in data:
            collect(data[field])
    return list(dict.fromkeys(urls))


def generate(
    *,
    kind: str,
    payload: dict[str, Any],
    output_path: str,
    poll_timeout: float = 600,
    poll_interval: float = 3,
) -> dict[str, Any]:
    """Submit one image/video job, poll it, and download the first output."""
    if kind not in ("image", "video"):
        raise ValueError(f"Unknown ImagineArt generation kind: {kind}")
    headers = _headers()
    submitted = _unwrap(
        request_json(
            "POST",
            f"{BASE_URL}/{kind}/generate",
            headers=headers,
            json=payload,
        )
    )
    generation_id = _generation_id(submitted)

    def fetch() -> dict[str, Any]:
        body = _unwrap(
            request_json(
                "GET",
                f"{BASE_URL}/generations/{generation_id}/status",
                headers=headers,
            )
        )
        state = str(body.get("status") or body.get("state") or "").lower()
        if state in _DONE:
            body["status"] = "completed"
        elif state in _FAILED:
            body["status"] = "failed"
        elif not state and _output_urls(body):
            body["status"] = "completed"
        return body

    start = time.time()
    final = poll(fetch, timeout=poll_timeout, interval=poll_interval)
    urls = _output_urls(final)
    if not urls:
        raise ValueError(
            f"ImagineArt generation {generation_id} completed without an output URL"
        )
    path = Path(output_path)
    download(urls[0], path)
    return {
        "output": str(path),
        "generation_id": generation_id,
        "output_url": urls[0],
        "duration_seconds": round(time.time() - start, 2),
    }
