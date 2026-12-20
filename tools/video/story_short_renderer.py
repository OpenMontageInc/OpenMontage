"""Remotion 9:16 hybrid-2d storytelling renderer with Windows-safe staging."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from lib.paths import REPO_ROOT
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ResumeSupport,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
    format_tool_error,
)

COMPOSITION_ID = "StoryShort916"
ALLOWED_SCENE_KINDS = ("image", "video")


def _to_posix(value: str | Path) -> str:
    return str(value).replace("\\", "/")


def _convert_word_caption(item: dict[str, Any]) -> dict[str, Any]:
    word = str(item.get("word") or "")
    if "start_sec" in item:
        start_ms = round(float(item["start_sec"]) * 1000.0)
    else:
        start_ms = round(float(item.get("startMs", 0)))

    if "end_sec" in item:
        end_ms = round(float(item["end_sec"]) * 1000.0)
    else:
        end_ms = round(float(item.get("endMs", start_ms)))

    converted: dict[str, Any] = {
        "word": word,
        "startMs": max(0, int(start_ms)),
        "endMs": max(int(start_ms), int(end_ms)),
    }
    if item.get("page_break_after") or item.get("pageBreakAfter"):
        converted["pageBreakAfter"] = True
    return converted


def build_story_short_props(
    scenes: list[dict[str, Any]],
    words: list[dict[str, Any]] | None = None,
    audio_file: str | None = None,
    captions_enabled: bool = True,
    fps: int = 30,
) -> dict[str, Any]:
    """Convert second-based mixed image/video scenes and word timestamps into StoryShort916 props."""
    if int(fps) <= 0:
        raise ValueError(f"fps must be positive, got {fps}")

    resolved_fps = int(fps)
    built_scenes: list[dict[str, Any]] = []
    max_end_frame = 0

    for idx, scene in enumerate(scenes):
        kind = str(scene.get("kind") or "")
        if kind not in ALLOWED_SCENE_KINDS:
            raise ValueError(
                f"scene[{idx}] kind must be one of {ALLOWED_SCENE_KINDS}, got {kind!r}"
            )
        file_ref = str(scene.get("file") or "").strip()
        if not file_ref:
            raise ValueError(f"scene[{idx}] file must be non-empty")

        start_sec = float(scene.get("start_sec", 0.0))
        duration_sec = float(scene.get("duration_sec", 0.0))
        if start_sec < 0.0:
            raise ValueError(f"scene[{idx}] start_sec must be >= 0, got {start_sec}")
        if duration_sec <= 0.0:
            raise ValueError(f"scene[{idx}] duration_sec must be > 0, got {duration_sec}")

        start_frame = round(start_sec * resolved_fps)
        duration_frames = max(1, round(duration_sec * resolved_fps))
        max_end_frame = max(max_end_frame, start_frame + duration_frames)

        scene_prop: dict[str, Any] = {
            "kind": kind,
            "file": _to_posix(file_ref),
            "startFrame": start_frame,
            "durationInFrames": duration_frames,
        }
        if scene.get("zoom") is not None:
            scene_prop["zoom"] = float(scene["zoom"])
        built_scenes.append(scene_prop)

    built_words = [_convert_word_caption(w) for w in (words or []) if isinstance(w, dict)]
    total_frames = max_end_frame if built_scenes else resolved_fps * 5

    props: dict[str, Any] = {
        "scenes": built_scenes,
        "words": built_words,
        "captionsEnabled": bool(captions_enabled),
        "fps": resolved_fps,
        "durationInFrames": total_frames,
    }
    if audio_file:
        props["audioFile"] = _to_posix(audio_file)
    return props


def render_story_short(
    scenes: list[dict[str, Any]],
    output_path: Path | str,
    words: list[dict[str, Any]] | None = None,
    audio_path: Path | str | None = None,
    captions_enabled: bool = True,
    fps: int = 30,
    work_dir: Path | str | None = None,
    remotion_dir: Path | str | None = None,
) -> Path:
    """Render a 9:16 hybrid-2d storytelling video via Remotion with Windows-safe staging."""
    if not scenes:
        raise ValueError("scenes must be a non-empty list")

    npx_path = shutil.which("npx")
    if not npx_path:
        raise RuntimeError(
            "npx executable not found on PATH; install Node.js and Remotion dependencies."
        )

    validated_sources: list[tuple[int, Path, dict[str, Any]]] = []
    for idx, scene in enumerate(scenes):
        raw_path = scene.get("file") or scene.get("path") or ""
        src_path = Path(str(raw_path))
        if not src_path.is_file():
            raise FileNotFoundError(f"scene[{idx}] media file not found: {src_path}")
        validated_sources.append((idx, src_path, scene))

    audio_src: Path | None = None
    if audio_path is not None and str(audio_path).strip():
        audio_src = Path(audio_path)
        if not audio_src.is_file():
            raise FileNotFoundError(f"Input audio not found: {audio_src}")

    dst = Path(output_path)
    dst.parent.mkdir(parents=True, exist_ok=True)

    remotion_root = (
        Path(remotion_dir) if remotion_dir is not None else (REPO_ROOT / "remotion-composer")
    )
    token = uuid.uuid4().hex
    staging_token_dir = remotion_root / "public" / "_staging" / token
    staging_token_dir.mkdir(parents=True, exist_ok=True)

    resolved_work_dir = Path(work_dir) if work_dir is not None else dst.resolve().parent
    remotion_tmp = resolved_work_dir / "_remotion_tmp"
    remotion_tmp.mkdir(parents=True, exist_ok=True)
    tmp_resolved = str(remotion_tmp.resolve())

    env = os.environ.copy()
    env["REMOTION_TMP"] = tmp_resolved
    env["TMP"] = tmp_resolved
    env["TEMP"] = tmp_resolved

    try:
        staged_scenes: list[dict[str, Any]] = []
        for idx, src_path, scene in validated_sources:
            suffix = src_path.suffix or (".mp4" if scene.get("kind") == "video" else ".png")
            staged_name = f"scene_{idx:03d}{suffix}"
            staged_file = staging_token_dir / staged_name
            shutil.copy2(src_path, staged_file)

            staged_scene = dict(scene)
            staged_scene["file"] = f"_staging/{token}/{staged_name}"
            staged_scenes.append(staged_scene)

        audio_rel: str | None = None
        if audio_src is not None:
            audio_suffix = audio_src.suffix or ".wav"
            audio_staged_name = f"audio{audio_suffix}"
            shutil.copy2(audio_src, staging_token_dir / audio_staged_name)
            audio_rel = f"_staging/{token}/{audio_staged_name}"

        props = build_story_short_props(
            scenes=staged_scenes,
            words=words,
            audio_file=audio_rel,
            captions_enabled=captions_enabled,
            fps=fps,
        )
        props_path = staging_token_dir / "props.json"
        with open(props_path, "w", encoding="utf-8") as handle:
            json.dump(props, handle, ensure_ascii=False, indent=2)

        cmd = [
            npx_path,
            "remotion",
            "render",
            COMPOSITION_ID,
            str(dst.resolve()),
            f"--props={props_path.resolve()}",
            "--codec=h264",
            "--audio-codec=aac",
        ]
        subprocess.run(
            cmd,
            cwd=remotion_root,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    finally:
        shutil.rmtree(staging_token_dir, ignore_errors=True)
        shutil.rmtree(remotion_tmp, ignore_errors=True)

    return dst


class StoryShortRenderer(BaseTool):
    """Render 9:16 hybrid-2d storytelling shorts with Remotion."""

    name = "story_short_renderer"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "video_post"
    provider = "remotion"
    runtime = ToolRuntime.LOCAL
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["cmd:npx"]
    install_instructions = (
        "Install Node.js (with npx on PATH) and run 'npm install' inside remotion-composer/."
    )
    agent_skills = ["remotion", "video-toolkit"]
    capabilities = [
        "hybrid_2d_story_render",
        "vertical_9_16_composition",
        "word_level_captions",
    ]

    input_schema = {
        "type": "object",
        "required": ["scenes", "output_path"],
        "properties": {
            "scenes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["kind", "file", "start_sec", "duration_sec"],
                    "properties": {
                        "kind": {"type": "string", "enum": ["image", "video"]},
                        "file": {"type": "string"},
                        "start_sec": {"type": "number", "minimum": 0},
                        "duration_sec": {"type": "number", "exclusiveMinimum": 0},
                        "zoom": {"type": "number"},
                    },
                },
            },
            "words": {
                "type": "array",
                "items": {"type": "object"},
            },
            "audio_path": {"type": ["string", "null"]},
            "captions_enabled": {"type": "boolean", "default": True},
            "output_path": {"type": "string"},
            "fps": {"type": "integer", "default": 30, "minimum": 1},
            "work_dir": {"type": ["string", "null"]},
            "remotion_dir": {"type": ["string", "null"]},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "output_path": {"type": "string"},
            "fps": {"type": "integer"},
            "scene_count": {"type": "integer"},
            "captions_enabled": {"type": "boolean"},
            "compute_duration_sec": {"type": "number"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=2048, vram_mb=0, disk_mb=1000, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0)
    resume_support = ResumeSupport.FROM_START
    idempotency_key_fields = ["scenes", "words", "audio_path", "captions_enabled", "fps"]
    side_effects = [
        "stages temporary media/props in remotion-composer/public/_staging/<token> and _remotion_tmp in work_dir, cleans up in finally"
    ]
    user_visible_verification = [
        "Verify output MP4 is 1080x1920 at 30fps with synchronized captions and audio",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        try:
            scenes = list(inputs.get("scenes") or [])
            words = list(inputs.get("words") or [])
            audio_path = inputs.get("audio_path")
            captions_enabled = bool(inputs.get("captions_enabled", True))
            output_path = Path(inputs["output_path"])
            fps = int(inputs.get("fps", 30))
            work_dir = Path(inputs["work_dir"]) if inputs.get("work_dir") else None
            remotion_dir = (
                Path(inputs["remotion_dir"]) if inputs.get("remotion_dir") else None
            )

            rendered_path = render_story_short(
                scenes=scenes,
                output_path=output_path,
                words=words,
                audio_path=audio_path,
                captions_enabled=captions_enabled,
                fps=fps,
                work_dir=work_dir,
                remotion_dir=remotion_dir,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=format_tool_error("story_short_renderer", exc),
                duration_seconds=round(time.monotonic() - started, 2),
            )

        elapsed = round(time.monotonic() - started, 2)
        return ToolResult(
            success=True,
            data={
                "output_path": str(rendered_path),
                "output": str(rendered_path),
                "fps": fps,
                "scene_count": len(scenes),
                "captions_enabled": captions_enabled,
                "compute_duration_sec": elapsed,
            },
            artifacts=[str(rendered_path)],
            cost_usd=0.0,
            duration_seconds=elapsed,
        )
