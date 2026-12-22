"""Batch-cut approved short-form moments from a source video."""

from __future__ import annotations

import math
import re
import time
from pathlib import Path
from typing import Any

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

_CLIP_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class PonytailCut(BaseTool):
    name = "ponytail_cut"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "video_post"
    provider = "ffmpeg"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["cmd:ffmpeg"]
    install_instructions = "Install FFmpeg: https://ffmpeg.org/download.html"
    agent_skills = ["ffmpeg", "video-toolkit"]
    capabilities = [
        "batch_cut_approved_clips",
        "transcript_boundary_cuts",
        "short_form_clip_export",
    ]
    best_for = [
        "rendering approved transcript-timed clip candidates in one local batch",
        "low-cost Shorts, Reels, and TikTok source cuts",
    ]
    not_good_for = [
        "finding viral moments without candidate timestamps",
        "adding captions, reframing, or overlays",
        "editing DRM-protected content",
    ]
    input_schema = {
        "type": "object",
        "required": ["source_path", "output_dir", "clips"],
        "properties": {
            "source_path": {"type": "string"},
            "output_dir": {"type": "string"},
            "clips": {
                "type": "array",
                "minItems": 1,
                "maxItems": 100,
                "items": {
                    "type": "object",
                    "required": ["clip_id", "start_seconds", "end_seconds"],
                    "properties": {
                        "clip_id": {"type": "string"},
                        "start_seconds": {"type": "number", "minimum": 0},
                        "end_seconds": {"type": "number", "exclusiveMinimum": 0},
                        "hook": {"type": "string"},
                    },
                },
            },
            "codec": {
                "type": "string",
                "enum": ["libx264", "libx265"],
                "default": "libx264",
            },
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "clips": {"type": "array"},
            "completed": {"type": "integer"},
            "failed": {"type": "integer"},
        },
    }
    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=4000, network_required=False
    )
    idempotency_key_fields = ["source_path", "clips", "codec"]
    side_effects = ["writes one MP4 file per approved clip to output_dir"]
    fallback_tools = ["video_trimmer"]
    user_visible_verification = [
        "Play each output and verify the opening hook and cut boundaries",
        "Check that the selected timestamps do not clip words",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        source = Path(inputs["source_path"]).expanduser().resolve()
        if not source.is_file():
            return ToolResult(success=False, error=f"Source video not found: {source}")

        clips = inputs["clips"]
        if not isinstance(clips, list) or not clips or len(clips) > 100:
            return ToolResult(
                success=False,
                error="clips must contain between 1 and 100 approved clip definitions.",
            )
        codec = inputs.get("codec", "libx264")
        if codec not in {"libx264", "libx265"}:
            return ToolResult(
                success=False,
                error="codec must be either libx264 or libx265.",
            )

        output_dir = Path(inputs["output_dir"]).expanduser().resolve()
        validated = []
        seen_ids = set()
        for index, clip in enumerate(clips, start=1):
            if not isinstance(clip, dict):
                return ToolResult(
                    success=False, error=f"Clip {index} must be an object."
                )
            clip_id = str(clip.get("clip_id") or "")
            if not _CLIP_ID.fullmatch(clip_id):
                return ToolResult(
                    success=False,
                    error=(
                        f"Clip {index} has an unsafe clip_id; use letters, "
                        "numbers, '_' or '-'."
                    ),
                )
            if clip_id in seen_ids:
                return ToolResult(success=False, error=f"Duplicate clip_id: {clip_id}")
            seen_ids.add(clip_id)
            try:
                start_s = float(clip["start_seconds"])
                end_s = float(clip["end_seconds"])
            except (KeyError, TypeError, ValueError):
                return ToolResult(
                    success=False,
                    error=(
                        f"Clip {clip_id} requires numeric start_seconds and "
                        "end_seconds."
                    ),
                )
            if not math.isfinite(start_s) or not math.isfinite(end_s):
                return ToolResult(
                    success=False,
                    error=f"Clip {clip_id} timestamps must be finite numbers.",
                )
            if start_s < 0 or end_s <= start_s or end_s - start_s > 600:
                return ToolResult(
                    success=False,
                    error=(
                        f"Clip {clip_id} must have 0 <= start < end and be no "
                        "longer than 600 seconds."
                    ),
                )
            validated.append(
                {
                    "clip_id": clip_id,
                    "start_seconds": start_s,
                    "end_seconds": end_s,
                    "hook": clip.get("hook"),
                }
            )

        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return ToolResult(
                success=False, error=f"Could not create output directory: {exc}"
            )

        from tools.video.video_trimmer import VideoTrimmer

        trimmer = VideoTrimmer()
        completed = []
        failed = []
        for clip in validated:
            output_path = output_dir / f"{clip['clip_id']}.mp4"
            if output_path.resolve() == source:
                failed.append(
                    {
                        "clip_id": clip["clip_id"],
                        "error": "Output would overwrite source.",
                    }
                )
                continue
            result = trimmer.execute(
                {
                    "operation": "cut",
                    "input_path": str(source),
                    "output_path": str(output_path),
                    "start_seconds": clip["start_seconds"],
                    "end_seconds": clip["end_seconds"],
                    "codec": codec,
                }
            )
            if result.success:
                completed.append(
                    {
                        **clip,
                        "output_path": str(output_path),
                        "artifact": result.artifacts[0]
                        if result.artifacts
                        else str(output_path),
                    }
                )
            else:
                failed.append(
                    {"clip_id": clip["clip_id"], "error": result.error or "Cut failed."}
                )

        data = {
            "clips": completed,
            "completed": len(completed),
            "failed": len(failed),
            "failures": failed,
        }
        return ToolResult(
            success=not failed,
            data=data,
            artifacts=[item["artifact"] for item in completed],
            error=f"{len(failed)} clip cut(s) failed." if failed else None,
            duration_seconds=round(time.time() - started, 3),
        )
