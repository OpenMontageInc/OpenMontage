"""Shared FFmpeg audio mixer for vertical short-form videos (voice + BGM ducking + SFX)."""

from __future__ import annotations

import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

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

logger = logging.getLogger(__name__)

SUPPORTED_BGM_EXTENSIONS = (".mp3", ".wav", ".m4a")
SUPPORTED_SFX_EXTENSIONS = (".wav", ".mp3", ".m4a")

_RunFn = Callable[..., subprocess.CompletedProcess[Any]]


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
    default_gain_db: float = 0.0,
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
        raw_gain = cue.get("gain_db")
        gain_db = float(default_gain_db if raw_gain is None else raw_gain)
        resolved.append(
            {
                "action": action,
                "path": sfx_path,
                "start_sec": max(0.0, float(cue.get("start_sec", 0.0))),
                "gain_db": gain_db,
            }
        )
    return resolved


def _run_ffmpeg_aac(
    cmd_prefix: list[str],
    filter_complex: str,
    output_path: Path,
    run_fn: _RunFn,
) -> None:
    """Finalize an FFmpeg filtergraph into a 48kHz stereo 192kbps AAC output."""
    cmd = list(cmd_prefix) + [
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
    run_fn(cmd, check=True, capture_output=True, text=True)


def _append_foreground_inputs(
    cmd: list[str],
    filter_parts: list[str],
    start_input: int,
    dur: str,
    voice_path: Path | None,
    base_audio_path: Path | None,
    resolved_sfx: list[dict[str, Any]],
) -> list[str]:
    """Append foreground audio inputs (voice, base clip audio, SFX cues) and filter chains."""
    next_input = start_input
    fg_labels: list[str] = []

    for label_name, media_path in (
        ("voice_fg", voice_path),
        ("base_fg", base_audio_path),
    ):
        if media_path is None:
            continue
        cmd.extend(["-i", str(media_path)])
        filter_parts.append(
            f"[{next_input}:a]atrim=0:{dur},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=channel_layouts=stereo,"
            f"apad=whole_dur={dur},atrim=0:{dur}[{label_name}]"
        )
        fg_labels.append(f"[{label_name}]")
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

    return fg_labels


def _run_bgm_only_branch(
    bgm_path: Path,
    total_duration: float,
    output_path: Path,
    run_fn: _RunFn | None = None,
) -> None:
    """Loop BGM to total_duration with smooth fades and no sidechaincompress."""
    runner = run_fn or subprocess.run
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
    cmd_prefix = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(bgm_path)]
    _run_ffmpeg_aac(cmd_prefix, filter_complex, output_path, runner)


def _run_foreground_only_branch(
    total_duration: float,
    resolved_sfx: list[dict[str, Any]],
    base_audio_path: Path | None,
    output_path: Path,
    voice_path: Path | None = None,
    run_fn: _RunFn | None = None,
) -> None:
    """Mix foreground audio (voice, optional base audio, SFX) without BGM."""
    runner = run_fn or subprocess.run
    dur = f"{total_duration:.6f}"
    cmd: list[str] = ["ffmpeg", "-y"]
    filter_parts: list[str] = []

    fg_labels = _append_foreground_inputs(
        cmd=cmd,
        filter_parts=filter_parts,
        start_input=0,
        dur=dur,
        voice_path=voice_path,
        base_audio_path=base_audio_path,
        resolved_sfx=resolved_sfx,
    )
    if len(fg_labels) == 1:
        filter_parts.append(
            f"{fg_labels[0]}atrim=0:{dur},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=channel_layouts=stereo[aout]"
        )
    else:
        filter_parts.append(
            f"{''.join(fg_labels)}amix=inputs={len(fg_labels)}:duration=first:normalize=0,"
            f"atrim=0:{dur},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=channel_layouts=stereo[aout]"
        )

    _run_ffmpeg_aac(cmd, ";".join(filter_parts), output_path, runner)


def _run_foreground_ducking_branch(
    bgm_path: Path,
    total_duration: float,
    resolved_sfx: list[dict[str, Any]],
    base_audio_path: Path | None,
    output_path: Path,
    voice_path: Path | None = None,
    bgm_volume_db: float = -10.0,
    run_fn: _RunFn | None = None,
) -> None:
    """Layer foreground (voice, SFX, optional base audio) and duck BGM via sidechaincompress."""
    runner = run_fn or subprocess.run
    dur = f"{total_duration:.6f}"
    cmd: list[str] = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(bgm_path)]
    filter_parts: list[str] = [
        f"[0:a]atrim=0:{dur},asetpts=PTS-STARTPTS,"
        f"aresample=48000,aformat=channel_layouts=stereo,volume={bgm_volume_db:.2f}dB[bgm_base]"
    ]

    fg_labels = _append_foreground_inputs(
        cmd=cmd,
        filter_parts=filter_parts,
        start_input=1,
        dur=dur,
        voice_path=voice_path,
        base_audio_path=base_audio_path,
        resolved_sfx=resolved_sfx,
    )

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

    _run_ffmpeg_aac(cmd, ";".join(filter_parts), output_path, runner)


