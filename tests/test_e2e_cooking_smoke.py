"""End-to-end smoke test for the cooking ASMR post-production pipeline.

Exercises the real FFmpeg, FFprobe, and Remotion (`CookingShort916`) toolchain
end-to-end using synthetic local media (no network calls, no live muse2api):
1. Synthetic muse-video clips (720x1280 @ 24fps, 3s with audio), 2s BGM, 1s SFX.
2. `prepare_cooking_timeline()` -> 1080x1920 @ 30fps `edited.mp4` + `base_audio.wav`.
3. `mix_cooking_audio()` -> 48kHz stereo `mixed.m4a` (BGM loop + SFX + base audio).
4. FFmpeg mux -> `muxed.mp4`.
5. `render_cooking_overlay()` in both `"none"` and `"vi"` modes + `ffprobe` checks
   + clean `remotion-composer/public/_staging/` verification.
6. `metadata.json` generation & UTF-8 schema validation.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from lib.paths import REPO_ROOT
from tools.audio.cooking_audio_mixer import mix_cooking_audio
from tools.video.cooking_editor import prepare_cooking_timeline
from tools.video.remotion_overlay import render_cooking_overlay


def _make_synthetic_clip(path: Path, seconds: float, freq: int, color: str) -> None:
    """Create a synthetic 720x1280 @ 24fps MP4 clip with AAC audio mimicking muse-video."""
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=720x1280:r=24:d={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={seconds}",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def _make_synthetic_audio(path: Path, seconds: float, freq: int) -> None:
    """Create a synthetic mono WAV/MP3 tone for BGM or SFX."""
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={seconds}",
            "-ar",
            "44100",
            "-ac",
            "1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def _probe_media(path: Path) -> dict[str, Any]:
    """Run ffprobe on a media file and return parsed JSON."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(proc.stdout or "{}")


def _assert_final_render_specs(path: Path, expected_duration: float = 5.0) -> dict[str, Any]:
    """Assert final video meets 1080x1920 @ 30fps, 48kHz stereo audio, and expected duration."""
    assert path.is_file(), f"Missing rendered output: {path}"
    assert path.stat().st_size > 0, f"Empty rendered output: {path}"

    info = _probe_media(path)
    streams = info.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

    assert video is not None, f"{path.name}: missing video stream"
    assert int(video["width"]) == 1080, f"{path.name}: expected width 1080, got {video.get('width')}"
    assert int(video["height"]) == 1920, f"{path.name}: expected height 1920, got {video.get('height')}"
    assert video.get("r_frame_rate") == "30/1", (
        f"{path.name}: expected r_frame_rate '30/1', got {video.get('r_frame_rate')!r}"
    )
    assert video.get("avg_frame_rate") == "30/1", (
        f"{path.name}: expected avg_frame_rate '30/1', got {video.get('avg_frame_rate')!r}"
    )

    assert audio is not None, f"{path.name}: missing audio stream"
    assert int(audio["sample_rate"]) == 48000, (
        f"{path.name}: expected audio sample_rate 48000, got {audio.get('sample_rate')!r}"
    )
    assert int(audio["channels"]) == 2, (
        f"{path.name}: expected 2 audio channels (stereo), got {audio.get('channels')!r}"
    )

    raw_duration = (info.get("format") or {}).get("duration") or video.get("duration")
    assert raw_duration is not None, f"{path.name}: missing duration"
    actual_duration = float(raw_duration)
    assert abs(actual_duration - expected_duration) <= 0.2, (
        f"{path.name}: expected duration {expected_duration}±0.2s, got {actual_duration:.3f}s"
    )
    return info


