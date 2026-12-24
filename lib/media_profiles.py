"""Internal media profile constants and render-profile helpers.

Defines platform-specific media profiles (resolution, aspect ratio, codec, etc.)
so the composer and publisher agents can format output correctly.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Optional


class AspectRatio(str, Enum):
    LANDSCAPE_16_9 = "16:9"
    PORTRAIT_9_16 = "9:16"
    SQUARE_1_1 = "1:1"
    CINEMATIC_21_9 = "21:9"
    STANDARD_4_3 = "4:3"


@dataclass(frozen=True)
class MediaProfile:
    """A named render profile for a target platform/format.

    ``fps`` is the platform's highest useful rate, not a rate to force:
    footage shot below it keeps its own rate (see ``delivery_fps``).
    """
    name: str
    width: int
    height: int
    aspect_ratio: AspectRatio
    fps: int
    codec: str
    audio_codec: str
    crf: int
    pixel_format: str = "yuv420p"
    max_file_size_mb: Optional[float] = None
    max_duration_seconds: Optional[float] = None
    caption_format: str = "srt"
    notes: str = ""


# ---- Platform profiles ----

YOUTUBE_LANDSCAPE = MediaProfile(
    name="youtube_landscape",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=18,
    caption_format="srt",
    notes="YouTube standard HD upload",
)

YOUTUBE_4K = MediaProfile(
    name="youtube_4k",
    width=3840, height=2160,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=18,
    caption_format="srt",
    notes="YouTube 4K upload",
)

YOUTUBE_SHORTS = MediaProfile(
    name="youtube_shorts",
    width=1080, height=1920,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_duration_seconds=60,
    caption_format="srt",
    notes="YouTube Shorts (max 60s, vertical)",
)

INSTAGRAM_REELS = MediaProfile(
    name="instagram_reels",
    width=1080, height=1920,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=250,
    max_duration_seconds=90,
    caption_format="srt",
    notes="Instagram Reels (max 90s, vertical)",
)

INSTAGRAM_FEED = MediaProfile(
    name="instagram_feed",
    width=1080, height=1080,
    aspect_ratio=AspectRatio.SQUARE_1_1,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=250,
    max_duration_seconds=60,
    notes="Instagram feed video (square)",
)

TIKTOK = MediaProfile(
    name="tiktok",
    width=1080, height=1920,
    aspect_ratio=AspectRatio.PORTRAIT_9_16,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=287,
    max_duration_seconds=600,
    caption_format="srt",
    notes="TikTok (max 10min, vertical preferred)",
)

LINKEDIN = MediaProfile(
    name="linkedin",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=20,
    max_file_size_mb=5120,
    max_duration_seconds=600,
    caption_format="srt",
    notes="LinkedIn video (landscape preferred, max 10min)",
)

CINEMATIC = MediaProfile(
    name="cinematic",
    width=2560, height=1080,
    aspect_ratio=AspectRatio.CINEMATIC_21_9,
    fps=24, codec="libx264", audio_codec="aac", crf=16,
    notes="Cinematic ultra-wide format",
)

GENERIC_HD = MediaProfile(
    name="generic_hd",
    width=1920, height=1080,
    aspect_ratio=AspectRatio.LANDSCAPE_16_9,
    fps=30, codec="libx264", audio_codec="aac", crf=23,
    caption_format="srt",
    notes="Generic HD output (no platform-specific constraints)",
)


# ---- Profile registry ----

ALL_PROFILES: dict[str, MediaProfile] = {
    p.name: p for p in [
        YOUTUBE_LANDSCAPE, YOUTUBE_4K, YOUTUBE_SHORTS,
        INSTAGRAM_REELS, INSTAGRAM_FEED,
        TIKTOK, LINKEDIN, CINEMATIC, GENERIC_HD,
    ]
}


def get_profile(name: str) -> MediaProfile:
    """Get a media profile by name."""
    if name not in ALL_PROFILES:
        available = ", ".join(ALL_PROFILES.keys())
        raise ValueError(f"Unknown profile {name!r}. Available: {available}")
    return ALL_PROFILES[name]


def get_profiles_for_platform(platform: str) -> list[MediaProfile]:
    """Get all profiles matching a platform prefix."""
    return [p for name, p in ALL_PROFILES.items() if name.startswith(platform)]


def ffmpeg_output_args(
    profile: MediaProfile, source_fps: Optional[Fraction] = None,
) -> list[str]:
    """Generate FFmpeg output arguments for a media profile.

    ``source_fps`` keeps footage at its own rate up to the profile's cap.
    """
    args = [
        "-c:v", profile.codec,
        "-c:a", profile.audio_codec,
        "-crf", str(profile.crf),
        "-pix_fmt", profile.pixel_format,
        *BT709_TAG_ARGS,
        "-movflags", "+faststart",
        "-r", format_rate(delivery_fps(profile, source_fps)),
        "-vf", f"scale={profile.width}:{profile.height}",
    ]
    return args


# ---- Frame rate ----

def parse_frame_rate(value: Any) -> Optional[Fraction]:
    """Parse an ffprobe rate such as ``24/1`` or ``30000/1001``; None if unusable."""
    try:
        rate = Fraction(str(value))
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return rate if rate > 0 else None


def format_rate(rate: Fraction) -> str:
    """Exact FFmpeg spelling of a rate: ``24`` or ``30000/1001``."""
    return str(rate.numerator) if rate.denominator == 1 else f"{rate.numerator}/{rate.denominator}"


def delivery_fps(profile: MediaProfile, source_fps: Optional[Fraction]) -> Fraction:
    """Rate to deliver: the source's own up to the profile cap.

    Above the cap, divide by the smallest whole number that fits, so frames
    are dropped evenly (60 -> 30, 50 -> 25, 120 -> 30). Unknown source: the
    profile rate.
    """
    cap = Fraction(profile.fps)
    if source_fps is None or source_fps <= 0:
        return cap
    divisor = 1
    while source_fps / divisor > cap * Fraction(1001, 1000):
        divisor += 1
    return source_fps / divisor


def source_frame_rate(stream: Optional[dict]) -> Optional[Fraction]:
    """Frame rate of an ffprobe video stream.

    ``r_frame_rate`` is exact for constant-rate footage. Phones writing
    variable-rate files can report a timebase-like value there (e.g. 600/1),
    so fall back to the average when it is missing or implausibly higher.
    """
    if not stream:
        return None
    real = parse_frame_rate(stream.get("r_frame_rate"))
    average = parse_frame_rate(stream.get("avg_frame_rate"))
    if real is None or (average is not None and real > average * Fraction(3, 2)):
        return average
    return real


# ---- Colour ----

BT709_TAG_ARGS = [
    "-colorspace", "bt709",
    "-color_primaries", "bt709",
    "-color_trc", "bt709",
    "-color_range", "tv",
]

# Through 16-bit RGB: swscale does not change the matrix in a direct
# YUV-to-YUV conversion. ``auto`` reads the frame's own tags; untagged frames
# are taken as BT.601, which is how FFmpeg itself encodes RGB to YUV.
_TO_BT709 = (
    "scale=in_color_matrix=auto:in_range=auto,format=rgb48le,"
    "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
)
# Recent FFmpeg takes the encoder's colour tags from the frames, ignoring
# -color_trc/-color_primaries when the frames say "unknown": tag the frames.
_TAG_BT709 = "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"


def probe_video_stream(path: str | Path) -> Optional[dict]:
    """First video stream's rate and colour fields from ffprobe; None if unreadable."""
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries",
                "stream=pix_fmt,r_frame_rate,avg_frame_rate,color_range,"
                "color_space,color_transfer,color_primaries",
                "-of", "json", str(path),
            ],
            capture_output=True, text=True, timeout=30, check=False,
        )
        streams = json.loads(result.stdout or "{}").get("streams") or []
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return streams[0] if result.returncode == 0 and streams else None


