"""Shared HTTP, retry, polling, and concurrency client for local muse2api."""

from __future__ import annotations

import base64
import mimetypes
import os
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests

DEFAULT_BASE_URL = "http://127.0.0.1:18610"
DEFAULT_HTTP_TIMEOUT = 60
DEFAULT_IMAGE_POLL_TIMEOUT = 180
DEFAULT_VIDEO_POLL_TIMEOUT = 360
DEFAULT_POLL_INTERVAL = 3.0
MAX_ALLOWED_CONCURRENCY = 2
_RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})
_MAX_RETRIES = 4
_COMPLETED_STATUSES = frozenset({"completed", "succeeded", "done"})

_SEMAPHORE_LOCK = threading.Lock()
_SEMAPHORES: dict[int, threading.Semaphore] = {}

_MIME_FALLBACKS = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def normalize_base_url(base_url: str | None) -> str:
    """Normalize a muse2api base URL by stripping trailing '/' and '/v1'."""
    raw = (base_url or os.getenv("MUSE2API_BASE_URL") or DEFAULT_BASE_URL).strip()
    cleaned = raw.rstrip("/")
    if cleaned.endswith("/v1"):
        cleaned = cleaned[:-3].rstrip("/")
    return cleaned or DEFAULT_BASE_URL


def _auth_headers() -> dict[str, str]:
    api_key = os.getenv("MUSE2API_KEY", "").strip()
    if not api_key:
        return {}
    return {"Authorization": f"Bearer {api_key}"}


def _resolve_http_timeout(http_timeout: int | None) -> int:
    if http_timeout is not None:
        return int(http_timeout)
    raw = os.getenv("MUSE2API_HTTP_TIMEOUT", "").strip()
    return int(raw) if raw else DEFAULT_HTTP_TIMEOUT


def _resolve_poll_timeout(poll_timeout: int | None, default_seconds: int) -> int:
    if poll_timeout is not None:
        return int(poll_timeout)
    raw = os.getenv("MUSE2API_POLL_TIMEOUT", "").strip()
    return int(raw) if raw else default_seconds


def _resolve_poll_interval(poll_interval: float | None) -> float:
    if poll_interval is not None:
        return float(poll_interval)
    raw = os.getenv("MUSE2API_POLL_INTERVAL", "").strip()
    return float(raw) if raw else DEFAULT_POLL_INTERVAL


def _get_semaphore() -> threading.Semaphore:
    raw = os.getenv("MUSE2API_MAX_CONCURRENCY", str(MAX_ALLOWED_CONCURRENCY)).strip()
    try:
        parsed = int(raw)
    except ValueError:
        parsed = MAX_ALLOWED_CONCURRENCY
    limit = min(MAX_ALLOWED_CONCURRENCY, max(1, parsed))
    with _SEMAPHORE_LOCK:
        if limit not in _SEMAPHORES:
            _SEMAPHORES[limit] = threading.Semaphore(limit)
        return _SEMAPHORES[limit]


def _encode_reference_image(reference_image: Path | str) -> str:
    path = Path(reference_image)
    if not path.is_file():
        raise FileNotFoundError(f"Reference image not found: {path}")
    mime, _ = mimetypes.guess_type(str(path))
    if not mime:
        mime = _MIME_FALLBACKS.get(path.suffix.lower(), "image/png")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _request_with_retry(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    timeout: int,
    json_payload: dict[str, Any] | None = None,
) -> requests.Response:
    last_exc: Exception | None = None
    for attempt in range(_MAX_RETRIES + 1):
        try:
            if method == "POST":
                resp = requests.post(
                    url,
                    headers=headers,
                    json=json_payload,
                    timeout=timeout,
                )
            else:
                resp = requests.get(url, headers=headers, timeout=timeout)
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_exc = exc
            if attempt >= _MAX_RETRIES:
                raise RuntimeError(
                    f"muse2api request failed after {_MAX_RETRIES + 1} attempts ({url}): {exc}"
                ) from exc
            time.sleep(float(2**attempt))
            continue

        if resp.status_code in _RETRYABLE_STATUS_CODES:
            if attempt >= _MAX_RETRIES:
                raise RuntimeError(
                    f"muse2api returned HTTP {resp.status_code} after {_MAX_RETRIES + 1} attempts ({url}): {resp.text}"
                )
            time.sleep(float(2**attempt))
            continue

        if resp.status_code not in (200, 201, 202):
            raise RuntimeError(
                f"muse2api HTTP {resp.status_code} for {url}: {resp.text}"
            )
        return resp

    raise RuntimeError(f"muse2api request failed ({url}): {last_exc}")


def _extract_media_url(payload: dict[str, Any]) -> str | None:
    if isinstance(payload.get("url"), str) and payload["url"]:
        return payload["url"]
    for key in ("video", "image", "result"):
        nested = payload.get(key)
        if isinstance(nested, dict) and isinstance(nested.get("url"), str) and nested["url"]:
            return nested["url"]
    return None