def _probe_audio_metadata(
    output_path: Path,
    run_fn: _RunFn | None = None,
) -> dict[str, Any]:
    """Probe mixed audio output with ffprobe and return parsed JSON."""
    runner = run_fn or subprocess.run
    proc = runner(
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
    run_fn: _RunFn | None = None,
) -> None:
    """Verify mixed output contains a 48kHz stereo audio stream matching expected duration."""
    info = _probe_audio_metadata(output_path, run_fn=run_fn)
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


def _mix_short_audio_impl(
    total_duration: float,
    output_path: Path | str,
    bgm_path: Path | str | None = None,
    voice_path: Path | str | None = None,
    sfx_cues: list[dict[str, Any]] | None = None,
    sfx_root: Path | str = "assets/sfx",
    base_audio_path: Path | str | None = None,
    keep_clip_audio: bool = False,
    strict_sfx: bool = False,
    bgm_volume_db: float = -12.0,
    sfx_default_gain_db: float = -6.0,
    run_fn: _RunFn | None = None,
) -> Path:
    """Internal audio mixer allowing callers to inject subprocess.run for testing."""
    duration = float(total_duration)
    if duration <= 0.0:
        raise ValueError(f"total_duration must be positive, got {total_duration}")

    bgm: Path | None = None
    if bgm_path is not None:
        bgm = Path(bgm_path)
        if not bgm.is_file():
            raise FileNotFoundError(f"BGM file not found: {bgm}")

    voice: Path | None = None
    if voice_path is not None:
        voice = Path(voice_path)
        if not voice.is_file():
            raise FileNotFoundError(f"Voice file not found: {voice}")

    active_base_audio: Path | None = None
    if keep_clip_audio and base_audio_path is not None:
        candidate = Path(base_audio_path)
        if not candidate.is_file():
            raise FileNotFoundError(f"base_audio_path not found: {candidate}")
        active_base_audio = candidate

    resolved_sfx = _resolve_sfx_cues(
        sfx_cues or [],
        Path(sfx_root),
        strict_sfx=strict_sfx,
        default_gain_db=sfx_default_gain_db,
    )

    has_foreground = (
        voice is not None or bool(resolved_sfx) or active_base_audio is not None
    )
    if bgm is None and not has_foreground:
        raise ValueError(
            "Provide at least one audio source: bgm_path, voice_path, sfx_cues, or base_audio_path"
        )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    runner = run_fn or subprocess.run
    if bgm is not None and not has_foreground:
        _run_bgm_only_branch(bgm, duration, out, run_fn=runner)
    elif bgm is None:
        _run_foreground_only_branch(
            total_duration=duration,
            resolved_sfx=resolved_sfx,
            base_audio_path=active_base_audio,
            output_path=out,
            voice_path=voice,
            run_fn=runner,
        )
    else:
        _run_foreground_ducking_branch(
            bgm_path=bgm,
            total_duration=duration,
            resolved_sfx=resolved_sfx,
            base_audio_path=active_base_audio,
            output_path=out,
            voice_path=voice,
            bgm_volume_db=bgm_volume_db,
            run_fn=runner,
        )

    _verify_mixed_audio(out, duration, run_fn=runner)
    return out


def mix_short_audio(
    total_duration: float,
    output_path: Path | str,
    bgm_path: Path | str | None = None,
    voice_path: Path | str | None = None,
    sfx_cues: list[dict[str, Any]] | None = None,
    sfx_root: Path | str = "assets/sfx",
    base_audio_path: Path | str | None = None,
    keep_clip_audio: bool = False,
    strict_sfx: bool = False,
    bgm_volume_db: float = -12.0,
    sfx_default_gain_db: float = -6.0,
) -> Path:
    """Mix voice narration, BGM (sidechain-ducked), SFX cues, and optional clip audio."""
    return _mix_short_audio_impl(
        total_duration=total_duration,
        output_path=output_path,
        bgm_path=bgm_path,
        voice_path=voice_path,
        sfx_cues=sfx_cues,
        sfx_root=sfx_root,
        base_audio_path=base_audio_path,
        keep_clip_audio=keep_clip_audio,
        strict_sfx=strict_sfx,
        bgm_volume_db=bgm_volume_db,
        sfx_default_gain_db=sfx_default_gain_db,
        run_fn=subprocess.run,
    )


