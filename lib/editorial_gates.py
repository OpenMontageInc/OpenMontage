"""Additive editorial gates: proposal hook/central question, scene policy,
and asset-manifest safety/duplication checks.

These functions do not modify existing schemas/manifests. New fields live in
the free-form ``metadata`` objects that already exist in proposal_packet,
scene_plan and asset_manifest schemas.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any

from lib.footage_dedup import (
    FootageDuplicateError,
    compute_footage_fingerprint,
    FootageDedupRegistry,
)
from lib.footage_safety import (
    REVIEW_FLAGS,
    evaluate_footage_safety,
    is_stock_or_archive,
)

VISUAL_MODES = (
    "real_stock",
    "real_archive",
    "generated_2d",
    "generated_ai",
    "text_card",
)
BROLL_MIN_HOLD_SECONDS = 2.5
BROLL_MAX_HOLD_SECONDS = 6.0
MIN_FLASH_SECONDS = 1.0
MAX_FOCUS_GAP_SECONDS = 6.0
MAX_LEGACY_SCENE_SECONDS = 8.0

BANNED_HOOK_PHRASES = (
    "в этом видео",
    "давайте разберёмся",
    "давайте разберемся",
    "здравствуйте",
    "привет, друзья",
    "in this video",
    "hey guys",
    "let me explain",
    "welcome back",
)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _is_placeholder(value: Any) -> bool:
    text = _text(value).casefold()
    if not text:
        return True
    markers = ("placeholder", "todo", "tbd", "fixme", "плейсхолдер", "заполнить позже", "lorem ipsum")
    if any(m in text for m in markers):
        return True
    if len(text) < 4 or text in {"...", "n/a", "none", "null", "-"}:
        return True
    if re.fullmatch(r"[\[\(<{].*[\]\)>}]", text):
        return True
    if len(set(re.findall(r"[a-zа-яё0-9]+", text))) <= 1:
        return True
    return False


def _find_hook_15s(packet: dict[str, Any]) -> tuple[Any, str]:
    meta = packet.get("metadata") if isinstance(packet.get("metadata"), dict) else {}
    if "hook_15s" in meta:
        return meta.get("hook_15s"), "metadata.hook_15s"
    selected = packet.get("selected_concept") if isinstance(packet.get("selected_concept"), dict) else {}
    selected_id = selected.get("concept_id")
    per_concept = meta.get("hook_15s_by_concept")
    if selected_id and isinstance(per_concept, dict) and selected_id in per_concept:
        return per_concept.get(selected_id), f"metadata.hook_15s_by_concept[{selected_id}]"
    if isinstance(selected.get("hook_15s"), dict):
        return selected.get("hook_15s"), "selected_concept.hook_15s"
    if isinstance(packet.get("hook_15s"), dict):
        return packet.get("hook_15s"), "hook_15s"
    options = packet.get("concept_options") if isinstance(packet.get("concept_options"), list) else []
    if selected_id:
        for option in options:
            if isinstance(option, dict) and option.get("id") == selected_id and isinstance(option.get("hook_15s"), dict):
                return option.get("hook_15s"), f"concept_options[{selected_id}].hook_15s"
    return None, "metadata.hook_15s"


def validate_proposal_packet(packet: dict[str, Any]) -> dict[str, Any]:
    """Require central_question + hook_15s (0-5s, 5-15s, source_claim_id)."""
    failures: list[str] = []
    warnings: list[str] = []
    if not isinstance(packet, dict):
        return {
            "passed": False,
            "failures": ["proposal_packet must be a JSON object"],
            "warnings": [],
            "error": "PROPOSAL_GATE_FAILED: proposal_packet must be a JSON object",
        }
    meta = packet.get("metadata") if isinstance(packet.get("metadata"), dict) else {}

    central_question = packet.get("central_question")
    if central_question is None:
        central_question = meta.get("central_question")
    if _is_placeholder(central_question):
        failures.append(
            "central_question is required, non-empty and not a placeholder "
            "(root proposal_packet.central_question or metadata.central_question)"
        )

    hook, hook_path = _find_hook_15s(packet)
    if not isinstance(hook, dict):
        failures.append(
            f"hook_15s is required at {hook_path}: object with beat_0_5, beat_5_15, source_claim_id"
        )
    else:
        for field in ("beat_0_5", "beat_5_15", "source_claim_id"):
            if field not in hook:
                failures.append(f"{hook_path}.{field} is required")
            elif _is_placeholder(hook.get(field)):
                failures.append(f"{hook_path}.{field} is empty/placeholder")
        if hook.get("beat_0_5") is not None and len(_text(hook.get("beat_0_5"))) > 0:
            pass
        for field in ("beat_0_5", "beat_5_15"):
            text = _text(hook.get(field))
            low = text.casefold()
            for phrase in BANNED_HOOK_PHRASES:
                if phrase in low:
                    failures.append(f"{hook_path}.{field} contains banned phrase {phrase!r}")
        if isinstance(hook.get("reveals_ending"), bool) and hook["reveals_ending"]:
            warnings.append("hook_15s.reveals_ending=true: hook may spoil the central question")
        if not hook.get("source_claim_id") or _is_placeholder(hook.get("source_claim_id")):
            pass  # already reported above
    report = {
        "passed": not failures,
        "failures": failures,
        "warnings": warnings,
        "hook_path": hook_path,
        "central_question_present": not _is_placeholder(central_question),
    }
    if failures:
        report["error"] = "PROPOSAL_GATE_FAILED: " + "; ".join(failures)
    return report


def _focus_gaps_ok(scene_id: str, duration: float, focus_changes: dict[str, Any], limit: float) -> list[str]:
    out: list[str] = []
    offsets = focus_changes.get(scene_id) if isinstance(focus_changes, dict) else None
    if not isinstance(offsets, list) or not offsets:
        if duration > limit + 1e-9:
            out.append(
                f"scene {scene_id}: {duration:.2f}s > {limit:.1f}s without focus change "
                f"(add metadata.focus_changes[{scene_id!r}])"
            )
        return out
    try:
        points = sorted(float(x) for x in offsets)
    except (TypeError, ValueError):
        return [f"scene {scene_id}: metadata.focus_changes must contain numbers"]
    gaps = [points[0]] + [b - a for a, b in zip(points, points[1:])] + [duration - points[-1]]
    bad = [g for g in gaps if g > limit + 1e-9]
    if bad:
        out.append(
            f"scene {scene_id}: max gap {max(bad):.2f}s > {limit:.1f}s between focus changes"
        )
    return out


def validate_scene_plan_policy(
    plan: dict[str, Any],
    *,
    strict_visual_modes: bool = True,
    strict_focus_gap: bool = True,
    min_broll_seconds: float = BROLL_MIN_HOLD_SECONDS,
    max_broll_seconds: float = BROLL_MAX_HOLD_SECONDS,
    min_flash_seconds: float = MIN_FLASH_SECONDS,
    max_focus_gap_seconds: float = MAX_FOCUS_GAP_SECONDS,
) -> dict[str, Any]:
    failures: list[str] = []
    warnings: list[str] = []
    if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list):
        return {
            "passed": False,
            "failures": ["scene_plan must contain a scenes array"],
            "warnings": [],
            "error": "SCENE_PLAN_GATE_FAILED: scene_plan must contain a scenes array",
        }
    meta = plan.get("metadata") if isinstance(plan.get("metadata"), dict) else {}
    visual_modes = meta.get("visual_modes") if isinstance(meta.get("visual_modes"), dict) else {}
    visual_types = meta.get("visual_types") if isinstance(meta.get("visual_types"), dict) else {}
    focus_changes = meta.get("focus_changes") if isinstance(meta.get("focus_changes"), dict) else {}
    dramatic_flashes = set(meta.get("dramatic_flashes") or [])
    ai_disclosure = meta.get("ai_disclosure")
    resolved_modes: dict[str, str] = {}

    for scene in plan.get("scenes", []):
        if not isinstance(scene, dict):
            failures.append("scene entry must be an object")
            continue
        sid = str(scene.get("id") or "")
        if not sid:
            failures.append("scene missing id")
            continue
        try:
            start = float(scene.get("start_seconds"))
            end = float(scene.get("end_seconds"))
        except (TypeError, ValueError):
            failures.append(f"scene {sid}: start_seconds/end_seconds must be numbers")
            continue
        duration = end - start
        if duration <= 0:
            failures.append(f"scene {sid}: duration must be > 0")
            continue
        scene_type = str(scene.get("type") or "")
        mode = visual_modes.get(sid) or scene.get("visual_mode")
        if not mode:
            if strict_visual_modes:
                failures.append(
                    f"scene {sid}: metadata.visual_modes[{sid!r}] is required "
                    f"(one of {', '.join(VISUAL_MODES)})"
                )
                mode = "unknown"
            else:
                # Legacy mapping only when explicitly non-strict.
                legacy_map = {
                    "broll": "real_archive",
                    "talking_head": "real_stock",
                    "diagram": "generated_2d",
                    "text_card": "text_card",
                    "animation": "generated_2d",
                    "character_scene": "generated_2d",
                    "generated": "generated_2d",
                    "screen_recording": "generated_2d",
                    "transition": "generated_2d",
                }
                mode = legacy_map.get(scene_type, "generated_2d")
                warnings.append(f"scene {sid}: visual_mode inferred as {mode} (legacy mode)")
        if mode not in VISUAL_MODES:
            if not (strict_visual_modes and mode == "unknown"):
                failures.append(
                    f"scene {sid}: unknown visual_mode {mode!r}; allowed: {', '.join(VISUAL_MODES)}"
                )
        resolved_modes[sid] = str(mode)

        if duration < min_flash_seconds and sid not in dramatic_flashes:
            failures.append(
                f"scene {sid}: {duration:.2f}s < {min_flash_seconds:.1f}s flash limit "
                f"(unless listed in metadata.dramatic_flashes)"
            )
        is_broll = (
            scene_type == "broll"
            or mode in {"real_stock", "real_archive"}
            or visual_types.get(sid) == "archival"
        )
        if is_broll and not (min_broll_seconds <= duration <= max_broll_seconds):
            failures.append(
                f"scene {sid}: b-roll/archive hold {duration:.2f}s outside "
                f"[{min_broll_seconds:.1f}, {max_broll_seconds:.1f}]s"
            )
        if strict_focus_gap or is_broll:
            failures.extend(
                _focus_gaps_ok(sid, duration, focus_changes, max_focus_gap_seconds)
            )
        elif duration > MAX_LEGACY_SCENE_SECONDS + 1e-9:
            warnings.append(
                f"scene {sid}: {duration:.2f}s > legacy visual gate limit {MAX_LEGACY_SCENE_SECONDS:.0f}s"
            )
        if mode == "generated_ai":
            disclosed = False
            if isinstance(ai_disclosure, bool):
                disclosed = ai_disclosure
            elif isinstance(ai_disclosure, dict):
                disclosed = bool(ai_disclosure.get(sid))
            elif isinstance(scene.get("ai_disclosure"), bool):
                disclosed = scene.get("ai_disclosure")
            if not disclosed:
                failures.append(
                    f"scene {sid}: visual_mode=generated_ai requires metadata.ai_disclosure=true "
                    f"(or metadata.ai_disclosure[{sid!r}]=true)"
                )
        if mode == "text_card" and scene_type not in {"text_card", "animation"}:
            warnings.append(
                f"scene {sid}: visual_mode=text_card but scene.type={scene_type!r}; "
                "prefer scene.type=text_card"
            )

    report = {
        "passed": not failures,
        "failures": failures,
        "warnings": warnings,
        "resolved_modes": resolved_modes,
    }
    if failures:
        report["error"] = "SCENE_PLAN_GATE_FAILED: " + "; ".join(failures)
    return report


def validate_asset_manifest_policy(
    manifest: dict[str, Any],
    *,
    project_dir: str | Path | None = None,
    safety_review_map: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate stock/archive safety reviews and duplicate footage in a manifest."""
    failures: list[str] = []
    warnings: list[str] = []
    checked: list[dict[str, Any]] = []
    if not isinstance(manifest, dict) or not isinstance(manifest.get("assets"), list):
        return {
            "passed": False,
            "failures": ["asset_manifest must contain an assets array"],
            "warnings": [],
            "error": "ASSET_MANIFEST_GATE_FAILED: asset_manifest must contain an assets array",
        }
    base = Path(project_dir) if project_dir else None
    safety_review_map = safety_review_map or {}
    fingerprints: list[tuple[str, dict[str, Any]]] = []
    tmp_ctx = tempfile.TemporaryDirectory(prefix="footage_manifest_gate_")
    registry_path = Path(tmp_ctx.name) / ".footage_dedup_registry.json"
    registry = FootageDedupRegistry(registry_path)
    try:
        for asset in manifest.get("assets", []):
            if not isinstance(asset, dict):
                failures.append("asset entry must be an object")
                continue
            aid = str(asset.get("id") or asset.get("path") or "<asset>")
            asset_type = str(asset.get("type") or asset.get("subtype") or "").casefold()
            path_raw = str(asset.get("path") or "")
            if asset_type not in {"image", "video", "footage", "broll", "archival"}:
                continue
            asset_path = Path(path_raw)
            if not asset_path.is_absolute() and base is not None:
                asset_path = base / asset_path
            stock = is_stock_or_archive(asset, asset_path)
            review = safety_review_map.get(aid) or asset.get("safety_review")
            if stock:
                report = evaluate_footage_safety(
                    asset_path=asset_path if asset_path.is_file() else None,
                    metadata=asset,
                    safety_review=review,
                )
                checked.append({"asset_id": aid, "stock": True, "safety": report})
                if not report["passed"]:
                    failures.append(
                        f"asset {aid}: {report.get('code')}: {report.get('error')}"
                    )
            else:
                checked.append({"asset_id": aid, "stock": False, "safety": "not_required"})
            if asset_path.is_file():
                try:
                    fp = compute_footage_fingerprint(asset_path)
                    match = registry.evaluate(fp)
                    if match is not None:
                        failures.append(
                            f"asset {aid}: duplicate of {match['duplicate_of']!r} "
                            f"({match['match_type']}, distance={match['distance']})"
                        )
                    else:
                        registry.register(fp, metadata={**asset, "asset_id": aid})
                    fingerprints.append((aid, fp))
                except FootageDuplicateError as exc:
                    failures.append(f"asset {aid}: {exc}")
                except Exception as exc:  # noqa: BLE001
                    warnings.append(f"asset {aid}: fingerprint skipped ({exc})")
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()
    report = {
        "passed": not failures,
        "failures": failures,
        "warnings": warnings,
        "checked": checked,
        "fingerprint_count": len(fingerprints),
    }
    if failures:
        report["error"] = "ASSET_MANIFEST_GATE_FAILED: " + "; ".join(failures)
    return report
