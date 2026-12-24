"""OpenRouter image generation and reference-image editing tool."""

from __future__ import annotations

import base64
import math
import time
from pathlib import Path
from typing import Any

import requests
from jsonschema import validate

from tools import openrouter_media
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
from tools.provider_pricing import PriceQuoteRequired

_DEFAULT_MODEL = "black-forest-labs/flux.2-pro"
_COMMON_RATIOS = (
    ("1:1", 1.0),
    ("16:9", 16 / 9),
    ("9:16", 9 / 16),
    ("4:3", 4 / 3),
    ("3:4", 3 / 4),
    ("3:2", 3 / 2),
    ("2:3", 2 / 3),
    ("21:9", 21 / 9),
)


def _aspect_ratio_from_dimensions(width: int, height: int) -> str:
    if width <= 0 or height <= 0:
        return "1:1"
    target = width / height
    best_label = "1:1"
    best_diff = math.inf
    for label, ratio in _COMMON_RATIOS:
        diff = abs(ratio - target)
        if diff < best_diff:
            best_diff = diff
            best_label = label
    return best_label


class OpenRouterImage(BaseTool):
    """Generate and edit images across models via OpenRouter's Images API."""

    name = "openrouter_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "openrouter"
    hosting_provider = "openrouter"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.SEEDED
    runtime = ToolRuntime.API

    dependencies = ["env:OPENROUTER_API_KEY"]
    install_instructions = openrouter_media.INSTALL_INSTRUCTIONS
    agent_skills = ["openrouter-media"]

    capabilities = ["generate_image", "text_to_image", "image_edit"]
    supports = {
        "aspect_ratio": True,
        "custom_size": True,
        "image_edit": True,
        "multiple_reference_images": True,
        "seed": True,
        "multi_model_gateway": True,
    }
    best_for = [
        "multi-provider image generation and reference edits through one OPENROUTER_API_KEY",
        "FLUX.2, Gemini Image, GPT Image, Seedream, Qwen Image, Recraft, and Grok Imagine slugs",
    ]
    not_good_for = ["offline generation"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "minLength": 1},
            "model": {"type": "string", "default": _DEFAULT_MODEL},
            "generation_mode": {
                "type": "string",
                "enum": ["generate", "edit", "precise_edit"],
                "default": "generate",
            },
            "aspect_ratio": {"type": "string"},
            "resolution": {"type": "string"},
            "size": {"type": "string"},
            "width": {"type": "integer", "minimum": 1},
            "height": {"type": "integer", "minimum": 1},
            "quality": {
                "type": "string",
                "enum": ["auto", "low", "medium", "high", "standard", "hd"],
            },
            "background": {
                "type": "string",
                "enum": ["auto", "transparent", "opaque"],
            },
            "output_format": {
                "type": "string",
                "enum": ["png", "jpeg", "webp"],
            },
            "n": {"type": "integer", "minimum": 1, "maximum": 10},
            "seed": {"type": "integer"},
            "image_path": {"type": "string"},
            "image_paths": {"type": "array", "items": {"type": "string"}},
            "image_url": {"type": "string"},
            "image_urls": {"type": "array", "items": {"type": "string"}},
            "provider_routing": {"type": "object"},
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=200, network_required=True
    )
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = [
        "prompt",
        "model",
        "aspect_ratio",
        "resolution",
        "size",
        "n",
        "seed",
    ]
    side_effects = ["calls OpenRouter Images API", "writes generated image files"]
    user_visible_verification = ["Inspect generated image for prompt fidelity and composition"]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if openrouter_media.get_api_key() else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        raise PriceQuoteRequired(
            "OpenRouter image pricing depends on the selected model slug"
        )

    def _build_payload(self, inputs: dict[str, Any], model: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model,
            "prompt": inputs["prompt"],
        }
        if inputs.get("aspect_ratio"):
            payload["aspect_ratio"] = inputs["aspect_ratio"]
        elif inputs.get("size"):
            payload["size"] = inputs["size"]
        elif inputs.get("width") and inputs.get("height"):
            payload["aspect_ratio"] = _aspect_ratio_from_dimensions(
                int(inputs["width"]), int(inputs["height"])
            )

        if inputs.get("resolution"):
            payload["resolution"] = inputs["resolution"]
        if inputs.get("quality") and inputs["quality"] != "auto":
            payload["quality"] = inputs["quality"]
        if inputs.get("background") and inputs["background"] != "auto":
            payload["background"] = inputs["background"]
        if inputs.get("output_format"):
            payload["output_format"] = inputs["output_format"]
        if inputs.get("n") is not None:
            payload["n"] = int(inputs["n"])
        if inputs.get("seed") is not None:
            payload["seed"] = int(inputs["seed"])
        if inputs.get("provider_routing") is not None:
            payload["provider"] = inputs["provider_routing"]

        references: list[dict[str, Any]] = []
        for path_item in [
            *([inputs["image_path"]] if inputs.get("image_path") else []),
            *(inputs.get("image_paths") or []),
        ]:
            references.append(
                {
                    "type": "image_url",
                    "image_url": {"url": openrouter_media.encode_image_data_url(path_item)},
                }
            )
        for url_item in [
            *([inputs["image_url"]] if inputs.get("image_url") else []),
            *(inputs.get("image_urls") or []),
        ]:
            references.append(
                {
                    "type": "image_url",
                    "image_url": {"url": str(url_item)},
                }
            )
        if references:
            payload["input_references"] = references
        return payload

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        api_key = openrouter_media.get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error=f"{self.name}: {openrouter_media.INSTALL_INSTRUCTIONS}",
            )

        started = time.time()
        try:
            validate(inputs, self.input_schema)
            prompt = str(inputs["prompt"]).strip()
            if not prompt:
                raise ValueError("prompt cannot be empty")
            model = str(inputs.get("model") or _DEFAULT_MODEL).strip() or _DEFAULT_MODEL
            payload = self._build_payload({**inputs, "prompt": prompt}, model)

            url = f"{openrouter_media.get_base_url()}/images"
            headers = {
                **openrouter_media.auth_headers(api_key),
                "Content-Type": "application/json",
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=180)
            if not resp.ok:
                raise RuntimeError(openrouter_media.format_http_error(resp))

            body = resp.json()
            items = body.get("data") if isinstance(body, dict) else None
            if not isinstance(items, list) or not items:
                raise RuntimeError("OpenRouter returned no generated image data")

            requested = Path(inputs.get("output_path") or f"{self.name}.png")
            requested.parent.mkdir(parents=True, exist_ok=True)
            saved_paths: list[Path] = []
            for idx, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                b64 = item.get("b64_json")
                img_url = item.get("url")
                if isinstance(b64, str) and b64:
                    raw = base64.b64decode(b64)
                elif isinstance(img_url, str) and img_url:
                    # Signed URLs carry their own credentials; never forward auth.
                    dl = requests.get(img_url, timeout=60)
                    dl.raise_for_status()
                    raw = dl.content
                else:
                    continue

                ext = openrouter_media.ext_from_media_type(
                    item.get("media_type"),
                    raw,
                    default=requested.suffix or ".png",
                )
                if idx == 0:
                    out_path = requested.with_suffix(ext)
                else:
                    out_path = requested.with_name(f"{requested.stem}_{idx + 1}{ext}")
                temp = out_path.with_name(out_path.name + ".part")
                temp.write_bytes(raw)
                temp.replace(out_path)
                saved_paths.append(out_path)

            if not saved_paths:
                raise RuntimeError("OpenRouter image entries lacked b64_json and url")

            cost_usd = openrouter_media.extract_usage_cost(body)
        except Exception as exc:  # noqa: BLE001
            return ToolResult(
                success=False,
                error=f"{self.name}: {type(exc).__name__}: {exc}",
            )

        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "model": model,
                "prompt": prompt,
                "output": str(saved_paths[0]),
                "output_path": str(saved_paths[0]),
                "outputs": [str(p) for p in saved_paths],
                "cost_status": "settled" if cost_usd is not None else "unquoted",
            },
            artifacts=[str(p) for p in saved_paths],
            cost_usd=cost_usd,
            duration_seconds=round(time.time() - started, 2),
            model=model,
        )
