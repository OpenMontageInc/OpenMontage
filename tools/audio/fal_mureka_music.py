"""Generate songs and instrumentals with Mureka V9.6 through fal.ai.

This provider uses OpenMontage's shared ``FAL_KEY`` credential and the fal.ai
queue API, then downloads every generated track to project-local paths.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)

# fal list prices for mureka/v9.6 (fal model pages, 2026-12-28), billed per track.
_PRICE_INSTRUMENTAL = 0.15
_PRICE_SONG_WITH_LYRICS = 0.15
_PRICE_SONG_FROM_PROMPT = 0.50

# Genres fal's mureka/v9.6/generate/song schema accepts for prompt-to-song.
STYLES = [
    "pop",
    "rock",
    "jazz",
    "r&b",
    "edm",
    "ambient",
    "folk",
    "latin",
    "k-pop",
    "j-pop",
    "house",
    "gospel",
    "lo-fi",
]


class FalMurekaMusic(BaseTool):
    """Full-length songs (with vocals) or instrumentals from Mureka V9.6."""

    name = "fal_mureka_music"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "music_generation"
    provider = "fal.ai"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.ASYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["env:FAL_KEY"]
    install_instructions = (
        "Set FAL_KEY to a fal.ai API key. "
        "Get one at https://fal.ai/dashboard/keys"
    )
    fallback_tools = ["suno_music", "fal_elevenlabs_music", "music_gen"]
    agent_skills = ["music", "provider-model-refresh"]

    capabilities = [
        "generate_song",
        "generate_background_music",
        "generate_instrumental",
    ]
    supports = {
        "instrumental": True,
        "vocals": True,
        "lyrics": True,
        "style_control": True,
        "exact_duration": False,
        "multiple_outputs": True,
        "lossless_output": True,
    }
    best_for = [
        "full songs with vocals from your own lyrics",
        "full-length instrumental beds to trim under a video",
        "Mureka V9.6 through a shared fal.ai account",
    ]
    not_good_for = [
        "offline generation",
        "tracks shorter than about two minutes without trimming",
        "frame-exact timing (duration is a target, 120-300 s)",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["instrumental", "song"],
                "default": "instrumental",
                "description": "instrumental = no vocals; song = vocals from lyrics or from a prompt",
            },
            "prompt": {
                "type": "string",
                "description": (
                    "Mood, genre, instrumentation (and vocals for songs). Required for "
                    "instrumental (max 1,024 chars) and for songs without lyrics "
                    "(max 2,000 chars). With lyrics it steers the arrangement."
                ),
            },
            "lyrics": {
                "type": "string",
                "description": "song mode: lyrics to sing, up to 5,000 characters.",
            },
            "styles": {
                "type": "array",
                "items": {"type": "string", "enum": STYLES},
                "description": "song mode without lyrics: one or more genres.",
            },
            "gender": {
                "type": "string",
                "enum": ["female", "male"],
                "description": "song mode with lyrics: preferred vocal gender.",
            },
            "duration_seconds": {
                "type": "integer",
                "minimum": 120,
                "maximum": 300,
                "description": "Target length (120-300 s). Omit to let the model decide.",
            },
            "num_outputs": {
                "type": "integer",
                "minimum": 1,
                "maximum": 3,
                "default": 1,
                "description": "Tracks to generate; each is billed.",
            },
            "output_format": {
                "type": "string",
                "enum": ["mp3", "wav", "flac"],
                "default": "mp3",
            },
            "output_path": {
                "type": "string",
                "default": "mureka_output.mp3",
                "description": "First track's path; extra tracks get _2, _3 suffixes.",
            },
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1,
        ram_mb=256,
        vram_mb=0,
        disk_mb=200,
        network_required=True,
    )
    retry_policy = RetryPolicy(
        max_retries=0,
        retryable_errors=["rate_limit", "timeout"],
    )
    idempotency_key_fields = [
        "mode",
        "prompt",
        "lyrics",
        "styles",
        "gender",
        "duration_seconds",
        "num_outputs",
        "output_format",
    ]
    side_effects = [
        "writes audio files next to output_path",
        "submits one paid fal.ai generation request",
    ]
    user_visible_verification = [
        "Listen to each track for mood, vocals, lyrics and length; trim to the cut",
    ]

    _ENDPOINTS = {
        "instrumental": "mureka/v9.6/generate/instrumental",
        "song": "mureka/v9.6/generate/song",
    }
    _POLL_INTERVAL_SECONDS = 5
    _MAX_WAIT_SECONDS = 900

    def _get_api_key(self) -> str | None:
        return os.environ.get("FAL_KEY") or os.environ.get("FAL_AI_API_KEY")

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if self._get_api_key() else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        """fal bills per track: $0.15, or $0.50 for a song from a prompt alone."""
        count = int(inputs.get("num_outputs", 1) or 1)
        mode = inputs.get("mode", "instrumental")
        if mode == "song" and not inputs.get("lyrics"):
            unit = _PRICE_SONG_FROM_PROMPT
        elif mode == "song":
            unit = _PRICE_SONG_WITH_LYRICS
        else:
            unit = _PRICE_INSTRUMENTAL
        return round(unit * count, 2)

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 120.0

    def _build_payload(self, inputs: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
        mode = inputs.get("mode", "instrumental")
        if mode not in self._ENDPOINTS:
            return None, "mode must be 'instrumental' or 'song'"
        prompt = inputs.get("prompt") or None
        lyrics = inputs.get("lyrics") or None
        styles = list(inputs.get("styles") or [])
        gender = inputs.get("gender")

        count = int(inputs.get("num_outputs", 1) or 1)
        if not 1 <= count <= 3:
            return None, "num_outputs must be between 1 and 3"
        output_format = inputs.get("output_format", "mp3")
        if output_format not in ("mp3", "wav", "flac"):
            return None, "output_format must be mp3, wav or flac"
        payload: dict[str, Any] = {"num_outputs": count, "output_format": output_format}

        duration = inputs.get("duration_seconds")
        if duration is not None:
            duration = int(duration)
            if not 120 <= duration <= 300:
                return None, "duration_seconds must be between 120 and 300 (or omitted)"
            payload["duration"] = duration

        if mode == "instrumental":
            if lyrics or styles or gender:
                return None, "lyrics, styles and gender apply to mode='song' only"
            if not prompt:
                return None, "prompt is required for an instrumental"
            if len(prompt) > 1024:
                return None, "instrumental prompt must be at most 1,024 characters"
            payload["prompt"] = prompt
            return payload, None

        if not (prompt or lyrics):
            return None, "song mode needs lyrics or a prompt"
        if lyrics and len(lyrics) > 5000:
            return None, "lyrics must be at most 5,000 characters"
        if prompt and len(prompt) > 2000:
            return None, "song prompt must be at most 2,000 characters"
        if lyrics and styles:
            return None, "styles apply to prompt-only songs; describe the style in prompt instead"
        if gender and not lyrics:
            return None, "gender applies to songs from lyrics"
        unknown = sorted(set(styles) - set(STYLES))
        if unknown:
            return None, f"unsupported styles: {', '.join(unknown)}"
        if lyrics:
            payload["lyrics"] = lyrics
        if prompt:
            payload["prompt"] = prompt
        if styles:
            payload["styles"] = styles
        if gender:
            if gender not in ("female", "male"):
                return None, "gender must be 'female' or 'male'"
            payload["gender"] = gender
        return payload, None

    @staticmethod
    def _track_url(track: dict[str, Any], output_format: str) -> str:
        lossless = track.get(f"{output_format}_audio") if output_format != "mp3" else None
        if isinstance(lossless, dict) and lossless.get("url"):
            return lossless["url"]
        return track["audio"]["url"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        api_key = self._get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error="No fal.ai API key found. " + self.install_instructions,
            )
        payload, error = self._build_payload(inputs)
        if error:
            return ToolResult(success=False, error=error)
        mode = inputs.get("mode", "instrumental")
        endpoint = self._ENDPOINTS[mode]
        output_format = payload["output_format"]

        import requests

        started = time.time()
        headers = {
            "Authorization": f"Key {api_key}",
            "Content-Type": "application/json",
        }
        try:
            submit = requests.post(
                f"https://queue.fal.run/{endpoint}",
                headers=headers,
                json=payload,
                timeout=30,
            )
            submit.raise_for_status()
            queue_data = submit.json()
            status_url = queue_data["status_url"]
            response_url = queue_data["response_url"]

            deadline = time.monotonic() + self._MAX_WAIT_SECONDS
            while True:
                if time.monotonic() >= deadline:
                    return ToolResult(
                        success=False,
                        error=(
                            "Mureka generation timed out while waiting in the fal queue; "
                            f"check {status_url} before submitting again"
                        ),
                        duration_seconds=round(time.time() - started, 2),
                    )
                time.sleep(self._POLL_INTERVAL_SECONDS)
                status_resp = requests.get(status_url, headers=headers, timeout=20)
                status_resp.raise_for_status()
                status = status_resp.json().get("status", "UNKNOWN")
                if status == "COMPLETED":
                    break
                if status in {"FAILED", "CANCELLED"}:
                    return ToolResult(
                        success=False,
                        error=f"Mureka generation {status.lower()} on fal.ai",
                        duration_seconds=round(time.time() - started, 2),
                    )

            result_resp = requests.get(response_url, headers=headers, timeout=30)
            result_resp.raise_for_status()
            data = result_resp.json()
            tracks = data.get("songs") or [data]

            first = Path(inputs.get("output_path", f"mureka_output.{output_format}"))
            first.parent.mkdir(parents=True, exist_ok=True)
            outputs: list[dict[str, Any]] = []
            for index, track in enumerate(tracks, start=1):
                path = first if index == 1 else first.with_name(f"{first.stem}_{index}{first.suffix}")
                audio = requests.get(self._track_url(track, output_format), timeout=180)
                audio.raise_for_status()
                path.write_bytes(audio.content)
                duration_ms = track.get("duration")
                outputs.append(
                    {
                        "output": str(path),
                        "song_id": track.get("song_id"),
                        "duration_seconds": duration_ms / 1000 if duration_ms else None,
                    }
                )
        except Exception as exc:
            safe_error = str(exc).replace(api_key, "[REDACTED]")
            return ToolResult(
                success=False,
                error=f"fal.ai Mureka V9.6 generation failed: {safe_error}",
                duration_seconds=round(time.time() - started, 2),
            )

        billed = {**inputs, "num_outputs": payload["num_outputs"]}
        return ToolResult(
            success=True,
            data={
                "provider": "fal.ai",
                "model": endpoint,
                "mode": mode,
                "prompt": payload.get("prompt"),
                "has_lyrics": bool(payload.get("lyrics")),
                "format": output_format,
                "output": outputs[0]["output"],
                "song_id": outputs[0]["song_id"],
                "duration_seconds": outputs[0]["duration_seconds"],
                "tracks": outputs,
            },
            artifacts=[item["output"] for item in outputs],
            cost_usd=self.estimate_cost(billed),
            duration_seconds=round(time.time() - started, 2),
            model=endpoint,
        )
