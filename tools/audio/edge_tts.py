"""edge-tts text-to-speech provider tool (бесплатный, без API-ключа).

Использует Microsoft Edge TTS через пакет ``edge-tts``. Поддерживает ru-RU,
kk-KZ и многие en-* голоса. Возвращает аудиофайл (WAV/MP3) и, по запросу,
тайминги слов в формате WebVTT (для ``subtitle_gen``).

Зависимости: ``edge-tts`` (pip). Ключ API не требуется — сетевой вызов к
бесплатному Edge TTS endpoints.
"""

from __future__ import annotations

import asyncio
import shutil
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

try:  # edge-tts — бесплатный, устанавливается через requirements.txt
    import edge_tts as _edge_tts
except Exception:  # pragma: no cover — импорт проверяется get_status()
    _edge_tts = None


class EdgeTTS(BaseTool):
    name = "edge_tts"
    version = "0.1.0"
    tier = ToolTier.VOICE
    capability = "tts"
    provider = "edge_tts"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.API  # сетевой вызов, но ключ API не нужен

    dependencies = []  # edge-tts пакет проверяется в get_status()
    install_instructions = (
        "Установите edge-tts: pip install edge-tts\n"
        "Ключ API не требуется (бесплатный Microsoft Edge TTS)."
    )
    agent_skills = ["text-to-speech"]

    capabilities = ["text_to_speech", "word_timings"]
    supports = {
        "voice_cloning": False,
        "multilingual": True,
        "offline": False,
        "native_audio": True,
        "word_timings": True,
    }
    best_for = [
        "бесплатный синтез речи на ru/kk/en без API-ключа",
        "получение таймингов слов для субтитров",
    ]
    not_good_for = [
        "голосовой клон",
        "офлайн-работа (требуется сеть к Edge TTS)",
    ]

    # Голос по умолчанию на язык.
    _DEFAULT_VOICE = {"ru": "ru-RU-DmitryNeural", "kk": "kk-KZ-AigulNeural", "en": "en-US-EmmaNeural"}
    _voices_cache: dict[str, list[dict[str, Any]]] = {}

    input_schema = {
        "type": "object",
        "required": ["text", "language"],
        "properties": {
            "text": {"type": "string", "description": "Текст для озвучивания"},
            "language": {
                "type": "string",
                "description": "Код языка (ru, kk, en)",
                "default": "ru",
            },
            "voice": {
                "type": "string",
                "description": "ShortName голоса edge-tts (например ru-RU-DmitryNeural)",
            },
            "output_path": {
                "type": "string",
                "description": "Куда сохранить аудио (projects/<id>/assets/audio/...)",
            },
            "include_word_timings": {
                "type": "boolean",
                "default": False,
                "description": "Вернуть тайминги слов (WebVTT) для subtitle_gen",
            },
            "rate": {"type": "string", "default": "+0%", "description": "Скорость речи (например '+10%', '-20%')"},
            "volume": {"type": "string", "default": "+0%", "description": "Громкость (например '+0%')"},
            "pitch": {"type": "string", "default": "+0Hz", "description": "Высота тона (например '+5Hz', '-10%')"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=100, network_required=True
    )
    retry_policy = RetryPolicy(max_retries=2, backoff_seconds=3.0)
    idempotency_key_fields = ["text", "language", "voice", "rate", "volume", "pitch"]
    side_effects = ["writes audio file to output_path", "calls Edge TTS (network, free)"]
    user_visible_verification = ["Послушать сгенерированное аудио на разборчивость"]

    # --- Discovery / status ------------------------------------------------

    def get_status(self) -> ToolStatus:
        if _edge_tts is None:
            return ToolStatus.UNAVAILABLE
        return ToolStatus.AVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0  # Edge TTS бесплатный

    # --- Voices ------------------------------------------------------------

    async def _list_voices(self) -> list[dict[str, Any]]:
        return await _edge_tts.list_voices()  # type: ignore[attr-defined]

    def _voices_for_language(self, language: str) -> list[dict[str, Any]]:
        if language in self._voices_cache:
            return self._voices_cache[language]
        try:
            voices = asyncio.run(self._list_voices())
        except Exception:
            voices = []
        self._voices_cache[language] = voices
        return voices

    def _default_voice(self, language: str) -> str:
        if language in self._DEFAULT_VOICE:
            return self._DEFAULT_VOICE[language]
        for v in self._voices_for_language(language):
            if v.get("Locale", "").split("-")[0] == language:
                return v["ShortName"]
        return self._DEFAULT_VOICE["en"]

    # --- Execution ---------------------------------------------------------

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        if self.get_status() != ToolStatus.AVAILABLE:
            return ToolResult(
                success=False,
                error="edge-tts не доступен. " + self.install_instructions,
            )

        start = time.time()
        text = inputs["text"]
        language = inputs.get("language", "ru")
        voice = inputs.get("voice") or self._default_voice(language)
        output_path = Path(inputs.get("output_path", "tts_output.wav"))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        include_timings = bool(inputs.get("include_word_timings"))

        rate = inputs.get("rate", "+0%")
        volume = inputs.get("volume", "+0%")
        pitch = inputs.get("pitch", "+0%")

        word_timings: list[dict[str, Any]] = []

        try:
            communicate = _edge_tts.Communicate(  # type: ignore[attr-defined]
                text, voice, rate=rate, volume=volume, pitch=pitch
            )
            asyncio.run(communicate.save(str(output_path)))

            if include_timings:
                # save() израсходовал поток, создаём новый Communicate для таймингов.
                communicate2 = _edge_tts.Communicate(  # type: ignore[attr-defined]
                    text, voice, rate=rate, volume=volume, pitch=pitch
                )
                boundaries = asyncio.run(_collect_word_boundaries(communicate2))
                for b in boundaries:
                    offset = int(b.get("Offset", 0))  # 100-нс интервалы
                    duration = int(b.get("Duration", 0))
                    word_timings.append(
                        {
                            "word": b.get("Text", ""),
                            "start": offset / 10_000_000.0,
                            "end": (offset + duration) / 10_000_000.0,
                        }
                    )

        except Exception as exc:  # noqa: BLE001 — поверх verbatim
            return ToolResult(success=False, error=f"edge-tts generation failed: {exc}")

        duration = _audio_duration(output_path)
        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "language": language,
                "voice": voice,
                "model": "edge-tts",
                "output": str(output_path),
                "format": output_path.suffix.lstrip("."),
                "word_timings": word_timings,
                "word_count": len(word_timings),
            },
            artifacts=[str(output_path)],
            duration_seconds=duration or round(time.time() - start, 2),
        )


async def _collect_word_boundaries(communicate) -> list[dict[str, Any]]:
    """Собирает WordBoundary события из edge-tts Communicate.stream()."""
    boundaries: list[dict[str, Any]] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "WordBoundary":
            boundaries.append(chunk)
    return boundaries


def _audio_duration(path: Path) -> float | None:
    """Попытка определить длительность аудио через ffprobe (опционально)."""
    if not shutil.which("ffprobe"):
        return None
    try:
        import subprocess

        out = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "format=duration", "-of",
                "default=noprint_wrappers=1:nokey=1", str(path),
            ],
            capture_output=True, text=True, timeout=30,
        )
        if out.returncode == 0 and out.stdout.strip():
            return float(out.stdout.strip())
    except Exception:
        pass
    return None
