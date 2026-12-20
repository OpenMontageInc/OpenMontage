"""Cartoon 3D renderer tool (Remotion + Three.js) with 2-Tier QA, fallback, and safe concat."""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageStat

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

GLB_MAX_BYTES = 3 * 1024 * 1024
GLB_MAX_TRIANGLES = 30_000
_SAFE_GLB_NAME_RE = re.compile(r"^[a-zA-Z0-9._-]+\.glb$")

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


def load_asset_catalog(composer_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    root = composer_dir or COMPOSER_DIR
    catalog_path = root / "src" / "engine" / "library" / "catalog.json"
    if not catalog_path.is_file():
        return {}
    entries = json.loads(catalog_path.read_text(encoding="utf-8"))
    return {str(e["id"]): e for e in entries if isinstance(e, dict) and e.get("id")}


def _sanitize_glb_name(file_name: Any) -> str | None:
    if not isinstance(file_name, str):
        return None
    trimmed = file_name.strip()
    if not trimmed or ".." in trimmed or "/" in trimmed or "\\" in trimmed:
        return None
    return trimmed if _SAFE_GLB_NAME_RE.match(trimmed) else None


def inspect_glb_budget(
    glb_path: Path,
    max_bytes: int = GLB_MAX_BYTES,
    max_triangles: int = GLB_MAX_TRIANGLES,
) -> dict[str, Any]:
    issues: list[str] = []
    if not glb_path.is_file():
        return {"ok": False, "bytes": 0, "triangles": 0, "issues": [f"GLB file not found: {glb_path.name}"]}

    raw = glb_path.read_bytes()
    size_bytes = len(raw)
    if size_bytes < 20:
        return {"ok": False, "bytes": size_bytes, "triangles": 0, "issues": ["GLB header truncated (< 20 bytes)"]}

    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    if magic != 0x46546C67 or version != 2:
        return {"ok": False, "bytes": size_bytes, "triangles": 0, "issues": [f"Invalid glTF 2.0 binary header (magic=0x{magic:08x}, version={version})"]}
    if total_len > size_bytes:
        return {"ok": False, "bytes": size_bytes, "triangles": 0, "issues": ["GLB file truncated relative to header length"]}

    chunk_len, chunk_type = struct.unpack_from("<II", raw, 12)
    if chunk_type != 0x4E4F534A or 20 + chunk_len > size_bytes:
        return {"ok": False, "bytes": size_bytes, "triangles": 0, "issues": ["Missing or truncated glTF JSON chunk"]}

    try:
        gltf = json.loads(raw[20 : 20 + chunk_len].decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "bytes": size_bytes, "triangles": 0, "issues": [f"Invalid glTF JSON chunk: {exc}"]}

    accessors = gltf.get("accessors") or []
    triangles = 0
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            if "indices" in prim:
                idx = prim["indices"]
                if isinstance(idx, int) and 0 <= idx < len(accessors):
                    triangles += int(accessors[idx].get("count", 0)) // 3
            else:
                pos_idx = (prim.get("attributes") or {}).get("POSITION")
                if isinstance(pos_idx, int) and 0 <= pos_idx < len(accessors):
                    triangles += int(accessors[pos_idx].get("count", 0)) // 3

    if size_bytes > max_bytes:
        issues.append(f"GLB size {size_bytes} bytes exceeds {max_bytes} byte limit")
    if triangles > max_triangles:
        issues.append(f"GLB triangle count {triangles} exceeds {max_triangles} limit")

    return {"ok": len(issues) == 0, "bytes": size_bytes, "triangles": triangles, "issues": issues}


def validate_story_spec_static(
    spec: dict[str, Any],
    composer_dir: Path | None = None,
    warnings_out: list[str] | None = None,
    disabled_glb_ids_out: set[str] | None = None,
) -> list[str]:
    """Tier 1 static QA for C3DStorySpec before launching headless Chromium."""
    issues: list[str] = []
    if not isinstance(spec, dict):
        return ["story_spec must be a JSON object"]

    root = composer_dir or COMPOSER_DIR
    catalog = load_asset_catalog(root)
    glb_root = (root / "public" / "assets" / "glb").resolve()

    if spec.get("comp", "StoryShort3D") != "StoryShort3D":
        issues.append(f"Expected comp='StoryShort3D', got {spec.get('comp')!r}")

    cast = spec.get("cast")
    if not isinstance(cast, dict):
        issues.append("cast must be an object mapping castId -> StickmanCast")
        cast = {}

    shots = spec.get("shots")
    if not isinstance(shots, list) or len(shots) == 0:
        issues.append("shots must be a non-empty list")
        return issues

    prev_end: float | None = None
    for idx, shot in enumerate(shots):
        if not isinstance(shot, dict):
            issues.append(f"shots[{idx}] must be an object")
            continue
        sid = str(shot.get("id") or f"shots[{idx}]")
        start_sec = float(shot.get("start_sec", 0.0))
        end_sec = float(shot.get("end_sec", 0.0))
        if end_sec <= start_sec:
            issues.append(f"{sid}: end_sec ({end_sec}) must be > start_sec ({start_sec})")

        if prev_end is not None:
            if start_sec < prev_end - 1e-6:
                issues.append(
                    f"{sid}: overlap detected (start_sec={start_sec} < prev_end={prev_end})"
                )
            elif start_sec - prev_end > 0.05:
                issues.append(
                    f"{sid}: timeline gap > 0.05s detected (start_sec={start_sec}, prev_end={prev_end})"
                )
        prev_end = end_sec

        camera = shot.get("camera")
        safe_center = camera.get("safeCenter") if isinstance(camera, dict) else None
        if (
            not isinstance(safe_center, (list, tuple))
            or len(safe_center) != 2
            or not all(isinstance(v, (int, float)) for v in safe_center)
        ):
            issues.append(f"{sid}: camera.safeCenter must be a 2-element [x, y] coordinate")
        else:
            cx, cy = float(safe_center[0]), float(safe_center[1])
            if not (SAFE_ZONE_X[0] <= cx <= SAFE_ZONE_X[1] and SAFE_ZONE_Y[0] <= cy <= SAFE_ZONE_Y[1]):
                issues.append(
                    f"{sid}: camera.safeCenter [{cx:.3f}, {cy:.3f}] outside Shorts safe zone "
                    f"x={SAFE_ZONE_X}, y={SAFE_ZONE_Y}"
                )

        actors = shot.get("actors") or []
        if not isinstance(actors, list):
            issues.append(f"{sid}: actors must be a list")
        else:
            for a_idx, actor in enumerate(actors):
                if not isinstance(actor, dict):
                    issues.append(f"{sid}.actors[{a_idx}] must be an object")
                    continue
                cid = str(actor.get("castId") or "")
                if cid not in cast:
                    issues.append(f"{sid}.actors[{a_idx}]: dangling castId {cid!r} not found in cast")

        shot_props = shot.get("props") or []
        if not isinstance(shot_props, list):
            issues.append(f"{sid}: props must be a list")
        else:
            for p_idx, prop in enumerate(shot_props):
                if not isinstance(prop, dict):
                    issues.append(f"{sid}.props[{p_idx}] must be an object")
                    continue
                aid = str(prop.get("assetId") or "")
                entry = catalog.get(aid)
                if entry is None:
                    issues.append(f"{sid}.props[{p_idx}]: unknown assetId {aid!r} not in catalog.json")
                    continue

                raw_override = prop.get("glbOverride")
                if raw_override is not None:
                    safe_override = _sanitize_glb_name(raw_override)
                    if not safe_override:
                        issues.append(
                            f"{sid}.props[{p_idx}]: invalid glbOverride {raw_override!r} (path traversal or non-.glb rejected)"
                        )
                        continue
                    glb_name = safe_override
                elif entry.get("source") == "glb" and entry.get("glbFile"):
                    glb_name = _sanitize_glb_name(entry.get("glbFile"))
                    if not glb_name:
                        issues.append(f"{sid}.props[{p_idx}]: invalid catalog glbFile for {aid!r}")
                        continue
                else:
                    glb_name = None

                if glb_name is not None:
                    candidate = (glb_root / glb_name).resolve()
                    if not str(candidate).startswith(str(glb_root)):
                        issues.append(f"{sid}.props[{p_idx}]: GLB path traversal rejected for {glb_name!r}")
                        continue
                    budget = inspect_glb_budget(candidate, max_bytes=GLB_MAX_BYTES, max_triangles=GLB_MAX_TRIANGLES)
                    if not budget["ok"]:
                        detail = "; ".join(budget["issues"])
                        if entry.get("builderId"):
                            msg = f"{sid}.props[{p_idx}] ({aid}): GLB {glb_name} failed budget ({detail}); falling back to procedural builder {entry['builderId']!r}"
                            if warnings_out is not None:
                                warnings_out.append(msg)
                            if disabled_glb_ids_out is not None:
                                disabled_glb_ids_out.add(aid)
                        else:
                            issues.append(f"{sid}.props[{p_idx}] ({aid}): GLB-only asset failed budget ({detail})")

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


def _extract_frame_at(video_path: Path, frame_png: Path, sec: float) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{max(0.0, sec):.3f}",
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


def _extract_mid_frame(video_path: Path, frame_png: Path, duration_sec: float) -> None:
    _extract_frame_at(video_path, frame_png, max(0.0, duration_sec / 2.0))


def _build_contact_sheet(
    shot_items: list[tuple[str, Path]],
    output_path: Path,
    cols: int = 4,
) -> None:
    if not shot_items:
        return
    thumb_w, thumb_h = 360, 640
    rows = (len(shot_items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * thumb_w, rows * thumb_h), (15, 23, 42))
    draw = ImageDraw.Draw(sheet)

    for idx, (label, img_path) in enumerate(shot_items):
        r = idx // cols
        c = idx % cols
        x0 = c * thumb_w
        y0 = r * thumb_h
        with Image.open(img_path) as im:
            resized = im.convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            sheet.paste(resized, (x0, y0))
        draw.rectangle([x0 + 8, y0 + 8, x0 + 130, y0 + 40], fill=(15, 23, 42))
        draw.text((x0 + 16, y0 + 16), label, fill=(250, 204, 21))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path)


