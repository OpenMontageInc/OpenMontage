"""Real E2E smoke tests for Phase 2 renders (cartoon-3d & hybrid-2d StoryShort916)."""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from fractions import Fraction
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageStat

from lib.paths import REPO_ROOT
from tools.audio.short_audio_mixer import mix_short_audio
from tools.video.cartoon3d_renderer import Cartoon3DRenderer, concat_scenes_safe
from tools.video.story_short_renderer import StoryShortRenderer


def _make_words(text: str, start_sec: float, end_sec: float) -> list[dict[str, Any]]:
    tokens = [t for t in text.strip().split() if t]
    if not tokens:
        return []
    step = (end_sec - start_sec) / len(tokens)
    words: list[dict[str, Any]] = []
    for idx, token in enumerate(tokens):
        w_start = round(start_sec + idx * step, 3)
        w_end = round(start_sec + (idx + 1) * step, 3)
        words.append({"word": token, "start_sec": w_start, "end_sec": w_end})
    return words


def _make_tone_wav(path: Path, duration_sec: float, freq_hz: float) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq_hz}:duration={duration_sec}",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            path.as_posix(),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return path


def _make_synthetic_png(path: Path, width: int = 1080, height: int = 1920) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (width, height), (24, 34, 56))
    draw = ImageDraw.Draw(img)
    draw.rectangle([80, 220, width - 80, height - 320], fill=(42, 74, 128), outline=(250, 204, 21), width=8)
    draw.ellipse([290, 560, 790, 1060], fill=(249, 115, 22), outline=(255, 255, 255), width=10)
    img.save(path)
    return path