class ShortAudioMixer(BaseTool):
    """Shared FFmpeg audio mixer supporting voice-over ducking, BGM, and SFX cues."""

    name = "short_audio_mixer"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "audio_processing"
    provider = "ffmpeg"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["cmd:ffmpeg", "cmd:ffprobe"]
    install_instructions = "Install FFmpeg and FFprobe and ensure both are on PATH."
    agent_skills = ["ffmpeg", "video-toolkit"]

    capabilities = [
        "select_bgm",
        "mix_short_audio",
        "voice_ducking",
        "sidechain_ducking",
    ]

    input_schema = {
        "type": "object",
        "required": ["total_duration", "output_path"],
        "properties": {
            "total_duration": {"type": "number", "exclusiveMinimum": 0},
            "output_path": {"type": "string"},
            "bgm_path": {"type": ["string", "null"]},
            "mood": {"type": ["string", "null"]},
            "bgm_root": {"type": ["string", "null"]},
            "voice_path": {"type": ["string", "null"]},
            "sfx_cues": {
                "type": "array",
                "default": [],
                "items": {
                    "type": "object",
                    "required": ["action", "start_sec"],
                    "properties": {
                        "action": {"type": "string"},
                        "start_sec": {"type": "number", "minimum": 0},
                        "gain_db": {"type": "number"},
                    },
                },
            },
            "sfx_root": {"type": "string", "default": "assets/sfx"},
            "base_audio_path": {"type": ["string", "null"]},
            "keep_clip_audio": {"type": "boolean", "default": False},
            "strict_sfx": {"type": "boolean", "default": False},
            "bgm_volume_db": {"type": "number", "default": -12.0},
            "sfx_default_gain_db": {"type": "number", "default": -6.0},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "output": {"type": "string"},
            "output_path": {"type": "string"},
            "bgm_path": {"type": ["string", "null"]},
            "voice_path": {"type": ["string", "null"]},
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
        "voice_path",
        "sfx_cues",
        "sfx_root",
        "base_audio_path",
        "keep_clip_audio",
        "strict_sfx",
        "bgm_volume_db",
        "sfx_default_gain_db",
    ]
    side_effects = ["writes mixed AAC audio file to output_path"]
    user_visible_verification = [
        "Verify mixed audio matches timeline duration with clean voice-over ducking over BGM",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        try:
            bgm_input = inputs.get("bgm_path")
            bgm_path: Path | None
            if bgm_input:
                bgm_path = Path(bgm_input)
            elif inputs.get("mood"):
                bgm_root = Path(inputs.get("bgm_root") or "assets/bgm")
                bgm_path = select_bgm(str(inputs["mood"]), bgm_root)
            else:
                bgm_path = None

            voice_input = inputs.get("voice_path")
            voice_path = Path(voice_input) if voice_input else None

            out = mix_short_audio(
                total_duration=float(inputs["total_duration"]),
                output_path=Path(inputs["output_path"]),
                bgm_path=bgm_path,
                voice_path=voice_path,
                sfx_cues=list(inputs.get("sfx_cues") or []),
                sfx_root=Path(inputs.get("sfx_root") or "assets/sfx"),
                base_audio_path=(
                    Path(inputs["base_audio_path"])
                    if inputs.get("base_audio_path")
                    else None
                ),
                keep_clip_audio=bool(inputs.get("keep_clip_audio", False)),
                strict_sfx=bool(inputs.get("strict_sfx", False)),
                bgm_volume_db=float(inputs.get("bgm_volume_db", -12.0)),
                sfx_default_gain_db=float(inputs.get("sfx_default_gain_db", -6.0)),
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                error=format_tool_error("short_audio_mixer", exc),
                duration_seconds=round(time.monotonic() - started, 2),
            )

        return ToolResult(
            success=True,
            data={
                "output": str(out),
                "output_path": str(out),
                "bgm_path": str(bgm_path) if bgm_path is not None else None,
                "voice_path": str(voice_path) if voice_path is not None else None,
                "total_duration": float(inputs["total_duration"]),
            },
            artifacts=[str(out)],
            cost_usd=0.0,
            duration_seconds=round(time.monotonic() - started, 2),
        )
