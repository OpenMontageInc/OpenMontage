"""VieNeu-TTS Vietnamese narration through its OpenAI-compatible server API.

The tool deliberately targets a separately managed VieNeu server. It does not
download model weights or silently fall back to another voice provider.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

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


DEFAULT_MODEL = "vieneu-v3-turbo"
DEFAULT_VOICE = "Hải Đăng"
REQUEST_TIMEOUT_SECONDS = 300


def _base_url() -> str:
    return os.environ.get("VIENEU_API_BASE_URL", "").strip().rstrip("/")


def _api_root(base_url: str) -> str:
    return base_url[:-3] if base_url.endswith("/v1") else base_url


class VieNeuTTS(BaseTool):
    name = "vieneu_tts"
    version = "0.1.0"
    tier = ToolTier.VOICE
    capability = "tts"
    provider = "vieneu"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.HYBRID

    dependencies = ["env:VIENEU_API_BASE_URL"]
    install_instructions = (
        "Start a VieNeu-TTS v3 Turbo server with its OpenAI-compatible API, "
        "then set VIENEU_API_BASE_URL to its private server URL."
    )
    agent_skills = ["vieneu-tts"]
    capabilities = ["text_to_speech", "vietnamese", "preset_voices"]
    supports = {
        "voice_cloning": False,
        "multilingual": True,
        "offline": False,
        "native_audio": True,
        "openai_compatible_api": True,
    }
    best_for = ["Vietnamese narration", "self-hosted GPU TTS"]
    not_good_for = ["voice cloning", "unverified language-specific quality claims"]
    resource_profile = ResourceProfile(
        cpu_cores=2, ram_mb=2048, vram_mb=0, disk_mb=0, network_required=True
    )
    retry_policy = RetryPolicy(max_retries=0, retryable_errors=[])
    idempotency_key_fields = ["text", "model", "voice", "output_format"]
    side_effects = ["writes audio file to output_path", "sends narration text to configured VieNeu server"]
    user_visible_verification = ["Listen to generated Vietnamese audio for intelligibility and pronunciation"]

    input_schema = {
        "type": "object",
        "required": ["text", "output_path"],
        "properties": {
            "text": {"type": "string", "minLength": 1},
            "model": {"type": "string", "default": DEFAULT_MODEL},
            "voice": {"type": "string", "default": DEFAULT_VOICE},
            "output_format": {"type": "string", "enum": ["wav"], "default": "wav"},
            "output_path": {"type": "string"},
        },
    }

    def get_status(self) -> ToolStatus:
        base_url = _base_url()
        if not base_url.startswith(("http://", "https://")):
            return ToolStatus.UNAVAILABLE
        try:
            headers = {"Accept": "application/json"}
            api_key = os.environ.get("VIENEU_API_KEY", "").strip()
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            request = Request(f"{_api_root(base_url)}/health", headers=headers)
            with urlopen(request, timeout=2) as response:
                return ToolStatus.AVAILABLE if 200 <= response.status < 300 else ToolStatus.UNAVAILABLE
        except (HTTPError, URLError, TimeoutError, OSError, ValueError):
            return ToolStatus.UNAVAILABLE

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        base_url = _base_url()
        if not base_url.startswith(("http://", "https://")):
            return ToolResult(success=False, error="VieNeu server chưa được cấu hình: thiếu VIENEU_API_BASE_URL.")

        output_path = Path(inputs["output_path"])
        output_path.parent.mkdir(parents=True, exist_ok=True)
        endpoint = f"{_api_root(base_url)}/v1/audio/speech"
        payload = {
            "model": str(inputs.get("model") or DEFAULT_MODEL),
            "voice": str(inputs.get("voice") or DEFAULT_VOICE),
            "input": str(inputs["text"]),
            "response_format": "wav",
        }
        headers = {"Content-Type": "application/json", "Accept": "audio/wav"}
        api_key = os.environ.get("VIENEU_API_KEY", "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        started = time.time()
        try:
            request = Request(endpoint, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
            with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                audio = response.read()
            if not audio:
                return ToolResult(success=False, error="VieNeu server trả về file WAV rỗng.")
            output_path.write_bytes(audio)
        except HTTPError as exc:
            detail = exc.read(1200).decode("utf-8", errors="replace")
            return ToolResult(success=False, error=f"VieNeu API trả HTTP {exc.code}: {detail}")
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            return ToolResult(success=False, error=f"Không gọi được VieNeu API: {exc}")

        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "model": payload["model"],
                "voice": payload["voice"],
                "text_length": len(payload["input"]),
                "output": str(output_path),
                "format": "wav",
            },
            artifacts=[str(output_path)],
            duration_seconds=round(time.time() - started, 2),
            cost_usd=None,  # The GPU lease manager, not this API adapter, owns compute billing.
            model=payload["model"],
        )
