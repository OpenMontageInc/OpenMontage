"""GenMagic multi-model image generation and reference editing tool."""

from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Any

from tools import genmagic_client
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

DEFAULT_IMAGE_MODEL = "google/gemini-nano-banana-3"

SUPPORTED_IMAGE_MODELS = (
    "google/gemini-nano-banana-3",
    "google/gemini-nano-banana-2.1",
    "black-forest-labs/flux-3-image-klein",
    "black-forest-labs/flux-3-1-image",
    "openai/gpt-image-2.6-flare",
    "bytedance-seed/seedream-5-5",
    "recraft/recraft-v4.1",
)

SUPPORTED_SIZES = (
    "1024x1024",
    "1536x1024",
    "1024x1536",
    "1792x1024",
    "1024x1792",
)


class GenMagicImage(BaseTool):
    name = "genmagic_image"
    version = "1.0.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "genmagic"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["env:GENMAGIC_API_KEY"]
    install_instructions = genmagic_client.INSTALL_INSTRUCTIONS
    agent_skills: list[str] = []

    capabilities = ["generate_image", "text_to_image", "image_edit"]
    supports = {
        "custom_size": True,
        "image_edit": True,
        "multiple_reference_images": True,
        "multi_model_gateway": True,
    }
    best_for = [
        "Generating and editing images across Nano Banana 3, FLUX 3.1, GPT Image 2.6, Seedream 5.5, and Recraft v4.1 on one key",
        "Pay-as-you-go image production without separate provider subscriptions",
    ]
    not_good_for = ["offline generation"]
    fallback_tools = ["flux_image", "google_imagen", "openai_image"]
    quality_score = 0.87

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string"},
            "model": {"type": "string", "default": DEFAULT_IMAGE_MODEL},
            "size": {"type": "string", "enum": list(SUPPORTED_SIZES), "default": "1024x1024"},
            "output_format": {"type": "string", "enum": ["png", "jpeg", "webp"], "default": "png"},
            "image_url": {"type": "string"},
            "image_path": {"type": "string"},
            "image_urls": {"type": "array", "items": {"type": "string"}},
            "image_paths": {"type": "array", "items": {"type": "string"}},
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256, disk_mb=100, network_required=True)
    retry_policy = RetryPolicy(max_retries=1, retryable_errors=["rate_limit", "timeout"])
    idempotency_key_fields = ["prompt", "model", "size", "output_format"]
    side_effects = ["writes image file to output_path", "calls GenMagic Images API"]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if genmagic_client.get_api_key() else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        model = str(inputs.get("model") or DEFAULT_IMAGE_MODEL)
        if "klein" in model:
            return 0.014
        if "flux-3-1" in model:
            return 0.023
        return 0.06

    def _build_payload(self, inputs: dict[str, Any]) -> dict[str, Any]:
        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required")
        model = str(inputs.get("model") or DEFAULT_IMAGE_MODEL).strip()
        size = str(inputs.get("size") or "1024x1024")
        if size not in SUPPORTED_SIZES:
            raise ValueError(f"Unsupported size {size!r}; choose from {SUPPORTED_SIZES}")
        output_format = str(inputs.get("output_format") or "png")
        if output_format not in ("png", "jpeg", "webp"):
            raise ValueError(f"Unsupported output_format {output_format!r}")

        refs: list[str] = []
        if inputs.get("image_url"):
            refs.append(str(inputs["image_url"]))
        if inputs.get("image_path"):
            refs.append(str(inputs["image_path"]))
        refs.extend(str(x) for x in (inputs.get("image_urls") or []))
        refs.extend(str(x) for x in (inputs.get("image_paths") or []))
        if len(refs) > 16:
            raise ValueError("GenMagic supports at most 16 reference images")

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "size": size,
            "n": 1,
            "output_format": output_format,
            "response_format": "b64_json",
        }
        if refs:
            encoded = [genmagic_client.encode_media_reference(ref) for ref in refs]
            payload["image"] = encoded[0] if len(encoded) == 1 else encoded
        return payload

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        api_key = genmagic_client.get_api_key()
        if not api_key:
            return ToolResult(success=False, error="GENMAGIC_API_KEY not set. " + self.install_instructions)

        started = time.time()
        try:
            payload = self._build_payload(inputs)
            body, headers = genmagic_client.post_json("/images/generations", payload, api_key)
            items = body.get("data")
            if not isinstance(items, list) or not items or not isinstance(items[0], dict):
                raise genmagic_client.GenMagicError("GenMagic returned no image data")
            item = items[0]
            ext = payload["output_format"]
            output_path = Path(inputs.get("output_path") or f"genmagic_image.{ext}")
            output_path.parent.mkdir(parents=True, exist_ok=True)

            if isinstance(item.get("b64_json"), str) and item["b64_json"]:
                output_path.write_bytes(base64.b64decode(item["b64_json"]))
            elif isinstance(item.get("url"), str) and item["url"]:
                genmagic_client.download_file(item["url"], output_path)
            else:
                raise genmagic_client.GenMagicError("GenMagic response contained neither b64_json nor url")

            cost_usd = genmagic_client.cost_usd_from_headers(headers)
        except Exception as exc:  # noqa: BLE001
            return ToolResult(success=False, error=f"GenMagic image generation failed: {exc}", cost_usd=0.0)

        return ToolResult(
            success=True,
            data={
                "provider": "genmagic",
                "model": payload["model"],
                "prompt": payload["prompt"],
                "output": str(output_path),
                "output_path": str(output_path),
                "revised_prompt": item.get("revised_prompt"),
            },
            artifacts=[str(output_path)],
            cost_usd=cost_usd if cost_usd is not None else self.estimate_cost(inputs),
            duration_seconds=round(time.time() - started, 2),
            model=payload["model"],
        )
