"""VoiceStudio local HTTP text-to-speech provider tool (clone-only)."""

from __future__ import annotations

import io
import json
import os
import time
import wave
from pathlib import Path
from typing import Any, Optional

import requests

from tools.audio.tts_normalizer_vi import normalize_for_tts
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

_DEFAULT_BASE_URL = "http://127.0.0.1:3900"
_DEFAULT_MODEL = "omnivoice"
_DEFAULT_VOICE_VI = "Quang-Toan"
_DEFAULT_NUM_STEP = 32
_DEFAULT_VOICES_DIR = "./assets/voices"
_DEFAULT_TIMEOUT_SEC = 180


def _env_or_default(key: str, default: str) -> str:
    val = os.environ.get(key, "").strip()
    return val if val else default


def _build_5_step_blocker(base_url: str, detail: str) -> str:
    return (
        "VoiceStudio local TTS unavailable (5-step blocker report):\n"
        f"1. Đã thử gì: Gọi preflight GET {base_url}/profiles tới VoiceStudio local.\n"
        f"2. Lỗi gì: {detail}\n"
        "3. Phân loại lỗi: Dịch vụ VoiceStudio local chưa chạy hoặc không phản hồi trên loopback.\n"
        "4. Các lựa chọn: (a) Mở ứng dụng VoiceStudio Electron để khởi động server tại "
        f"{base_url} rồi thử lại; hoặc (b) Chủ động chọn degraded path local `piper_tts` "
        "cho cả video (không tự động fallback).\n"
        "5. Khuyến nghị: Khởi động VoiceStudio Electron để giữ chất lượng giọng clone tiếng Việt."
    )


