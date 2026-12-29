"""Shared HTTP client and safety guards for lxmone.xyz media tools.

lxmone.xyz exposes OpenAI-compatible media endpoints under ``/v1``:

- Video (Protocol A): ``POST /v1/videos`` (with ``seconds``) and
  ``GET /v1/videos/{task_id}``
- Image: ``POST /v1/images/generations``

``requests`` is imported lazily inside functions so registry discovery stays
fast and works even without ``requests`` installed.
"""

from __future__ import annotations

import base64
import email.utils
import json
import mimetypes
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin, urlparse

DEFAULT_BASE_URL = "https://lxmone.xyz/v1"
ENV_API_KEY = "LXMONE_API_KEY"
ENV_BASE_URL = "LXMONE_BASE_URL"

INSTALL_INSTRUCTIONS = (
    "Set LXMONE_API_KEY to your lxmone.xyz API key "
    "(optional: LXMONE_BASE_URL, default https://lxmone.xyz/v1).\n"
    "  Docs: https://lxmone.xyz/docs/"
)

TERMINAL_SUCCESS = frozenset({"completed", "succeeded", "success"})
TERMINAL_FAILURE = frozenset(
    {"failed", "unverified", "error", "cancelled", "canceled", "expired"}
)

TASK_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,255}$")
ALLOWED_IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
MAX_LOCAL_IMAGE_BYTES = 20 * 1024 * 1024
MAX_VIDEO_DOWNLOAD_BYTES = 512 * 1024 * 1024
MAX_IMAGE_DOWNLOAD_BYTES = 100 * 1024 * 1024
MAX_DOWNLOAD_REDIRECTS = 5
_DOWNLOAD_CHUNK_SIZE = 64 * 1024


