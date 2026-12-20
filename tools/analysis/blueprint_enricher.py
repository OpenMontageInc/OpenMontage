"""Thin wrapper over VideoAnalyzer that caches reusable reference blueprints.

Runs VideoAnalyzer into ``blueprints/<slug>/``, computes speech ratio and
3-band pipeline routing, enriches ``brief["metadata"]`` for downstream
Vietnamese script generation, validates against ``video_analysis_brief`` schema,
and returns a structured 5-step blocker when a URL hits a login/download wall.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from lib.paths import REPO_ROOT
from schemas.artifacts import validate_artifact
from tools.analysis.video_analyzer import VideoAnalyzer
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

DEFAULT_BLUEPRINTS_ROOT = REPO_ROOT / "blueprints"


def classify_speech_ratio(speech_ratio: float) -> str:
    """Route a reference video into a Phase 2 pipeline based on speech ratio."""
    if speech_ratio < 0.10:
        return "cooking-asmr"
    if speech_ratio <= 0.35:
        return "ask_user"
    return "storytelling-shorts"


def _to_posix(path_str: str) -> str:
    return path_str.replace("\\", "/")


def _is_url(source: str) -> bool:
    return source.startswith(("http://", "https://", "www."))


def _slugify(source: str, explicit_slug: str | None) -> str:
    if explicit_slug and explicit_slug.strip():
        raw = explicit_slug.strip().lower()
    elif _is_url(source):
        parsed = urlparse(source if "://" in source else f"https://{source}")
        parts = [p for p in parsed.path.split("/") if p]
        host = parsed.netloc.replace("www.", "").split(".")[0]
        raw = f"{host}-{'-'.join(parts[-2:])}" if parts else host
    else:
        raw = Path(source).stem.lower()
    cleaned = re.sub(r"[^a-z0-9-]+", "-", raw).strip("-")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    return cleaned[:64] or "ref-video"


def _compute_speech_ratio(brief: dict[str, Any]) -> float:
    duration = float((brief.get("source") or {}).get("duration_seconds") or 0.0)
    if duration <= 0.0:
        return 0.0
    segments = (brief.get("narration_transcript") or {}).get("segments") or []
    speaking = sum(
        max(0.0, float(seg.get("end", 0.0)) - float(seg.get("start", 0.0)))
        for seg in segments
    )
    ratio = speaking / duration
    return round(max(0.0, min(1.0, ratio)), 4)


def _extract_audio_energy_peaks(brief: dict[str, Any]) -> list[float]:
    energy = (brief.get("style_profile") or {}).get("audio_energy_profile") or {}
    peaks = energy.get("peaks")
    if isinstance(peaks, list):
        return [round(float(p), 3) for p in peaks]
    offset = energy.get("recommended_offset")
    if offset is not None:
        return [round(float(offset), 3)]
    return []


def _blocked_url_message(source: str, detail: str) -> str:
    return (
        f"Blocked: Could not download reference video from URL: {source}\n"
        f"Reason: {detail}\n\n"
        "5-step escalation to unblock:\n"
        "1. Open the URL in your own browser while logged in (Facebook/TikTok/Instagram).\n"
        "2. Download the video locally as an .mp4 file (or use your own screen recording).\n"
        "3. Save the file inside this workspace (e.g. projects/refs/ref.mp4).\n"
        "4. Re-run blueprint_enricher with the local .mp4 path as `source`.\n"
        "5. If you cannot obtain the .mp4, describe the pacing and hook verbally to proceed without a cached video."
    )


class BlueprintEnricher(BaseTool):
    """Thin wrapper over VideoAnalyzer that enriches and caches blueprints."""

    name = "blueprint_enricher"
    version = "0.1.0"
    tier = ToolTier.ANALYZE
    capability = "analysis"
    provider = "local"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["cmd:ffmpeg"]
    install_instructions = (
        "Uses local VideoAnalyzer (FFmpeg + optional yt-dlp / faster-whisper / scenedetect)."
    )
    agent_skills = ["video-understand", "ffmpeg"]

    capabilities = [
        "analyze_reference_video",
        "cache_blueprint",
        "classify_speech_ratio",
    ]
    best_for = [
        "extracting reusable reference blueprints under blueprints/<slug>/",
        "routing reference videos between cooking-asmr and storytelling-shorts",
    ]
    not_good_for = [
        "editing source footage directly",
        "generating final video",
    ]

    input_schema = {
        "type": "object",
        "required": ["source"],
        "properties": {
            "source": {
                "type": "string",
                "description": "Reference video URL or local .mp4 file path",
            },
            "slug": {
                "type": "string",
                "description": "Optional blueprint slug under blueprints/<slug>/",
            },
            "analysis_depth": {
                "type": "string",
                "enum": ["transcript_only", "standard", "deep"],
                "default": "standard",
                "description": "Analysis depth passed through to VideoAnalyzer",
            },
            "max_keyframes": {
                "type": "integer",
                "default": 20,
                "minimum": 1,
                "maximum": 50,
                "description": "Maximum keyframes to extract",
            },
            "blueprints_root": {
                "type": "string",
                "description": "Override root directory for cached blueprints (default: blueprints/)",
            },
        },
    }

    output_schema = {
        "type": "object",
        "description": "Enriched VideoAnalysisBrief cached at blueprints/<slug>/video_analysis_brief.json",
    }

    resource_profile = ResourceProfile(
        cpu_cores=2,
        ram_mb=2048,
        vram_mb=0,
        disk_mb=3000,
        network_required=False,
    )
    idempotency_key_fields = ["source", "slug", "analysis_depth"]
    side_effects = [
        "writes blueprints/<slug>/video_analysis_brief.json",
        "writes keyframe images to blueprints/<slug>/keyframes/",
    ]
    fallback_tools = ["video_analyzer"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        source = inputs["source"]
        slug = _slugify(source, inputs.get("slug"))
        root = Path(inputs["blueprints_root"]) if inputs.get("blueprints_root") else DEFAULT_BLUEPRINTS_ROOT
        output_dir = root / slug
        output_dir.mkdir(parents=True, exist_ok=True)

        analyzer_inputs: dict[str, Any] = {
            "source": source,
            "analysis_depth": inputs.get("analysis_depth", "standard"),
            "max_keyframes": inputs.get("max_keyframes", 20),
            "output_dir": str(output_dir),
        }

        va_result = VideoAnalyzer().execute(analyzer_inputs)
        if not va_result.success:
            err = va_result.error or "VideoAnalyzer failed"
            if _is_url(source):
                return ToolResult(success=False, error=_blocked_url_message(source, err))
            return ToolResult(success=False, error=err)

        brief: dict[str, Any] = dict(va_result.data or {})
        meta_info = brief.get("_analysis_meta") or {}
        steps_failed = meta_info.get("steps_failed") or []
        download_errs = [s for s in steps_failed if str(s).startswith("download:")]
        scenes = (brief.get("structure_analysis") or {}).get("scenes") or []
        duration = float((brief.get("source") or {}).get("duration_seconds") or 0.0)
        if _is_url(source) and download_errs and duration <= 0.0 and not scenes:
            return ToolResult(
                success=False,
                error=_blocked_url_message(source, "; ".join(download_errs)),
            )

        speech_ratio = _compute_speech_ratio(brief)
        routing_decision = classify_speech_ratio(speech_ratio)
        cut_timestamps = [round(float(s.get("start_time", 0.0)), 3) for s in scenes]
        scene_durations = [
            round(max(0.0, float(s.get("end_time", 0.0)) - float(s.get("start_time", 0.0))), 3)
            for s in scenes
        ]
        audio_energy_peaks = _extract_audio_energy_peaks(brief)

        if "local_path" in (brief.get("source") or {}):
            brief["source"]["local_path"] = _to_posix(str(brief["source"]["local_path"]))
        for kf in brief.get("keyframes") or []:
            if "path" in kf and kf["path"]:
                kf["path"] = _to_posix(str(kf["path"]))

        ideas_path = _to_posix(str(output_dir / "ideas.json"))
        existing_meta = dict(brief.get("metadata") or {})
        existing_meta.update(
            {
                "blueprint_slug": slug,
                "cut_timestamps": cut_timestamps,
                "scene_durations": scene_durations,
                "audio_energy_peaks": audio_energy_peaks,
                "speech_ratio": speech_ratio,
                "routing_decision": routing_decision,
                "hook_pattern": existing_meta.get("hook_pattern", ""),
                "text_timing": existing_meta.get(
                    "text_timing",
                    {
                        "has_on_screen_text": None,
                        "text_style_notes": "",
                        "suggested_overlay_mode": (
                            "asmr_minimal" if routing_decision == "cooking-asmr" else "kinetic_captions"
                        ),
                    },
                ),
                "ideas_backlog_path": ideas_path,
            }
        )
        brief["metadata"] = existing_meta

        validate_artifact("video_analysis_brief", brief)

        brief_path = output_dir / "video_analysis_brief.json"
        brief_path.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")

        artifacts = [_to_posix(str(brief_path))]
        kf_dir = output_dir / "keyframes"
        if kf_dir.exists():
            artifacts.append(_to_posix(str(kf_dir)))

        return ToolResult(
            success=True,
            data=brief,
            artifacts=artifacts,
            duration_seconds=round(time.time() - start, 2),
        )
