"""VoiceStudio TTS tool — local ElevenLabs-compatible alternative.

Requires VoiceStudio (https://github.com/debpalash/VoiceStudio) running locally.
Its backend exposes an ElevenLabs-compatible API at http://127.0.0.1:3900/elevenlabs.

No API key is required for loopback requests. Set VOICESTUDIO_URL to override
the base URL (e.g. for a remote instance that requires OMNIVOICE_API_KEY). With a
non-loopback URL the script text, audio and key leave this machine, so the tool
stops reporting itself as local/offline.

with_timestamps uses VoiceStudio's /with-timestamps endpoint, which times the
characters of the input text and returns the same alignment object as ElevenLabs.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import os
import time
import wave
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import requests

from tools.audio.elevenlabs_tts import ElevenLabsTTS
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


API_PATH = "/elevenlabs"
DEFAULT_BASE_URL = f"http://127.0.0.1:3900{API_PATH}"
DEFAULT_VOICE_ID = "default"
DEFAULT_OUTPUT_FORMAT = "mp3_44100_128"
# Reported when no engine was named: VoiceStudio uses whichever engine is active
# in the app and does not say which one it was.
ACTIVE_ENGINE = "voicestudio-active-engine"
HEALTH_TIMEOUT = 2.0
TTS_TIMEOUT = 120
TIMESTAMPS_TIMEOUT = 240  # synthesis plus speech recognition


class VoiceStudioTTS(BaseTool):
    name = "voicestudio_tts"
    version = "0.1.0"
    tier = ToolTier.VOICE
    capability = "tts"
    provider = "voicestudio"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC

    fallback_tools = ["openai_tts", "piper_tts"]
    agent_skills = ["text-to-speech"]

    capabilities = ["text_to_speech", "voice_cloning", "word_timestamps"]
    not_good_for = [
        "machines without VoiceStudio installed",
    ]

    install_instructions = (
        "Install and run VoiceStudio: https://github.com/debpalash/VoiceStudio\n"
        "Optionally set VOICESTUDIO_URL to override the default base URL "
        "(http://127.0.0.1:3900/elevenlabs).\n"
        "For non-loopback instances set OMNIVOICE_API_KEY. The script text, audio "
        "and key are then sent to that host: use an https:// URL, and do not treat "
        "it as offline or private."
    )

    input_schema = {
        "type": "object",
        "required": ["text"],
        "properties": {
            "text": {
                "type": "string",
                "description": "Text to synthesize (max 4096 characters).",
            },
            "voice_id": {
                "type": "string",
                "description": (
                    "VoiceStudio voice profile name/ID, 'default', or an engine "
                    "preset. Call GET /v1/voices on VoiceStudio to list options."
                ),
                "default": DEFAULT_VOICE_ID,
            },
            "model_id": {
                "type": "string",
                "description": (
                    "VoiceStudio engine ID (e.g. 'voxcpm2'). Omit it to use "
                    "whichever engine is active in the VoiceStudio app."
                ),
            },
            "output_format": {
                "type": "string",
                "enum": [
                    "mp3_44100_128",
                    "mp3_44100_192",
                    "pcm_16000",
                    "pcm_24000",
                    "pcm_44100",
                    "wav_44100",
                ],
                "default": DEFAULT_OUTPUT_FORMAT,
                "description": "pcm_* audio is written in a WAV container.",
            },
            "speed": {
                "type": "number",
                "default": 1.0,
                "minimum": 0.25,
                "maximum": 4.0,
                "description": "Speaking speed multiplier.",
            },
            "language_code": {
                "type": "string",
                "description": "BCP-47 language code hint (optional).",
            },
            "seed": {
                "type": "integer",
                "description": "Random seed for reproducibility (optional).",
            },
            "output_path": {
                "type": "string",
                "description": "Local filesystem path to write the audio file.",
            },
            "with_timestamps": {
                "type": "boolean",
                "default": False,
                "description": (
                    "Return word-level timings of the input text "
                    "(data.word_timestamps) and write <output>.alignment.json. "
                    "data.alignment_method is 'recognized' when VoiceStudio timed "
                    "the audio with speech recognition, or 'estimated' when no "
                    "recognition model is installed and timings are approximate."
                ),
            },
        },
    }

    retry_policy = RetryPolicy(max_retries=1)
    # No idempotency_key_fields: the default voice and active engine can change
    # inside VoiceStudio, so equal inputs do not guarantee equal audio.
    user_visible_verification = ["Listen to generated audio for natural speech quality"]

    @property
    def runtime(self) -> ToolRuntime:
        return ToolRuntime.LOCAL if self._is_loopback() else ToolRuntime.API

    @property
    def supports(self) -> dict[str, bool]:
        return {
            "voice_cloning": True,
            "multilingual": True,
            "offline": self._is_loopback(),
            "native_audio": True,
            "timestamps": True,
        }

    @property
    def best_for(self) -> list[str]:
        if not self._is_loopback():
            return ["zero-cost self-hosted TTS", "voice cloning on your own server"]
        return [
            "privacy-sensitive or offline production",
            "zero-cost local TTS",
            "voice cloning without cloud keys",
        ]

    @property
    def resource_profile(self) -> ResourceProfile:
        return ResourceProfile(
            cpu_cores=2,
            ram_mb=1024,
            vram_mb=0,
            disk_mb=100,
            network_required=not self._is_loopback(),
        )

    @property
    def side_effects(self) -> list[str]:
        call = (
            "calls local VoiceStudio API"
            if self._is_loopback()
            else "sends script text to the remote VoiceStudio host in VOICESTUDIO_URL"
        )
        return ["writes audio file to output_path", call]

    def _base_url(self) -> str:
        """ElevenLabs-compatible base; VOICESTUDIO_URL may omit the /elevenlabs path."""
        url = (os.environ.get("VOICESTUDIO_URL") or DEFAULT_BASE_URL).rstrip("/")
        return url if url.endswith(API_PATH) else url + API_PATH

    def _is_loopback(self) -> bool:
        """Whether requests stay on this machine."""
        host = urlsplit(self._base_url()).hostname or ""
        if host == "localhost":
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        key = os.environ.get("OMNIVOICE_API_KEY")
        if key:
            h["xi-api-key"] = key
        return h

    def get_status(self) -> ToolStatus:
        try:
            health_url = (
                self._base_url().removesuffix(API_PATH)
                + "/.well-known/voicestudio-speech"
            )
            resp = requests.get(health_url, timeout=HEALTH_TIMEOUT)
            if resp.ok:
                return ToolStatus.AVAILABLE
        except requests.exceptions.ConnectionError:
            pass
        except Exception:
            pass
        return ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        try:
            result = self._generate(inputs)
        except Exception as exc:
            return ToolResult(success=False, error=f"VoiceStudio TTS failed: {exc}")
        result.duration_seconds = round(time.time() - start, 2)
        result.cost_usd = 0.0
        return result

    def _generate(self, inputs: dict[str, Any]) -> ToolResult:
        text = inputs["text"]
        if len(text) > 4096:
            raise ValueError("text exceeds VoiceStudio's 4096-character limit")

        voice_id = inputs.get("voice_id") or DEFAULT_VOICE_ID
        model_id = inputs.get("model_id")
        if model_id and model_id.startswith("eleven_"):
            # VoiceStudio would accept it and run its active engine instead, and
            # tts_selector routes these IDs to the paid elevenlabs_tts.
            raise ValueError(
                f"{model_id!r} is an ElevenLabs model; pass a VoiceStudio engine ID "
                "(e.g. 'voxcpm2') or omit model_id to use the active engine"
            )
        output_format = inputs.get("output_format") or DEFAULT_OUTPUT_FORMAT
        with_timestamps = bool(inputs.get("with_timestamps", False))

        payload: dict[str, Any] = {"text": text}
        if model_id:
            payload["model_id"] = model_id
        for field in ("language_code", "seed"):
            if field in inputs:
                payload[field] = inputs[field]
        if "speed" in inputs:
            # VoiceStudio, like ElevenLabs, only reads speed from voice_settings.
            payload["voice_settings"] = {"speed": inputs["speed"]}

        resp = self._post_speech(voice_id, payload, output_format, with_timestamps)

        alignment = None
        if with_timestamps:
            body = resp.json()
            audio_bytes = base64.b64decode(body.get("audio_base64") or "")
            alignment = body.get("alignment") or body.get("normalized_alignment")
            if not alignment or not alignment.get("characters"):
                raise ValueError(
                    "VoiceStudio returned no alignment for a with_timestamps request"
                )
        else:
            audio_bytes = resp.content
        if not audio_bytes:
            raise ValueError("VoiceStudio returned empty audio")

        ext = "mp3" if output_format.startswith("mp3") else "wav"
        output_path = Path(inputs.get("output_path") or f"tts_output.{ext}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if output_format.startswith("pcm_"):
            # Headerless 16-bit mono samples; ffmpeg and Remotion need a container.
            with wave.open(str(output_path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(int(output_format.split("_")[1]))
                wav.writeframes(audio_bytes)
        else:
            output_path.write_bytes(audio_bytes)

        artifacts = [str(output_path)]
        extra: dict[str, Any] = {}
        if alignment:
            words = ElevenLabsTTS.words_from_alignment(alignment)
            alignment_path = output_path.with_name(output_path.name + ".alignment.json")
            alignment_path.write_text(
                json.dumps(
                    {"text": text, "alignment": alignment, "words": words},
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            artifacts.append(str(alignment_path))
            extra = {
                "word_timestamps": words,
                "alignment_path": str(alignment_path),
                "alignment_matches_text": "".join(alignment["characters"]) == text,
                "alignment_method": resp.headers.get("X-OmniVoice-Alignment"),
            }

        engine = model_id or ACTIVE_ENGINE
        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "model": engine,
                "voice_id": voice_id,
                "text_length": len(text),
                "output": str(output_path),
                "format": output_format,
                "cost_usd": 0.0,
                **extra,
            },
            artifacts=artifacts,
            model=engine,
        )

    def _post_speech(
        self,
        voice_id: str,
        payload: dict[str, Any],
        output_format: str,
        with_timestamps: bool,
    ) -> requests.Response:
        url = f"{self._base_url()}/v1/text-to-speech/{voice_id}"
        if with_timestamps:
            url += "/with-timestamps"
        try:
            resp = requests.post(
                url,
                json=payload,
                headers=self._headers(),
                params={"output_format": output_format},
                timeout=TIMESTAMPS_TIMEOUT if with_timestamps else TTS_TIMEOUT,
            )
        except requests.exceptions.ConnectionError as exc:
            raise ConnectionError(
                f"VoiceStudio not reachable at {self._base_url()}: {exc}"
            ) from exc
        if resp.ok:
            return resp

        try:
            detail = resp.json().get("detail", {})
        except Exception:
            detail = resp.text
        # VoiceStudio's own errors carry a dict; a plain 404/405 means the route
        # does not exist in the running version.
        if (
            with_timestamps
            and resp.status_code in (404, 405)
            and not isinstance(detail, dict)
        ):
            raise RuntimeError(
                "this VoiceStudio version has no /with-timestamps endpoint; "
                "update VoiceStudio or set with_timestamps to false"
            )
        raise RuntimeError(f"VoiceStudio TTS returned {resp.status_code}: {detail}")
