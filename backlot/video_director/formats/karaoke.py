"""Karaoke subtitle + audio generation helpers.

Provides:
- ASS subtitle file generation from dialogue list
- FFmpeg mux: video frames + audio + subtitle -> MP4
"""

from __future__ import annotations

import subprocess
from pathlib import Path

# ASS format constants
ASS_HEADER = """[Script Info]
Title: Karaoke Subtitles
ScriptType: v4.00+
WrapStyle: 0
PlayResX: 1280
PlayResY: 720
YCbCr Matrix: TV.601
V4 styles: {num_styles}
\"\"\"
[AVISettings]
UpscaleMode: 2
Video Render Mode: 10
\"\"\"
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Encoding, Text
"""

# ASS style definition
ASS_STYLE = """[V4 Styles]
Format: Name, Fontsize, PrimaryColour, SecondaryColour, TertiaryColour, BackColour, FontName, Shadow, Alignment, EdgeStyle, Outline, ShadowColour, BalloonAlign, TextAlign, MarginL, MarginR, MarginV, Encoding
Style: Karaoke, 28, &H00FFFFFF, &H000000FF, &H00000000, &H80000000, Arial, 0, 2, 1, 1, &H00000000, 2, 2, 50, 50, 50, 1"""


def generate_ass_subtitle(
    scenes: list[dict],
    output_path: str | Path,
    fps: int = 10,
    font_size: int = 28,
) -> str:
    """Generate ASS subtitle file from dialogue scenes.

    Args:
        scenes: list of {action, dialogue, duration}
        output_path: path to write the ASS file
        fps: frame rate for timing
        font_size: subtitle font size

    Returns:
        Path to the generated ASS file
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    # Count distinct styles
    num_styles = 1

    with open(out, "w", encoding="utf-8") as f:
        f.write(ASS_HEADER.format(num_styles=num_styles))
        f.write(ASS_STYLE)
        # Calculate timing (start/end times in centiseconds)
        cumulative = 0.0
        for idx, scene in enumerate(scenes):
            dialogue = scene.get("dialogue", "").strip()
            if not dialogue:
                continue
            duration = float(scene.get("duration", 2.0)) or 2.0
            start_s = cumulative
            end_s = cumulative + duration

            # Convert to centiseconds (ASS format uses centiseconds)
            start_cs = int(round(start_s * 100))
            end_cs = int(round(end_s * 100))

            # Scene index for reference
            line_num = idx + 1

            f.write(
                f"Dialogue: 0,{start_cs:07d},{end_cs:07d},Karaoke,Primus,"
                f"100,100,100,0,{escape_ass_text(dialogue)})\\N"
            )
            cumulative = end_s

    return str(out)


def escape_ass_text(text: str) -> str:
    """Escape special characters for ASS format."""
    text = text.replace("\\\\", "\\\\\\\\")
    text = text.replace("\\n", "\\\\n")
    text = text.replace("\\", "\\\\")
    return text


def ffmpeg_karaoke_mux(
    frame_pattern: str,
    audio_path: str,
    subtitle_path: str,
    output_path: str,
    duration_s: int,
) -> str:
    """Mux video frames + audio + subtitle into a single MP4.

    Uses FFmpeg to:
    1. Overlay the ASS subtitle on the video frames
    2. Add the audio track
    3. Output a single MP4 with faststart

    Args:
        frame_pattern: glob pattern for PNG frames
        audio_path: path to audio MP3
        subtitle_path: path to ASS subtitle file
        output_path: path to output MP4
        duration_s: duration in seconds

    Returns:
        ffmpeg stdout
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    cmd = [
        "ffmpeg",
        "-y",
        "-framerate", "10",
        "-i", str(frame_pattern),
        "-i", str(audio_path),
        "-vf", f"ass={subtitle_path}",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-c:a", "aac",
        "-b:a", "128k",
        "-t", str(duration_s),
        "-movflags", "+faststart",
        str(out),
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg karaoke mux failed: {proc.stderr[-800:]}")
    return proc.stdout


def ffmpeg_audio_mux(
    frame_pattern: str,
    audio_path: str,
    output_path: str,
    duration_s: int,
) -> str:
    """Simple mux: video frames + audio (no subtitles).

    Used when karaoke is disabled but audio is enabled.
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    cmd = [
        "ffmpeg",
        "-y",
        "-framerate", "10",
        "-i", str(frame_pattern),
        "-i", str(audio_path),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-c:a", "aac",
        "-b:a", "128k",
        "-t", str(duration_s),
        "-movflags", "+faststart",
        str(out),
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg audio mux failed: {proc.stderr[-800:]}")
    return proc.stdout