class VoiceStudioTTS(BaseTool):
    """Local Vietnamese clone TTS via VoiceStudio Electron loopback API."""

    name = "voicestudio_tts"
    version = "0.1.0"
    tier = ToolTier.VOICE
    capability = "tts"
    provider = "voicestudio"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = (
        "Start the local VoiceStudio Electron app (listening on http://127.0.0.1:3900) "
        "and optionally set VOICESTUDIO_* variables in .env."
    )
    agent_skills: list[str] = []

    capabilities = [
        "text_to_speech",
        "voice_cloning",
        "offline_generation",
        "vietnamese_tts",
    ]
    supports = {
        "voice_cloning": True,
        "multilingual": True,
        "offline": True,
        "native_audio": True,
    }
    best_for = [
        "Vietnamese storytelling narration with clone voice consistency",
        "zero-cost local GPU/CPU TTS via VoiceStudio OmniVoice",
    ]
    not_good_for = [
        "cloud execution when local VoiceStudio Electron app is closed",
        "voice design mode (strictly clone-only)",
    ]

    input_schema = {
        "type": "object",
        "required": ["text", "output_path"],
        "properties": {
            "text": {"type": "string", "description": "Source text to synthesize"},
            "output_path": {"type": "string", "description": "Destination WAV file path"},
            "voice": {"type": "string", "description": "Clone voice profile name"},
            "language": {"type": "string", "default": "vi"},
            "num_step": {"type": "integer", "default": 32},
            "flush_after": {"type": "boolean", "default": True},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "output_path": {"type": "string"},
            "profile_id": {"type": "string"},
            "normalized_text": {"type": "string"},
            "duration_sec": {"type": "number"},
            "metadata": {"type": "object"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=1024, vram_mb=2048, disk_mb=100, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["text", "voice", "language", "num_step"]
    side_effects = ["writes WAV file to output_path", "calls local VoiceStudio HTTP API"]
    user_visible_verification = ["Play output WAV and verify Vietnamese clone pronunciation"]

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        default_voice: Optional[str] = None,
        num_step: Optional[int] = None,
        voices_dir: Optional[Path | str] = None,
        timeout_sec: Optional[int] = None,
    ) -> None:
        self.base_url = (
            base_url or _env_or_default("VOICESTUDIO_BASE_URL", _DEFAULT_BASE_URL)
        ).rstrip("/")
        self.model = model or _env_or_default("VOICESTUDIO_MODEL", _DEFAULT_MODEL)
        self.default_voice = default_voice or _env_or_default(
            "VOICESTUDIO_VOICE_VI", _DEFAULT_VOICE_VI
        )
        self.num_step = (
            num_step
            if num_step is not None
            else int(_env_or_default("VOICESTUDIO_NUM_STEP", str(_DEFAULT_NUM_STEP)))
        )
        self.voices_dir = Path(
            voices_dir or _env_or_default("VOICESTUDIO_VOICES_DIR", _DEFAULT_VOICES_DIR)
        )
        self.timeout_sec = (
            timeout_sec
            if timeout_sec is not None
            else int(_env_or_default("VOICESTUDIO_TIMEOUT_SEC", str(_DEFAULT_TIMEOUT_SEC)))
        )

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def _fetch_profiles(self) -> list[dict[str, Any]]:
        resp = requests.get(f"{self.base_url}/profiles", timeout=5)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            raise ValueError(f"Expected list from /profiles, got {type(data).__name__}")
        return data

    def check_ready(self) -> tuple[bool, str]:
        """Check whether the local VoiceStudio server is reachable."""
        try:
            self._fetch_profiles()
            return True, "ok"
        except Exception as exc:
            return False, str(exc)

    def ensure_clone_voice_profile(self, voice_name: str) -> str:
        """Resolve a clone-only profile ID, auto-registering from voice_catalog.json if needed."""
        profiles = self._fetch_profiles()
        for prof in profiles:
            if prof.get("name") == voice_name:
                kind = prof.get("kind")
                if kind == "design":
                    raise ValueError(
                        f"Voice profile {voice_name!r} uses forbidden kind='design'; "
                        "only 'clone' profiles are permitted."
                    )
                if kind != "clone":
                    raise ValueError(
                        f"Voice profile {voice_name!r} has unsupported kind={kind!r}; expected 'clone'."
                    )
                return str(prof["id"])

        catalog_path = self.voices_dir / "voice_catalog.json"
        if not catalog_path.is_file():
            raise ValueError(
                f"Voice profile {voice_name!r} not found in VoiceStudio and "
                f"catalog {catalog_path} does not exist."
            )

        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        entry = (catalog.get("voices") or {}).get(voice_name)
        if not isinstance(entry, dict):
            raise ValueError(
                f"Voice profile {voice_name!r} not found in VoiceStudio or {catalog_path}."
            )

        if entry.get("kind") != "clone":
            raise ValueError(
                f"Catalog entry for {voice_name!r} has kind={entry.get('kind')!r}; "
                "only 'clone' is permitted."
            )

        ref_audio_path = Path(entry["ref_audio"])
        if not ref_audio_path.is_absolute():
            ref_audio_path = self.voices_dir / ref_audio_path
        if not ref_audio_path.is_file():
            raise FileNotFoundError(
                f"Reference audio for clone voice {voice_name!r} not found: {ref_audio_path}"
            )

        ref_text = str(entry.get("ref_text") or "").strip()
        with open(ref_audio_path, "rb") as audio_file:
            resp = requests.post(
                f"{self.base_url}/profiles",
                data={"name": voice_name, "kind": "clone", "ref_text": ref_text},
                files={"ref_audio": (ref_audio_path.name, audio_file, "audio/wav")},
                timeout=self.timeout_sec,
            )
        resp.raise_for_status()
        created = resp.json()
        return str(created["id"])

    def flush_voicestudio_vram(self) -> bool:
        """Best-effort VRAM flush via POST /system/flush-memory."""
        try:
            resp = requests.post(f"{self.base_url}/system/flush-memory", timeout=10)
            resp.raise_for_status()
            return True
        except Exception:
            return False

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()

        ready, detail = self.check_ready()
        if not ready:
            return ToolResult(
                success=False,
                error=_build_5_step_blocker(self.base_url, detail),
                cost_usd=0.0,
                duration_seconds=round(time.monotonic() - started, 3),
                model=self.model,
            )

        raw_text = str(inputs.get("text") or "")
        if not raw_text.strip():
            return ToolResult(
                success=False,
                error="Input 'text' must be a non-empty string.",
                cost_usd=0.0,
                duration_seconds=round(time.monotonic() - started, 3),
                model=self.model,
            )

        raw_output_path = str(inputs.get("output_path") or "").strip()
        if not raw_output_path:
            return ToolResult(
                success=False,
                error="Input 'output_path' must be a non-empty string.",
                cost_usd=0.0,
                duration_seconds=round(time.monotonic() - started, 3),
                model=self.model,
            )

        output_path = Path(raw_output_path)
        voice_name = str(inputs.get("voice") or self.default_voice)
        language = str(inputs.get("language") or "vi")
        num_step = int(inputs.get("num_step") if inputs.get("num_step") is not None else self.num_step)
        flush_after = bool(inputs.get("flush_after", True))

        try:
            profile_id = self.ensure_clone_voice_profile(voice_name)
            normalized_text = normalize_for_tts(raw_text)

            payload = {
                "model": self.model,
                "voice": profile_id,
                "input": normalized_text,
                "response_format": "wav",
                "language": language,
                "num_step": num_step,
            }
            resp = requests.post(
                f"{self.base_url}/v1/audio/speech",
                json=payload,
                timeout=self.timeout_sec,
            )
            resp.raise_for_status()
            wav_bytes = resp.content

            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if frames <= 0 or rate <= 0:
                    raise ValueError("VoiceStudio returned an empty WAV stream.")
                audio_duration = round(frames / float(rate), 3)

            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(wav_bytes)

            flushed = self.flush_voicestudio_vram() if flush_after else False
        except Exception as exc:
            return ToolResult(
                success=False,
                error=f"voicestudio_tts failed: {exc}",
                cost_usd=0.0,
                duration_seconds=round(time.monotonic() - started, 3),
                model=self.model,
            )

        elapsed = round(time.monotonic() - started, 3)
        return ToolResult(
            success=True,
            data={
                "output_path": str(output_path),
                "profile_id": profile_id,
                "voice": voice_name,
                "normalized_text": normalized_text,
                "duration_sec": audio_duration,
                "flushed_vram": flushed,
                "metadata": {
                    "compute_duration_sec": elapsed,
                    "device": "local_gpu_or_cpu",
                },
            },
            artifacts=[str(output_path)],
            cost_usd=0.0,
            duration_seconds=elapsed,
            model=self.model,
        )