def _mux_video_audio(video_only: Path, audio_path: Path, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        video_only.resolve().as_posix(),
        "-i",
        audio_path.resolve().as_posix(),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "copy",
        "-shortest",
        "-movflags",
        "+faststart",
        output_path.resolve().as_posix(),
    ]
    subprocess.run(
        cmd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _prepare_story_props(
    story_spec: dict[str, Any],
    disabled_glb_ids: set[str] | None = None,
) -> dict[str, Any]:
    props = json.loads(json.dumps(story_spec))
    if disabled_glb_ids:
        existing = set(props.get("disabledGlbAssetIds") or [])
        props["disabledGlbAssetIds"] = sorted(existing | disabled_glb_ids)
    fps = max(1, int(props.get("fps", 30)))
    words = ((props.get("captions") or {}).get("words")) or []
    if words:
        for shot in props.get("shots") or []:
            if not shot.get("rigTuples"):
                s0 = float(shot.get("start_sec", 0.0))
                s1 = float(shot.get("end_sec", s0))
                shot_words = [
                    w for w in words
                    if float(w.get("end_sec", 0.0)) >= s0 and float(w.get("start_sec", 0.0)) <= s1
                ]
                shot["rigTuples"] = words_to_rig_tuples(shot_words, fps=fps, scene_start_sec=s0)
    return props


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
        "cartoon3d_story_still_sheet",
        "cartoon3d_story_render",
    ]

    input_schema = {
        "type": "object",
        "required": ["mode", "output_path"],
        "properties": {
            "mode": {
                "type": "string",
                "enum": [
                    "still_preview",
                    "render_scene",
                    "concat_scenes",
                    "story_still_sheet",
                    "render_story",
                ],
            },
            "scene_spec": {"type": "object"},
            "story_spec": {"type": "object"},
            "audio_path": {"type": ["string", "null"]},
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

        if mode in ("story_still_sheet", "render_story"):
            return self._execute_story_mode(mode, inputs, output_path, started)

        if mode not in ("still_preview", "render_scene"):
            elapsed = round(time.monotonic() - started, 3)
            return ToolResult(
                success=False,
                error=f"Unsupported mode {mode!r}; expected still_preview, render_scene, concat_scenes, story_still_sheet, or render_story",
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

    def _execute_story_mode(
        self,
        mode: str,
        inputs: dict[str, Any],
        output_path: Path,
        started: float,
    ) -> ToolResult:
        story_spec = inputs.get("story_spec") or {}
        composer_dir = Path(inputs["composer_dir"]) if inputs.get("composer_dir") else None
        tier1_warnings: list[str] = []
        disabled_glb_ids: set[str] = set()
        tier1_issues = validate_story_spec_static(
            story_spec,
            composer_dir=composer_dir,
            warnings_out=tier1_warnings,
            disabled_glb_ids_out=disabled_glb_ids,
        )
        if tier1_issues:
            elapsed = round(time.monotonic() - started, 3)
            return ToolResult(
                success=False,
                error=f"Tier 1 story static QA failed: {'; '.join(tier1_issues)}",
                data={
                    "mode": mode,
                    "tier1_issues": tier1_issues,
                    "tier1_warnings": tier1_warnings,
                    "compute_duration_sec": elapsed,
                },
                cost_usd=0.0,
                duration_seconds=elapsed,
            )

        work_dir = Path(inputs.get("work_dir") or output_path.parent)
        work_dir.mkdir(parents=True, exist_ok=True)
        remotion_tmp = work_dir / "_remotion_tmp"
        remotion_tmp.mkdir(parents=True, exist_ok=True)

        props_path = work_dir / f".story_props_{uuid.uuid4().hex}.json"
        preflight_png = work_dir / f".preflight_{uuid.uuid4().hex}.png"
        video_only_mp4 = work_dir / f".video_only_{uuid.uuid4().hex}.mp4"
        probe_pngs: list[Path] = []
        gl = str(inputs.get("gl") or "angle")
        scale = float(inputs.get("scale", 1.0))

        try:
            props = _prepare_story_props(story_spec, disabled_glb_ids=disabled_glb_ids)
            props_path.write_text(
                json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            fps = max(1, int(props.get("fps", 30)))
            duration_frames = max(1, int(props.get("durationInFrames", 300)))
            duration_sec = duration_frames / fps

            if mode == "story_still_sheet":
                shot_results: list[dict[str, Any]] = []
                sheet_items: list[tuple[str, Path]] = []
                all_passed = True

                for shot in props["shots"]:
                    sid = str(shot["id"])
                    s0 = float(shot["start_sec"])
                    s1 = float(shot["end_sec"])
                    mid_frame = max(0, min(duration_frames - 1, int(round(((s0 + s1) * 0.5) * fps))))
                    shot_png = output_path.parent / f"{sid}.png"
                    shot_png.parent.mkdir(parents=True, exist_ok=True)

                    gl_used = gl
                    _run_render_mjs(
                        comp="StoryShort3D",
                        props_path=props_path,
                        output_path=shot_png,
                        gl=gl_used,
                        scale=scale,
                        remotion_tmp=remotion_tmp,
                        still_frame=mid_frame,
                        composer_dir=composer_dir,
                    )
                    qa = evaluate_still_image_qa(shot_png)
                    if gl_used == "angle" and qa["needs_swangle_fallback"]:
                        gl_used = "swangle"
                        _run_render_mjs(
                            comp="StoryShort3D",
                            props_path=props_path,
                            output_path=shot_png,
                            gl=gl_used,
                            scale=scale,
                            remotion_tmp=remotion_tmp,
                            still_frame=mid_frame,
                            composer_dir=composer_dir,
                        )
                        qa = evaluate_still_image_qa(shot_png)

                    if not qa["passed"]:
                        all_passed = False
                    shot_results.append(
                        {
                            "id": sid,
                            "frame": mid_frame,
                            "path": shot_png.resolve().as_posix(),
                            "gl_backend_used": gl_used,
                            "qa": qa,
                        }
                    )
                    sheet_items.append((sid, shot_png))

                _build_contact_sheet(sheet_items, output_path)
                elapsed = round(time.monotonic() - started, 3)
                out_posix = output_path.resolve().as_posix()
                return ToolResult(
                    success=all_passed,
                    data={
                        "output_path": out_posix,
                        "mode": mode,
                        "shots": shot_results,
                        "tier1_warnings": tier1_warnings,
                        "compute_duration_sec": elapsed,
                    },
                    error=None if all_passed else "One or more story shots failed Tier 2 pixel QA",
                    artifacts=[out_posix, *[s["path"] for s in shot_results]],
                    cost_usd=0.0,
                    duration_seconds=elapsed,
                )

            # mode == "render_story" (Mốc 0: 1-frame ANGLE preflight fail-fast, NO swangle fallback)
            preflight_frame = min(15, max(0, duration_frames // 4))
            _run_render_mjs(
                comp="StoryShort3D",
                props_path=props_path,
                output_path=preflight_png,
                gl=gl,
                scale=scale,
                remotion_tmp=remotion_tmp,
                still_frame=preflight_frame,
                composer_dir=composer_dir,
            )
            preflight_qa = evaluate_still_image_qa(preflight_png)
            if not preflight_qa["passed"]:
                elapsed = round(time.monotonic() - started, 3)
                return ToolResult(
                    success=False,
                    error=(
                        f"GPU preflight failed under --gl {gl} (swangle fallback disabled for render_story): "
                        f"{'; '.join(preflight_qa['issues'])}"
                    ),
                    data={
                        "mode": mode,
                        "gl_backend_used": gl,
                        "preflight_qa": preflight_qa,
                        "tier1_warnings": tier1_warnings,
                        "compute_duration_sec": elapsed,
                    },
                    cost_usd=0.0,
                    duration_seconds=elapsed,
                )

            audio_path_str = inputs.get("audio_path")
            render_target = video_only_mp4 if audio_path_str else output_path
            render_target.parent.mkdir(parents=True, exist_ok=True)
            _run_render_mjs(
                comp="StoryShort3D",
                props_path=props_path,
                output_path=render_target,
                gl=gl,
                scale=scale,
                remotion_tmp=remotion_tmp,
                still_frame=None,
                composer_dir=composer_dir,
            )

            qa_probes: list[dict[str, Any]] = []
            for pct in (0.15, 0.50, 0.85):
                p_png = work_dir / f".probe_{int(pct * 100)}_{uuid.uuid4().hex}.png"
                probe_pngs.append(p_png)
                _extract_frame_at(render_target, p_png, duration_sec * pct)
                p_qa = evaluate_still_image_qa(p_png)
                p_qa["pct"] = pct
                qa_probes.append(p_qa)

            all_probes_ok = all(p["passed"] for p in qa_probes)
            if not all_probes_ok:
                elapsed = round(time.monotonic() - started, 3)
                return ToolResult(
                    success=False,
                    error="Story 3-point Tier 2 pixel QA failed",
                    data={
                        "mode": mode,
                        "gl_backend_used": gl,
                        "qa_probes": qa_probes,
                        "tier1_warnings": tier1_warnings,
                        "compute_duration_sec": elapsed,
                    },
                    cost_usd=0.0,
                    duration_seconds=elapsed,
                )

            if audio_path_str:
                audio_p = Path(audio_path_str)
                if not audio_p.is_file():
                    raise FileNotFoundError(f"audio_path not found: {audio_p}")
                _mux_video_audio(render_target, audio_p, output_path)

            elapsed = round(time.monotonic() - started, 3)
            out_posix = output_path.resolve().as_posix()
            return ToolResult(
                success=True,
                data={
                    "output_path": out_posix,
                    "mode": mode,
                    "gl_backend_used": gl,
                    "gl_fallback_used": False,
                    "preflight_qa": preflight_qa,
                    "qa_probes": qa_probes,
                    "tier1_warnings": tier1_warnings,
                    "compute_duration_sec": elapsed,
                },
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
            for temp_file in (props_path, preflight_png, video_only_mp4, *probe_pngs):
                try:
                    temp_file.unlink(missing_ok=True)
                except OSError:
                    pass