def test_e2e_cooking_pipeline_smoke(tmp_path: Path) -> None:
    """Run full edit -> audio mix -> mux -> Remotion (none & vi) -> metadata.json smoke flow."""
    # 1. Generate synthetic muse-video source clips (720x1280 @ 24fps, 3s), 2s BGM, 1s SFX.
    sources_dir = tmp_path / "sources"
    sfx_root = tmp_path / "sfx"
    work_dir = tmp_path / "work"
    out_dir = tmp_path / "output"
    for d in (sources_dir, sfx_root, work_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)

    clip_1 = sources_dir / "clip_01.mp4"
    clip_2 = sources_dir / "clip_02.mp4"
    bgm_path = sources_dir / "bgm.wav"
    sfx_path = sfx_root / "sizzle.wav"

    _make_synthetic_clip(clip_1, seconds=3.0, freq=520, color="darkorange")
    _make_synthetic_clip(clip_2, seconds=3.0, freq=660, color="gold")
    _make_synthetic_audio(bgm_path, seconds=2.0, freq=220)
    _make_synthetic_audio(sfx_path, seconds=1.0, freq=880)

    # 2. Run prepare_cooking_timeline() -> edited.mp4 (5.0s, 1080x1920 @ 30fps) + base_audio.wav.
    edited_video = work_dir / "edited.mp4"
    base_audio = work_dir / "base_audio.wav"
    timeline_res = prepare_cooking_timeline(
        clips=[
            {"path": clip_1, "duration_sec": 2.5, "keep_clip_audio": True},
            {"path": clip_2, "duration_sec": 2.5, "keep_clip_audio": False},
        ],
        output_video_path=edited_video,
        output_base_audio_path=base_audio,
        target_fps=30,
    )
    assert timeline_res["total_duration"] == 5.0
    assert timeline_res["fps"] == 30
    assert edited_video.is_file()
    assert base_audio.is_file()

    edited_probe = _probe_media(edited_video)
    edited_streams = edited_probe.get("streams") or []
    edited_v = next((s for s in edited_streams if s.get("codec_type") == "video"), None)
    assert edited_v is not None
    assert int(edited_v["width"]) == 1080 and int(edited_v["height"]) == 1920
    assert edited_v.get("r_frame_rate") == "30/1"
    assert not any(s.get("codec_type") == "audio" for s in edited_streams)
    assert abs(float(edited_probe["format"]["duration"]) - 5.0) <= 0.2

    # 3. Run mix_cooking_audio() -> mixed.m4a (5.0s, BGM loop + sizzle SFX at 1.0s + base audio).
    mixed_audio = work_dir / "mixed.m4a"
    mixed_out = mix_cooking_audio(
        total_duration=5.0,
        bgm_path=bgm_path,
        sfx_cues=[{"action": "sizzle", "start_sec": 1.0, "gain_db": 0.0}],
        sfx_root=sfx_root,
        output_path=mixed_audio,
        base_audio_path=base_audio,
        keep_clip_audio=True,
        strict_sfx=True,
    )
    assert mixed_out == mixed_audio and mixed_audio.is_file()

    # 4. Mux edited.mp4 + mixed.m4a -> muxed.mp4.
    muxed_video = work_dir / "muxed.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(edited_video),
            "-i",
            str(mixed_audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-shortest",
            str(muxed_video),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert muxed_video.is_file()

    # 5. Render overlays in both 'none' and 'vi' (real npx remotion render) modes.
    scenes = [
        {
            "scene_id": "scene_01",
            "start_sec": 0.0,
            "duration_sec": 2.5,
            "step_label": "Phi thơm tỏi băm",
            "ingredients": ["2 muỗng nước mắm"],
        },
        {
            "scene_id": "scene_02",
            "start_sec": 2.5,
            "duration_sec": 2.5,
            "step_label": "Đổ trứng đánh tan",
            "ingredients": ["3 quả trứng gà"],
        },
    ]

    final_none = out_dir / "final_none.mp4"
    render_cooking_overlay(
        video_path=muxed_video,
        scenes=scenes,
        text_overlay_mode="none",
        output_path=final_none,
        fps=30,
    )
    _assert_final_render_specs(final_none, expected_duration=5.0)

    final_vi = out_dir / "final_vi.mp4"
    render_cooking_overlay(
        video_path=muxed_video,
        scenes=scenes,
        text_overlay_mode="vi",
        output_path=final_vi,
        fps=30,
    )
    vi_probe = _assert_final_render_specs(final_vi, expected_duration=5.0)

    staging_dir = REPO_ROOT / "remotion-composer" / "public" / "_staging"
    remaining_staged = list(staging_dir.glob("*")) if staging_dir.exists() else []
    assert remaining_staged == [], f"_staging directory was not cleaned up: {remaining_staged}"

    # 6. Write and validate UTF-8 metadata.json for Phase 2 (youtube-agent-skills).
    rendered_duration = round(float(vi_probe["format"]["duration"]), 2)
    metadata_payload = {
        "title_candidates": [
            "Trứng Chiên Nước Mắm Thơm Lừng Chỉ 5 Phút #Shorts",
            "Bí Quyết Phi Thơm Tỏi Băm Với Trứng Gà ASMR",
            "Món Ngon Mỗi Ngày: Trứng Chiên Nước Mắm Đậm Đà",
        ],
        "dish_name": "Trứng chiên nước mắm",
        "ingredients": ["2 muỗng nước mắm", "3 quả trứng gà"],
        "text_overlay_mode": "vi",
        "duration_sec": rendered_duration,
        "scenes": scenes,
    }
    metadata_path = out_dir / "metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as handle:
        json.dump(metadata_payload, handle, ensure_ascii=False, indent=2)

    raw_text = metadata_path.read_text(encoding="utf-8")
    assert raw_text.strip(), "metadata.json must be non-empty"
    assert "Phi thơm tỏi băm" in raw_text and "\\u" not in raw_text

    parsed = json.loads(raw_text)
    required_keys = {
        "title_candidates",
        "dish_name",
        "ingredients",
        "text_overlay_mode",
        "duration_sec",
        "scenes",
    }
    assert required_keys.issubset(parsed.keys())
    assert isinstance(parsed["title_candidates"], list) and len(parsed["title_candidates"]) >= 1
    assert all(isinstance(t, str) and t.strip() for t in parsed["title_candidates"])
    assert isinstance(parsed["dish_name"], str) and parsed["dish_name"].strip()
    assert isinstance(parsed["ingredients"], list) and len(parsed["ingredients"]) >= 1
    assert all(isinstance(i, str) and i.strip() for i in parsed["ingredients"])
    assert parsed["text_overlay_mode"] in ("vi", "en", "none")
    assert isinstance(parsed["duration_sec"], (int, float)) and parsed["duration_sec"] > 0
    assert isinstance(parsed["scenes"], list) and len(parsed["scenes"]) == 2
    for scene in parsed["scenes"]:
        assert isinstance(scene["scene_id"], str) and scene["scene_id"]
        assert isinstance(scene["start_sec"], (int, float))
        assert isinstance(scene["duration_sec"], (int, float)) and scene["duration_sec"] > 0
        assert isinstance(scene["step_label"], str) and scene["step_label"].strip()
        assert isinstance(scene["ingredients"], list)
