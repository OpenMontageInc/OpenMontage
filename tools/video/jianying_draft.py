"""JianYing draft generator tool for OpenMontage.

Bridges OpenMontage and Windows Content Studio with JianYing Pro.
Generates complete JianYing draft projects (video clips, voiceovers, BGM,
sound effects, styled subtitles, and transitions) and registers them into
root_meta_info.json so they appear immediately in JianYing's Recent Projects list.
"""

from __future__ import annotations

import argparse
import json
import math
import ntpath
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolStability,
    ToolTier,
)

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg"}
TRANSITION_NAMES = {
    "dissolve": "叠化",
    "crossfade": "叠化",
    "fade_black": "闪黑",
    "fade_white": "闪白",
    "叠化": "叠化",
    "闪黑": "闪黑",
    "闪白": "闪白",
}
CLIP_OBJECT_KEYS = frozenset({
    "path",
    "media",
    "duration",
    "duration_sec",
    "transition",
    "source_in",
})
CLIP_EDIT_DECISION_KEYS = frozenset({
    "source",
    "in_seconds",
    "out_seconds",
    "source_in_seconds",
})
EDIT_DECISIONS_CONVERSION_HINT = (
    "Convert edit_decisions cuts to path=source. "
    "Use source_in_seconds for source_in when the cut has it "
    "(Explainer/HyperFrames, where in_seconds is the output timeline position); "
    "otherwise use in_seconds for Cinematic/FFmpeg edits. "
    "Set duration=out_seconds-in_seconds when speed is 1.0. "
    "Omitting speed is only safe when speed is 1.0; "
    "any speed other than 1.0 must be pre-rendered."
)
SECONDS_TO_US = 1_000_000


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Clip {field} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"Clip {field} must be a finite number")
    return number


def normalize_clip_item(item: Union[str, Path, Dict[str, Any]]) -> Dict[str, Any]:
    """Validate one clip and return path, duration, transition, and source_in."""
    if isinstance(item, (str, Path)):
        path = str(item)
        if not path:
            raise ValueError("Clip path is required")
        return {"path": path, "duration": None, "transition": None, "source_in": 0.0}
    if not isinstance(item, dict):
        raise ValueError("Clip must be a path string or an object")

    if "speed" in item:
        raise ValueError(
            "Clip speed is not supported. Omitting speed is only safe when "
            "speed is 1.0; any speed other than 1.0 must be pre-rendered "
            "before export."
        )

    unknown = sorted(set(item) - CLIP_OBJECT_KEYS)
    if unknown:
        hint = ""
        if CLIP_EDIT_DECISION_KEYS & set(unknown):
            hint = " " + EDIT_DECISIONS_CONVERSION_HINT
        raise ValueError(
            "Unrecognised clip keys: "
            + ", ".join(unknown)
            + "."
            + hint
            + " Supported clip fields: path, duration, source_in, transition."
        )

    path = item.get("path") or item.get("media")
    if not path:
        raise ValueError("Clip path is required")

    duration = item.get("duration")
    if duration is None:
        duration = item.get("duration_sec")
    duration_sec = None
    if duration is not None:
        duration_sec = _finite_number(duration, "duration")
        if duration_sec <= 0:
            raise ValueError("Clip duration must be greater than 0")

    source_in = item.get("source_in", 0)
    if source_in is None:
        source_in = 0
    source_in_sec = _finite_number(source_in, "source_in")
    if source_in_sec < 0:
        raise ValueError("Clip source_in must be non-negative")

    return {
        "path": str(path),
        "duration": duration_sec,
        "transition": item.get("transition"),
        "source_in": source_in_sec,
    }


