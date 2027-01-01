"""Shared Orvado API HTTP client for video and image provider tools.

Orvado (https://orvado.dev) is a multi-model media gateway exposing one Bearer
key (`ORVADO_API_KEY`) over OpenAI-style image endpoints and an asynchronous
video task API:

    POST /v1/async/videos        (with Idempotency-Key) -> {"id", "status", ...}
    GET  /v1/async/videos/{id}                          -> {"id", "status", "result", ...}
    POST /v1/images/generations                         -> {"data": [{"url" | "b64_json"}]}
    POST /v1/images/edits        (multipart image[])    -> {"data": [{"url" | "b64_json"}]}

`requests` is imported lazily inside functions so registry discovery stays fast
and tests can isolate HTTP calls cleanly.
"""

from __future__ import annotations

import base64
import os
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

DEFAULT_BASE_URL = "https://orvado.dev/v1"
ENV_KEYS = ("ORVADO_API_KEY",)
BASE_URL_ENV_KEY = "ORVADO_BASE_URL"

IN_FLIGHT_STATUSES = frozenset({"queued", "running"})
TERMINAL_SUCCESS = frozenset({"completed"})
TERMINAL_FAILURE = frozenset(
    {"failed", "cancelled", "submission_unknown", "reconciliation_required"}
)

INSTALL_INSTRUCTIONS = (
    "Set ORVADO_API_KEY to your Orvado API key.\n"
    "  Get one at https://orvado.dev/dashboard\n"
    "  Optional: ORVADO_BASE_URL overrides https://orvado.dev/v1."
)


class OrvadoError(RuntimeError):
    """Raised for any Orvado API or transport failure."""

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        task_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.task_id = task_id


class OrvadoTimeoutError(OrvadoError):
    """Raised when polling an async video task exceeds the configured timeout."""


def get_api_key() -> str | None:
    """Return the configured Orvado API key, or None if unset/blank."""
    for key in ENV_KEYS:
        value = os.environ.get(key, "").strip()
        if value:
            return value
    return None


def get_base_url(override: str | None = None) -> str:
    """Return the normalized Orvado API base URL without trailing slashes."""
    raw = (override or os.environ.get(BASE_URL_ENV_KEY) or DEFAULT_BASE_URL).strip()
    return raw.rstrip("/")


def _headers(
    api_key: str,
    *,
    json_body: bool = True,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {api_key}"}
    if json_body:
        headers["Content-Type"] = "application/json"
    if extra:
        headers.update(extra)
    return headers


def _extract_error_detail(response: Any) -> tuple[str | None, str]:
    code: str | None = None
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        text = str(getattr(response, "text", "") or "").strip()
        return None, text[:500] or "no response body"

    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            raw_code = err.get("code") or err.get("type")
            code = str(raw_code) if raw_code else None
            msg = err.get("message") or str(err)
            return code, str(msg)[:500]
        if isinstance(err, str) and err.strip():
            return None, err.strip()[:500]
        msg = body.get("message")
        if isinstance(msg, str) and msg.strip():
            return None, msg.strip()[:500]
    return code, str(body)[:500]


def _raise_for_status(
    response: Any,
    context: str,
    *,
    task_id: str | None = None,
) -> None:
    status = int(getattr(response, "status_code", 200))
    if status >= 400:
        code, detail = _extract_error_detail(response)
        code_part = f" ({code})" if code else ""
        raise OrvadoError(
            f"{context} failed with HTTP {status}{code_part}: {detail}",
            code=code,
            status_code=status,
            task_id=task_id,
        )


def _parse_json_object(response: Any, context: str) -> dict[str, Any]:
    try:
        body = response.json()
    except Exception as exc:  # noqa: BLE001
        text = str(getattr(response, "text", "") or "")
        raise OrvadoError(
            f"{context} returned a non-JSON response: {text[:500]}"
        ) from exc
    if not isinstance(body, dict):
        raise OrvadoError(
            f"{context} returned an unexpected payload: {str(body)[:500]}"
        )
    return body


def read_task_status(payload: dict[str, Any], *, task_id: str | None = None) -> str:
    """Validate and return an Orvado async video task status string."""
    raw_status = payload.get("status")
    status = str(raw_status).strip().lower() if raw_status is not None else ""
    if not status:
        raise OrvadoError(
            "Orvado video status response missing status.",
            task_id=task_id,
        )
    if status in IN_FLIGHT_STATUSES or status in TERMINAL_SUCCESS:
        return status
    if status in TERMINAL_FAILURE:
        err = payload.get("error")
        code: str | None = None
        if isinstance(err, dict):
            raw_code = err.get("code")
            code = str(raw_code) if raw_code else None
            message = str(err.get("message") or f'task ended with status "{status}"')
        elif isinstance(err, str) and err.strip():
            message = err.strip()
        else:
            message = f'task ended with status "{status}"'
        code_part = f" ({code})" if code else ""
        raise OrvadoError(
            f"Orvado video generation failed{code_part}: {message}",
            code=code,
            task_id=task_id,
        )
    raise OrvadoError(
        f"Orvado video status response has unknown status: {status!r}",
        task_id=task_id,
    )


def extract_video_urls(payload: dict[str, Any], *, task_id: str | None = None) -> list[str]:
    """Extract output video URLs from a completed Orvado async video payload."""
    result = payload.get("result")
    videos = result.get("videos") if isinstance(result, dict) else None
    if not isinstance(videos, list) or not videos:
        raise OrvadoError(
            "Orvado video generation completed without output video URLs.",
            task_id=task_id,
        )
    urls: list[str] = []
    for entry in videos:
        if not isinstance(entry, dict):
            raise OrvadoError(
                "Orvado video generation returned a malformed video entry.",
                task_id=task_id,
            )
        url = str(entry.get("url") or "").strip()
        if not url:
            raise OrvadoError(
                "Orvado video generation returned a video entry without a URL.",
                task_id=task_id,
            )
        urls.append(url)
    return urls


def submit_video(
    payload: dict[str, Any],
    api_key: str,
    *,
    idempotency_key: str | None = None,
    base_url: str | None = None,
    timeout: int = 60,
) -> tuple[dict[str, Any], str]:
    """Submit an async video task to POST /v1/async/videos.

    Returns ``(response_payload, idempotency_key)``. Never retries a paid POST.
    """
    import requests

    endpoint = f"{get_base_url(base_url)}/async/videos"
    idem_key = (idempotency_key or "").strip() or f"openmontage-{uuid.uuid4()}"
    headers = _headers(api_key, json_body=True, extra={"Idempotency-Key": idem_key})

    try:
        response = requests.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=timeout,
        )
    except OrvadoError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise OrvadoError(f"Could not reach Orvado at {endpoint}: {exc}") from exc

    _raise_for_status(response, "Orvado video submission")
    data = _parse_json_object(response, "Orvado video submission")
    task_id = str(data.get("id") or "").strip()
    if not task_id:
        raise OrvadoError(
            f"Orvado video submission response missing task id: {str(data)[:500]}"
        )
    return data, idem_key


