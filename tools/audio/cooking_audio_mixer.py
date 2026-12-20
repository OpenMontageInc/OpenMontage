"""Two-branch FFmpeg audio mixer and mood-based BGM selector for cooking ASMR."""

from __future__ import annotations

import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Any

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

logger = logging.getLogger(__name__)

SUPPORTED_BGM_EXTENSIONS = (".mp3", ".wav", ".m4a")
SUPPORTED_SFX_EXTENSIONS = (".wav", ".mp3", ".m4a")


def select_bgm(mood: str, bgm_root: Path | str) -> Path:
    """Pick a deterministic local BGM track matching the requested mood directory."""
    root = Path(bgm_root)
    mood_dir = root / mood
    if not mood_dir.is_dir():
        raise FileNotFoundError(f"BGM mood directory not found: {mood_dir}")

    candidates = sorted(
        p
        for p in mood_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_BGM_EXTENSIONS
    )
    if not candidates:
        raise FileNotFoundError(
            f"No supported BGM tracks {SUPPORTED_BGM_EXTENSIONS} found in {mood_dir}"
        )
    return candidates[0]


def _resolve_sfx_file(action: str, sfx_root: Path) -> Path | None:
    """Resolve an SFX file for an action name under ``sfx_root``."""
    action_dir = sfx_root / action
    if action_dir.is_dir():
        candidates = sorted(
            p
            for p in action_dir.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_SFX_EXTENSIONS
        )
        if candidates:
            return candidates[0]

    for ext in SUPPORTED_SFX_EXTENSIONS:
        direct = sfx_root / f"{action}{ext}"
        if direct.is_file():
            return direct
    return None


def _resolve_sfx_cues(
    sfx_cues: list[dict[str, Any]],
    sfx_root: Path,
    strict_sfx: bool,
) -> list[dict[str, Any]]:
    """Resolve SFX cue files, warning or raising when an action is missing."""
    resolved: list[dict[str, Any]] = []
    for cue in sfx_cues:
        action = str(cue["action"])
        sfx_path = _resolve_sfx_file(action, sfx_root)
        if sfx_path is None:
            if strict_sfx:
                raise FileNotFoundError(
                    f"Missing SFX asset for action {action!r} in {sfx_root}"
                )
            logger.warning(
                "Missing SFX asset for action %r in %s; skipping cue", action, sfx_root
            )
            continue
        resolved.append(
            {
                "action": action,
                "path": sfx_path,
                "start_sec": max(0.0, float(cue.get("start_sec", 0.0))),
                "gain_db": float(cue.get("gain_db", 0.0)),
            }
        )
    return resolved