def clip_source_range_us(
    source_in_sec: float,
    duration_sec: Optional[float],
    material_duration_us: int,
) -> Tuple[int, int]:
    """Return (source_start_us, clip_duration_us) for a video clip."""
    source_in_us = int(source_in_sec * SECONDS_TO_US)
    if source_in_us > material_duration_us:
        raise ValueError(
            f"Clip source_in {source_in_sec}s is beyond the video duration "
            f"({material_duration_us / SECONDS_TO_US:.3f}s)"
        )
    if duration_sec is None:
        clip_dur_us = material_duration_us - source_in_us
        if clip_dur_us <= 0:
            raise ValueError("Clip source_in is at or beyond the end of the video")
    else:
        clip_dur_us = int(duration_sec * SECONDS_TO_US)
        if clip_dur_us <= 0:
            raise ValueError("Clip duration must be greater than 0")
    if source_in_us + clip_dur_us > material_duration_us:
        raise ValueError(
            f"Clip source range {source_in_sec}s+{clip_dur_us / SECONDS_TO_US:.3f}s "
            f"exceeds video duration ({material_duration_us / SECONDS_TO_US:.3f}s)"
        )
    return source_in_us, clip_dur_us


def get_default_jianying_drafts_path() -> Path:
    """Find default JianYing drafts directory on Windows."""
    env_path = os.environ.get("JIANYING_DRAFTS_PATH") or os.environ.get("JIANYING_DRAFT_PATH")
    if env_path:
        p = Path(env_path).resolve()
        if not p.is_dir():
            raise FileNotFoundError(f"Configured JianYing drafts directory does not exist: {p}")
        return p

    if os.name != "nt":
        raise FileNotFoundError("Set JIANYING_DRAFTS_PATH to an existing JianYing drafts directory.")

    app_data = os.environ.get("LOCALAPPDATA")
    if not app_data:
        app_data = str(Path.home() / "AppData" / "Local")

    default_path = Path(app_data) / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft"
    if not default_path.is_dir():
        raise FileNotFoundError(
            f"JianYing drafts directory not found: {default_path}. "
            "Open JianYing to initialize it, or set JIANYING_DRAFTS_PATH."
        )
    return default_path


