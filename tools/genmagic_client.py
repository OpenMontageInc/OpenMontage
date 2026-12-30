"""Shared GenMagic API client for OpenMontage image and video tools.

GenMagic (https://genmagic.co) provides one pay-as-you-go API key in front of
460+ video, image, audio, and text models with transparent per-asset pricing:

    POST /api/v1/images/generations -> {"data": [{"b64_json" | "url", ...}]}
    POST /api/v1/videos             -> {"id", "status", "model", "status_url"}
    GET  /api/v1/videos/{id}        -> {"id", "status", "url", "cost_cents", "error"}

`requests` is imported lazily inside functions so tool registry discovery stays
fast and dependency-free.
"""

from __future__ import annotations

import base64
import mimetypes
import os
import time
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "https://genmagic.co/api/v1"
CLIENT_HEADER = "openmontage/1.0.0"

TERMINAL_SUCCESS = {"completed", "succeeded"}
TERMINAL_FAILURE = {"failed", "canceled", "cancelled"}

INSTALL_INSTRUCTIONS = (
    "Set GENMAGIC_API_KEY to your GenMagic API key.\n"
    "  Get one at https://genmagic.co/get-api-key ($0.50 free starter credit)."
)


class GenMagicError(RuntimeError):
    """Raised for any GenMagic API or transport failure."""


def get_api_key() -> str | None:
    """Return the configured GenMagic API key, or None if unset."""
    value = os.environ.get("GENMAGIC_API_KEY", "").strip()
    return value or None


def get_base_url() -> str:
    """Return the configured GenMagic API base URL without a trailing slash."""
    raw = os.environ.get("GENMAGIC_BASE_URL", DEFAULT_BASE_URL).strip()
    return (raw or DEFAULT_BASE_URL).rstrip("/")


def _headers(api_key: str, json_body: bool = True) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "X-GenMagic-Client": CLIENT_HEADER,
        "Accept": "application/json",
    }
    if json_body:
        headers["Content-Type"] = "application/json"
    return headers


def _redact(text: str, api_key: str) -> str:
    if api_key and api_key in text:
        return text.replace(api_key, "[redacted]")
    return text


def _error_detail(response: Any, api_key: str) -> str:
    try:
        body = response.json()
    except Exception:  # noqa: BLE001
        body = None
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict) and isinstance(err.get("message"), str) and err["message"]:
            return _redact(err["message"], api_key)[:300]
        if isinstance(err, str) and err:
            return _redact(err, api_key)[:300]
        if isinstance(body.get("message"), str) and body["message"]:
            return _redact(body["message"], api_key)[:300]
    raw = getattr(response, "text", "") or getattr(response, "reason", "Unknown error")
    return _redact(str(raw), api_key)[:300]


def cost_usd_from_headers(headers: Any) -> float | None:
    """Parse GenMagic's X-Cost-Cents metering header into USD, or None if absent."""
    if not headers:
        return None
    raw = headers.get("x-cost-cents") or headers.get("X-Cost-Cents")
    if raw is None:
        return None
    try:
        cents = float(raw)
    except (TypeError, ValueError):
        return None
    return round(cents / 100.0, 6) if cents >= 0 else None


def encode_media_reference(source: str) -> str:
    """Return an https/data URL unchanged, or base64-encode a local image file."""
    cleaned = str(source).strip()
    lowered = cleaned.lower()
    if lowered.startswith(("https://", "http://", "data:")):
        return cleaned
    path = Path(cleaned)
    if not path.is_file():
        raise GenMagicError(f"Reference image file does not exist: {cleaned}")
    mime, _ = mimetypes.guess_type(path.name)
    if not mime or not mime.startswith("image/"):
        mime = "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def post_json(
    path: str,
    payload: dict[str, Any],
    api_key: str,
    timeout: float = 180.0,
) -> tuple[dict[str, Any], Any]:
    """POST JSON to a GenMagic /api/v1 path and return (body, headers)."""
    import requests

    url = f"{get_base_url()}{path}"
    try:
        response = requests.post(
            url,
            headers=_headers(api_key, json_body=True),
            json=payload,
            timeout=timeout,
            allow_redirects=False,
        )
    except Exception as exc:  # noqa: BLE001
        raise GenMagicError(f"Could not reach GenMagic at {path}: {_redact(str(exc), api_key)}") from exc

    if getattr(response, "status_code", 200) >= 400:
        detail = _error_detail(response, api_key)
        raise GenMagicError(f"GenMagic request {path} failed (HTTP {response.status_code}): {detail}")

    try:
        body = response.json()
    except Exception as exc:  # noqa: BLE001
        raise GenMagicError(f"GenMagic returned non-JSON response for {path}") from exc

    if not isinstance(body, dict):
        raise GenMagicError(f"GenMagic returned unexpected payload type for {path}")
    return body, response.headers


def get_json(
    path: str,
    api_key: str,
    timeout: float = 60.0,
) -> tuple[dict[str, Any], Any]:
    """GET JSON from a GenMagic /api/v1 path and return (body, headers)."""
    import requests

    url = f"{get_base_url()}{path}"
    try:
        response = requests.get(
            url,
            headers=_headers(api_key, json_body=False),
            timeout=timeout,
            allow_redirects=False,
        )
    except Exception as exc:  # noqa: BLE001
        raise GenMagicError(f"Could not reach GenMagic at {path}: {_redact(str(exc), api_key)}") from exc

    if getattr(response, "status_code", 200) >= 400:
        detail = _error_detail(response, api_key)
        raise GenMagicError(f"GenMagic request {path} failed (HTTP {response.status_code}): {detail}")

    try:
        body = response.json()
    except Exception as exc:  # noqa: BLE001
        raise GenMagicError(f"GenMagic returned non-JSON response for {path}") from exc

    if not isinstance(body, dict):
        raise GenMagicError(f"GenMagic returned unexpected payload type for {path}")
    return body, response.headers


def poll_video(
    job_id: str,
    api_key: str,
    *,
    interval: float = 5.0,
    timeout: float = 900.0,
) -> tuple[dict[str, Any], Any]:
    """Poll GET /api/v1/videos/{job_id} until completed or failed."""
    deadline = time.monotonic() + max(timeout, 1.0)
    while True:
        body, headers = get_json(f"/videos/{job_id}", api_key)
        status = str(body.get("status") or "").lower()
        if status in TERMINAL_SUCCESS:
            if not body.get("url"):
                raise GenMagicError(f"GenMagic video job {job_id} completed without a media URL")
            return body, headers
        if status in TERMINAL_FAILURE:
            err = body.get("error") or "Video generation failed"
            raise GenMagicError(f"GenMagic video job {job_id} failed: {err}")
        if time.monotonic() >= deadline:
            raise GenMagicError(
                f"GenMagic video job {job_id} timed out after {timeout:.0f}s (status={status or 'unknown'}). "
                f"Resume using resume_job={{'job_id': '{job_id}'}}."
            )
        time.sleep(max(interval, 0.1))


def download_file(url: str, output_path: Path, timeout: float = 180.0) -> Path:
    """Download a hosted GenMagic media artifact to output_path."""
    import requests

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        response = requests.get(url, timeout=timeout, stream=True)
    except Exception as exc:  # noqa: BLE001
        raise GenMagicError(f"Could not download GenMagic media: {exc}") from exc

    if getattr(response, "status_code", 200) >= 400:
        raise GenMagicError(f"GenMagic media download failed (HTTP {response.status_code})")

    with output_path.open("wb") as handle:
        for chunk in response.iter_content(chunk_size=65536):
            if chunk:
                handle.write(chunk)
    return output_path