def _run_bgm_only_branch(
    bgm_path: Path,
    total_duration: float,
    output_path: Path,
) -> None:
    """Branch 1: loop BGM to total_duration with smooth fades, no sidechaincompress."""
    dur = f"{total_duration:.6f}"
    fade_in = min(0.5, total_duration * 0.1)
    fade_out = min(1.0, total_duration * 0.15)
    fade_out_start = max(0.0, total_duration - fade_out)

    filter_complex = (
        f"[0:a]atrim=0:{dur},asetpts=PTS-STARTPTS,"
        f"aresample=48000,aformat=channel_layouts=stereo,"
        f"afade=t=in:st=0:d={fade_in:.3f},"
        f"afade=t=out:st={fade_out_start:.3f}:d={fade_out:.3f}[aout]"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-stream_loop",
        "-1",
        "-i",
        str(bgm_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[aout]",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
    ]
    if output_path.suffix.lower() in (".m4a", ".mp4"):
        cmd.extend(["-movflags", "+faststart"])
    cmd.append(str(output_path))
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def _run_foreground_ducking_branch(
    bgm_path: Path,
    total_duration: float,
    resolved_sfx: list[dict[str, Any]],
    base_audio_path: Path | None,
    output_path: Path,
) -> None:
    """Branch 2: layer SFX + optional base audio as foreground, ducking BGM via sidechain."""
    dur = f"{total_duration:.6f}"
    cmd: list[str] = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(bgm_path)]
    filter_parts: list[str] = [
        f"[0:a]atrim=0:{dur},asetpts=PTS-STARTPTS,"
        f"aresample=48000,aformat=channel_layouts=stereo,volume=-10dB[bgm_base]"
    ]

    next_input = 1
    fg_labels: list[str] = []

    if base_audio_path is not None:
        cmd.extend(["-i", str(base_audio_path)])
        filter_parts.append(
            f"[{next_input}:a]atrim=0:{dur},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=channel_layouts=stereo,"
            f"apad=whole_dur={dur},atrim=0:{dur}[base_fg]"
        )
        fg_labels.append("[base_fg]")
        next_input += 1

    for idx, cue in enumerate(resolved_sfx):
        cmd.extend(["-i", str(cue["path"])])
        delay_ms = max(0, int(round(cue["start_sec"] * 1000)))
        gain_db = f"{cue['gain_db']:.2f}dB"
        label = f"[sfx_{idx}]"
        filter_parts.append(
            f"[{next_input}:a]aresample=48000,aformat=channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms},volume={gain_db},"
            f"apad=whole_dur={dur},atrim=0:{dur},asetpts=PTS-STARTPTS{label}"
        )
        fg_labels.append(label)
        next_input += 1

    if len(fg_labels) == 1:
        filter_parts.append(f"{fg_labels[0]}asplit=2[fg_main][fg_sc]")
    else:
        filter_parts.append(
            f"{''.join(fg_labels)}amix=inputs={len(fg_labels)}:duration=first:normalize=0,"
            f"asplit=2[fg_main][fg_sc]"
        )

    filter_parts.append(
        "[bgm_base][fg_sc]sidechaincompress="
        "threshold=0.02:ratio=8:attack=20:release=250:makeup=1[bgm_ducked]"
    )
    filter_parts.append(
        f"[bgm_ducked][fg_main]amix=inputs=2:duration=first:normalize=0,"
        f"atrim=0:{dur},asetpts=PTS-STARTPTS,"
        f"aresample=48000,aformat=channel_layouts=stereo[aout]"
    )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[aout]",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
    )
    if output_path.suffix.lower() in (".m4a", ".mp4"):
        cmd.extend(["-movflags", "+faststart"])
    cmd.append(str(output_path))
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def _probe_audio_metadata(output_path: Path) -> dict[str, Any]:
    """Probe mixed audio output with ffprobe and return parsed JSON."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(output_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(proc.stdout or "{}")


def _verify_mixed_audio(
    output_path: Path,
    expected_duration: float,
    tolerance_sec: float = 0.15,
) -> None:
    """Verify mixed output contains a 48kHz stereo audio stream matching expected duration."""
    info = _probe_audio_metadata(output_path)
    streams = info.get("streams") or []
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if audio is None:
        raise RuntimeError(f"Mixed audio output {output_path} has no audio stream")

    sample_rate = int(audio.get("sample_rate") or 0)
    channels = int(audio.get("channels") or 0)
    if sample_rate != 48000 or channels != 2:
        raise RuntimeError(
            f"Mixed audio output {output_path} expected 48000Hz/2ch, "
            f"got {sample_rate}Hz/{channels}ch"
        )

    raw_duration = (info.get("format") or {}).get("duration") or audio.get("duration")
    if raw_duration is None:
        raise RuntimeError(f"Mixed audio output {output_path} is missing duration metadata")
    actual_duration = float(raw_duration)
    if abs(actual_duration - expected_duration) > tolerance_sec:
        raise RuntimeError(
            f"Mixed audio output {output_path} duration mismatch: "
            f"expected {expected_duration:.3f}s (±{tolerance_sec:.2f}s), got {actual_duration:.3f}s"
        )


def mix_cooking_audio(
    total_duration: float,
    bgm_path: Path | str,
    sfx_cues: list[dict[str, Any]],
    sfx_root: Path | str,
    output_path: Path | str,
    base_audio_path: Path | str | None = None,
    keep_clip_audio: bool = False,
    strict_sfx: bool = False,
) -> Path:
    """Mix cooking BGM with optional SFX cues and per-clip base audio into 48kHz stereo AAC.

    Uses two distinct FFmpeg filtergraphs:
    1. BGM-only branch (no valid SFX cues and no active base audio): loops BGM to
       ``total_duration`` with fade-in/out and no ``sidechaincompress``.
    2. Foreground ducking branch: layers SFX cues and/or base audio as foreground,
       ducks BGM via ``sidechaincompress``, and outputs exact ``total_duration``.
    """
    duration = float(total_duration)
    if duration <= 0.0:
        raise ValueError(f"total_duration must be positive, got {total_duration}")

    bgm = Path(bgm_path)
    if not bgm.is_file():
        raise FileNotFoundError(f"BGM file not found: {bgm}")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    resolved_sfx = _resolve_sfx_cues(sfx_cues or [], Path(sfx_root), strict_sfx=strict_sfx)
    active_base_audio: Path | None = None
    if keep_clip_audio and base_audio_path is not None:
        candidate = Path(base_audio_path)
        if not candidate.is_file():
            raise FileNotFoundError(f"base_audio_path not found: {candidate}")
        active_base_audio = candidate

    if not resolved_sfx and active_base_audio is None:
        _run_bgm_only_branch(bgm, duration, out)
    else:
        _run_foreground_ducking_branch(bgm, duration, resolved_sfx, active_base_audio, out)

    _verify_mixed_audio(out, duration)
    return out


class CookingAudioMixer(BaseTool):
    """Two-branch FFmpeg audio mixer for cooking ASMR timelines."""

    name = "cooking_audio_mixer"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "audio_processing"
    provider = "ffmpeg"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["cmd:ffmpeg", "cmd:ffprobe"]
    install_instructions = "Install FFmpeg and FFprobe and ensure both are on PATH."
    agent_skills = ["ffmpeg", "video-toolkit"]

    capabilities = ["select_bgm", "mix_cooking_audio", "sidechain_ducking"]

    input_schema = {
        "type": "object",
        "required": ["total_duration", "output_path"],
        "properties": {
            "total_duration": {"type": "number", "exclusiveMinimum": 0},
            "bgm_path": {"type": "string"},
            "mood": {"type": "string"},
            "bgm_root": {"type": "string"},
            "sfx_cues": {
                "type": "array",
                "default": [],
                "items": {
                    "type": "object",
                    "required": ["action", "start_sec"],
                    "properties": {
                        "action": {"type": "string"},
                        "start_sec": {"type": "number", "minimum": 0},
                        "gain_db": {"type": "number", "default": 0.0},
                    },
                },
            },
            "sfx_root": {"type": "string", "default": "assets/sfx"},
            "output_path": {"type": "string"},
            "base_audio_path": {"type": ["string", "null"]},
            "keep_clip_audio": {"type": "boolean", "default": False},
            "strict_sfx": {"type": "boolean", "default": False},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "output": {"type": "string"},
            "output_path": {"type": "string"},
            "bgm_path": {"type": "string"},
            "total_duration": {"type": "number"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=512, vram_mb=0, disk_mb=500, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0)
    resume_support = ResumeSupport.FROM_START
    idempotency_key_fields = [
        "total_duration",
        "bgm_path",
        "mood",
        "bgm_root",
        "sfx_cues",
        "sfx_root",
        "base_audio_path",
        "keep_clip_audio",
        "strict_sfx",
    ]
    side_effects = ["writes mixed AAC audio file to output_path"]
    user_visible_verification = [
        "Verify mixed audio matches timeline duration with smooth BGM ducking over SFX",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        try:
            bgm_input = inputs.get("bgm_path")
            if bgm_input:
                bgm_path = Path(bgm_input)
            elif inputs.get("mood") and inputs.get("bgm_root"):
                bgm_path = select_bgm(str(inputs["mood"]), Path(inputs["bgm_root"]))
            else:
                raise ValueError("Provide either 'bgm_path' or both 'mood' and 'bgm_root'")

            out = mix_cooking_audio(
                total_duration=float(inputs["total_duration"]),
                bgm_path=bgm_path,
                sfx_cues=list(inputs.get("sfx_cues") or []),
                sfx_root=Path(inputs.get("sfx_root") or "assets/sfx"),
                output_path=Path(inputs["output_path"]),
                base_audio_path=(
                    Path(inputs["base_audio_path"])
                    if inputs.get("base_audio_path")
                    else None
                ),
                keep_clip_audio=bool(inputs.get("keep_clip_audio", False)),
                strict_sfx=bool(inputs.get("strict_sfx", False)),
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=format_tool_error("cooking_audio_mixer", exc),
                duration_seconds=round(time.monotonic() - started, 2),
            )

        return ToolResult(
            success=True,
            data={
                "output": str(out),
                "output_path": str(out),
                "bgm_path": str(bgm_path),
                "total_duration": float(inputs["total_duration"]),
            },
            artifacts=[str(out)],
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 2),
        )
