"""Small, locally synthesized scene cues for the Stickman Autopilot track."""

from __future__ import annotations

import math
import random
import struct
import subprocess
import wave
from pathlib import Path


RATE = 22050


def _kind(cue: str) -> str:
    value = (cue or "").lower()
    if any(word in value for word in ("whoosh", "swoosh", "lia", "quét", "bay", "chạy", "lướt")):
        return "whoosh"
    if any(word in value for word in ("impact", "thud", "va", "đập", "rơi", "đóng", "mạnh")):
        return "impact"
    if any(word in value for word in ("chime", "bell", "chuông", "thành công", "mở ra", "sáng")):
        return "chime"
    if any(word in value for word in ("pop", "xuất hiện", "bật", "nhấn", "chỉ")):
        return "pop"
    return "soft_tick"


def _samples(kind: str, seconds: float, seed: int) -> list[float]:
    count = max(1, int(RATE * seconds))
    rng = random.Random(seed)
    values = []
    for i in range(count):
        t = i / RATE
        p = i / count
        if kind == "whoosh":
            env = math.sin(math.pi * p) ** 1.7
            value = (rng.random() * 2 - 1) * env * 0.34 + math.sin(2 * math.pi * (170 + 120 * p) * t) * env * 0.16
        elif kind == "impact":
            env = math.exp(-10 * p)
            value = math.sin(2 * math.pi * (92 - 28 * p) * t) * env * 0.48
        elif kind == "chime":
            env = math.exp(-5 * p)
            value = (math.sin(2 * math.pi * 880 * t) * 0.22 + math.sin(2 * math.pi * 1320 * t) * 0.12) * env
        elif kind == "pop":
            env = math.exp(-12 * p)
            value = math.sin(2 * math.pi * (680 - 300 * p) * t) * env * 0.3
        else:
            env = math.exp(-16 * p)
            value = math.sin(2 * math.pi * 540 * t) * env * 0.17
        values.append(value)
    return values


def make_track(scenes: list[dict], duration_s: int, path: Path) -> int:
    """Create a quiet, scene-synchronized cue bed; returns cue count."""
    total = max(1, int(duration_s * RATE))
    track = [0.0] * total
    position = 0.0
    count = 0
    for index, scene in enumerate(scenes):
        cue = str(scene.get("sfx") or scene.get("action") or "soft tick")
        kind = _kind(cue)
        start = min(total, int((position + min(0.35, float(scene.get("duration", 1)) * 0.15)) * RATE))
        clip = _samples(kind, 0.42 if kind == "whoosh" else 0.28, index + len(cue))
        for offset, value in enumerate(clip):
            at = start + offset
            if at >= total:
                break
            track[at] += value
        count += 1
        position += max(0.1, float(scene.get("duration", 1) or 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(b"".join(struct.pack("<h", int(max(-0.92, min(0.92, sample)) * 32767)) for sample in track))
    return count


def mix_with_voice(voice_path: Path, effects_path: Path, output_path: Path, duration_s: int) -> None:
    """Mix quiet scene cues under the original narration without retiming it."""
    command = [
        "ffmpeg", "-y", "-i", str(voice_path), "-i", str(effects_path),
        "-filter_complex", "[1:a]volume=0.22[fx];[0:a][fx]amix=inputs=2:duration=first:normalize=0[a]",
        "-map", "[a]", "-c:a", "libmp3lame", "-q:a", "3", "-t", str(max(1, duration_s)), str(output_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"Không trộn được hiệu ứng âm thanh: {result.stderr[-600:]}")
