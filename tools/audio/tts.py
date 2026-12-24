"""Core TTS facade — provides `generate_tts`, `speak`, `VOICE_LABELS`.

Design:
- `generate_tts(text, voice=None, output_path=None)` → async, returns the
  absolute path of the generated audio file.
- `speak(text, voice=None, output_path=None)` → sync wrapper around
  `generate_tts`.
- `VOICE_LABELS` → dict of `{voice_name: display_label}` shared across the
  Video Director and the rest of the application.

Fallback chain (non-Qwen only): VieNeu-TTS (self-hosted, primary) →
OpenAI-compatible TTS → Piper (local).  Azure/Cartesia/Doubao/ElevenLabs/
Gemini/Fal/OpenAI etc. are registered in `tools.audio` and picked by
`tts_selector` when a policy is requested.
"""

from __future__ import annotations

import asyncio
import os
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

# ── Voice labels (Vietnamese + English) ─────────────────────────────────────
VOICE_LABELS: dict[str, str] = {
    # VieNeu-TTS voices (default family)
    "ngoc-duc": "Ngọc Dực – mạch lạc, kể chuyện",
    "ngoc-duoc": "Ngọc Dực – mạch lạc, kể chuyện",
    "hai-kieu-chat": "Hải Kiều Chat – trong, nhiệt tình",
    "minh-quan-ket-trong": "Minh Quân & Kết Trung – trong, thiện cảm",
    "hai-dang": "Hải Đăng – trung tính, rõ ràng",
    "trong-nhu-nguoi-qa": "Trọng Nhu Ngữ Cô Qua – tự nhiên",
    # OpenAI-style voices (mp3)
    "alloy": "Alloy – trung tính, rõ ràng",
    "ash": "Ash – trầm, chuyên nghiệp",
    "ballad": "Ballad – ấm áp, kể chuyện",
    "coral": "Coral – ngọt, truyền cảm",
    "echo": "Echo – trầm, thân thiện",
    "fable": "Fable – lãng mạn, mơ mộng",
    "onyx": "Onyx – thép, hấn",
    "nova": "Nova – trẻ trung, năng động",
    "sage": "Sage – khôn ngoan, thư giãn",
    "shimmer": "Shimmer – nhẹ nhàng, lạc quan",
    # Piper local voices (default)
    "en_US-amy-medium": "Amy (US) – thân thiện, tự nhiên",
    "en_US-bob-medium": "Bob (US) – đồng dạng người nói",
}

# Fallback TTS provider chain (order matters).  First non-empty env wins.
def _provider_chain() -> list[str]:
    chain = []
    for env_name in (
        "VIENEU_API_BASE_URL",
        "OPENAI_API_BASE_URL",
        "AZURE_TTS_ENDPOINT",
        "CARTESIA_API_URL",
        "FAL_KEY",
    ):
        if os.environ.get(env_name):
            chain.append(env_name)
    return chain

_PROVIDER_ORDER = _provider_chain()


# ── TTS facade ─────────────────────────────────────────────────────────────
def generate_tts(
    text: str,
    voice: str | None = None,
    output_path: str | Path | None = None,
    model: str | None = None,
    language: str = "vi",
) -> str:
    """Generate speech for *text* and write it to *output_path*."""
    import asyncio

    if not text.strip():
        raise ValueError("text không được để trống")

    out = Path(output_path) if output_path else Path(f"/tmp/tts_{os.getpid()}_{id(text)}.mp3")
    out.parent.mkdir(parents=True, exist_ok=True)

    # 1) VieNeu-TTS (primary) – self-hosted, Vietnamese-first.
    if _PROVIDER_ORDER and "VIENEU_API_BASE_URL" in _PROVIDER_ORDER:
        try:
            from tools.audio.vieneu_tts import VieNeuTTS

            tool = VieNeuTTS()
            status = tool.get_status()
            if status == ToolStatus.AVAILABLE:
                req = {
                    "text": text,
                    "model": model or "vieneu-v3-turbo",
                    "voice": voice or "Hải Đăng",
                    "output_path": str(out),
                }
                result = tool.execute(req)
                if result.success:
                    return str(out)
        except ImportError:
            pass
        except Exception:
            pass

    # 2) OpenAI-compatible TTS (DeepSeek, etc.)
    if "OPENAI_API_BASE_URL" in _PROVIDER_ORDER:
        try:
            from tools.audio.openai_tts import OpenAITTS

            tool = OpenAITTS()
            status = tool.get_status()
            if status == ToolStatus.AVAILABLE:
                req = {
                    "text": text,
                    "voice": voice or "alloy",
                    "output_path": str(out),
                    "model": model or "tts-1",
                }
                result = tool.execute(req)
                if result.success:
                    return str(out)
        except ImportError:
            pass
        except Exception:
            pass

    # 3) Piper local fallback
    try:
        from tools.audio.piper_tts import PiperTTS

        tool = PiperTTS()
        status = tool.get_status()
        if status == ToolStatus.AVAILABLE:
            req = {"text": text, "voice": voice or "en_US-amy-medium",
                   "output_path": str(out)}
            result = tool.execute(req)
            if result.success:
                return str(out)
    except ImportError:
        pass
    except Exception:
        pass

    raise RuntimeError(
        "Không tìm thấy TTS provider phù hợp. "
        "Cấu hình VIENEU_API_BASE_URL hoặc OPENAI_API_BASE_URL hoặc Piper."
    )


def speak(
    text: str,
    voice: str | None = None,
    output_path: str | Path | None = None,
    model: str | None = None,
    language: str = "vi",
) -> str:
    """Synchronous wrapper around `generate_tts`."""
    return asyncio.run(
        generate_tts(text, voice, output_path, model, language)
    )


# ── back-compat alias ───────────────────────────────────────────────────────
_generate_tts = generate_tts
