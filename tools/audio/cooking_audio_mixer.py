"""Two-branch FFmpeg audio mixer and mood-based BGM selector for cooking ASMR."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

from tools.audio.short_audio_mixer import (
    SUPPORTED_BGM_EXTENSIONS,
    SUPPORTED_SFX_EXTENSIONS,
    _mix_short_audio_impl,
    _probe_audio_metadata,
    _resolve_sfx_cues,
    _resolve_sfx_file,
    _run_bgm_only_branch,
    _run_foreground_ducking_branch,
    _verify_mixed_audio,
    select_bgm,
)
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
    bgm = Path(bgm_path)
    return _mix_short_audio_impl(
        total_duration=total_duration,
        output_path=output_path,
        bgm_path=bgm,
        voice_path=None,
        sfx_cues=sfx_cues,
        sfx_root=sfx_root,
        base_audio_path=base_audio_path,
        keep_clip_audio=keep_clip_audio,
        strict_sfx=strict_sfx,
        bgm_volume_db=-10.0,
        sfx_default_gain_db=0.0,
        run_fn=subprocess.run,
    )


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
