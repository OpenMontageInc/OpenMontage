"""Select and route local LLM operations according to OpenMontage configuration."""

from __future__ import annotations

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


class LLMSelector(BaseTool):
    name = "llm_selector"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "llm"
    provider = "selector"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.LOCAL

    agent_skills = []
    capabilities = [
        "select_llm_provider",
        "discover_models",
        "check_llm_health",
        "chat",
    ]
    supports = {
        "user_preference_routing": True,
        "provider_discovery": True,
        "local_only": True,
    }
    best_for = [
        "route pipeline helper tasks to configured local LLM",
        "discover available local models",
        "verify local inference server health before a task",
    ]
    not_good_for = [
        "selecting cloud model providers not registered as OpenMontage tools",
        "replacing the coding assistant's own model",
    ]
    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["health", "models", "chat"],
                "description": "The local model operation to route.",
            },
            "provider": {
                "type": "string",
                "enum": ["auto", "ollama", "lmstudio"],
                "default": "auto",
            },
            "base_url": {"type": "string"},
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
            "selected_tool": {"type": "string"},
            "selected_provider": {"type": "string"},
            "selected_model": {"type": "string"},
            "selection_reason": {"type": "string"},
            "text": {"type": "string"},
            "models": {"type": "array"},
            "healthy": {"type": "boolean"},
        },
    }
    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=4096, vram_mb=0, disk_mb=0, network_required=False
    )
    side_effects = []
    fallback_tools = ["local_llm"]
    user_visible_verification = [
        "Check health before routing substantial work",
        "Report the selected provider and model",
    ]

    def _local_tool(self):
        from tools.llm.local_llm import LocalLLM

        return LocalLLM()

    @property
    def provider_matrix(self) -> dict[str, dict[str, str]]:
        return {
            "ollama": {"tool": "local_llm", "strength": "local Ollama inference"},
            "lmstudio": {
                "tool": "local_llm",
                "strength": "OpenAI-compatible LM Studio inference",
            },
        }

    def get_status(self) -> ToolStatus:
        return self._local_tool().get_status()

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        import os

        from lib.config_model import OpenMontageConfig

        operation = inputs["operation"]
        if operation not in {"health", "models", "chat"}:
            return ToolResult(
                success=False, error=f"Unsupported LLM operation: {operation}"
            )

        configured_provider = (
            os.environ.get("OPENMONTAGE_LLM_PROVIDER")
            or OpenMontageConfig.load().llm.provider
        ).lower()
        requested_provider = inputs.get("provider", "auto")
        provider = (
            configured_provider if requested_provider == "auto" else requested_provider
        )
        if provider not in {"ollama", "lmstudio"}:
            return ToolResult(
                success=False,
                error=(
                    f"Configured provider {provider!r} is not supported by "
                    "llm_selector. "
                    "Set llm.provider to 'ollama' or 'lmstudio', or pass provider "
                    "explicitly. This selector does not replace the assistant model."
                ),
            )

        delegated = dict(inputs)
        delegated["provider"] = provider
        delegated["operation"] = operation
        result = self._local_tool().execute(delegated)
        if result.success:
            result.data["selected_tool"] = "local_llm"
            result.data["selected_provider"] = provider
            if operation == "chat":
                result.data["selected_model"] = result.data.get("model")
            selection_source = (
                "configured provider"
                if requested_provider == "auto"
                else "explicit preference"
            )
            result.data["selection_reason"] = (
                f"Resolved {selection_source} to {provider}."
            )
        return result
