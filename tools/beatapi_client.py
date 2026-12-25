"""Shared BeatAPI HTTP, upload, polling, and secret-redaction helpers.

BeatAPI (https://beatapi.io) is a unified multi-model API gateway offering one
API key and one USD balance across asynchronous video and image generation
models (Muse Video 2, Seedance 2.6, HappyWan, Muse Image 2, Nano Banana 3,
and more).

Every asynchronous media generation follows the same contract documented at
https://beatapi.io/docs:

    POST /v1/videos/tasks   -> 201 {"data": {"id": "task_...", "status": "queued", ...}}
    POST /v1/images/tasks   -> 201 {"data": {"id": "task_...", "status": "queued", ...}}
    GET  /v1/tasks/{id}     -> 200 {"data": {"id": ..., "status": ..., "output": ..., "usage": ...}}
    POST /v1/files          -> 201 {"data": {"id": "file_...", "url": "https://files.beatapi.io/..."}}

Safety invariants:
- `requests` is imported lazily inside functions so tool registry discovery
  stays fast and zero-network.
- Paid submissions are NEVER retried automatically on timeout or transport
  errors; lost POST responses raise `BeatAPIUncertainSubmissionError` with the
  `idempotency_key` so callers do not double-charge.
- Any API key appearing in error messages or echoed provider bodies is
  redacted before surfacing to callers.
"""

from __future__ import annotations

import json
import math
import mimetypes
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

DEFAULT_BASE_URL = "https://api.beatapi.io"
ENV_KEY = "BEATAPI_API_KEY"
BASE_URL_ENV = "BEATAPI_BASE_URL"
CONTRACT_PATH = Path(__file__).resolve().parent / "provider_contracts" / "beatapi_models.json"

TERMINAL_SUCCESS = {"succeeded", "completed", "success"}
TERMINAL_FAILURE = {"failed", "cancelled", "canceled", "error"}

# Per BeatAPI /v1/files contract (https://beatapi.io/openapi.json).
_ALLOWED_UPLOAD_MIMES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".aac": "audio/aac",
    ".m4a": "audio/mp4",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".srt": "application/x-subrip",
}
_VIDEO_UPLOAD_EXTS = {".mp4", ".mov"}
_MAX_NON_VIDEO_BYTES = 50 * 1024 * 1024
_MAX_VIDEO_BYTES = 100 * 1024 * 1024

CODE_HINTS: dict[str, str] = {
    "missing_api_key": "Set BEATAPI_API_KEY from https://beatapi.io/dashboard/apikeys.",
    "invalid_api_key": "Check or rotate BEATAPI_API_KEY at https://beatapi.io/dashboard/apikeys.",
    "insufficient_credits": "Add USD balance at https://beatapi.io/pricing before submitting a new task.",
    "forbidden": "This model requires account top-up or permission; check https://beatapi.io/dashboard/apikeys.",
    "bad_request": "Fix the rejected field or combination named in the error message.",
    "content_policy_violation": "Revise the prompt or input media; do not resend unchanged.",
    "idempotency_conflict": "Reuse an Idempotency-Key only with the exact same request body, or wait if the original request is still in flight.",
    "model_retired": "The requested model was retired; inspect tool.get_info()['model_catalog'] for supported models.",
    "rate_limit_exceeded": "Wait for Retry-After before submitting again.",
    "processing_timeout": "The upstream task timed out; failed video tasks are refunded automatically.",
    "processing_unavailable": "Upstream capacity is temporarily unavailable; retry with backoff.",
    "processing_failed": "Generation failed upstream; check usage.credits_refunded on the task.",
    "result_transfer_failed": "BeatAPI could not transfer the output asset; retry later.",
}

RETRYABLE_CODES = {
    "rate_limit_exceeded",
    "processing_unavailable",
    "processing_timeout",
    "result_transfer_failed",
    "internal_error",
}

INSTALL_INSTRUCTIONS = (
    "Set BEATAPI_API_KEY to your BeatAPI API key.\n"
    "  1. Create a key at https://beatapi.io/dashboard/apikeys\n"
    "  2. Check live per-model pricing and add prepaid USD balance at https://beatapi.io/pricing\n"
    "  Optional: BEATAPI_BASE_URL overrides https://api.beatapi.io "
    "(e.g. https://api-asia.beatapi.io from Asia)."
)


