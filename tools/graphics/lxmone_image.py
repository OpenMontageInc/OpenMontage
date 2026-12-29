"""Opt-in lxmone.xyz image generation adapter (/v1/images/generations).

Strictly opt-in: unavailable unless ``LXMONE_API_KEY`` is configured.
"""

from __future__ import annotations

import base64
import time
import uuid
from pathlib import Path
from typing import Any

from tools import lxmone_client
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

_DEFAULT_MODEL = "seedream-5.5"

IMAGE_MODELS: dict[str, dict[str, Any]] = {
    "seedream-5.5": {
        "operations": ("text_to_image",),
        "default_size": "1024x1024",
        "doc_url": "https://lxmone.xyz/docs/",
    },
}


class LxmoneImage(BaseTool):
    """Generate images via lxmone.xyz OpenAI-compatible /v1/images/generations."""

    name = "lxmone_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "lxmone"
    hosting_provider = "lxmone"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = [f"env:{lxmone_client.ENV_API_KEY}"]
    install_instructions = lxmone_client.INSTALL_INSTRUCTIONS
    agent_skills = ["provider-model-refresh"]

    capabilities = ["generate_image", "text_to_image"]
    supports = {
        "text_to_image": True,
        "custom_size": True,
        "aspect_ratio": True,
        "multiple_outputs": True,
        "multi_model_gateway": True,
    }
    models = {
        model_id: {op: "/images/generations" for op in spec["operations"]}
        for model_id, spec in IMAGE_MODELS.items()
    }
    best_for = [
        "opt-in lxmone.xyz Seedream 5.5 image generation via /v1/images/generations",
    ]
    not_good_for = ["offline generation", "inpainting or mask editing"]
    fallback_tools: list[str] = []

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "description": "Image generation prompt."},
            "model": {
                "type": "string",
                "enum": list(IMAGE_MODELS),
                "default": _DEFAULT_MODEL,
                "description": "Exact lxmone.xyz image model ID.",
            },
            "size": {
                "type": "string",
                "description": "Output WxH dimensions (e.g. 1024x1024, 2048x2048).",
            },
            "width": {"type": "integer", "minimum": 256, "maximum": 4096},
            "height": {"type": "integer", "minimum": 256, "maximum": 4096},
            "aspect_ratio": {"type": "string"},
            "quality": {"type": "string"},
            "seed": {"type": "integer"},
            "n": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1},
            "response_format": {
                "type": "string",
                "enum": ["url", "b64_json"],
                "default": "url",
            },
            "idempotency_key": {
                "type": "string",
                "description": "Optional Idempotency-Key header value; generated automatically if omitted.",
            },
            "external_task_id": {
                "type": "string",
                "description": "Optional caller idempotency identifier used as Idempotency-Key.",
            },
            "base_url": {
                "type": "string",
                "description": "Optional override for LXMONE_BASE_URL (must be https://).",
            },
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=200, network_required=True
    )
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = sorted(
        set(input_schema["properties"])
        - {"output_path", "idempotency_key", "external_task_id", "base_url"}
    )
    side_effects = [
        "submits a single-attempt paid image generation request to lxmone.xyz",
        "writes generated image file(s) to output_path",
    ]
    user_visible_verification = ["Inspect generated image for prompt fidelity"]

    @staticmethod
    def _output_paths(output_path: str | None, count: int) -> list[Path]:
        if not output_path:
            return [Path(f"lxmone_image_{idx + 1}.png") for idx in range(count)]
        base_path = Path(output_path)
        suffix = base_path.suffix or ".png"
        if count == 1:
            return [base_path if base_path.suffix else base_path.with_suffix(suffix)]
        stem_path = base_path.with_suffix("") if base_path.suffix else base_path
        return [
            stem_path.parent / f"{stem_path.name}_{idx + 1}{suffix}"
            for idx in range(count)
        ]

    def get_status(self) -> ToolStatus:
        return (
            ToolStatus.AVAILABLE
            if lxmone_client.get_api_key()
            else ToolStatus.UNAVAILABLE
        )

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["hosting_provider"] = self.hosting_provider
        info["model_catalog"] = {
            model_id: {
                "operations": list(spec["operations"]),
                "endpoint": "/images/generations",
                "default_size": spec["default_size"],
                "doc_url": spec["doc_url"],
                "pricing_status": "quote_required",
            }
            for model_id, spec in IMAGE_MODELS.items()
        }
        return info

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        raise PriceQuoteRequired(
            "Obtain a current price quote from https://lxmone.xyz/docs/ for the selected image model"
        )

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 20.0

    def build_request(self, inputs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """Validate inputs and construct the POST /v1/images/generations payload."""
        model = str(inputs.get("model") or _DEFAULT_MODEL).strip()
        if model not in IMAGE_MODELS:
            raise ValueError(
                f"Unsupported lxmone.xyz image model {model!r}; supported: {list(IMAGE_MODELS)}"
            )
        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required for lxmone_image generation")

        for unsupported in (
            "image_url",
            "image_path",
            "image_urls",
            "image_paths",
            "mask_url",
            "mask_path",
        ):
            if inputs.get(unsupported):
                raise ValueError(
                    f"lxmone_image (/v1/images/generations) does not accept {unsupported}"
                )
        if inputs.get("generation_mode") in {"edit", "precise_edit"}:
            raise ValueError(
                "lxmone_image supports text_to_image generation only, not image editing"
            )

        n = inputs.get("n", 1)
        if isinstance(n, bool) or not isinstance(n, int) or n < 1 or n > 4:
            raise ValueError("n must be an integer between 1 and 4")

        response_format = str(inputs.get("response_format") or "url")
        if response_format not in {"url", "b64_json"}:
            raise ValueError("response_format must be 'url' or 'b64_json'")

        size = inputs.get("size")
        if not size and inputs.get("width") and inputs.get("height"):
            size = f"{int(inputs['width'])}x{int(inputs['height'])}"
        size = str(size or IMAGE_MODELS[model]["default_size"])

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "size": size,
            "n": n,
            "response_format": response_format,
        }
        for optional_key in ("aspect_ratio", "quality", "seed"):
            if inputs.get(optional_key) is not None:
                payload[optional_key] = inputs[optional_key]
        return model, payload

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        api_key = lxmone_client.get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error=f"{lxmone_client.ENV_API_KEY} not set. {self.install_instructions}",
            )

        started = time.time()
        try:
            base_url = lxmone_client.get_base_url(inputs.get("base_url"))
            model, payload = self.build_request(inputs)
            idempotency_key = str(
                inputs.get("idempotency_key")
                or inputs.get("external_task_id")
                or uuid.uuid4()
            )
            response = lxmone_client.submit_billable_post(
                f"{base_url}/images/generations",
                payload,
                api_key,
                idempotency_key=idempotency_key,
            )
            items = response.get("data")
            if not isinstance(items, list) or not items:
                raise lxmone_client.LxmoneError(
                    "lxmone.xyz image generation returned no image outputs"
                )

            out_paths = self._output_paths(inputs.get("output_path"), len(items))
            written: list[str] = []
            source_urls: list[str] = []
            for item, out_path in zip(items, out_paths):
                if not isinstance(item, dict):
                    raise lxmone_client.LxmoneError(
                        "lxmone.xyz returned an invalid image item"
                    )
                if item.get("b64_json"):
                    raw = base64.b64decode(item["b64_json"], validate=True)
                    if not raw:
                        raise ValueError("Provider returned empty base64 image")
                    if len(raw) > lxmone_client.MAX_IMAGE_DOWNLOAD_BYTES:
                        raise ValueError("Decoded image exceeds size limit")
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    part = out_path.with_name(out_path.name + ".part")
                    try:
                        part.write_bytes(raw)
                        part.replace(out_path)
                    except Exception:
                        part.unlink(missing_ok=True)
                        raise
                    written.append(str(out_path))
                elif item.get("url"):
                    url = str(item["url"])
                    lxmone_client.download_media(
                        url,
                        out_path,
                        max_bytes=lxmone_client.MAX_IMAGE_DOWNLOAD_BYTES,
                    )
                    written.append(str(out_path))
                    source_urls.append(url)
                else:
                    raise lxmone_client.LxmoneError(
                        "lxmone.xyz image item contained neither url nor b64_json"
                    )
        except Exception as exc:  # noqa: BLE001
            return ToolResult(
                success=False,
                error=f"lxmone.xyz image generation failed: {exc}",
                data={
                    "provider": self.provider,
                    "hosting_provider": self.hosting_provider,
                },
                duration_seconds=round(time.time() - started, 2),
            )

        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "hosting_provider": self.hosting_provider,
                "model": model,
                "prompt": payload["prompt"],
                "operation": "text_to_image",
                "output": written[0],
                "output_path": written[0],
                "outputs": written,
                "images_generated": len(written),
                "source_urls": source_urls,
                "idempotency_key": idempotency_key,
                "usage": response.get("usage"),
                "cost_status": "usage_reported_unpriced",
            },
            artifacts=written,
            cost_usd=None,
            duration_seconds=round(time.time() - started, 2),
            model=model,
        )
