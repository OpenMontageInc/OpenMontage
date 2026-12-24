"""Script-aware visual-beat helpers for stock footage selection.

Additive helpers used by ``image_selector`` / ``video_selector`` and the
editorial gate. They never call any external API: they only normalise the
optional ``visual_beat`` / ``query_variants`` inputs and decide whether a
provider is a stock/archive source that must pass the footage safety gate.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

# Providers that return existing stock/archive footage rather than generating.
STOCK_PROVIDERS: frozenset[str] = frozenset(
    {
        "pexels",
        "pixabay",
        "coverr",
        "videvo",
        "storyblocks",
        "shutterstock",
        "unsplash",
        "archive_org",
        "wikimedia",
        "loc",
        "nara",
        "nasa",
        "esa",
        "jaxa",
        "noaa",
        "openverse",
        "dareful",
        "mixkit",
        "pond5_pd",
        "pond5",
        "direct_clip_search",
        "corpus_builder",
    }
)

STOCK_CAPABILITIES: frozenset[str] = frozenset(
    {
        "stock_image",
        "stock_video",
        "search_image",
        "search_video",
        "clip_acquisition",
        "corpus_population",
    }
)

STOCK_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "pexels_image",
        "pexels_video",
        "pixabay_image",
        "pixabay_video",
        "coverr_video",
        "coverr_image",
        "direct_clip_search",
        "corpus_builder",
    }
)

_BEAT_LIST_FIELDS = ("must_show", "must_avoid", "script_line_ids", "query_variants")


class VisualBeatError(ValueError):
    """Некорректный visual_beat / query_variants."""


def _clean_str(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _as_str_list(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        raise VisualBeatError(f"visual_beat.{field} должен быть строкой или списком строк")
    out: list[str] = []
    for item in items:
        if not isinstance(item, str):
            raise VisualBeatError(f"visual_beat.{field} должен содержать только строки")
        text = item.strip()
        if text:
            out.append(text)
    return out


def normalize_visual_beat(beat: Any) -> dict[str, Any]:
    """Normalise a scene visual beat; returns ``{}`` when not provided.

    Accepted fields (all optional except that a provided beat should carry at
    least one of subject/action/setting/query_variants):
      subject, action, setting, must_show, must_avoid, query_variants,
      negative_query, locale, script_line_ids.
    """
    if beat is None:
        return {}
    if not isinstance(beat, dict):
        raise VisualBeatError("visual_beat должен быть JSON-объектом")
    out: dict[str, Any] = {}
    for key in ("subject", "action", "setting", "negative_query", "locale"):
        if key in beat:
            if not isinstance(beat[key], str):
                raise VisualBeatError(f"visual_beat.{key} должен быть строкой")
            out[key] = beat[key].strip()
    for key in _BEAT_LIST_FIELDS:
        if key in beat:
            out[key] = _as_str_list(beat[key], key)
    if not any(
        [
            out.get("subject"),
            out.get("action"),
            out.get("setting"),
            out.get("query_variants"),
        ]
    ):
        raise VisualBeatError(
            "visual_beat должен содержать subject/action/setting или query_variants"
        )
    return out


def _dedupe_queries(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        text = re.sub(r"\s+", " ", str(item or "")).strip()
        if not text:
            continue
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def build_query_variants(inputs: dict[str, Any] | None) -> list[str]:
    """Return ordered, de-duplicated search queries for a request.

    Order: explicit ``query_variants`` → ``visual_beat.query_variants`` →
    query composed from the beat → original ``query``/``prompt`` fallback.
    Existing callers that only pass a ``prompt`` keep exactly one query.
    """
    if not isinstance(inputs, dict):
        return []
    queries: list[str] = []
    raw_variants = inputs.get("query_variants")
    if raw_variants is not None:
        queries.extend(_as_str_list(raw_variants, "query_variants"))

    beat = normalize_visual_beat(inputs.get("visual_beat")) if inputs.get("visual_beat") is not None else {}
    if beat:
        queries.extend(beat.get("query_variants") or [])
        if not beat.get("query_variants"):
            composed = " ".join(
                part
                for part in (
                    beat.get("subject"),
                    beat.get("action"),
                    beat.get("setting"),
                )
                if part
            )
            if composed:
                queries.append(composed)
        if beat.get("must_show"):
            # A useful extra query when the beat has concrete visual evidence.
            concrete = " ".join(beat["must_show"])
            if concrete:
                queries.append(concrete)

    base = _clean_str(inputs.get("query")) or _clean_str(inputs.get("prompt"))
    if base:
        queries.append(base)
    return _dedupe_queries(queries)


def is_stock_provider(tool: Any) -> bool:
    """True when a provider tool returns existing stock/archive media."""
    name = str(getattr(tool, "name", "") or "").casefold()
    provider = str(getattr(tool, "provider", "") or "").casefold()
    capabilities = {
        str(c).casefold() for c in (getattr(tool, "capabilities", []) or [])
    }
    return bool(
        name in STOCK_TOOL_NAMES
        or provider in STOCK_PROVIDERS
        or capabilities & STOCK_CAPABILITIES
    )


def visual_beat_context(inputs: dict[str, Any] | None) -> dict[str, Any]:
    """Small JSON-safe subset persisted on selection results."""
    if not isinstance(inputs, dict):
        return {}
    beat = inputs.get("visual_beat")
    if beat is None:
        return {}
    try:
        return normalize_visual_beat(beat)
    except VisualBeatError:
        # The selector validates before provider execution; keep result metadata simple.
        return {"raw": beat} if isinstance(beat, dict) else {}


def must_avoid_matches(metadata: dict[str, Any] | None, inputs: dict[str, Any] | None) -> list[str]:
    """Return must_avoid terms found in provider metadata/tags/alt text."""
    if not isinstance(inputs, dict):
        return []
    beat_raw = inputs.get("visual_beat")
    avoid: list[str] = []
    if isinstance(beat_raw, dict):
        avoid.extend(_as_str_list(beat_raw.get("must_avoid"), "must_avoid"))
    if inputs.get("must_avoid") is not None:
        avoid.extend(_as_str_list(inputs.get("must_avoid"), "must_avoid"))
    avoid = [a for a in avoid if a]
    if not avoid or not isinstance(metadata, dict):
        return []
    text_parts: list[str] = []
    for key in (
        "query", "query_used", "alt", "tags", "source_tags", "title",
        "description", "name", "filename", "source_url", "page_url",
    ):
        val = metadata.get(key)
        if isinstance(val, str):
            text_parts.append(val)
        elif isinstance(val, (list, tuple)):
            text_parts.extend(str(x) for x in val if isinstance(x, str))
    haystack = " ".join(text_parts).casefold()
    return [term for term in avoid if term.casefold() in haystack]