def get_video_task(
    task_id: str,
    api_key: str,
    *,
    base_url: str | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    """Fetch the current status payload for an Orvado async video task."""
    import requests

    encoded_id = quote(task_id, safe="")
    url = f"{get_base_url(base_url)}/async/videos/{encoded_id}"
    try:
        response = requests.get(
            url,
            headers=_headers(api_key, json_body=False),
            timeout=timeout,
        )
    except OrvadoError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise OrvadoError(
            f"Could not poll Orvado video task {task_id}: {exc}",
            task_id=task_id,
        ) from exc

    _raise_for_status(response, f"Orvado video poll for {task_id}", task_id=task_id)
    return _parse_json_object(response, f"Orvado video poll for {task_id}")


def poll_video_task(
    task_id: str,
    api_key: str,
    *,
    interval: float = 5.0,
    timeout: float = 600.0,
    request_timeout: int = 30,
    base_url: str | None = None,
) -> dict[str, Any]:
    """Poll GET /v1/async/videos/{id} until completion, failure, or timeout."""
    if interval <= 0 or timeout <= 0:
        raise ValueError("poll_interval and poll_timeout must be positive")

    elapsed = 0.0
    last_status = "unknown"
    consecutive_transient_errors = 0

    while True:
        try:
            payload = get_video_task(
                task_id,
                api_key,
                base_url=base_url,
                timeout=request_timeout,
            )
        except OrvadoError as exc:
            is_transient = exc.status_code is None or exc.status_code in {429, 500, 502, 503, 504}
            if not is_transient:
                raise
            consecutive_transient_errors += 1
            if consecutive_transient_errors >= 5:
                raise OrvadoError(
                    f"Polling Orvado video task {task_id} failed after "
                    f"{consecutive_transient_errors} consecutive transient errors: {exc}",
                    status_code=exc.status_code,
                    task_id=task_id,
                ) from exc
            if elapsed + interval >= timeout:
                raise OrvadoTimeoutError(
                    f"Orvado video task {task_id} did not finish within {timeout:.0f}s "
                    f"(last status: {last_status}). Resume with resume_job instead of resubmitting.",
                    task_id=task_id,
                ) from exc
            time.sleep(interval)
            elapsed += interval
            continue

        consecutive_transient_errors = 0
        last_status = read_task_status(payload, task_id=task_id)
        if last_status in TERMINAL_SUCCESS:
            extract_video_urls(payload, task_id=task_id)
            return payload

        if elapsed + interval >= timeout:
            raise OrvadoTimeoutError(
                f"Orvado video task {task_id} did not finish within {timeout:.0f}s "
                f"(last status: {last_status}). Resume with resume_job instead of resubmitting.",
                task_id=task_id,
            )

        time.sleep(interval)
        elapsed += interval


def generate_images(
    payload: dict[str, Any],
    api_key: str,
    *,
    base_url: str | None = None,
    timeout: int = 180,
) -> dict[str, Any]:
    """Generate images via POST /v1/images/generations."""
    import requests

    endpoint = f"{get_base_url(base_url)}/images/generations"
    try:
        response = requests.post(
            endpoint,
            headers=_headers(api_key, json_body=True),
            json=payload,
            timeout=timeout,
        )
    except OrvadoError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise OrvadoError(f"Could not reach Orvado at {endpoint}: {exc}") from exc

    _raise_for_status(response, "Orvado image generation")
    return _parse_json_object(response, "Orvado image generation")


def edit_images(
    fields: dict[str, str],
    images: list[tuple[str, bytes, str]],
    api_key: str,
    *,
    base_url: str | None = None,
    timeout: int = 180,
) -> dict[str, Any]:
    """Edit images via multipart POST /v1/images/edits with image[] parts."""
    import requests

    endpoint = f"{get_base_url(base_url)}/images/edits"
    files = [
        ("image[]", (filename, content, mime_type))
        for filename, content, mime_type in images
    ]
    try:
        response = requests.post(
            endpoint,
            headers=_headers(api_key, json_body=False),
            data=fields,
            files=files,
            timeout=timeout,
        )
    except OrvadoError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise OrvadoError(f"Could not reach Orvado at {endpoint}: {exc}") from exc

    _raise_for_status(response, "Orvado image edit")
    return _parse_json_object(response, "Orvado image edit")


def require_https_url(url: str, label: str) -> str:
    """Validate that a remote asset URL uses https://."""
    cleaned = str(url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(f"Orvado {label} requires a public https:// URL.")
    return cleaned


def download_bytes(url: str, *, timeout: int = 120) -> tuple[bytes, str]:
    """Fetch a remote HTTPS asset and return (bytes, content_type)."""
    import requests

    validated = require_https_url(url, "asset download")
    try:
        response = requests.get(validated, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        raise OrvadoError(f"Downloading Orvado asset failed: {exc}") from exc

    _raise_for_status(response, "Orvado asset download")
    content = getattr(response, "content", b"")
    if not content:
        raise OrvadoError("Orvado asset download returned empty content.")
    headers = getattr(response, "headers", {}) or {}
    content_type = str(headers.get("content-type") or headers.get("Content-Type") or "")
    mime = content_type.split(";", 1)[0].strip() or "application/octet-stream"
    return bytes(content), mime


def _write_atomic(content: bytes, output_path: str | Path) -> Path:
    if not content:
        raise OrvadoError("Provider returned empty media content.")
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".part")
    temp.write_bytes(content)
    temp.replace(path)
    return path


def download_to_path(url: str, output_path: str | Path, *, timeout: int = 300) -> Path:
    """Download an HTTPS URL or decode a base64 data URI atomically to disk."""
    cleaned = str(url or "").strip()
    if cleaned.startswith("data:"):
        head, _, body = cleaned.partition(",")
        if ";base64" not in head or not body:
            raise OrvadoError("Only base64 media data URIs are supported.")
        content = base64.b64decode(body, validate=True)
        return _write_atomic(content, output_path)
    content, _ = download_bytes(cleaned, timeout=timeout)
    return _write_atomic(content, output_path)


def write_base64_to_path(b64_data: str, output_path: str | Path) -> Path:
    """Decode base64 image data and write it atomically to disk."""
    try:
        content = base64.b64decode(b64_data, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise OrvadoError(f"Orvado returned invalid base64 image data: {exc}") from exc
    return _write_atomic(content, output_path)


def aspect_ratio_from_size(width: int, height: int, allowed: tuple[str, ...] | list[str]) -> str:
    """Snap pixel dimensions to the nearest supported aspect ratio string."""
    if not allowed:
        return "16:9"
    if width <= 0 or height <= 0:
        return allowed[0]
    target = width / height
    best = allowed[0]
    best_delta = float("inf")
    for ratio in allowed:
        if ":" not in ratio:
            continue
        left, _, right = ratio.partition(":")
        try:
            candidate = float(left) / float(right)
        except (ValueError, ZeroDivisionError):
            continue
        delta = abs(candidate - target)
        if delta < best_delta:
            best_delta = delta
            best = ratio
    return best
