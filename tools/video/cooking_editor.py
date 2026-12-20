"""Cooking timeline video normalizer and per-clip base audio builder."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ResumeSupport,
    ToolResult,
    ToolStability,
    ToolTier,
    format_tool_error,
)

TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920
MAX_CLIP_DURATION_SEC = 10.0


def _has_audio_stream(path: Path) -> bool:
    """Return True if the media file contains at least one audio stream."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(proc.stdout or "{}")
    return bool(data.get("streams"))


def _probe_video_duration(path: Path) -> float:
    """Return the video duration in seconds via ffprobe."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=duration:format=duration",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams") or []
    candidates = [
        streams[0].get("duration") if streams else None,
        (data.get("format") or {}).get("duration"),
    ]
    for raw in candidates:
        if raw is None:
            continue
        try:
            return float(raw)
        except (TypeError, ValueError):
            continue
    raise ValueError(f"Could not determine video duration for clip: {path}")


_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def _validate_clips(clips: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate clip entries and normalize their types."""
    if not clips:
        raise ValueError("clips must be a non-empty list")

    normalized: list[dict[str, Any]] = []
    for idx, clip in enumerate(clips):
        if "path" not in clip or "duration_sec" not in clip:
            raise ValueError(f"clip[{idx}] must include 'path' and 'duration_sec'")
        path = Path(clip["path"])
        if not path.is_file():
            raise FileNotFoundError(f"clip[{idx}] not found: {path}")
        duration_sec = float(clip["duration_sec"])
        if not (0.0 < duration_sec <= MAX_CLIP_DURATION_SEC):
            raise ValueError(
                f"clip[{idx}] duration_sec must be in (0, {MAX_CLIP_DURATION_SEC}], got {duration_sec}"
            )
        is_image = path.suffix.lower() in _IMAGE_EXTENSIONS
        if not is_image:
            actual_duration = _probe_video_duration(path)
            if actual_duration + 0.05 < duration_sec:
                raise ValueError(
                    f"clip[{idx}] ({path}) actual duration {actual_duration:.3f}s "
                    f"is shorter than requested duration_sec {duration_sec:.3f}s"
                )
        normalized.append(
            {
                "path": path,
                "duration_sec": duration_sec,
                "is_image": is_image,
                "keep_clip_audio": False if is_image else bool(clip.get("keep_clip_audio", False)),
            }
        )
    return normalized


def _build_video_timeline(
    clips: list[dict[str, Any]],
    output_video_path: Path,
    target_fps: int,
) -> None:
    """Normalize clips to 1080x1920 yuv420p at target_fps and concat without audio."""
    output_video_path.parent.mkdir(parents=True, exist_ok=True)
    cmd: list[str] = ["ffmpeg", "-y"]
    filter_parts: list[str] = []
    concat_inputs: list[str] = []

    for idx, clip in enumerate(clips):
        dur = f"{clip['duration_sec']:.6f}"
        if clip.get("is_image"):
            cmd.extend(["-loop", "1", "-t", dur, "-i", str(clip["path"])])
            frames = max(1, int(round(clip["duration_sec"] * target_fps)))
            filter_parts.append(
                f"[{idx}:v]scale={TARGET_WIDTH * 2}:{TARGET_HEIGHT * 2}:force_original_aspect_ratio=increase,"
                f"crop={TARGET_WIDTH * 2}:{TARGET_HEIGHT * 2},"
                f"zoompan=z='min(zoom+0.0012,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={TARGET_WIDTH}x{TARGET_HEIGHT}:fps={target_fps},"
                f"setsar=1,format=yuv420p[v{idx}]"
            )
        else:
            cmd.extend(["-i", str(clip["path"])])
            filter_parts.append(
                f"[{idx}:v]trim=0:{dur},setpts=PTS-STARTPTS,"
                f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=increase,"
                f"crop={TARGET_WIDTH}:{TARGET_HEIGHT},setsar=1,"
                f"framerate=fps={target_fps},format=yuv420p[v{idx}]"
            )
        concat_inputs.append(f"[v{idx}]")

    filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(clips)}:v=1:a=0[vout]")
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(target_fps),
            "-movflags",
            "+faststart",
            str(output_video_path),
        ]
    )
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def _build_base_audio_timeline(
    clips: list[dict[str, Any]],
    output_base_audio_path: Path,
) -> None:
    """Assemble 48kHz stereo WAV timeline matching per-clip keep_clip_audio flags."""
    output_base_audio_path.parent.mkdir(parents=True, exist_ok=True)
    cmd: list[str] = ["ffmpeg", "-y"]
    filter_parts: list[str] = []
    concat_inputs: list[str] = []

    for idx, clip in enumerate(clips):
        dur = f"{clip['duration_sec']:.6f}"
        use_clip_audio = clip["keep_clip_audio"] and _has_audio_stream(clip["path"])
        if use_clip_audio:
            cmd.extend(["-i", str(clip["path"])])
            filter_parts.append(
                f"[{idx}:a]atrim=0:{dur},asetpts=PTS-STARTPTS,"
                f"aresample=48000,aformat=channel_layouts=stereo,"
                f"apad=whole_dur={dur},atrim=0:{dur}[a{idx}]"
            )
        else:
            cmd.extend(
                [
                    "-f",
                    "lavfi",
                    "-t",
                    dur,
                    "-i",
                    "anullsrc=r=48000:cl=stereo",
                ]
            )
            filter_parts.append(
                f"[{idx}:a]atrim=0:{dur},asetpts=PTS-STARTPTS,"
                f"aresample=48000,aformat=channel_layouts=stereo[a{idx}]"
            )
        concat_inputs.append(f"[a{idx}]")

    filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(clips)}:v=0:a=1[aout]")
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[aout]",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(output_base_audio_path),
        ]
    )
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def prepare_cooking_timeline(
    clips: list[dict[str, Any]],
    output_video_path: Path | str,
    output_base_audio_path: Path | str | None = None,
    target_fps: int = 30,
) -> dict[str, Any]:
    """Normalize cooking clips to 1080x1920 and build optional per-clip base audio.

    Args:
        clips: Sequence of dicts with keys ``path``, ``duration_sec``, and ``keep_clip_audio``.
        output_video_path: Destination MP4 path for video-only normalized timeline.
        output_base_audio_path: Optional destination WAV path for 48kHz stereo base audio.
        target_fps: Output frame rate (default 30).

    Returns:
        Dict containing ``video_path``, ``base_audio_path``, ``total_duration``, and ``fps``.
    """
    if target_fps <= 0:
        raise ValueError(f"target_fps must be positive, got {target_fps}")

    normalized_clips = _validate_clips(clips)
    video_out = Path(output_video_path)
    _build_video_timeline(normalized_clips, video_out, target_fps)

    base_audio_out: Path | None = None
    if output_base_audio_path is not None and any(
        c["keep_clip_audio"] for c in normalized_clips
    ):
        base_audio_out = Path(output_base_audio_path)
        _build_base_audio_timeline(normalized_clips, base_audio_out)

    total_duration = round(sum(c["duration_sec"] for c in normalized_clips), 6)
    return {
        "video_path": video_out,
        "base_audio_path": base_audio_out,
        "total_duration": total_duration,
        "fps": int(target_fps),
    }


