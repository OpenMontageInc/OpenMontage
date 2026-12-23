"""Health, model discovery, and chat for local Ollama and LM Studio servers."""

from __future__ import annotations

import ipaddress
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)

_DEFAULT_URLS = {
    "ollama": "http://localhost:11434",
    "lmstudio": "http://localhost:1234/v1",
}


def _is_loopback_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(url)
        port = parsed.port
    except ValueError:
        return False
    if parsed.scheme != "http" or parsed.username or parsed.password:
        return False
    if parsed.query or parsed.fragment or not parsed.hostname:
        return False
    if port is not None and not 1 <= port <= 65535:
        return False
    host = parsed.hostname.lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class LocalLLM(BaseTool):
    name = "local_llm"
    version = "0.2.0"
    tier = ToolTier.CORE
    capability = "llm"
    provider = "local"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.LOCAL

    dependencies = []
    install_instructions = (
        "Run Ollama at http://localhost:11434 or LM Studio's local server "
        "(usually http://localhost:1234/v1). No paid API key is required."
    )
    agent_skills = []
    capabilities = ["chat", "text_generation", "model_discovery", "health_check"]
    supports = {
        "providers": ["ollama", "lmstudio"],
        "operations": ["health", "models", "chat"],
        "offline_inference": True,
    }
    best_for = [
        "offline script and idea assistance",
        "free local classification and extraction",
        "low-cost development and testing",
    ]
    not_good_for = [
        "latency-sensitive cloud production",
        "tasks needing a GPU-class model on low-memory machines",
        "guaranteed factual research without verification",
    ]
    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {"type": "string", "enum": ["health", "models", "chat"]},
            "provider": {
                "type": "string",
                "enum": ["ollama", "lmstudio"],
                "description": (
                    "Defaults to config.yaml llm.provider or "
                    "OPENMONTAGE_LLM_PROVIDER."
                ),
            },
            "base_url": {
                "type": "string",
                "description": "Local server URL; loopback hosts only.",
            },
            "model": {"type": "string"},
            "prompt": {"type": "string"},
            "messages": {"type": "array", "items": {"type": "object"}},
            "temperature": {"type": "number", "minimum": 0, "maximum": 2},
            "max_tokens": {"type": "integer", "minimum": 1, "maximum": 32768},
            "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "provider": {"type": "string"},
            "model": {"type": "string"},
            "models": {"type": "array"},
            "healthy": {"type": "boolean"},
            "usage": {"type": "object"},
        },
    }
    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=4096, vram_mb=0, disk_mb=0, network_required=False
    )
    idempotency_key_fields = [
        "operation",
        "provider",
        "base_url",
        "model",
        "prompt",
        "messages",
    ]
    side_effects = []
    fallback_tools = []
    user_visible_verification = [
        "Use the health operation to confirm the configured local server is reachable",
        "Inspect available models before choosing one",
        "Spot-check generated facts and output format",
    ]

    @staticmethod
    def _configuration(inputs: dict[str, Any]) -> tuple[str, str, int, str | None]:
        from lib.config_model import OpenMontageConfig

        config = OpenMontageConfig.load()
        provider = str(
            inputs.get("provider")
            or os.environ.get("OPENMONTAGE_LLM_PROVIDER")
            or config.llm.provider
        ).lower()
        if provider not in _DEFAULT_URLS:
            raise ValueError(
                f"Unsupported configured LLM provider {provider!r}; "
                "local_llm supports 'ollama' and 'lmstudio'."
            )

        env_url = os.environ.get(
            "OLLAMA_BASE_URL" if provider == "ollama" else "LM_STUDIO_BASE_URL"
        )
        base_url = str(
            inputs.get("base_url")
            or env_url
            or config.llm.base_url
            or _DEFAULT_URLS[provider]
        ).rstrip("/")
        if not _is_loopback_url(base_url):
            raise ValueError(
                "Local LLM base_url must use http:// and a loopback host "
                "(localhost, 127.0.0.1, or ::1)."
            )

        model = (
            inputs.get("model")
            or os.environ.get("OPENMONTAGE_LLM_MODEL")
            or config.llm.model
        )
        timeout = inputs.get("timeout_seconds", config.llm.timeout_seconds)
        return provider, base_url, int(timeout), model

    @staticmethod
    def _request(
        url: str, *, payload: dict[str, Any] | None = None, timeout: int = 120
    ) -> tuple[dict[str, Any] | None, str | None]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"} if data is not None else {},
            method="POST" if data is not None else "GET",
        )
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(request, timeout=timeout) as response:
                body = response.read().decode("utf-8")
            parsed = json.loads(body)
            if not isinstance(parsed, dict):
                return None, "Local LLM server returned a non-object JSON response."
            return parsed, None
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            return None, f"Local LLM server returned HTTP {exc.code}: {detail}"
        except (urllib.error.URLError, TimeoutError) as exc:
            return None, f"Local LLM server is unreachable at {url}: {exc}"
        except json.JSONDecodeError as exc:
            return None, f"Local LLM server returned invalid JSON: {exc}"

    @staticmethod
    def _models_endpoint(provider: str, base_url: str) -> str:
        if provider == "ollama":
            return f"{base_url}/api/tags"
        return f"{base_url}/models"

    def get_status(self) -> ToolStatus:
        try:
            provider, base_url, _, _ = self._configuration({})
        except (ValueError, OSError):
            return ToolStatus.UNAVAILABLE
        payload, error = self._request(
            self._models_endpoint(provider, base_url),
            timeout=0.5,
        )
        return (
            ToolStatus.AVAILABLE
            if payload is not None and error is None
            else ToolStatus.UNAVAILABLE
        )

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        operation = inputs["operation"]
        if operation not in {"health", "models", "chat"}:
            return ToolResult(
                success=False, error=f"Unknown local LLM operation: {operation}"
            )
        try:
            provider, base_url, timeout, configured_model = self._configuration(inputs)
        except (ValueError, OSError) as exc:
            return ToolResult(success=False, error=str(exc))

        if operation in {"health", "models"}:
            endpoint = self._models_endpoint(provider, base_url)
            payload, error = self._request(endpoint, timeout=timeout)
            if error:
                return ToolResult(success=False, error=error)
            if provider == "ollama":
                models = [
                    item.get("name") or item.get("model")
                    for item in payload.get("models", [])
                    if isinstance(item, dict)
                    and (item.get("name") or item.get("model"))
                ]
            else:
                models = [
                    item.get("id")
                    for item in payload.get("data", [])
                    if isinstance(item, dict) and item.get("id")
                ]
            return ToolResult(
                success=True,
                data={
                    "operation": operation,
                    "provider": provider,
                    "base_url": base_url,
                    "healthy": True,
                    "models": models,
                    "model_count": len(models),
                    "configured_model": configured_model,
                },
                duration_seconds=round(time.time() - started, 3),
            )

        model = inputs.get("model") or configured_model
        models_payload, models_error = self._request(
            self._models_endpoint(provider, base_url),
            timeout=timeout,
        )
        if models_error:
            return ToolResult(success=False, error=models_error)
        if provider == "ollama":
            available_models = [
                item.get("name") or item.get("model")
                for item in models_payload.get("models", [])
                if isinstance(item, dict) and (item.get("name") or item.get("model"))
            ]
        else:
            available_models = [
                item.get("id")
                for item in models_payload.get("data", [])
                if isinstance(item, dict) and item.get("id")
            ]
        if not model and available_models:
            model = available_models[0]
        if not model:
            return ToolResult(
                success=False,
                error=(
                    "No local models are available. Download or load one, then "
                    "run operation='models'."
                ),
            )
        if model not in available_models:
            return ToolResult(
                success=False,
                error=(
                    f"Model {model!r} is not available from {provider}. "
                    f"Available models: {', '.join(available_models) or '(none)'}."
                ),
            )
        messages = inputs.get("messages")
        if messages is None:
            prompt = inputs.get("prompt")
            if not prompt:
                return ToolResult(
                    success=False, error="chat requires prompt or messages."
                )
            messages = [{"role": "user", "content": prompt}]

        if provider == "ollama":
            endpoint = f"{base_url}/api/chat"
            body: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "stream": False,
                "options": {"temperature": inputs.get("temperature", 0.7)},
            }
            if inputs.get("max_tokens") is not None:
                body["options"]["num_predict"] = inputs["max_tokens"]
        else:
            endpoint = f"{base_url}/chat/completions"
            body = {
                "model": model,
                "messages": messages,
                "temperature": inputs.get("temperature", 0.7),
                "stream": False,
            }
            if inputs.get("max_tokens") is not None:
                body["max_tokens"] = inputs["max_tokens"]

        payload, error = self._request(endpoint, payload=body, timeout=timeout)
        if error:
            return ToolResult(success=False, error=error)
        if provider == "ollama":
            message = payload.get("message")
            text = message.get("content") if isinstance(message, dict) else None
            usage = {
                "prompt_tokens": payload.get("prompt_eval_count"),
                "completion_tokens": payload.get("eval_count"),
            }
        else:
            choices = payload.get("choices") or []
            message = (
                choices[0].get("message")
                if choices and isinstance(choices[0], dict)
                else None
            )
            text = message.get("content") if isinstance(message, dict) else None
            usage = payload.get("usage") or {}
        if not isinstance(text, str) or not text:
            return ToolResult(
                success=False,
                error=f"{provider} returned no text for the chat completion.",
            )
        return ToolResult(
            success=True,
            data={
                "operation": "chat",
                "text": text,
                "provider": provider,
                "model": model,
                "available_models": available_models,
                "usage": usage,
            },
            duration_seconds=round(time.time() - started, 3),
            model=model,
        )
