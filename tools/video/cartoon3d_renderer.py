"""Cartoon 3D renderer tool (Remotion + Three.js) with 2-Tier QA, fallback, and safe concat."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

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

COMPOSER_DIR = REPO_ROOT / "cartoon3d-composer"
RENDER_SCRIPT = COMPOSER_DIR / "scripts" / "render.mjs"
REQUIRED_LAYERS = ("background", "midground", "foreground")
SAFE_ZONE_X = (0.04, 0.84)
SAFE_ZONE_Y = (0.08, 0.75)

MIN_MEAN_LUMA = 5.0
MIN_LUMA_CONTRAST = 20.0
MAX_FLAT_AREA_RATIO = 0.95

STREAM_PARITY_KEYS = ("codec_name", "pix_fmt", "width", "height", "r_frame_rate", "profile")
_EMPHASIS_PUNCTUATION = ("!", "?", ".", ",", ":", ";", "…")


def validate_scene_spec_static(spec: dict[str, Any]) -> list[str]:
    """Tier 1 static QA for C3DSceneSpec before launching headless Chromium."""
    issues: list[str] = []
    if not isinstance(spec, dict):
        return ["scene_spec must be a JSON object"]

    layers = spec.get("layers")
    if not isinstance(layers, dict):
        issues.append("Missing layers object (background, midground, foreground required)")
    else:
        for layer_name in REQUIRED_LAYERS:
            layer_val = layers.get(layer_name)
            if not isinstance(layer_val, dict) or not layer_val:
                issues.append(f"Missing or empty layer: {layer_name}")

    hero_prop = spec.get("hero_prop")
    if not isinstance(hero_prop, dict) or not hero_prop:
        issues.append("Missing or empty hero_prop")

    beats = spec.get("beats")
    if not isinstance(beats, list) or len(beats) == 0:
        issues.append("beats must be a non-empty list")

    camera = spec.get("camera")
    center = camera.get("center") if isinstance(camera, dict) else None
    if (
        not isinstance(center, (list, tuple))
        or len(center) != 2
        or not all(isinstance(v, (int, float)) for v in center)
    ):
        issues.append("camera.center must be a 2-element [x, y] coordinate")
    else:
        cx, cy = float(center[0]), float(center[1])
        if not (SAFE_ZONE_X[0] <= cx <= SAFE_ZONE_X[1] and SAFE_ZONE_Y[0] <= cy <= SAFE_ZONE_Y[1]):
            issues.append(
                f"camera.center [{cx:.3f}, {cy:.3f}] outside Shorts safe zone "
                f"x={SAFE_ZONE_X}, y={SAFE_ZONE_Y}"
            )

    return issues


def evaluate_still_image_qa(image_path: Path | str) -> dict[str, Any]:
    """Tier 2 pixel QA: check mean luma, contrast (stddev), and flat area ratio."""
    path = Path(image_path)
    if not path.is_file():
        raise FileNotFoundError(f"Still image not found: {path}")

    with Image.open(path) as img:
        gray = img.convert("L")
        stat = ImageStat.Stat(gray)
        mean_luma = float(stat.mean[0])
        luma_contrast = float(stat.stddev[0])

        dx = ImageChops.difference(gray, ImageChops.offset(gray, 1, 0))
        dy = ImageChops.difference(gray, ImageChops.offset(gray, 0, 1))
        grad = ImageChops.lighter(dx, dy)
        hist = grad.histogram()
        total_pixels = max(1, gray.width * gray.height)
        flat_pixels = sum(hist[:2])  # local gradient <= 1
        flat_area_ratio = float(flat_pixels / total_pixels)

    issues: list[str] = []
    needs_swangle_fallback = mean_luma < MIN_MEAN_LUMA
    if needs_swangle_fallback:
        issues.append(f"mean_luma {mean_luma:.2f} < {MIN_MEAN_LUMA} (black/blank frame)")
    if luma_contrast < MIN_LUMA_CONTRAST:
        issues.append(f"luma_contrast {luma_contrast:.2f} < {MIN_LUMA_CONTRAST}")
    if flat_area_ratio > MAX_FLAT_AREA_RATIO:
        issues.append(f"flat_area_ratio {flat_area_ratio:.3f} > {MAX_FLAT_AREA_RATIO}")

    return {
        "mean_luma": round(mean_luma, 3),
        "luma_contrast": round(luma_contrast, 3),
        "flat_area_ratio": round(flat_area_ratio, 4),
        "needs_swangle_fallback": needs_swangle_fallback,
        "passed": len(issues) == 0,
        "issues": issues,
    }


def words_to_rig_tuples(
    words: list[dict[str, Any]],
    fps: int = 30,
    scene_start_sec: float = 0.0,
) -> list[list[float]]:
    """Convert word timestamps [{word, start_sec, end_sec}] to [frame, len, stress] tuples."""
    resolved_fps = max(1, int(fps))
    tuples: list[list[float]] = []

    for item in words:
        if not isinstance(item, dict):
            continue
        start_sec = float(item.get("start_sec", 0.0))
        end_sec = float(item.get("end_sec", start_sec))
        if end_sec <= scene_start_sec:
            continue

        rel_start = max(0.0, start_sec - scene_start_sec)
        rel_end = max(rel_start, end_sec - scene_start_sec)
        start_frame = int(round(rel_start * resolved_fps))
        len_frames = max(1, int(round((rel_end - rel_start) * resolved_fps)))

        word_text = str(item.get("word") or "").strip()
        if "stress" in item and isinstance(item["stress"], (int, float)):
            stress = float(item["stress"])
        else:
            stress = 0.9
            if word_text.endswith(_EMPHASIS_PUNCTUATION):
                stress += 0.55
            if len(word_text) >= 2 and word_text.isupper():
                stress += 0.35
            if item.get("emphasis"):
                stress += 0.4
        stress = round(max(0.0, min(2.0, stress)), 3)

        tuples.append([start_frame, len_frames, stress])

    return tuples


def _probe_video_stream(clip_path: Path) -> dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        f"stream={','.join(STREAM_PARITY_KEYS)}",
        "-of",
        "json",
        clip_path.as_posix(),
    ]
    proc = subprocess.run(
        cmd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    payload = json.loads(proc.stdout or "{}")
    streams = payload.get("streams") or []
    if not streams:
        raise RuntimeError(f"ffprobe returned no video stream for {clip_path}")
    stream = streams[0]
    return {key: stream.get(key) for key in STREAM_PARITY_KEYS}


def concat_scenes_safe(
    scene_paths: list[Path | str],
    output_path: Path | str,
) -> dict[str, Any]:
    """Concatenate scene MP4s via -c:v copy if ffprobe parity holds, else x264 yuv420p."""
    if not scene_paths:
        raise ValueError("scene_paths must be non-empty")

    resolved_clips = [Path(p) for p in scene_paths]
    for clip in resolved_clips:
        if not clip.is_file():
            raise FileNotFoundError(f"Scene clip not found: {clip}")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    stream_specs = [_probe_video_stream(clip) for clip in resolved_clips]
    first_spec = stream_specs[0]
    stream_parity = all(spec == first_spec for spec in stream_specs[1:])

    list_file = out.parent / f".concat_{uuid.uuid4().hex}.txt"
    try:
        lines = []
        for clip in resolved_clips:
            escaped = clip.resolve().as_posix().replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
        list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        if stream_parity:
            method = "copy"
            cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                list_file.resolve().as_posix(),
                "-c:v",
                "copy",
                "-c:a",
                "copy",
                out.resolve().as_posix(),
            ]
        else:
            method = "reencode_x264"
            cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                list_file.resolve().as_posix(),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-profile:v",
                "high",
                "-level:v",
                "4.1",
                "-crf",
                "18",
                "-preset",
                "medium",
                "-c:a",
                "aac",
                out.resolve().as_posix(),
            ]

        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    finally:
        try:
            list_file.unlink(missing_ok=True)
        except OSError:
            pass

    return {
        "output_path": out.resolve().as_posix(),
        "method": method,
        "stream_parity": stream_parity,
        "streams": stream_specs,
    }


def _prepare_props(
    scene_spec: dict[str, Any],
    words: list[dict[str, Any]] | None,
    scene_start_sec: float,
) -> dict[str, Any]:
    props = dict(scene_spec)
    if words and not props.get("rigTuples"):
        fps = int(props.get("fps", 30))
        props["rigTuples"] = words_to_rig_tuples(
            words, fps=fps, scene_start_sec=scene_start_sec
        )
    return props


def _run_render_mjs(
    comp: str,
    props_path: Path,
    output_path: Path,
    gl: str,
    scale: float,
    remotion_tmp: Path,
    still_frame: int | None = None,
    composer_dir: Path | None = None,
) -> None:
    root = composer_dir or COMPOSER_DIR
    script = root / "scripts" / "render.mjs"
    tmp_resolved = str(remotion_tmp.resolve())
    env = os.environ.copy()
    env["REMOTION_TMP"] = tmp_resolved
    env["TMP"] = tmp_resolved
    env["TEMP"] = tmp_resolved

    cmd = [
        "node",
        script.resolve().as_posix(),
        "--comp",
        comp,
        "--props",
        props_path.resolve().as_posix(),
        "--out",
        output_path.resolve().as_posix(),
        "--gl",
        gl,
        "--scale",
        str(scale),
    ]
    if still_frame is not None:
        cmd.extend(["--still-frame", str(still_frame)])

    subprocess.run(
        cmd,
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _extract_mid_frame(video_path: Path, frame_png: Path, duration_sec: float) -> None:
    mid_sec = max(0.0, duration_sec / 2.0)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{mid_sec:.3f}",
        "-i",
        video_path.resolve().as_posix(),
        "-frames:v",
        "1",
        frame_png.resolve().as_posix(),
    ]
    subprocess.run(
        cmd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


class Cartoon3DRenderer(BaseTool):
    """Render 9:16 3D Cartoon scenes with 2-Tier QA, angle->swangle fallback, and safe concat."""

    name = "cartoon3d_renderer"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "video_post"
    provider = "remotion_threejs"
    runtime = ToolRuntime.LOCAL
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["cmd:node", "cmd:ffmpeg", "cmd:ffprobe"]
    install_instructions = (
        "Install Node.js, FFmpeg/ffprobe on PATH, and run 'npm install' inside cartoon3d-composer/."
    )
    agent_skills = [
        "remotion",
        "threejs-fundamentals",
        "threejs-lighting",
        "threejs-postprocessing",
    ]
    capabilities = [
        "cartoon3d_still_preview",
        "cartoon3d_scene_render",
        "cartoon3d_safe_concat",
    ]

    input_schema = {
        "type": "object",
        "required": ["mode", "output_path"],
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["still_preview", "render_scene", "concat_scenes"],
            },
            "scene_spec": {"type": "object"},
            "scene_paths": {"type": "array", "items": {"type": "string"}},
            "output_path": {"type": "string"},
            "work_dir": {"type": "string"},
            "gl": {"type": "string", "enum": ["angle", "swangle"], "default": "angle"},
            "scale": {"type": "number", "default": 1.0},
            "still_frame": {"type": "integer", "default": 0, "minimum": 0},
            "words": {"type": "array", "items": {"type": "object"}},
            "scene_start_sec": {"type": "number", "default": 0.0},
            "composer_dir": {"type": ["string", "null"]},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "output_path": {"type": "string"},
            "mode": {"type": "string"},
            "qa": {"type": "object"},
            "gl_backend_used": {"type": "string"},
            "gl_fallback_used": {"type": "boolean"},
            "compute_duration_sec": {"type": "number"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=2048, vram_mb=512, disk_mb=1000, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0)
    resume_support = ResumeSupport.FROM_START
    idempotency_key_fields = ["mode", "scene_spec", "scene_paths", "gl", "scale", "still_frame"]
    side_effects = [
        "writes temporary props and _remotion_tmp inside work_dir, cleans up in finally"
    ]
    user_visible_verification = [
        "Verify rendered MP4/PNG passes Tier 1 static QA and Tier 2 pixel QA",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        mode = str(inputs.get("mode", ""))
        output_path = Path(inputs["output_path"])

        if mode == "concat_scenes":
            try:
                scene_paths = list(inputs.get("scene_paths") or [])
                concat_res = concat_scenes_safe(scene_paths, output_path)
                elapsed = round(time.monotonic() - started, 3)
                return ToolResult(
                    success=True,
                    data={
                        **concat_res,
                        "mode": mode,
                        "compute_duration_sec": elapsed,
                    },
                    artifacts=[concat_res["output_path"]],
                    cost_usd=0.0,
                    duration_seconds=elapsed,
                )
            except Exception as exc:
                elapsed = round(time.monotonic() - started, 3)
                return ToolResult(
                    success=False,
                    error=format_tool_error("cartoon3d_renderer", exc),
                    data={"mode": mode, "compute_duration_sec": elapsed},
                    cost_usd=0.0,
                    duration_seconds=elapsed,
                )

        if mode not in ("still_preview", "render_scene"):
            elapsed = round(time.monotonic() - started, 3)
            return ToolResult(
                success=False,
                error=f"Unsupported mode {mode!r}; expected still_preview, render_scene, or concat_scenes",
                data={"mode": mode, "compute_duration_sec": elapsed},
                cost_usd=0.0,
                duration_seconds=elapsed,
            )

        scene_spec = inputs.get("scene_spec") or {}
        tier1_issues = validate_scene_spec_static(scene_spec)
        if tier1_issues:
            elapsed = round(time.monotonic() - started, 3)
            return ToolResult(
                success=False,
                error=f"Tier 1 static QA failed: {'; '.join(tier1_issues)}",
                data={
                    "mode": mode,
                    "tier1_issues": tier1_issues,
                    "compute_duration_sec": elapsed,
                },
                cost_usd=0.0,
                duration_seconds=elapsed,
            )

        work_dir = Path(inputs.get("work_dir") or output_path.parent)
        work_dir.mkdir(parents=True, exist_ok=True)
        remotion_tmp = work_dir / "_remotion_tmp"
        remotion_tmp.mkdir(parents=True, exist_ok=True)

        props_path = work_dir / f".props_{uuid.uuid4().hex}.json"
        probe_png = work_dir / f".probe_{uuid.uuid4().hex}.png"
        gl = str(inputs.get("gl") or "angle")
        scale = float(inputs.get("scale", 1.0))
        still_frame = int(inputs.get("still_frame", 0))
        words = inputs.get("words")
        scene_start_sec = float(inputs.get("scene_start_sec", 0.0))
        composer_dir = Path(inputs["composer_dir"]) if inputs.get("composer_dir") else None

        try:
            props = _prepare_props(scene_spec, words, scene_start_sec)
            props_path.write_text(
                json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            comp = str(props.get("comp") or "DioramaShort")
            fps = max(1, int(props.get("fps", 30)))
            duration_frames = max(1, int(props.get("durationInFrames", 150)))
            duration_sec = duration_frames / fps

            gl_used = gl
            gl_fallback_used = False

            if mode == "still_preview":
                _run_render_mjs(
                    comp=comp,
                    props_path=props_path,
                    output_path=output_path,
                    gl=gl_used,
                    scale=scale,
                    remotion_tmp=remotion_tmp,
                    still_frame=still_frame,
                    composer_dir=composer_dir,
                )
                qa = evaluate_still_image_qa(output_path)
            else:
                _run_render_mjs(
                    comp=comp,
                    props_path=props_path,
                    output_path=output_path,
                    gl=gl_used,
                    scale=scale,
                    remotion_tmp=remotion_tmp,
                    still_frame=None,
                    composer_dir=composer_dir,
                )
                _extract_mid_frame(output_path, probe_png, duration_sec)
                qa = evaluate_still_image_qa(probe_png)

                if gl_used == "angle" and qa["needs_swangle_fallback"]:
                    gl_used = "swangle"
                    gl_fallback_used = True
                    _run_render_mjs(
                        comp=comp,
                        props_path=props_path,
                        output_path=output_path,
                        gl=gl_used,
                        scale=scale,
                        remotion_tmp=remotion_tmp,
                        still_frame=None,
                        composer_dir=composer_dir,
                    )
                    _extract_mid_frame(output_path, probe_png, duration_sec)
                    qa = evaluate_still_image_qa(probe_png)

            elapsed = round(time.monotonic() - started, 3)
            out_posix = output_path.resolve().as_posix()
            return ToolResult(
                success=bool(qa["passed"]),
                data={
                    "output_path": out_posix,
                    "mode": mode,
                    "qa": qa,
                    "gl_backend_used": gl_used,
                    "gl_fallback_used": gl_fallback_used,
                    "compute_duration_sec": elapsed,
                },
                error=None if qa["passed"] else f"Tier 2 pixel QA failed: {'; '.join(qa['issues'])}",
                artifacts=[out_posix],
                cost_usd=0.0,
                duration_seconds=elapsed,
            )
        except Exception as exc:
            elapsed = round(time.monotonic() - started, 3)
            return ToolResult(
                success=False,
                error=format_tool_error("cartoon3d_renderer", exc),
                data={"mode": mode, "compute_duration_sec": elapsed},
                cost_usd=0.0,
                duration_seconds=elapsed,
            )
        finally:
            shutil.rmtree(remotion_tmp, ignore_errors=True)
            for temp_file in (props_path, probe_png):
                try:
                    temp_file.unlink(missing_ok=True)
                except OSError:
                    pass
