"""Validation for Backlot's optional deployment URL prefix."""

from __future__ import annotations

import re

# Keep the prefix to unreserved URL path characters. This excludes percent
# escapes, quotes, whitespace, and other characters that need extra decoding or
# HTML escaping; the HTML renderer still escapes the value defensively.
_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._~-]+$")
_RESERVED_FIRST_SEGMENTS = {"api", "ui", "media", "thumb", "p"}


def normalize_base_path(value: str | None) -> str:
    """Return a normalized URL prefix, or ``""`` for the default root deployment.

    A prefix must be a clean path (for example ``/openmontage``). Reject values
    that could become protocol-relative URLs, inject HTML/query fragments, or
    collide with Backlot's own root routes.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("base path must be a string")
    if value in ("", "/"):
        return ""
    if any(ord(ch) < 0x20 or ch.isspace() for ch in value):
        raise ValueError("base path must not contain whitespace or control characters")
    if value.startswith("//"):
        raise ValueError("base path must not start with '//'")
    if any(ch in value for ch in "\\?#%\"'`<>"):
        raise ValueError("base path contains an invalid character")
    if not value.startswith("/"):
        value = "/" + value
    if "//" in value:
        raise ValueError("base path must not contain empty path segments")
    if value.endswith("/"):
        value = value[:-1]
    segments = value.split("/")[1:]
    if not segments:
        return ""
    for segment in segments:
        if segment in (".", ".."):
            raise ValueError("base path must not contain '.' or '..' segments")
        if not _SEGMENT_RE.fullmatch(segment):
            raise ValueError("base path may only contain URL-unreserved characters")
    if segments[0].lower() in _RESERVED_FIRST_SEGMENTS:
        raise ValueError("base path must not start with a reserved Backlot route")
    return value
