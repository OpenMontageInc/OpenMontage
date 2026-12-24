"""OpenRouter narration TTS tool via POST /api/v1/audio/speech."""

from __future__ import annotations

import base64
from typing import Any

import requests

from tools import openrouter_media
from tools.audio._speech_api import SpeechAPI

_DEFAULT_MODEL_ID = "hexgrad/kokoro-82m"
_DEFAULT_VOICE_ID = "af_heart"


class OpenRouterTTS(SpeechAPI):
    """Synthesize speech across hosted TTS models through OpenRouter."""

    name = "openrouter_tts"
    provider = "openrouter"
    hosting_provider = "openrouter"
    credential = openrouter_media.ENV_API_KEY
    dependencies = ["env:OPENROUTER_API_KEY"]
    install_instructions = openrouter_media.INSTALL_INSTRUCTIONS
    agent_skills = ["openrouter-media", "text-to-speech"]

    capabilities = [
        "text_to_speech",
        "voice_selection",
        "multilingual",
        "word_timestamps",
    ]
    supports = {
        "native_audio": True,
        "multilingual": True,
        "timestamps": True,
        "word_timestamps": True,
        "multi_model_gateway": True,
    }
    best_for = [
        "unified TTS routing across Kokoro, ElevenLabs, MiniMax, Gemini TTS, and Voxtral with OPENROUTER_API_KEY",
    ]

    input_schema = {
        "type": "object",
        "required": ["text"],
        "properties": {
            "text": {"type": "string", "minLength": 1, "maxLength": 60000},
            "model_id": {"type": "string", "default": _DEFAULT_MODEL_ID},
            "model": {"type": "string"},
            "voice_id": {"type": "string", "default": _DEFAULT_VOICE_ID},
            "voice": {"type": "string"},
            "instructions": {"type": "string"},
            "speed": {"type": "number", "minimum": 0.25, "maximum": 4.0},
            "output_format": {
                "type": "string",
                "enum": ["mp3", "wav", "pcm"],
                "default": "mp3",
            },
            "with_timestamps": {"type": "boolean", "default": False},
            "timestamps": {"type": "boolean", "default": False},
            "provider_routing": {"type": "object"},
            "output_path": {"type": "string"},
        },
    }

    def generate(self, inputs: dict[str, Any], key: str):
        text = str(inputs.get("text") or "").strip()
        if not text:
            raise ValueError("text is required")

        model_id = (
            str(inputs.get("model_id") or inputs.get("model") or _DEFAULT_MODEL_ID).strip()
            or _DEFAULT_MODEL_ID
        )
        voice_id = (
            str(inputs.get("voice_id") or inputs.get("voice") or _DEFAULT_VOICE_ID).strip()
            or _DEFAULT_VOICE_ID
        )
        fmt = str(inputs.get("output_format") or "mp3").strip().lower()
        with_ts = bool(inputs.get("with_timestamps") or inputs.get("timestamps"))

        payload: dict[str, Any] = {
            "model": model_id,
            "input": text,
            "voice": voice_id,
            "response_format": fmt,
        }
        if inputs.get("speed") is not None:
            payload["speed"] = float(inputs["speed"])
        if inputs.get("instructions"):
            payload["instructions"] = str(inputs["instructions"])
        if with_ts:
            payload["timestamp_granularities"] = ["word"]
        if inputs.get("provider_routing") is not None:
            payload["provider"] = inputs["provider_routing"]

        url = f"{openrouter_media.get_base_url()}/audio/speech"
        headers = {
            **openrouter_media.auth_headers(key),
            "Content-Type": "application/json",
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=180)
        if not resp.ok:
            raise RuntimeError(openrouter_media.format_http_error(resp))

        alignment = None
        words = None
        cost_usd = None
        content_type = (resp.headers.get("content-type") or "").lower()
        if "application/json" in content_type:
            body = resp.json()
            encoded = body.get("audio_base64") or body.get("audio") or body.get("audio_data")
            if isinstance(encoded, str) and encoded:
                content = base64.b64decode(encoded)
            elif isinstance(body.get("url"), str) and body["url"]:
                dl = requests.get(body["url"], timeout=60)
                dl.raise_for_status()
                content = dl.content
            else:
                raise RuntimeError("OpenRouter TTS JSON response contained no audio")

            raw_alignment = body.get("alignment") or body.get("normalized_alignment")
            raw_words = body.get("words") or body.get("word_timestamps")
            if isinstance(raw_words, list):
                alignment = {"words": raw_words}
                words = raw_words
            elif isinstance(raw_alignment, dict):
                alignment = raw_alignment
                if (
                    isinstance(raw_alignment.get("characters"), list)
                    and isinstance(raw_alignment.get("character_start_times_seconds"), list)
                    and isinstance(raw_alignment.get("character_end_times_seconds"), list)
                ):
                    from tools.audio.elevenlabs_tts import ElevenLabsTTS

                    words = ElevenLabsTTS.words_from_alignment(raw_alignment)
            cost_usd = openrouter_media.extract_usage_cost(body)
        else:
            content = resp.content

        extra: dict[str, Any] = {"voice_id": voice_id}
        if words is not None:
            extra["word_timestamps"] = words
        if cost_usd is not None:
            extra["cost_status"] = "settled"

        result = self.save_audio(
            inputs,
            content,
            model=model_id,
            suffix=f".{fmt}",
            alignment=alignment,
            extra=extra,
        )
        if cost_usd is not None:
            result.cost_usd = cost_usd
        return result