def _make_synthetic_mp4(path: Path, duration_sec: float = 3.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=1080x1920:rate=30:duration={duration_sec}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            path.as_posix(),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return path


def _probe_media(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            path.as_posix(),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    payload = json.loads(proc.stdout or "{}")
    streams = payload.get("streams") or []
    fmt = payload.get("format") or {}

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    r_fps = v_stream.get("r_frame_rate") or "0/1"
    fps_val = float(Fraction(r_fps)) if "/" in str(r_fps) else float(r_fps)

    summary = {
        "file": path.name,
        "width": int(v_stream.get("width", 0)),
        "height": int(v_stream.get("height", 0)),
        "fps": round(fps_val, 3),
        "pix_fmt": v_stream.get("pix_fmt"),
        "v_codec": v_stream.get("codec_name"),
        "sample_rate": int(a_stream.get("sample_rate", 0)) if a_stream else 0,
        "channels": int(a_stream.get("channels", 0)) if a_stream else 0,
        "a_codec": a_stream.get("codec_name"),
        "duration": round(float(fmt.get("duration", 0.0)), 3),
    }
    return summary


def _extract_mid_frame_luma(mp4_path: Path, out_png: Path, timestamp_sec: float = 3.0) -> float:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            str(timestamp_sec),
            "-i",
            mp4_path.as_posix(),
            "-frames:v",
            "1",
            out_png.as_posix(),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    with Image.open(out_png) as img:
        return round(float(ImageStat.Stat(img.convert("L")).mean[0]), 3)


def test_e2e_cartoon3d_smoke() -> None:
    work_dir = REPO_ROOT / "projects" / "_e2e_smoke_tmp" / f"c3d_{uuid.uuid4().hex[:8]}"
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        words_s1 = _make_words("Xin chào các bạn hôm nay", 0.0, 2.8)
        words_s2 = _make_words("Cùng khám phá câu chuyện mới", 3.2, 5.8)
        all_words = words_s1 + words_s2

        base_character = {
            "id": "narrator",
            "name": "Minh",
            "silhouette": "chibi",
            "skinColor": "#fcd5b5",
            "hairColor": "#1f2937",
            "hairStyle": "short",
            "outfitPrimary": "#2563eb",
            "outfitSecondary": "#f59e0b",
            "paperEdgeColor": "#ffffff",
            "paperEdgeWidth": 10,
            "position": [0, 0.15, 0.2],
            "scale": 1.0,
        }

        spec1 = {
            "comp": "DioramaShort",
            "durationInFrames": 90,
            "fps": 30,
            "palette": {
                "background": "#1e293b",
                "floor": "#d6c7b2",
                "wall": "#475569",
                "accent": "#f97316",
                "primary": "#2563eb",
                "secondary": "#f59e0b",
                "ink": "#0f172a",
            },
            "lighting": {
                "ambientIntensity": 0.45,
                "keyIntensity": 3.2,
                "keyPosition": [4.0, 6.5, 4.5],
                "keyColor": "#fff7ed",
                "rimIntensity": 2.2,
                "rimColor": "#93c5fd",
                "rimPosition": [-3.5, 4.0, -3.0],
                "shadowEnabled": True,
            },
            "camera": {"position": [0, 0.9, 2.2], "fov": 64, "center": [0.44, 0.44]},
            "layers": {
                "background": {"primitive": "backdrop", "color": "#334155", "scale": 2.4, "position": [0, 0, -2.2]},
                "midground": {"primitive": "arch", "color": "#64748b", "scale": 1.15, "position": [0, 0, -0.8]},
                "foreground": {"primitive": "desk", "color": "#92400e", "scale": 1.1, "position": [0, -0.3, 1.0]},
            },
            "hero_prop": {"type": "box", "color": "#f97316", "position": [-0.75, -0.15, 0.6], "scale": 1.5},
            "character_bible": {**base_character, "expression": "happy", "prop": "book", "scale": 2.3},
            "beats": [{"start_sec": 0.0, "end_sec": 3.0, "action": "talk", "expression": "happy"}],
        }
        spec2 = {
            "comp": "DioramaShort",
            "durationInFrames": 90,
            "fps": 30,
            "palette": {
                "background": "#1e293b",
                "floor": "#d6c7b2",
                "wall": "#475569",
                "accent": "#2563eb",
                "primary": "#2563eb",
                "secondary": "#f59e0b",
                "ink": "#0f172a",
            },
            "lighting": {
                "ambientIntensity": 0.45,
                "keyIntensity": 3.2,
                "keyPosition": [4.0, 6.5, 4.5],
                "keyColor": "#fff7ed",
                "rimIntensity": 2.2,
                "rimColor": "#93c5fd",
                "rimPosition": [-3.5, 4.0, -3.0],
                "shadowEnabled": True,
            },
            "camera": {"position": [0, 0.9, 2.2], "fov": 64, "center": [0.44, 0.44]},
            "layers": {
                "background": {"primitive": "backdrop", "color": "#334155", "scale": 2.4, "position": [0, 0, -2.2]},
                "midground": {"primitive": "pillars", "color": "#64748b", "scale": 1.15, "position": [0, 0, -0.8]},
                "foreground": {"primitive": "bench", "color": "#92400e", "scale": 1.1, "position": [0, -0.3, 1.0]},
            },
            "hero_prop": {"type": "lantern", "color": "#2563eb", "position": [-0.75, -0.15, 0.6], "scale": 1.5},
            "character_bible": {**base_character, "expression": "surprised", "prop": "pointer", "scale": 2.3},
            "beats": [{"start_sec": 0.0, "end_sec": 3.0, "action": "point", "expression": "surprised"}],
        }

        renderer = Cartoon3DRenderer()
        scene0 = work_dir / "scene_000.mp4"
        scene1 = work_dir / "scene_001.mp4"

        res1 = renderer.execute(
            {
                "mode": "render_scene",
                "scene_spec": spec1,
                "words": all_words,
                "scene_start_sec": 0.0,
                "gl": "angle",
                "still_frame": 15,
                "work_dir": str(work_dir / "s1"),
                "output_path": str(scene0),
            }
        )
        assert scene0.is_file(), f"Scene 1 render failed (no MP4): {res1.error}"
        assert res1.data["qa"]["mean_luma"] >= 5.0, f"Scene 1 black frame: {res1.data['qa']}"
        assert res1.data["qa"]["luma_contrast"] >= 20.0, f"Scene 1 low contrast: {res1.data['qa']}"
        if not res1.success:
            print(f"\n[E2E cartoon-3d] scene_000 QA note: {res1.error} (qa={res1.data['qa']})")

        res2 = renderer.execute(
            {
                "mode": "render_scene",
                "scene_spec": spec2,
                "words": all_words,
                "scene_start_sec": 3.0,
                "gl": "angle",
                "still_frame": 15,
                "work_dir": str(work_dir / "s2"),
                "output_path": str(scene1),
            }
        )
        assert scene1.is_file(), f"Scene 2 render failed (no MP4): {res2.error}"
        assert res2.data["qa"]["mean_luma"] >= 5.0, f"Scene 2 black frame: {res2.data['qa']}"
        assert res2.data["qa"]["luma_contrast"] >= 20.0, f"Scene 2 low contrast: {res2.data['qa']}"
        if not res2.success:
            print(f"\n[E2E cartoon-3d] scene_001 QA note: {res2.error} (qa={res2.data['qa']})")

        concat_mp4 = work_dir / "video_concat.mp4"
        concat_scenes_safe([scene0, scene1], concat_mp4)

        voice_wav = _make_tone_wav(work_dir / "voice.wav", 6.0, 440.0)
        bgm_wav = _make_tone_wav(work_dir / "bgm.wav", 6.0, 220.0)
        mixed_m4a = mix_short_audio(
            total_duration=6.0,
            output_path=work_dir / "mixed.m4a",
            bgm_path=bgm_wav,
            voice_path=voice_wav,
        )

        final_mp4 = work_dir / "final_cartoon3d.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                concat_mp4.as_posix(),
                "-i",
                mixed_m4a.as_posix(),
                "-c:v",
                "copy",
                "-c:a",
                "copy",
                "-shortest",
                final_mp4.as_posix(),
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        probe = _probe_media(final_mp4)
        mean_luma = _extract_mid_frame_luma(final_mp4, work_dir / "mid_c3d.png", timestamp_sec=3.0)
        print(f"\n[E2E cartoon-3d] ffprobe={json.dumps(probe)} mean_luma={mean_luma}")

        assert probe["width"] == 1080
        assert probe["height"] == 1920
        assert probe["fps"] == 30.0
        assert probe["pix_fmt"] == "yuv420p"
        assert probe["sample_rate"] == 48000
        assert probe["channels"] == 2
        assert probe["duration"] > 4.0
        assert mean_luma >= 5.0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def test_e2e_hybrid2d_smoke() -> None:
    work_dir = REPO_ROOT / "projects" / "_e2e_smoke_tmp" / f"h2d_{uuid.uuid4().hex[:8]}"
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        png_path = _make_synthetic_png(work_dir / "scene_000.png")
        clip_path = _make_synthetic_mp4(work_dir / "scene_001.mp4", duration_sec=3.0)
        voice_wav = _make_tone_wav(work_dir / "voice.wav", 6.0, 440.0)
        bgm_wav = _make_tone_wav(work_dir / "bgm.wav", 6.0, 220.0)
        mixed_m4a = mix_short_audio(
            total_duration=6.0,
            output_path=work_dir / "mixed.m4a",
            bgm_path=bgm_wav,
            voice_path=voice_wav,
        )

        scenes = [
            {
                "kind": "image",
                "file": str(png_path),
                "start_sec": 0.0,
                "duration_sec": 3.0,
                "zoom": 1.08,
            },
            {
                "kind": "video",
                "file": str(clip_path),
                "start_sec": 3.0,
                "duration_sec": 3.0,
            },
        ]
        words = _make_words("Xin chào các bạn hôm nay", 0.2, 2.8) + _make_words(
            "Cùng khám phá câu chuyện mới", 3.2, 5.8
        )

        final_mp4 = work_dir / "final_hybrid2d.mp4"
        res = StoryShortRenderer().execute(
            {
                "scenes": scenes,
                "words": words,
                "audio_path": str(mixed_m4a),
                "captions_enabled": True,
                "fps": 30,
                "work_dir": str(work_dir),
                "output_path": str(final_mp4),
            }
        )
        assert res.success, f"StoryShort916 render failed: {res.error}"

        probe = _probe_media(final_mp4)
        mean_luma = _extract_mid_frame_luma(final_mp4, work_dir / "mid_h2d.png", timestamp_sec=3.0)
        print(f"\n[E2E hybrid-2d] ffprobe={json.dumps(probe)} mean_luma={mean_luma}")

        assert probe["width"] == 1080
        assert probe["height"] == 1920
        assert probe["fps"] == 30.0
        assert probe["sample_rate"] == 48000
        assert probe["channels"] == 2
        assert probe["duration"] > 4.0
        assert mean_luma >= 5.0
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