def is_bt709_limited(stream: Optional[dict]) -> bool:
    """True when the pixels are already BT.709 limited range 8-bit 4:2:0."""
    return bool(stream) and (
        stream.get("pix_fmt") == "yuv420p"
        and stream.get("color_space") == "bt709"
        and stream.get("color_range") in ("tv", None, "unknown")
    )


def bt709_video_filter(stream: Optional[dict]) -> str:
    """Filter giving tagged yuv420p BT.709 limited range, converting only if needed."""
    convert = "format=yuv420p" if is_bt709_limited(stream) else _TO_BT709
    return f"{convert},{_TAG_BT709}"


def is_bt709_delivery(stream: Optional[dict]) -> bool:
    """True when the file is already yuv420p BT.709 limited range with full tags."""
    return is_bt709_limited(stream) and all(
        stream.get(key) == value for key, value in (
            ("color_range", "tv"), ("color_transfer", "bt709"), ("color_primaries", "bt709"),
        )
    )


def deliver_bt709_in_place(
    path: str | Path, run: Callable[[list[str]], Any], crf: int = 18,
    audio_from: str | Path | None = None,
) -> bool:
    """Rewrite a rendered video in place as tagged BT.709 when it is not already.

    ``run`` executes the FFmpeg command (a tool's ``run_command``).
    ``audio_from`` replaces the render's sound with that file's, stream-copied
    (Remotion re-encodes a video's sound two AAC frames late). Returns True
    when the picture was converted. A file ffprobe cannot read is left alone
    for the caller's own output checks.
    """
    path = Path(path)
    stream = probe_video_stream(path)
    if stream is None or (is_bt709_delivery(stream) and audio_from is None):
        return False
    tmp = path.with_name(f".{path.stem}.bt709-{secrets.token_hex(4)}{path.suffix}")
    try:
        run(bt709_delivery_command(path, tmp, stream, crf=crf, audio_from=audio_from))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return not is_bt709_delivery(stream)


def bt709_delivery_command(
    input_path: str | Path, output_path: str | Path,
    stream: Optional[dict], crf: int = 18, preset: str = "medium",
    audio_from: str | Path | None = None,
) -> list[str]:
    """FFmpeg command giving tagged BT.709 picture, audio stream-copied.

    The picture is re-encoded only when it is not BT.709 already; the audio
    comes from ``audio_from`` when given, else from the input.
    """
    cmd = ["ffmpeg", "-y", "-i", str(input_path)]
    if audio_from is not None:
        cmd += ["-i", str(audio_from)]
    cmd += ["-map", "0:v:0", "-map", "1:a?" if audio_from is not None else "0:a?"]
    if is_bt709_delivery(stream):
        cmd += ["-c:v", "copy"]
    else:
        cmd += [
            "-vf", bt709_video_filter(stream),
            "-c:v", "libx264", "-crf", str(crf), "-preset", preset,
            "-pix_fmt", "yuv420p", *BT709_TAG_ARGS,
        ]
    return cmd + ["-c:a", "copy", "-movflags", "+faststart", str(output_path)]