class CookingEditor(BaseTool):
    """Stage ``edit`` normalizer for 9:16 cooking ASMR clip timelines."""

    name = "cooking_editor"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "video_post"
    provider = "ffmpeg"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["cmd:ffmpeg", "cmd:ffprobe"]
    install_instructions = "Install FFmpeg and FFprobe and ensure both are on PATH."
    agent_skills = ["ffmpeg", "video-toolkit"]

    capabilities = ["normalize_vertical", "concat_clips", "extract_per_clip_audio"]

    input_schema = {
        "type": "object",
        "required": ["clips"],
        "properties": {
            "clips": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["path", "duration_sec"],
                    "properties": {
                        "path": {"type": "string"},
                        "duration_sec": {"type": "number", "exclusiveMinimum": 0, "maximum": 10.0},
                        "keep_clip_audio": {"type": "boolean", "default": False},
                    },
                },
            },
            "output_video_path": {"type": "string"},
            "output_path": {"type": "string"},
            "output_base_audio_path": {"type": ["string", "null"]},
            "target_fps": {"type": "integer", "default": 30, "minimum": 1},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "video_path": {"type": "string"},
            "base_audio_path": {"type": ["string", "null"]},
            "total_duration": {"type": "number"},
            "fps": {"type": "integer"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=1000, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0)
    resume_support = ResumeSupport.FROM_START
    idempotency_key_fields = ["clips", "target_fps", "output_base_audio_path"]
    side_effects = ["writes normalized video and optional base audio WAV"]
    user_visible_verification = [
        "Verify output video is 1080x1920 at target FPS with synced base audio",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        output_video = inputs.get("output_video_path") or inputs.get("output_path")
        if not output_video:
            return ToolResult(
                success=False,
                error="cooking_editor requires 'output_video_path' or 'output_path'",
            )
        try:
            res = prepare_cooking_timeline(
                clips=inputs["clips"],
                output_video_path=Path(output_video),
                output_base_audio_path=(
                    Path(inputs["output_base_audio_path"])
                    if inputs.get("output_base_audio_path")
                    else None
                ),
                target_fps=int(inputs.get("target_fps", 30)),
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=format_tool_error("cooking_editor", exc),
                duration_seconds=round(time.monotonic() - started, 2),
            )

        artifacts = [str(res["video_path"])]
        if res["base_audio_path"] is not None:
            artifacts.append(str(res["base_audio_path"]))

        return ToolResult(
            success=True,
            data={
                "video_path": str(res["video_path"]),
                "output_path": str(res["video_path"]),
                "base_audio_path": (
                    str(res["base_audio_path"]) if res["base_audio_path"] is not None else None
                ),
                "total_duration": res["total_duration"],
                "fps": res["fps"],
            },
            artifacts=artifacts,
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 2),
        )
