"""Shared helpers for OpenRouter media tools (images and speech)."""

from __future__ import annotations

import base64
import mimetypes
import os
from pathlib import Path
from typing import Any

import requests

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_HTTP_REFERER = "https://github.com/OpenMontageInc/OpenMontage"
DEFAULT_APP_TITLE = "OpenMontage"
ENV_API_KEY = "OPENROUTER_API_KEY"
INSTALL_INSTRUCTIONS = (
    "Set OPENROUTER_API_KEY to your OpenRouter API key.\n"
    "  Get one at https://openrouter.ai/settings/keys"
)


def get_api_key() -> str | None:
    key = (os.environ.get(ENV_API_KEY) or "").strip()
    return key or None


def get_base_url() -> str:
    raw = (os.environ.get("OPENROUTER_BASE_URL") or DEFAULT_BASE_URL).strip()
    return raw.rstrip("/") or DEFAULT_BASE_URL


def attribution_headers() -> dict[str, str]:
    referer = (os.environ.get("OPENROUTER_HTTP_REFERER") or DEFAULT_HTTP_REFERER).strip()
    title = (os.environ.get("OPENROUTER_APP_TITLE") or DEFAULT_APP_TITLE).strip()
    headers: dict[str, str] = {}
    if referer:
        headers["HTTP-Referer"] = referer
    if title:
        headers["X-Title"] = title
    return headers


def auth_headers(api_key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        **attribution_headers(),
    }


def format_http_error(response: requests.Response) -> str:
    detail = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            err = payload.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("code") or "")
            elif isinstance(err, str):
                detail = err
            elif payload.get("message"):
                detail = str(payload["message"])
    except Exception:
        detail = ""
    if not detail:
        try:
            detail = (response.text or "").strip()
        except Exception:
            detail = ""
    detail = detail[:300].strip()
    return (
        f"OpenRouter API error ({response.status_code}): {detail}"
        if detail
        else f"OpenRouter API error ({response.status_code})"
    )


def detect_image_mime(data: bytes, fallback_path: str | Path | None = None) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if fallback_path is not None:
        guessed, _ = mimetypes.guess_type(str(fallback_path))
        if guessed and guessed.startswith("image/"):
            return guessed
    return "image/png"


def encode_image_data_url(image_path: str | Path) -> str:
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Reference image not found: {path}")
    raw = path.read_bytes()
    mime = detect_image_mime(raw, path)
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def ext_from_media_type(
    media_type: str | None,
    data: bytes | None = None,
    *,
    default: str = ".png",
) -> str:
    if data:
        mime_from_bytes = detect_image_mime(data)
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return ".png"
        if data[:3] == b"\xff\xd8\xff":
            return ".jpg"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return ".webp"
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return ".gif"
        _ = mime_from_bytes
    mt = (media_type or "").split(";", 1)[0].strip().lower()
    mapping = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }
    return mapping.get(mt, default)


def extract_usage_cost(payload: Any) -> float | None:
    if not isinstance(payload, dict):
        return None
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        return None
    cost = usage.get("cost")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0:
        return float(cost)
    return None