def _submit_and_download(
    *,
    kind: str,
    submit_path: str,
    poll_prefix: str,
    payload: dict[str, Any],
    output_path: Path | str,
    http_timeout: int,
    poll_timeout: int,
    poll_interval: float,
) -> Path:
    base = normalize_base_url(None)
    headers = _auth_headers()
    submit_url = f"{base}{submit_path}"

    with _get_semaphore():
        submit_resp = _request_with_retry(
            "POST",
            submit_url,
            headers=headers,
            timeout=http_timeout,
            json_payload=payload,
        )
        submit_data = submit_resp.json()
        task_id = submit_data.get("task_id") or submit_data.get("id")
        if not task_id:
            raise RuntimeError(f"{kind} submission response missing task_id: {submit_data}")

        poll_url = f"{base}{poll_prefix}/{task_id}"
        start = time.monotonic()
        media_url: str | None = None

        while True:
            poll_resp = _request_with_retry(
                "GET",
                poll_url,
                headers=headers,
                timeout=http_timeout,
            )
            poll_data = poll_resp.json()
            status = str(poll_data.get("status", "")).lower()

            if status == "failed":
                err = poll_data.get("error") or poll_data.get("detail") or "unknown error"
                raise RuntimeError(f"{kind} task {task_id} failed: {err}")

            if status in _COMPLETED_STATUSES:
                media_url = _extract_media_url(poll_data)
                if not media_url:
                    raise RuntimeError(
                        f"{kind} task {task_id} completed without media URL: {poll_data}"
                    )
                break

            if time.monotonic() - start >= poll_timeout:
                raise TimeoutError(
                    f"{kind} task {task_id} timed out after {poll_timeout}s"
                )
            time.sleep(poll_interval)

        resolved_url = urljoin(f"{base}/", media_url)
        parsed_resolved = urlparse(resolved_url)
        parsed_base = urlparse(base)
        dl_headers = (
            headers
            if (parsed_resolved.scheme.lower(), parsed_resolved.netloc.lower())
            == (parsed_base.scheme.lower(), parsed_base.netloc.lower())
            else {}
        )
        dl_resp = _request_with_retry(
            "GET",
            resolved_url,
            headers=dl_headers,
            timeout=http_timeout,
        )
        out_path = Path(output_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(dl_resp.content)
        return out_path


def check_ready(base_url: str | None = None, http_timeout: int = 10) -> dict[str, Any]:
    """Verify the muse2api service is reachable and has an active account."""
    base = normalize_base_url(base_url)
    ready_url = f"{base}/readyz"
    try:
        resp = requests.get(ready_url, headers=_auth_headers(), timeout=http_timeout)
    except requests.RequestException as exc:
        raise RuntimeError(
            f"muse2api is unreachable at {base}. Start it with `python start_all.py` in moonreel-studio. ({exc})"
        ) from exc

    if resp.status_code != 200:
        raise RuntimeError(
            f"muse2api readiness check returned HTTP {resp.status_code} at {ready_url}. "
            "Ensure `python start_all.py` in moonreel-studio is running."
        )

    data = resp.json()
    accounts = data.get("accounts", 0)
    accounts_count = (
        len(accounts)
        if isinstance(accounts, list)
        else (accounts if isinstance(accounts, int) and not isinstance(accounts, bool) else 0)
    )
    if data.get("status") != "ready" or accounts_count <= 0:
        raise RuntimeError(
            f"muse2api is not ready ({data}). Open {base}/admin to verify account cookies."
        )
    return data


def generate_image(
    prompt: str,
    output_path: Path | str,
    aspect_ratio: str = "9:16",
    reference_image: Path | str | None = None,
    http_timeout: int | None = None,
    poll_timeout: int | None = None,
    poll_interval: float | None = None,
) -> Path:
    """Generate an image via muse2api and save it to output_path."""
    payload: dict[str, Any] = {
        "prompt": prompt,
        "aspect_ratio": aspect_ratio,
    }
    if reference_image is not None:
        payload["reference_image"] = _encode_reference_image(reference_image)

    return _submit_and_download(
        kind="Image",
        submit_path="/v1/images/tasks",
        poll_prefix="/v1/images/tasks",
        payload=payload,
        output_path=output_path,
        http_timeout=_resolve_http_timeout(http_timeout),
        poll_timeout=_resolve_poll_timeout(poll_timeout, DEFAULT_IMAGE_POLL_TIMEOUT),
        poll_interval=_resolve_poll_interval(poll_interval),
    )


def generate_video(
    prompt: str,
    output_path: Path | str,
    duration: int = 5,
    aspect_ratio: str = "9:16",
    reference_image: Path | str | None = None,
    http_timeout: int | None = None,
    poll_timeout: int | None = None,
    poll_interval: float | None = None,
) -> Path:
    """Generate a video clip (1-10s) via muse2api and save it to output_path."""
    duration_int = int(duration)
    if duration_int < 1 or duration_int > 10:
        raise ValueError(f"duration must be between 1 and 10 seconds, got {duration}")

    payload: dict[str, Any] = {
        "prompt": prompt,
        "duration": duration_int,
        "aspect_ratio": aspect_ratio,
    }
    if reference_image is not None:
        payload["reference_image"] = _encode_reference_image(reference_image)

    return _submit_and_download(
        kind="Video",
        submit_path="/v1/videos",
        poll_prefix="/v1/videos",
        payload=payload,
        output_path=output_path,
        http_timeout=_resolve_http_timeout(http_timeout),
        poll_timeout=_resolve_poll_timeout(poll_timeout, DEFAULT_VIDEO_POLL_TIMEOUT),
        poll_interval=_resolve_poll_interval(poll_interval),
    )
