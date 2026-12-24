"""Execute a selected provider with footage-selection policy.

Used by ``image_selector`` and ``video_selector``. For stock/archive providers:
- try ``query_variants`` / ``visual_beat`` queries in order until a provider
  returns a result (no-result fallback is allowed);
- enforce ``must_avoid`` lexical guard;
- enforce the blocking safety gate (people / logos / watermarks / text);
- enforce hash-based duplicate blocking via the project dedup registry.

A safety or duplicate failure is returned immediately as ``success=False`` with
a clear error code; it never silently substitutes another clip.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lib.footage_dedup import (
    FootageDuplicateError,
    register_footage_asset,
    resolve_dedup_registry_path,
)
from lib.footage_safety import FootageSafetyError, assert_footage_safe
from lib.footage_selection import (
    VisualBeatError,
    build_query_variants,
    is_stock_provider,
    must_avoid_matches,
    visual_beat_context,
)

_SELECTOR_ONLY_KEYS = (
    "visual_beat",
    "query_variants",
    "must_avoid",
    "safety_review",
    "dedup_registry_path",
    "dedup_max_hamming",
    "project_dir",
)


def _extract_asset_path(result: Any) -> str | None:
    data = getattr(result, "data", None)
    if isinstance(data, dict):
        for key in (
            "output", "output_path", "file_path", "path", "video_path",
            "image_path", "local_path",
        ):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                return val
    artifacts = getattr(result, "artifacts", None)
    if isinstance(artifacts, (list, tuple)):
        for item in artifacts:
            if isinstance(item, str) and item.strip():
                return item
    return None


def _clean_adapted(adapted: dict[str, Any]) -> dict[str, Any]:
    out = dict(adapted)
    for key in _SELECTOR_ONLY_KEYS:
        out.pop(key, None)
    return out


def _remove_blocked_asset(asset_path: str | None) -> None:
    if not asset_path:
        return
    try:
        p = Path(asset_path)
        if p.is_file():
            p.unlink()
    except OSError:
        pass


def execute_provider_with_footage_policy(
    tool: Any,
    inputs: dict[str, Any],
    adapted: dict[str, Any],
):
    from tools.base_tool import ToolResult

    stock = is_stock_provider(tool)
    base_adapted = _clean_adapted(adapted)
    if not stock:
        return tool.execute(base_adapted)

    try:
        queries = build_query_variants(inputs)
    except VisualBeatError as exc:
        return ToolResult(
            success=False,
            error=f"VISUAL_BEAT_INVALID: {exc}",
            data={"code": "VISUAL_BEAT_INVALID"},
        )
    if not queries:
        return ToolResult(
            success=False,
            error="FOOTAGE_QUERY_MISSING: stock provider needs query/prompt or query_variants",
            data={"code": "FOOTAGE_QUERY_MISSING"},
        )

    props = {}
    if isinstance(getattr(tool, "input_schema", None), dict):
        props = tool.input_schema.get("properties", {}) or {}

    attempted: list[str] = []
    last_result = None
    for query in queries:
        attempt = dict(base_adapted)
        if "query" in props:
            attempt["query"] = query
        elif "prompt" in props:
            attempt["prompt"] = query
        else:
            attempt["query"] = query
        attempted.append(query)
        result = tool.execute(attempt)
        last_result = result

        if not result.success:
            # Empty provider result / transient provider failure: next query variant is allowed.
            continue

        data = dict(getattr(result, "data", None) or {})
        asset_path = _extract_asset_path(result)
        if not asset_path:
            return ToolResult(
                success=False,
                error=(
                    f"FOOTAGE_SAFETY_BLOCKED: stock provider {getattr(tool, 'name', '?')} "
                    "returned no output file path; refusing unverified footage"
                ),
                data={
                    **data,
                    "code": "FOOTAGE_SAFETY_BLOCKED",
                    "selected_tool": getattr(tool, "name", None),
                    "attempted_queries": attempted,
                    "query_used": query,
                },
            )

        metadata = dict(data)
        metadata["source_kind"] = "stock"
        metadata["query_used"] = query
        beat = inputs.get("visual_beat")
        if isinstance(beat, dict):
            for key in ("subject", "action", "setting"):
                val = beat.get(key)
                if isinstance(val, str) and val.strip():
                    metadata[f"beat_{key}"] = val.strip()

        avoid = must_avoid_matches(metadata, inputs)
        if avoid:
            return ToolResult(
                success=False,
                error=(
                    f"FOOTAGE_RELEVANCE_BLOCKED: metadata matches must_avoid terms "
                    f"{avoid!r} (asset={asset_path}, query={query!r})"
                ),
                data={
                    **data,
                    "code": "FOOTAGE_RELEVANCE_BLOCKED",
                    "reject_reason": "must_avoid",
                    "must_avoid_matches": avoid,
                    "selected_tool": getattr(tool, "name", None),
                    "attempted_queries": attempted,
                    "query_used": query,
                },
            )

        review = inputs.get("safety_review")
        if not isinstance(review, dict):
            review = data.get("safety_review") if isinstance(data.get("safety_review"), dict) else None
        try:
            safety_report = assert_footage_safe(
                asset_path=asset_path,
                metadata=metadata,
                inputs=inputs,
                safety_review=review,
                force=True,
            )
        except FootageSafetyError as exc:
            _remove_blocked_asset(asset_path)
            return ToolResult(
                success=False,
                error=f"{exc.code}: {exc.message}",
                data={
                    **data,
                    "code": exc.code,
                    "selected_tool": getattr(tool, "name", None),
                    "attempted_queries": attempted,
                    "query_used": query,
                    "safety_report": exc.report,
                    "blocked_asset_removed": True,
                },
            )

        try:
            registry_path = resolve_dedup_registry_path(inputs, asset_path)
            dedup_report = register_footage_asset(
                asset_path,
                registry_path,
                metadata={**metadata, "query_used": query},
                max_hamming=int(inputs.get("dedup_max_hamming", 6)),
            )
        except FootageDuplicateError as exc:
            _remove_blocked_asset(asset_path)
            return ToolResult(
                success=False,
                error=f"{exc.code}: {exc.message}",
                data={
                    **data,
                    "code": exc.code,
                    "selected_tool": getattr(tool, "name", None),
                    "attempted_queries": attempted,
                    "query_used": query,
                    "dedup_report": exc.report,
                    "blocked_asset_removed": True,
                },
            )
        except Exception as exc:  # noqa: BLE001
            return ToolResult(
                success=False,
                error=f"FOOTAGE_DEDUP_BLOCKED: cannot fingerprint {asset_path}: {exc}",
                data={
                    **data,
                    "code": "FOOTAGE_DEDUP_BLOCKED",
                    "selected_tool": getattr(tool, "name", None),
                    "attempted_queries": attempted,
                    "query_used": query,
                },
            )

        data["query_used"] = query
        data["attempted_queries"] = attempted
        data["visual_beat"] = visual_beat_context(inputs)
        data["safety_report"] = safety_report
        data["safety_gate_passed"] = True
        data["dedup"] = dedup_report
        data["dedup_fingerprint"] = dedup_report.get("sha256")
        result.data = data
        return result

    if last_result is not None:
        data = dict(getattr(last_result, "data", None) or {})
        data.setdefault("attempted_queries", attempted)
        last_result.data = data
        return last_result
    return ToolResult(
        success=False,
        error="FOOTAGE_NO_RESULT: no query variant returned a stock result",
        data={"attempted_queries": attempted},
    )
