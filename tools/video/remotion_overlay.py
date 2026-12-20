"""Remotion 9:16 cooking overlay tool (vi / en / none) with Windows-safe staging."""

from __future__ import annotations

import json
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
    ToolStability,
    ToolTier,
    format_tool_error,
)

COMPOSITION_ID = "CookingShort916"
ALLOWED_OVERLAY_MODES = ("vi", "en", "none")


def build_overlay_props(
    video_file: str,
    scenes: list[dict[str, Any]],
    text_overlay_mode: str,
    fps: int = 30,
) -> dict[str, Any]:
    """Convert second-based scene overlays into frame-accurate CookingShort916 props."""
    if text_overlay_mode not in ALLOWED_OVERLAY_MODES:
        raise ValueError(
            f"text_overlay_mode must be one of {ALLOWED_OVERLAY_MODES}, got {text_overlay_mode!r}"
        )
    if int(fps) <= 0:
        raise ValueError(f"fps must be positive, got {fps}")

    resolved_fps = int(fps)
    built_scenes: list[dict[str, Any]] = []
    max_end_frame = 0

    for idx, scene in enumerate(scenes):
        start_sec = float(scene.get("start_sec", 0.0))
        duration_sec = float(scene.get("duration_sec", 0.0))
        if start_sec < 0.0:
            raise ValueError(f"scene[{idx}] start_sec must be >= 0, got {start_sec}")
        if duration_sec <= 0.0:
            raise ValueError(f"scene[{idx}] duration_sec must be > 0, got {duration_sec}")

        start_frame = round(start_sec * resolved_fps)
        duration_frames = max(1, round(duration_sec * resolved_fps))
        max_end_frame = max(max_end_frame, start_frame + duration_frames)

        raw_ingredients = scene.get("ingredients") or []
        ingredients = [
            str(item)
            for item in raw_ingredients
            if item is not None and str(item).strip()
        ]

        built_scenes.append(
            {
                "startFrame": start_frame,
                "durationInFrames": duration_frames,
                "stepLabel": str(scene.get("step_label") or ""),
                "ingredients": ingredients,
            }
        )

    total_frames = max_end_frame if built_scenes else resolved_fps * 5
    return {
        "videoFile": str(video_file).replace("\\", "/"),
        "scenes": built_scenes,
        "textOverlayMode": text_overlay_mode,
        "fps": resolved_fps,
        "durationInFrames": total_frames,
    }


def render_cooking_overlay(
    video_path: Path | str,
    scenes: list[dict[str, Any]],
    text_overlay_mode: str,
    output_path: Path | str,
    fps: int = 30,
    remotion_dir: Path | str | None = None,
) -> Path:
    """Render 9:16 cooking text overlays via Remotion or copy directly when mode is 'none'."""
    if text_overlay_mode not in ALLOWED_OVERLAY_MODES:
        raise ValueError(
            f"text_overlay_mode must be one of {ALLOWED_OVERLAY_MODES}, got {text_overlay_mode!r}"
        )

    src = Path(video_path)
    if not src.is_file():
        raise FileNotFoundError(f"Input video not found: {src}")

    dst = Path(output_path)
    dst.parent.mkdir(parents=True, exist_ok=True)

    if text_overlay_mode == "none":
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        return dst

    npx_path = shutil.which("npx")
    if not npx_path:
        raise RuntimeError(
            "npx executable not found on PATH; install Node.js and Remotion dependencies."
        )

    remotion_root = (
        Path(remotion_dir) if remotion_dir is not None else (REPO_ROOT / "remotion-composer")
    )
    staging_dir = remotion_root / "public" / "_staging"
    staging_dir.mkdir(parents=True, exist_ok=True)

    token = uuid.uuid4().hex
    suffix = src.suffix or ".mp4"
    staged_video = staging_dir / f"{token}{suffix}"
    props_path = staging_dir / f"{token}_props.json"
    video_file_rel = f"_staging/{staged_video.name}"

    try:
        shutil.copy2(src, staged_video)
        props = build_overlay_props(
            video_file=video_file_rel,
            scenes=scenes,
            text_overlay_mode=text_overlay_mode,
            fps=fps,
        )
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
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    finally:
        for temp_path in (staged_video, props_path):
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    return dst


class RemotionOverlay(BaseTool):
    """Render 9:16 cooking step and ingredient overlays with Remotion."""

    name = "remotion_overlay"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "video_post"
    provider = "remotion"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["cmd:npx"]
    install_instructions = (
        "Install Node.js (with npx on PATH) and run 'npm install' inside remotion-composer/."
    )
    agent_skills = ["remotion", "video-toolkit"]
    capabilities = [
        "vertical_text_overlay",
        "cooking_step_cards",
        "ingredient_list_overlay",
    ]

    input_schema = {
        "type": "object",
        "required": ["video_path", "scenes", "text_overlay_mode", "output_path"],
        "properties": {
            "video_path": {"type": "string"},
            "scenes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["start_sec", "duration_sec", "step_label"],
                    "properties": {
                        "start_sec": {"type": "number", "minimum": 0},
                        "duration_sec": {"type": "number", "exclusiveMinimum": 0},
                        "step_label": {"type": "string"},
                        "ingredients": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                    },
                },
            },
            "text_overlay_mode": {"type": "string", "enum": ["vi", "en", "none"]},
            "output_path": {"type": "string"},
            "fps": {"type": "integer", "default": 30, "minimum": 1},
            "remotion_dir": {"type": ["string", "null"]},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "output_path": {"type": "string"},
            "text_overlay_mode": {"type": "string"},
            "fps": {"type": "integer"},
            "scene_count": {"type": "integer"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=2048, vram_mb=0, disk_mb=1000, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0)
    resume_support = ResumeSupport.FROM_START
    idempotency_key_fields = ["video_path", "scenes", "text_overlay_mode", "fps"]
    side_effects = ["stages temporary video/props in remotion-composer/public/_staging and writes rendered MP4"]
    user_visible_verification = [
        "Verify output MP4 is 1080x1920 at 30fps with legible safe-area overlays",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        try:
            video_path = Path(inputs["video_path"])
            output_path = Path(inputs["output_path"])
            scenes = list(inputs.get("scenes") or [])
            mode = str(inputs.get("text_overlay_mode", "none"))
            fps = int(inputs.get("fps", 30))
            remotion_dir = (
                Path(inputs["remotion_dir"]) if inputs.get("remotion_dir") else None
            )

            rendered_path = render_cooking_overlay(
                video_path=video_path,
                scenes=scenes,
                text_overlay_mode=mode,
                output_path=output_path,
                fps=fps,
                remotion_dir=remotion_dir,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=format_tool_error("remotion_overlay", exc),
                duration_seconds=round(time.monotonic() - started, 2),
            )

        return ToolResult(
            success=True,
            data={
                "output_path": str(rendered_path),
                "output": str(rendered_path),
                "text_overlay_mode": mode,
                "fps": fps,
                "scene_count": len(scenes),
            },
            artifacts=[str(rendered_path)],
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 2),
        )