class LxmoneError(RuntimeError):
    """Raised for lxmone.xyz API, validation, or transport failures."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        task_id: str | None = None,
        status: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.task_id = task_id
        self.status = status


class LxmoneTerminalError(LxmoneError):
    """Raised when a remote task reaches a terminal failure/unverified state."""

    def __init__(
        self,
        message: str,
        *,
        task_id: str,
        status: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, task_id=task_id, status=status)
        self.payload = payload or {}


class LxmoneTimeoutError(TimeoutError):
    """Raised when polling exceeds the configured timeout without completion."""

    def __init__(self, message: str, *, task_id: str, last_status: str) -> None:
        super().__init__(message)
        self.task_id = task_id
        self.last_status = last_status


def get_api_key() -> str | None:
    """Return the configured LXMONE_API_KEY, or None if unset/blank."""
    value = os.environ.get(ENV_API_KEY, "").strip()
    return value or None


def get_base_url(override: str | None = None) -> str:
    """Resolve and validate the lxmone.xyz API base URL."""
    raw = (override or os.environ.get(ENV_BASE_URL) or DEFAULT_BASE_URL).strip()
    parsed = urlparse(raw)
    is_loopback = parsed.hostname in {"localhost", "127.0.0.1"}
    if parsed.scheme != "https" and not (parsed.scheme == "http" and is_loopback):
        raise ValueError(
            "LXMONE_BASE_URL must use https:// (http:// is allowed only for localhost/127.0.0.1)"
        )
    if not parsed.netloc:
        raise ValueError("LXMONE_BASE_URL must include a valid host")
    return raw.rstrip("/")


def validate_task_id(task_id: Any) -> str:
    """Validate that a remote task identifier is safe to interpolate in a URL path."""
    value = str(task_id or "").strip()
    if not value or ".." in value or not TASK_ID_PATTERN.match(value):
        raise ValueError(f"Invalid lxmone.xyz task id: {task_id!r}")
    return value


def auth_headers(
    api_key: str,
    *,
    idempotency_key: str | None = None,
    json_body: bool = True,
) -> dict[str, str]:
    """Build authenticated headers for direct lxmone.xyz API calls."""
    headers = {"Authorization": f"Bearer {api_key}"}
    if json_body:
        headers["Content-Type"] = "application/json"
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def parse_retry_after(header_value: str | None) -> float | None:
    """Parse an HTTP Retry-After header (delta-seconds or HTTP-date)."""
    if not header_value:
        return None
    raw = header_value.strip()
    if not raw:
        return None
    try:
        seconds = float(raw)
        return max(0.0, seconds)
    except ValueError:
        pass
    try:
        target = email.utils.parsedate_to_datetime(raw)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        delta = (target - datetime.now(timezone.utc)).total_seconds()
        return max(0.0, delta)
    except (TypeError, ValueError, OverflowError):
        return None


def _extract_error_detail(response: Any) -> str:
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        body = None
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            msg = err.get("message") or err.get("detail") or err.get("code")
            if msg:
                return str(msg)[:500]
        elif isinstance(err, str) and err.strip():
            return err.strip()[:500]
        for key in ("message", "detail"):
            val = body.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()[:500]
    text = getattr(response, "text", "") or ""
    return str(text).strip()[:500] or "no error detail provided"


def _payload_error_detail(payload: dict[str, Any]) -> str:
    err = payload.get("error")
    if isinstance(err, dict):
        msg = err.get("message") or err.get("detail") or err.get("code")
        if msg:
            return str(msg)[:500]
    elif isinstance(err, str) and err.strip():
        return err.strip()[:500]
    for key in ("message", "detail", "reason"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:500]
    return "no error detail provided"


def save_checkpoint(job_path: str | Path | None, job: dict[str, Any]) -> None:
    """Atomically persist async job resume metadata to disk using UTF-8."""
    if not job_path:
        return
    target = Path(job_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    part.write_text(json.dumps(job, indent=2), encoding="utf-8")
    part.replace(target)


def local_image_to_data_uri(
    file_path: str | Path, *, max_bytes: int = MAX_LOCAL_IMAGE_BYTES
) -> str:
    """Encode a validated local image file as a base64 data URI."""
    path = Path(file_path)
    if not path.is_file():
        raise ValueError(f"Image file not found: {path}")
    suffix = path.suffix.lower()
    if suffix not in ALLOWED_IMAGE_SUFFIXES:
        raise ValueError(
            f"Unsupported image extension {suffix!r}; allowed: {sorted(ALLOWED_IMAGE_SUFFIXES)}"
        )
    size = path.stat().st_size
    if size <= 0:
        raise ValueError(f"Image file is empty: {path}")
    if size > max_bytes:
        raise ValueError(
            f"Image file {path.name} ({size} bytes) exceeds limit of {max_bytes} bytes"
        )
    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def submit_billable_post(
    url: str,
    payload: dict[str, Any],
    api_key: str,
    *,
    idempotency_key: str,
    timeout: float = 60.0,
) -> dict[str, Any]:
    """Execute a single-attempt billable POST with Idempotency-Key and no redirects.

    Never retries automatically and never follows 3xx redirects so a billable
    generation request cannot be replayed silently.
    """
    import requests

    headers = auth_headers(api_key, idempotency_key=idempotency_key, json_body=True)
    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=timeout,
            allow_redirects=False,
        )
    except Exception as exc:  # noqa: BLE001
        raise LxmoneError(
            f"Billable POST to {url} did not complete ({exc}). "
            f"Do not blindly resubmit; inspect the lxmone.xyz dashboard first "
            f"(idempotency_key={idempotency_key})."
        ) from exc

    status = getattr(response, "status_code", 200)
    if 300 <= status < 400:
        location = getattr(response, "headers", {}).get("Location", "")
        raise LxmoneError(
            f"Refusing to follow HTTP {status} redirect on billable POST to {url}"
            + (f" (location={location})" if location else "")
            + f". Check LXMONE_BASE_URL and provider dashboard before retrying "
            f"(idempotency_key={idempotency_key}).",
            status_code=status,
        )
    if status >= 400:
        detail = _extract_error_detail(response)
        raise LxmoneError(
            f"lxmone.xyz submission failed with HTTP {status}: {detail}",
            status_code=status,
        )

    try:
        data = response.json()
    except Exception as exc:  # noqa: BLE001
        raise LxmoneError(
            f"lxmone.xyz returned non-JSON submission response: "
            f"{str(getattr(response, 'text', ''))[:300]}"
        ) from exc

    if not isinstance(data, dict):
        raise LxmoneError("lxmone.xyz returned unexpected non-object submission payload")
    return data


def poll_video_task(
    base_url: str,
    task_id: str,
    api_key: str,
    *,
    timeout: float = 600.0,
    interval: float = 3.0,
    max_backoff: float = 30.0,
    request_timeout: float = 30.0,
) -> dict[str, Any]:
    """Poll GET /v1/videos/{task_id} with 429/409 backoff and clean terminal halts."""
    import requests

    if timeout <= 0 or interval <= 0:
        raise ValueError("poll_timeout and poll_interval must be positive")
    safe_id = validate_task_id(task_id)
    url = f"{base_url.rstrip('/')}/videos/{quote(safe_id, safe='')}"
    headers = auth_headers(api_key, json_body=False)

    deadline = time.monotonic() + timeout
    backoff_attempt = 0
    consecutive_transport_errors = 0
    last_status = "pending"

    while True:
        try:
            response = requests.get(
                url,
                headers=headers,
                timeout=request_timeout,
                allow_redirects=False,
            )
        except Exception as exc:  # noqa: BLE001
            consecutive_transport_errors += 1
            remaining = deadline - time.monotonic()
            if consecutive_transport_errors >= 5 or remaining <= 0:
                raise LxmoneError(
                    f"Polling lxmone.xyz task {safe_id} failed after transport error: {exc}. "
                    "Resume with the saved resume_job instead of resubmitting.",
                    task_id=safe_id,
                ) from exc
            delay = min(max_backoff, interval * (2**backoff_attempt))
            backoff_attempt += 1
            time.sleep(min(delay, remaining))
            continue

        status_code = getattr(response, "status_code", 200)
        if 300 <= status_code < 400:
            raise LxmoneError(
                f"Refusing to follow HTTP {status_code} redirect while polling task {safe_id}",
                status_code=status_code,
                task_id=safe_id,
            )

        if status_code == 429:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LxmoneTimeoutError(
                    f"lxmone.xyz task {safe_id} timed out after rate-limit responses "
                    f"(last status: {last_status}); resume with resume_job, do not resubmit.",
                    task_id=safe_id,
                    last_status=last_status,
                )
            retry_after = parse_retry_after(
                getattr(response, "headers", {}).get("Retry-After")
            )
            delay = (
                retry_after
                if retry_after is not None
                else min(max_backoff, interval * (2**backoff_attempt))
            )
            backoff_attempt += 1
            time.sleep(min(delay, remaining))
            continue

        if status_code == 409 or 500 <= status_code < 600:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LxmoneTimeoutError(
                    f"lxmone.xyz task {safe_id} timed out after HTTP {status_code} responses "
                    f"(last status: {last_status}); resume with resume_job, do not resubmit.",
                    task_id=safe_id,
                    last_status=last_status,
                )
            delay = min(max_backoff, interval * (2**backoff_attempt))
            backoff_attempt += 1
            time.sleep(min(delay, remaining))
            continue

        if status_code >= 400:
            detail = _extract_error_detail(response)
            raise LxmoneError(
                f"Polling lxmone.xyz task {safe_id} failed with HTTP {status_code}: {detail}",
                status_code=status_code,
                task_id=safe_id,
            )

        consecutive_transport_errors = 0
        backoff_attempt = 0

        try:
            data = response.json()
        except Exception as exc:  # noqa: BLE001
            raise LxmoneError(
                f"lxmone.xyz task {safe_id} poll returned non-JSON response",
                task_id=safe_id,
            ) from exc

        if not isinstance(data, dict):
            raise LxmoneError(
                f"lxmone.xyz task {safe_id} poll returned unexpected payload",
                task_id=safe_id,
            )

        raw_status = data.get("status") or data.get("state") or ""
        last_status = str(raw_status).strip().lower() or "pending"

        if last_status in TERMINAL_SUCCESS:
            return data
        if last_status in TERMINAL_FAILURE:
            detail = _payload_error_detail(data)
            raise LxmoneTerminalError(
                f"lxmone.xyz video task {safe_id} halted with terminal status "
                f"'{last_status}': {detail}. Do not resubmit automatically.",
                task_id=safe_id,
                status=last_status,
                payload=data,
            )

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise LxmoneTimeoutError(
                f"lxmone.xyz task {safe_id} is still '{last_status}' after {timeout:.0f}s; "
                "resume with the returned resume_job metadata, do not resubmit.",
                task_id=safe_id,
                last_status=last_status,
            )
        time.sleep(min(interval, remaining))


def extract_video_url(payload: dict[str, Any]) -> str | None:
    """Extract the generated video URL from a completed Protocol A task payload."""
    for key in ("video_url", "url", "download_url"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()

    for container_key in ("video", "output", "result", "data"):
        container = payload.get(container_key)
        if isinstance(container, dict):
            for key in ("url", "video_url", "download_url"):
                val = container.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
        elif isinstance(container, str) and container.strip():
            return container.strip()

    outputs = payload.get("outputs")
    if isinstance(outputs, list) and outputs:
        first = outputs[0]
        if isinstance(first, str) and first.strip():
            return first.strip()
        if isinstance(first, dict):
            for key in ("url", "video_url", "download_url"):
                val = first.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    return None


def download_media(
    url: str,
    output_path: str | Path,
    *,
    timeout: float = 180.0,
    max_bytes: int = MAX_VIDEO_DOWNLOAD_BYTES,
) -> Path:
    """Download media from an HTTPS URL or base64 data URI without Authorization headers.

    Writes atomically via a ``.part`` file and removes the temporary file on any
    failure so no partial artifact is left behind.
    """
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")

    if url.startswith("data:"):
        head, sep, body = url.partition(",")
        if not sep or ";base64" not in head:
            raise ValueError("Only base64 media data URIs are supported")
        raw = base64.b64decode(body, validate=True)
        if not raw:
            raise ValueError("Provider returned empty base64 media")
        if len(raw) > max_bytes:
            raise ValueError(f"Decoded media exceeds size limit of {max_bytes} bytes")
        part.write_bytes(raw)
        part.replace(target)
        return target

    import requests

    current_url = url
    response = None
    try:
        for _ in range(MAX_DOWNLOAD_REDIRECTS + 1):
            parsed = urlparse(current_url)
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError(
                    "Media download URL must be a valid https:// URL or base64 data URI"
                )
            # Explicitly pass empty headers so Authorization is never sent to CDN hosts.
            response = requests.get(
                current_url,
                headers={},
                timeout=timeout,
                stream=True,
                allow_redirects=False,
            )
            status = getattr(response, "status_code", 200)
            if 300 <= status < 400:
                location = getattr(response, "headers", {}).get("Location")
                if hasattr(response, "close"):
                    response.close()
                if not location:
                    raise LxmoneError(
                        f"Media download redirect HTTP {status} missing Location header"
                    )
                current_url = urljoin(current_url, location)
                response = None
                continue
            break
        else:
            raise LxmoneError(
                f"Media download exceeded maximum redirect limit ({MAX_DOWNLOAD_REDIRECTS})"
            )

        assert response is not None
        status = getattr(response, "status_code", 200)
        if status >= 400:
            raise LxmoneError(
                f"Media download failed with HTTP {status}",
                status_code=status,
            )

        written = 0
        with part.open("wb") as handle:
            if hasattr(response, "iter_content"):
                for chunk in response.iter_content(chunk_size=_DOWNLOAD_CHUNK_SIZE):
                    if not chunk:
                        continue
                    written += len(chunk)
                    if written > max_bytes:
                        raise ValueError(
                            f"Downloaded media exceeds size limit of {max_bytes} bytes"
                        )
                    handle.write(chunk)
            else:
                content = getattr(response, "content", b"")
                written = len(content)
                if written > max_bytes:
                    raise ValueError(
                        f"Downloaded media exceeds size limit of {max_bytes} bytes"
                    )
                handle.write(content)

        if written == 0:
            raise ValueError("Provider returned empty media download")

        part.replace(target)
        return target
    except Exception:
        if part.exists():
            part.unlink(missing_ok=True)
        raise
    finally:
        if response is not None and hasattr(response, "close"):
            response.close()