def get_default_jianying_exe() -> Optional[Path]:
    """Find default JianYing executable on Windows."""
    env_exe = os.environ.get("JIANYING_EXE")
    if env_exe and Path(env_exe).is_file():
        return Path(env_exe).resolve()

    app_data = os.environ.get("LOCALAPPDATA")
    if not app_data:
        app_data = str(Path.home() / "AppData" / "Local")

    candidates = [
        Path(app_data) / "JianyingPro" / "Apps" / "JianyingPro.exe",
        Path("C:/Program Files/JianyingPro/JianyingPro.exe"),
        Path("C:/Program Files (x86)/JianyingPro/JianyingPro.exe"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    return None


def register_draft_in_root_meta(
    draft_dir: Path,
    draft_id: str,
    draft_name: str,
    duration_us: int = 0,
    root_meta_file: Optional[Path] = None,
) -> bool:
    """Register draft into root_meta_info.json so JianYing displays it immediately in recent projects."""
    root_dir = draft_dir.parent
    if root_meta_file is None:
        root_meta_file = root_dir / "root_meta_info.json"

    if root_meta_file.is_symlink():
        return False
    if not root_meta_file.exists():
        meta = {
            "all_draft_store": [],
            "draft_ids": 0,
            "root_path": str(root_dir).replace("\\", "/"),
        }
    else:
        try:
            with open(root_meta_file, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            return False

    if not isinstance(meta, dict):
        return False

    now_us = int(time.time() * 1000000)
    fold_str = str(draft_dir).replace("\\", "/")
    store = meta.get("all_draft_store", [])
    if not isinstance(store, list) or any(not isinstance(item, dict) for item in store):
        return False

    store = [
        item
        for item in store
        if item.get("draft_id") != draft_id and item.get("draft_fold_path") != fold_str
    ]

    entry = {
        "cloud_draft_cover": False,
        "cloud_draft_sync": False,
        "draft_cloud_last_action_download": False,
        "draft_cloud_purchase_info": "",
        "draft_cloud_template_id": "",
        "draft_cloud_tutorial_info": "",
        "draft_cloud_videocut_purchase_info": "",
        "draft_cover": f"{fold_str}/draft_cover.jpg",
        "draft_fold_path": fold_str,
        "draft_id": draft_id,
        "draft_is_ai_shorts": False,
        "draft_is_cloud_temp_draft": False,
        "draft_is_infinite_canvas_draft": False,
        "draft_is_invisible": False,
        "draft_is_pippit_draft": False,
        "draft_is_web_article_video": False,
        "draft_json_file": f"{fold_str}/draft_content.json",
        "draft_name": draft_name,
        "draft_new_version": "",
        "draft_root_path": str(root_dir).replace("\\", "/"),
        "draft_timeline_materials_size": 0,
        "draft_type": "",
        "draft_web_article_video_enter_from": "",
        "pippit_avatar_url": "",
        "pippit_extra_info": "",
        "pippit_id": "",
        "pippit_user_name": "",
        "streaming_edit_draft_ready": True,
        "tm_draft_cloud_completed": "",
        "tm_draft_cloud_entry_id": -1,
        "tm_draft_cloud_modified": 0,
        "tm_draft_cloud_parent_entry_id": -1,
        "tm_draft_cloud_space_id": -1,
        "tm_draft_cloud_user_id": -1,
        "tm_draft_create": now_us,
        "tm_draft_modified": now_us,
        "tm_draft_removed": 0,
        "tm_duration": duration_us,
    }

    store.insert(0, entry)
    meta["all_draft_store"] = store
    meta["draft_ids"] = len(store)

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=root_meta_file.parent, delete=False
        ) as f:
            temp_path = Path(f.name)
            json.dump(meta, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, root_meta_file)
        return True
    except (OSError, TypeError, ValueError):
        return False
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def build_jianying_draft(
    draft_name: str,
    clips: List[Union[str, Dict[str, Any]]],
    voiceover: Optional[str] = None,
    bgm: Optional[str] = None,
    bgm_volume: float = 0.25,
    srt_path: Optional[str] = None,
    sfx_list: Optional[List[Dict[str, Any]]] = None,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    draft_root: Optional[Union[str, Path]] = None,
    auto_register: bool = True,
    default_image_duration_sec: float = 3.0,
    backup_existing: bool = False,
) -> Dict[str, Any]:
    # Validate all requested inputs before touching the destination draft.
    if not draft_name or draft_name in (".", "..") or ntpath.basename(draft_name) != draft_name or "/" in draft_name:
        raise ValueError("draft_name must be a single folder name")
    for item in clips:
        clip = normalize_clip_item(item)
        path = clip["path"]
        if not path or not Path(path).is_file():
            raise FileNotFoundError(f"Clip file not found: {path}")
        if clip["source_in"] and Path(path).suffix.lower() in IMAGE_EXTENSIONS:
            raise ValueError("Clip source_in is only valid for video sources")
    for label, path in (("voiceover", voiceover), ("bgm", bgm), ("srt", srt_path)):
        if path and not Path(path).is_file():
            raise FileNotFoundError(f"{label} file not found: {path}")
    for item in sfx_list or []:
        path = item.get("path") if isinstance(item, dict) else None
        if not path or not Path(path).is_file():
            raise FileNotFoundError(f"Sound effect file not found: {path}")

    if not (clips or voiceover or bgm):
        raise ValueError("JianYing export requires at least one clip, voiceover, or BGM")

    if draft_root is None:
        target_root = get_default_jianying_drafts_path()
    else:
        target_root = Path(draft_root).resolve()
    draft_folder = target_root / draft_name
    if draft_folder.is_symlink() or (draft_folder.exists() and not draft_folder.is_dir()):
        raise FileExistsError(f"Draft path is not a regular directory: {draft_folder}")
    if draft_folder.exists() and not backup_existing:
        raise FileExistsError(f"Draft already exists: {draft_folder}")

    try:
        import pyJianYingDraft as pj
    except ImportError:
        raise RuntimeError(
            "pyJianYingDraft is required. Install via `pip install pyjianyingdraft`."
        )

    target_root.mkdir(parents=True, exist_ok=True)
    backup_path = None
    with tempfile.TemporaryDirectory(prefix=".openmontage-draft-", dir=target_root) as staging:
        df = pj.DraftFolder(staging)
        sf = df.create_draft(draft_name, width, height, fps=fps, allow_replace=False)
        total_project_duration_us, clips_count, skipped_transitions = _populate_draft(
            pj, sf, clips, voiceover, bgm, bgm_volume, srt_path, sfx_list, default_image_duration_sec
        )

        if draft_folder.is_symlink() or (draft_folder.exists() and not draft_folder.is_dir()):
            raise FileExistsError(f"Draft path is not a regular directory: {draft_folder}")
        if draft_folder.exists():
            if not backup_existing:
                raise FileExistsError(f"Draft already exists: {draft_folder}")
            backup_path = target_root / f"{draft_name}.backup-{uuid.uuid4().hex}"
            draft_folder.rename(backup_path)

        try:
            if draft_folder.exists() or draft_folder.is_symlink():
                raise FileExistsError(f"Draft appeared during export: {draft_folder}")
            (Path(staging) / draft_name).rename(draft_folder)
        except OSError as exc:
            if backup_path is not None:
                if not draft_folder.exists() and not draft_folder.is_symlink():
                    try:
                        backup_path.rename(draft_folder)
                    except OSError:
                        pass
                if backup_path.exists():
                    raise RuntimeError(
                        f"Could not install replacement; original draft preserved at {backup_path}: {exc}"
                    ) from exc
            raise

    draft_id = str(uuid.uuid4()).upper()
    registered = False
    if auto_register:
        registered = register_draft_in_root_meta(
            draft_folder,
            draft_id=draft_id,
            draft_name=draft_name,
            duration_us=total_project_duration_us,
        )

    return {
        "success": True,
        "draft_name": draft_name,
        "draft_path": str(draft_folder),
        "backup_path": str(backup_path) if backup_path else None,
        "total_duration_sec": total_project_duration_us / 1000000,
        "clips_count": clips_count,
        "skipped_transitions": skipped_transitions,
        "has_voiceover": bool(voiceover),
        "has_bgm": bool(bgm),
        "has_subtitles": bool(srt_path and os.path.isfile(srt_path)),
        "registered_in_root_meta": registered,
        "jianying_draft_root": str(target_root),
    }


def _populate_draft(
    pj, sf, clips, voiceover, bgm, bgm_volume, srt_path, sfx_list, default_image_duration_sec
) -> tuple[int, int, list[dict[str, Any]]]:
    video_track = sf.append_track(pj.TrackSpec(pj.TrackType.video, name="主视频轨"))

    audio_vo_track = None
    if voiceover:
        audio_vo_track = sf.append_track(pj.TrackSpec(pj.TrackType.audio, name="主配音轨"))

    audio_bgm_track = None
    if bgm:
        audio_bgm_track = sf.append_track(pj.TrackSpec(pj.TrackType.audio, name="BGM音乐轨"))

    audio_sfx_track = None
    if sfx_list:
        audio_sfx_track = sf.append_track(pj.TrackSpec(pj.TrackType.audio, name="音效轨"))

    current_video_time_us = 0
    clips_count = 0

    trans_map = {
        name: getattr(pj.TransitionType, sdk_name, None)
        for name, sdk_name in TRANSITION_NAMES.items()
    }
    skipped_transitions = []

    for clip_index, item in enumerate(clips):
        clip = normalize_clip_item(item)
        clip_path = str(Path(clip["path"]).resolve())
        duration_sec = clip["duration"]
        trans_name = clip["transition"]
        source_in_sec = clip["source_in"]

        if not os.path.isfile(clip_path):
            continue

        ext = Path(clip_path).suffix.lower()
        is_image = ext in IMAGE_EXTENSIONS

        v_mat = pj.VideoMaterial(clip_path)

        if is_image:
            if source_in_sec:
                raise ValueError("Clip source_in is only valid for video sources")
            clip_dur_sec = float(duration_sec or default_image_duration_sec)
            clip_dur_us = int(clip_dur_sec * 1000000)
            target_tr = pj.Timerange(current_video_time_us, clip_dur_us)
            v_seg = pj.VideoSegment(v_mat, target_tr)
        else:
            source_in_us, clip_dur_us = clip_source_range_us(
                source_in_sec, duration_sec, v_mat.duration
            )
            target_tr = pj.Timerange(current_video_time_us, clip_dur_us)
            if duration_sec is not None or source_in_us:
                source_tr = pj.Timerange(source_in_us, clip_dur_us)
                v_seg = pj.VideoSegment(v_mat, target_tr, source_timerange=source_tr)
            else:
                v_seg = pj.VideoSegment(v_mat, target_tr)

        if trans_name:
            reason = None
            if not isinstance(trans_name, str) or trans_name not in trans_map:
                reason = "unsupported transition"
            elif clip_index == len(clips) - 1:
                reason = "no following clip"
            elif trans_map[trans_name] is None:
                reason = "transition unavailable in installed SDK"
            else:
                try:
                    v_seg.add_transition(trans_map[trans_name], duration="0.5s")
                except Exception as exc:
                    reason = f"SDK rejected transition: {exc}"
            if reason:
                skipped_transitions.append({
                    "clip_index": clip_index,
                    "transition": trans_name,
                    "reason": reason,
                })

        sf.add_segment(v_seg, track=video_track)
        current_video_time_us += clip_dur_us
        clips_count += 1

    vo_duration_us = 0
    if voiceover and os.path.isfile(voiceover) and audio_vo_track:
        vo_mat = pj.AudioMaterial(str(Path(voiceover).resolve()))
        vo_duration_us = vo_mat.duration
        vo_seg = pj.AudioSegment(
            vo_mat,
            pj.Timerange(0, vo_duration_us),
            volume=1.0,
        )
        sf.add_segment(vo_seg, track=audio_vo_track)

    bgm_dur = 0
    if bgm and os.path.isfile(bgm) and audio_bgm_track:
        bgm_mat = pj.AudioMaterial(str(Path(bgm).resolve()))
        total_timeline_duration = max(current_video_time_us, vo_duration_us)
        bgm_dur = min(bgm_mat.duration, total_timeline_duration) if total_timeline_duration else bgm_mat.duration
        if bgm_dur > 0:
            bgm_seg = pj.AudioSegment(
                bgm_mat,
                pj.Timerange(0, bgm_dur),
                volume=max(0.0, min(1.0, float(bgm_volume))),
            )
            sf.add_segment(bgm_seg, track=audio_bgm_track)

    if sfx_list and audio_sfx_track:
        for sfx in sfx_list:
            s_path = str(Path(sfx.get("path") or "").resolve())
            if not os.path.isfile(s_path):
                continue
            start_us = int(float(sfx.get("start_sec", 0.0)) * 1000000)
            vol = float(sfx.get("volume", 0.8))
            s_mat = pj.AudioMaterial(s_path)
            s_dur = s_mat.duration
            s_seg = pj.AudioSegment(
                s_mat,
                pj.Timerange(start_us, s_dur),
                volume=vol,
            )
            sf.add_segment(s_seg, track=audio_sfx_track)

    if srt_path and os.path.isfile(srt_path):
        resolved_srt = str(Path(srt_path).resolve())
        text_style = pj.TextStyle(size=8.0, bold=True, color=(1.0, 1.0, 1.0))
        clip_settings = pj.ClipSettings(transform_y=-0.78)
        sf.import_srt(
            resolved_srt,
            "字幕轨",
            text_style=text_style,
            clip_settings=clip_settings,
        )

    duration_us = max(current_video_time_us, vo_duration_us, bgm_dur)
    if duration_us <= 0:
        raise ValueError("JianYing export has no playable clip, voiceover, or BGM")
    sf.save()

    return duration_us, clips_count, skipped_transitions


class JianYingDraftExport(BaseTool):
    """OpenMontage tool to assemble cuts directly into JianYing Pro drafts."""

    name = "jianying_draft"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "video_post"
    provider = "jianying"
    stability = ToolStability.PRODUCTION
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["python:pyJianYingDraft"]
    install_instructions = "Install with: python -m pip install pyjianyingdraft==0.3.1"
    agent_skills = []

    capabilities = [
        "create_draft",
        "export_timeline",
        "import_srt",
        "auto_register",
        "launch_app",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "draft_name": {
                "type": "string",
                "description": "Name of the JianYing project draft to create",
            },
            "manifest_path": {
                "type": "string",
                "description": (
                    "Path to a JianYing export JSON object with top-level keys: "
                    "draft_name, clips (paths or objects with path, duration, source_in, "
                    "transition), voiceover, bgm, bgm_volume, srt_path, sfx_list, width, "
                    "height, fps, backup_existing, launch_app. At least one clip, voiceover "
                    "or BGM is required. OpenMontage scene_plan/scenes and "
                    "edit_decisions/cuts artifacts must be converted to this format first. "
                    + EDIT_DECISIONS_CONVERSION_HINT
                    + " Unrecognised clip keys such as in_seconds and source_in_seconds "
                    "are rejected."
                ),
            },
            "clips": {
                "type": "array",
                "items": {
                    "oneOf": [
                        {"type": "string"},
                        {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "path": {
                                    "type": "string",
                                    "description": "Video or image file path. Alias: media.",
                                },
                                "media": {
                                    "type": "string",
                                    "description": "Alias for path.",
                                },
                                "duration": {
                                    "type": "number",
                                    "exclusiveMinimum": 0,
                                    "description": (
                                        "Clip length on the JianYing timeline, in seconds. "
                                        "For video this is also the source span starting at "
                                        "source_in. Alias: duration_sec."
                                    ),
                                },
                                "duration_sec": {
                                    "type": "number",
                                    "exclusiveMinimum": 0,
                                    "description": "Alias for duration.",
                                },
                                "source_in": {
                                    "type": "number",
                                    "minimum": 0,
                                    "default": 0,
                                    "description": (
                                        "Start offset in the source video, in seconds. "
                                        "When converting edit_decisions, use "
                                        "source_in_seconds when the cut has it "
                                        "(Explainer/HyperFrames, where in_seconds is the "
                                        "output timeline position); otherwise use "
                                        "in_seconds for Cinematic/FFmpeg edits. "
                                        "Video sources are trimmed in the draft; they do "
                                        "not need to be pre-trimmed. Images must omit this "
                                        "field or set it to 0."
                                    ),
                                },
                                "transition": {
                                    "type": "string",
                                    "description": (
                                        "Transition to the following clip. Supported names: " + ", ".join(TRANSITION_NAMES)
                                        + ". Unsupported or failed transitions are reported "
                                        "in skipped_transitions."
                                    ),
                                },
                            },
                            "required": ["path"],
                        },
                    ]
                },
                "description": (
                    "List of video/image clip paths or objects. Supported object fields: "
                    "path, duration, source_in, transition (aliases: media, duration_sec). "
                    "source_in is the source start in seconds and defaults to 0. "
                    + EDIT_DECISIONS_CONVERSION_HINT
                    + " speed and edit_decisions keys such as in_seconds, out_seconds, "
                    "source, and source_in_seconds are rejected."
                ),
            },
            "voiceover": {
                "type": "string",
                "description": "Path to main narration audio file (wav/mp3)",
            },
            "bgm": {
                "type": "string",
                "description": "Path to background music audio file",
            },
            "bgm_volume": {
                "type": "number",
                "default": 0.25,
                "description": "BGM volume between 0.0 and 1.0",
            },
            "sfx_list": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "start_sec": {"type": "number", "minimum": 0},
                        "volume": {"type": "number", "minimum": 0, "maximum": 1},
                    },
                    "required": ["path"],
                },
                "description": "Sound-effect media and its start time on the timeline",
            },
            "srt_path": {
                "type": "string",
                "description": "Path to subtitle SRT file",
            },
            "width": {"type": "integer", "default": 1920},
            "height": {"type": "integer", "default": 1080},
            "fps": {"type": "integer", "default": 30},
            "backup_existing": {
                "type": "boolean",
                "default": False,
                "description": "Move an existing draft to a uniquely named backup before creating a replacement",
            },
            "launch_app": {
                "type": "boolean",
                "default": False,
                "description": "Whether to launch JianYing Pro desktop app upon completion",
            },
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        params = dict(inputs or {})

        try:
            manifest_path = params.get("manifest_path")
            params = {k: v for k, v in params.items() if v is not None}
            if manifest_path is not None:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    manifest_data = json.load(f)
                if not isinstance(manifest_data, dict):
                    raise ValueError("JianYing manifest must be a JSON object")
                params = {**manifest_data, **params}

            for flag in ("backup_existing", "launch_app"):
                if flag in params and not isinstance(params[flag], bool):
                    raise ValueError(f"{flag} must be a JSON boolean")

            result = build_jianying_draft(
                draft_name=params.get("draft_name") or f"OM_Project_{int(time.time())}",
                clips=params.get("clips") or [],
                voiceover=params.get("voiceover"),
                bgm=params.get("bgm"),
                bgm_volume=params.get("bgm_volume", 0.25),
                srt_path=params.get("srt_path"),
                sfx_list=params.get("sfx_list"),
                width=params.get("width", 1920),
                height=params.get("height", 1080),
                fps=params.get("fps", 30),
                backup_existing=params.get("backup_existing", False),
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Failed to build JianYing draft: {str(e)}",
            )

        if params.get("launch_app", False):
            exe_path = get_default_jianying_exe()
            if exe_path and exe_path.is_file():
                try:
                    subprocess.Popen([str(exe_path)])
                    result["jianying_launched"] = True
                except Exception as ex:
                    result["jianying_launched"] = False
                    result["launch_error"] = str(ex)

        draft_path = result.get("draft_path")
        return ToolResult(
            success=True,
            data=result,
            artifacts=[draft_path] if draft_path else [],
        )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="OpenMontage JianYing Draft CLI")
    parser.add_argument("--name", type=str, default=None, help="Draft name")
    parser.add_argument("--manifest", type=str, default=None, help="JSON manifest file")
    parser.add_argument("--clips", nargs="*", default=None, help="Video or image clip paths")
    parser.add_argument("--voiceover", type=str, default=None, help="Narration audio path")
    parser.add_argument("--bgm", type=str, default=None, help="BGM audio path")
    parser.add_argument("--bgm-volume", type=float, default=None, help="BGM volume (0.0 - 1.0)")
    parser.add_argument("--srt", type=str, default=None, help="Subtitle SRT file path")
    parser.add_argument("--backup-existing", action=argparse.BooleanOptionalAction, default=None, help="Back up an existing draft before creating its replacement")
    parser.add_argument("--launch", action=argparse.BooleanOptionalAction, default=None, help="Launch JianYing Pro app after creation")
    parser.add_argument("--json", action="store_true", help="Output JSON result")

    args = parser.parse_args()

    tool = JianYingDraftExport()
    kwargs: Dict[str, Any] = {
        "draft_name": args.name,
        "manifest_path": args.manifest,
        "clips": args.clips,
        "voiceover": args.voiceover,
        "bgm": args.bgm,
        "bgm_volume": args.bgm_volume,
        "srt_path": args.srt,
        "backup_existing": args.backup_existing,
        "launch_app": args.launch,
    }

    res = tool.execute(kwargs)
    if args.json:
        print(json.dumps(res.__dict__, ensure_ascii=False, indent=2))
    else:
        if res.success:
            print("✅ 剪映草稿已成功生成并注册！")
            print(f"工程名称: {res.data.get('draft_name')}")
            print(f"草稿路径: {res.data.get('draft_path')}")
            print(f"片段数量: {res.data.get('clips_count')}")
            print(f"总时长: {res.data.get('total_duration_sec'):.2f} 秒")
            for skipped in res.data.get("skipped_transitions", []):
                print(f"⚠ 已跳过片段 {skipped['clip_index'] + 1} 的转场 "
                      f"{skipped['transition']!r}: {skipped['reason']}")
            print(f"最近项目就绪: {'已自动注入主页' if res.data.get('registered_in_root_meta') else '未注入'}")
            print("\n👉 打开【剪映专业版】，在主页最近项目即可直接进入工程进行后期精剪与终审！")
        else:
            print(f"❌ 生成失败: {res.error}", file=sys.stderr)
    if not res.success:
        sys.exit(1)


if __name__ == "__main__":
    main()