class BeatAPIError(RuntimeError):
    """Structured error raised for BeatAPI API or transport failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status: int | None = None,
        retryable: bool = False,
        retry_after: str | None = None,
        request_id: str | None = None,
        task_id: str | None = None,
        usage: dict[str, Any] | None = None,
        outcome_unknown: bool = False,
        idempotency_key: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        self.retryable = retryable
        self.retry_after = retry_after
        self.request_id = request_id
        self.task_id = task_id
        self.usage = usage
        self.outcome_unknown = outcome_unknown
        self.idempotency_key = idempotency_key


class BeatAPIUncertainSubmissionError(BeatAPIError):
    """Raised when a paid POST timed out, dropped, or returned an ambiguous response.

    The server may have accepted and charged the task. Callers MUST NOT blindly
    resubmit with a fresh Idempotency-Key.
    """

    def __init__(
        self,
        message: str,
        *,
        idempotency_key: str | None = None,
        status: int | None = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            code="submission_outcome_unknown",
            status=status,
            retryable=False,
            request_id=request_id,
            outcome_unknown=True,
            idempotency_key=idempotency_key,
        )


class BeatAPITaskFailedError(BeatAPIError):
    """Raised when a polled BeatAPI task reaches a terminal failure state."""


def load_contract() -> dict[str, Any]:
    """Load the pinned BeatAPI model contract JSON."""
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def get_api_key() -> str | None:
    """Return the configured BeatAPI API key, or None if unset/blank."""
    value = os.environ.get(ENV_KEY, "").strip()
    return value or None


def base_url() -> str:
    """Return the configured BeatAPI API origin without a trailing slash."""
    configured = os.environ.get(BASE_URL_ENV, "").strip()
    return (configured or DEFAULT_BASE_URL).rstrip("/")


def redact_secret(text: Any, secret: str | None) -> str:
    """Strip any occurrence of `secret` from text before surfacing to users."""
    rendered = str(text or "")
    if secret:
        rendered = rendered.replace(f"Bearer {secret}", "Bearer [REDACTED]")
        rendered = rendered.replace(secret, "[REDACTED]")
    return rendered


def _headers(api_key: str, *, json_body: bool = True, idempotency_key: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {api_key}"}
    if json_body:
        headers["Content-Type"] = "application/json"
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def _parse_error_response(response: Any, api_key: str, context: str) -> BeatAPIError:
    status = int(getattr(response, "status_code", 0) or 0)
    resp_headers = getattr(response, "headers", None) or {}
    retry_after = resp_headers.get("Retry-After")
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        body = None

    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        err = body["error"]
        code = str(err.get("code") or "") or None
        raw_msg = err.get("message") or getattr(response, "reason", "") or f"HTTP {status}"
        msg = redact_secret(raw_msg, api_key)
        retry_after_val = retry_after or (
            str(err["retry_after_seconds"]) if err.get("retry_after_seconds") is not None else None
        )
        return BeatAPIError(
            f"{context} failed ({code or status}): {msg}",
            code=code,
            status=status,
            retryable=bool(err.get("retryable")) or (code in RETRYABLE_CODES),
            retry_after=retry_after_val,
            request_id=err.get("request_id"),
        )

    raw_text = (
        body.get("message")
        if isinstance(body, dict) and body.get("message")
        else getattr(response, "text", "") or getattr(response, "reason", "") or f"HTTP {status}"
    )
    msg = redact_secret(str(raw_text)[:500], api_key)
    return BeatAPIError(
        f"{context} failed with HTTP {status}: {msg}",
        code=None,
        status=status,
        retryable=status in {429, 500, 502, 503, 504},
        retry_after=retry_after,
    )


def _extract_data(response: Any, api_key: str, context: str) -> dict[str, Any]:
    try:
        body = response.json()
    except Exception as exc:  # noqa: BLE001
        text = redact_secret(getattr(response, "text", "")[:500], api_key)
        raise BeatAPIError(f"{context} returned a non-JSON response: {text}") from exc
    if not isinstance(body, dict):
        raise BeatAPIError(
            f"{context} returned an unexpected payload: {redact_secret(str(body)[:500], api_key)}"
        )
    if isinstance(body.get("error"), dict):
        err = body["error"]
        code = str(err.get("code") or "") or None
        msg = redact_secret(err.get("message") or str(body)[:500], api_key)
        raise BeatAPIError(
            f"{context} failed ({code or 'error'}): {msg}",
            code=code,
            retryable=bool(err.get("retryable")) or (code in RETRYABLE_CODES),
            request_id=err.get("request_id"),
        )
    data = body.get("data")
    if not isinstance(data, dict):
        raise BeatAPIError(
            f"{context} returned no 'data' object: {redact_secret(str(body)[:500], api_key)}"
        )
    return data


def create_task(
    path: str,
    payload: dict[str, Any],
    api_key: str,
    *,
    idempotency_key: str,
    timeout: int = 60,
) -> dict[str, Any]:
    """Submit a paid asynchronous media task ONCE and return its `data` record.

    Transport errors, timeouts, ambiguous HTTP statuses (408/500/502/504 or any
    >=500 without an explicit non-retryable structured refusal), and malformed
    2xx responses missing ``data.id`` all raise
    ``BeatAPIUncertainSubmissionError`` (``outcome_unknown=True``,
    ``retryable=False``) rather than allowing automatic retries that could
    double-charge.
    """
    import requests

    url = f"{base_url()}{path}"
    try:
        response = requests.post(
            url,
            headers=_headers(api_key, json_body=True, idempotency_key=idempotency_key),
            json=payload,
            timeout=timeout,
        )
    except Exception as exc:  # noqa: BLE001
        safe_exc = redact_secret(exc, api_key)
        raise BeatAPIUncertainSubmissionError(
            f"BeatAPI submission outcome is unknown because the POST to {path} "
            f"did not receive a response ({safe_exc}). Do not resubmit automatically; "
            f"check BeatAPI task history before retrying (idempotency_key={idempotency_key}).",
            idempotency_key=idempotency_key,
        ) from exc

    status = int(getattr(response, "status_code", 200) or 200)
    if status >= 400:
        err = _parse_error_response(response, api_key, "BeatAPI task submission")
        try:
            parsed_body = response.json()
        except Exception:  # noqa: BLE001
            parsed_body = None
        explicit_non_retryable_refusal = (
            isinstance(parsed_body, dict)
            and isinstance(parsed_body.get("error"), dict)
            and parsed_body["error"].get("retryable") is False
        )
        if status in {408, 500, 502, 504} or (status >= 500 and not explicit_non_retryable_refusal):
            raise BeatAPIUncertainSubmissionError(
                f"BeatAPI submission outcome is unknown after HTTP {status} from {path}: "
                f"{redact_secret(str(err), api_key)}. Do not resubmit automatically; "
                f"check BeatAPI task history before retrying (idempotency_key={idempotency_key}).",
                idempotency_key=idempotency_key,
                status=status,
                request_id=err.request_id,
            )
        if status == 409 or err.code == "idempotency_conflict":
            err.idempotency_key = idempotency_key
        raise err

    try:
        data = _extract_data(response, api_key, "BeatAPI task submission")
    except BeatAPIError as exc:
        raise BeatAPIUncertainSubmissionError(
            f"BeatAPI submission outcome is unknown because the HTTP {status} response from {path} "
            f"could not be parsed ({redact_secret(str(exc), api_key)}). Do not resubmit automatically; "
            f"check BeatAPI task history before retrying (idempotency_key={idempotency_key}).",
            idempotency_key=idempotency_key,
            status=status,
            request_id=exc.request_id,
        ) from exc

    task_id = data.get("id")
    if not isinstance(task_id, str) or not task_id.strip():
        raise BeatAPIUncertainSubmissionError(
            f"BeatAPI submission outcome is unknown because HTTP {status} from {path} "
            f"returned no valid task id ({redact_secret(str(data)[:500], api_key)}). "
            f"Do not resubmit automatically; check BeatAPI task history before retrying "
            f"(idempotency_key={idempotency_key}).",
            idempotency_key=idempotency_key,
            status=status,
            request_id=data.get("request_id"),
        )
    data["id"] = task_id.strip()
    return data


def get_task(task_id: str, api_key: str, *, timeout: float = 30.0) -> dict[str, Any]:
    """Fetch the current state of an accepted BeatAPI task (poll-only, read-only)."""
    import requests

    url = f"{base_url()}/v1/tasks/{quote(str(task_id), safe='')}"
    try:
        response = requests.get(
            url,
            headers=_headers(api_key, json_body=False),
            timeout=timeout,
        )
    except Exception as exc:  # noqa: BLE001
        raise BeatAPIError(
            f"Could not poll BeatAPI task {task_id}: {redact_secret(exc, api_key)}",
            task_id=task_id,
            retryable=True,
        ) from exc

    if getattr(response, "status_code", 200) >= 400:
        err = _parse_error_response(response, api_key, f"BeatAPI poll for {task_id}")
        err.task_id = task_id
        raise err

    return _extract_data(response, api_key, f"BeatAPI poll for {task_id}")


def poll_task(
    task_id: str,
    api_key: str,
    *,
    timeout: float = 900.0,
    interval: float = 5.0,
    request_timeout: float = 30.0,
) -> dict[str, Any]:
    """Poll `GET /v1/tasks/{task_id}` until terminal state or timeout.

    Read-only: never submits a new task. Follows `data.poll_after_seconds` when
    provided while capping every GET request timeout and sleep to the remaining
    deadline budget.
    """
    if (
        isinstance(timeout, bool)
        or isinstance(interval, bool)
        or isinstance(request_timeout, bool)
        or not isinstance(timeout, (int, float))
        or not isinstance(interval, (int, float))
        or not isinstance(request_timeout, (int, float))
        or not math.isfinite(timeout)
        or not math.isfinite(interval)
        or not math.isfinite(request_timeout)
        or timeout <= 0
        or interval <= 0
        or request_timeout <= 0
    ):
        raise ValueError("poll_timeout, poll_interval, and request_timeout must be finite positive numbers")

    deadline = time.monotonic() + float(timeout)
    last_status = "unknown"
    consecutive_errors = 0

    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(
                f"BeatAPI task {task_id} is still {last_status} after {timeout:.0f}s; "
                "resume with the returned resume_job metadata instead of resubmitting."
            )

        try:
            data = get_task(
                task_id,
                api_key,
                timeout=min(float(request_timeout), remaining),
            )
            consecutive_errors = 0
        except BeatAPIError as exc:
            if not exc.retryable:
                raise
            consecutive_errors += 1
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"BeatAPI task {task_id} timed out after {timeout:.0f}s while polling "
                    f"(last error: {exc}); resume with the returned resume_job metadata instead of resubmitting."
                ) from exc
            if consecutive_errors >= 5:
                raise
            time.sleep(min(float(interval), remaining))
            continue

        last_status = str(data.get("status") or "unknown").lower()
        if last_status in TERMINAL_SUCCESS:
            return data
        if last_status in TERMINAL_FAILURE:
            code = str(data.get("error_code") or "processing_failed")
            detail = redact_secret(data.get("error_message") or "no error detail provided", api_key)
            hint = CODE_HINTS.get(code, "")
            msg = f"BeatAPI task {task_id} failed ({code}): {detail}."
            if hint:
                msg = f"{msg} {hint}"
            raise BeatAPITaskFailedError(
                msg,
                code=code,
                retryable=code in RETRYABLE_CODES,
                request_id=data.get("request_id"),
                task_id=task_id,
                usage=data.get("usage") if isinstance(data.get("usage"), dict) else None,
            )

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(
                f"BeatAPI task {task_id} is still {last_status} after {timeout:.0f}s; "
                "resume with the returned resume_job metadata instead of resubmitting."
            )

        server_wait = data.get("poll_after_seconds")
        if (
            not isinstance(server_wait, bool)
            and isinstance(server_wait, (int, float))
            and math.isfinite(server_wait)
            and server_wait > 0
        ):
            wait_seconds = float(server_wait)
        else:
            wait_seconds = float(interval)
        time.sleep(min(wait_seconds, remaining))


def upload_file(file_path: str | Path, api_key: str, *, timeout: int = 120) -> str:
    """Upload a local media file to BeatAPI `POST /v1/files` and return its HTTPS URL."""
    import requests

    path = Path(file_path)
    if not path.is_file():
        raise ValueError(f"Local media file not found: {path}")

    suffix = path.suffix.lower()
    mime = _ALLOWED_UPLOAD_MIMES.get(suffix)
    if not mime:
        guessed, _ = mimetypes.guess_type(path.name)
        allowed_list = ", ".join(sorted(ext.lstrip(".") for ext in _ALLOWED_UPLOAD_MIMES))
        raise ValueError(
            f"Unsupported local upload format {suffix or guessed or 'unknown'!r} for {path.name}; "
            f"BeatAPI /v1/files supports: {allowed_list}"
        )

    size_bytes = path.stat().st_size
    if size_bytes <= 0:
        raise ValueError(f"Cannot upload empty file: {path}")
    max_bytes = _MAX_VIDEO_BYTES if suffix in _VIDEO_UPLOAD_EXTS else _MAX_NON_VIDEO_BYTES
    if size_bytes > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"File {path.name} ({size_bytes} bytes) exceeds BeatAPI's {limit_mb} MB upload limit")

    url = f"{base_url()}/v1/files"
    try:
        with path.open("rb") as handle:
            response = requests.post(
                url,
                headers=_headers(api_key, json_body=False),
                files={"file": (path.name, handle, mime)},
                timeout=timeout,
            )
    except Exception as exc:  # noqa: BLE001
        raise BeatAPIError(
            f"Uploading {path.name} to BeatAPI failed: {redact_secret(exc, api_key)}",
            retryable=True,
        ) from exc

    if getattr(response, "status_code", 200) >= 400:
        raise _parse_error_response(response, api_key, f"BeatAPI upload of {path.name}")

    data = _extract_data(response, api_key, f"BeatAPI upload of {path.name}")
    hosted_url = str(data.get("url") or "").strip()
    if not hosted_url or urlparse(hosted_url).scheme != "https":
        raise BeatAPIError(
            f"BeatAPI file upload returned an invalid URL: {redact_secret(str(data)[:500], api_key)}"
        )
    return hosted_url


def download_output(url: str, output_path: str | Path) -> str:
    """Download a BeatAPI-hosted HTTPS output atomically to `output_path`."""
    from tools.provider_jobs import download as _download_media

    return _download_media(url, Path(output_path))


def extract_media_urls(task_data: dict[str, Any], *, preferred_type: str | None = None) -> list[str]:
    """Extract ordered output HTTPS URLs from a succeeded BeatAPI task record."""
    output = task_data.get("output")
    if not isinstance(output, dict):
        return []

    urls: list[str] = []
    media = output.get("media")
    if isinstance(media, list):
        for item in media:
            if not isinstance(item, dict):
                continue
            if preferred_type and item.get("type") and item.get("type") != preferred_type:
                continue
            item_url = str(item.get("url") or "").strip()
            if item_url and item_url not in urls:
                urls.append(item_url)
    primary = str(output.get("url") or "").strip()
    if primary and primary not in urls:
        urls.insert(0, primary)
    return urls


def extract_settled_cost(
    task_data: dict[str, Any],
    estimated_cost_usd: float | None,
) -> tuple[float, str, dict[str, Any] | None]:
    """Return `(cost_usd, cost_status, usage_dict)` from a succeeded BeatAPI task."""
    usage = task_data.get("usage") if isinstance(task_data.get("usage"), dict) else None
    if usage:
        for field in ("credits_settled", "credits_charged"):
            val = usage.get(field)
            if isinstance(val, (int, float)):
                return round(float(val), 6), "settled", usage
    if estimated_cost_usd is not None:
        return round(float(estimated_cost_usd), 6), "estimated", usage
    return 0.0, "unavailable", usage
