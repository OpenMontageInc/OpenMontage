"""Orvado multi-model image generation and editing provider tool."""

from __future__ import annotations

import mimetypes
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from tools import orvado_client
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
from tools.orvado_models import (
    GPT_IMAGE_QUALITIES,
    GPT_IMAGE_SIZES,
    IMAGE_ASPECT_RATIOS,
    IMAGE_MODELS,
    IMAGE_ROUTES,
    PRICING_URL,
    PRICING_VERIFIED_ON,
    estimate_image_cost,
    resolve_image_model,
)
from tools.provider_pricing import PriceQuoteRequired

_DEFAULT_MODEL = "gpt-image-2.6-sunburst"
_DEFAULT_GPT_SIZE = "1024x1024"
_MAX_IMAGE_COUNT = 4
_MAX_EDIT_INPUT_IMAGES = 4


def _is_remote(entry: str) -> bool:
    return str(entry).strip().lower().startswith(("http://", "https://"))


def _guess_mime(name: str) -> str:
    mime, _ = mimetypes.guess_type(name)
    if mime and mime.startswith("image/"):
        return mime
    suffix = Path(name).suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".png": "image/png",
    }.get(suffix, "image/png")


def _load_edit_image(source: str, index: int) -> tuple[str, bytes, str]:
    cleaned = str(source).strip()
    if _is_remote(cleaned):
        content, mime = orvado_client.download_bytes(cleaned)
        parsed_name = Path(urlparse(cleaned).path).name or f"reference-{index + 1}.png"
        resolved_mime = mime if mime.startswith("image/") else _guess_mime(parsed_name)
        return parsed_name, content, resolved_mime

    path = Path(cleaned)
    if not path.is_file():
        raise ValueError(f"Orvado image edit input file not found: {path}")
    content = path.read_bytes()
    if not content:
        raise ValueError(f"Orvado image edit input file is empty: {path}")
    return path.name, content, _guess_mime(path.name)


class OrvadoImage(BaseTool):
    name = "orvado_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "orvado"
    hosting_provider = "orvado"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["env:ORVADO_API_KEY"]
    install_instructions = orvado_client.INSTALL_INSTRUCTIONS
    agent_skills = ["orvado"]

    capabilities = ["generate_image", "text_to_image", "image_edit"]
    supports = {
        "custom_size": True,
        "aspect_ratio": True,
        "image_edit": True,
        "multiple_reference_images": True,
        "multi_model_gateway": True,
    }
    provider_matrix = {
        model_id: dict(routes) for model_id, routes in IMAGE_ROUTES.items()
    }
    best_for = [
        "GPT Image 2.5/2.6 and Nano Banana 2/2.1/3/Pro generation and editing under one ORVADO_API_KEY",
        "multi-reference image editing (up to 4 reference images via multipart upload)",
        "1k/2k/4k resolution control on Nano Banana and quality/size tiers on GPT Image 2.6",
    ]
    not_good_for = ["offline generation", "batches of more than 4 images per request"]
    fallback_tools = ["atlas_image", "flux_image", "google_imagen", "openai_image"]
    quality_score = 0.86

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "minLength": 1},
            "model": {
                "type": "string",
                "default": _DEFAULT_MODEL,
                "enum": sorted(IMAGE_MODELS),
                "description": (
                    "Exact live Orvado image model id (see get_info()['model_catalog'])."
                ),
            },
            "generation_mode": {
                "type": "string",
                "enum": ["generate", "edit"],
                "default": "generate",
                "description": "Set to 'edit' (or pass reference images) to use /v1/images/edits.",
            },
            "n": {
                "type": "integer",
                "minimum": 1,
                "maximum": _MAX_IMAGE_COUNT,
                "default": 1,
                "description": "Number of images to generate (1-4).",
            },
            "size": {
                "type": "string",
                "description": (
                    "Explicit WxH size string (e.g. 1024x1024, 1536x1024, 2048x2048). "
                    f"Common sizes: {', '.join(GPT_IMAGE_SIZES)}."
                ),
            },
            "width": {"type": "integer", "description": "Image width in pixels."},
            "height": {"type": "integer", "description": "Image height in pixels."},
            "aspect_ratio": {
                "type": "string",
                "enum": list(IMAGE_ASPECT_RATIOS),
                "description": "Aspect ratio for Nano Banana models.",
            },
            "resolution": {
                "type": "string",
                "description": "Resolution tier (1k, 2k, 4k) for Nano Banana models.",
            },
            "quality": {
                "type": "string",
                "enum": list(GPT_IMAGE_QUALITIES),
                "description": "Quality tier (auto, low, medium, high) for GPT Image models.",
            },
            "output_format": {
                "type": "string",
                "enum": ["png", "jpeg", "webp"],
                "description": "Output image format when supported by the model.",
            },
            "image_url": {"type": "string"},
            "image_path": {"type": "string"},
            "image_urls": {"type": "array", "items": {"type": "string"}},
            "image_paths": {"type": "array", "items": {"type": "string"}},
            "dry_run": {
                "type": "boolean",
                "default": False,
                "description": "Validate parameters and return estimated cost without calling the API.",
            },
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, disk_mb=250, network_required=True
    )
    # Paid submission: never retry automatically.
    retry_policy = RetryPolicy(max_retries=0)
    idempotency_key_fields = [
        "prompt",
        "model",
        "generation_mode",
        "n",
        "size",
        "width",
        "height",
        "aspect_ratio",
        "resolution",
        "quality",
        "output_format",
        "image_url",
        "image_path",
        "image_urls",
        "image_paths",
    ]
    side_effects = [
        "calls Orvado image API",
        "writes generated image files to output_path",
    ]
    user_visible_verification = [
        "Inspect generated images for prompt fidelity, framing, and edit consistency"
    ]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if orvado_client.get_api_key() else ToolStatus.UNAVAILABLE

    def get_info(self) -> dict[str, Any]:
        info = super().get_info()
        info["pricing_url"] = PRICING_URL
        info["pricing_verified_on"] = PRICING_VERIFIED_ON
        info["model_catalog"] = {
            model_id: {
                "vendor": spec["vendor"],
                "family": spec["family"],
                "style": spec["style"],
                "operations": list(spec["operations"]),
                "max_count": spec["max_count"],
                "max_input_images": spec["max_input_images"],
                "pricing_unit": spec["pricing_unit"],
                **(
                    {"resolutions": list(spec["resolutions"])}
                    if "resolutions" in spec
                    else {}
                ),
                **(
                    {"size_prices_usd": dict(spec["size_prices_usd"])}
                    if "size_prices_usd" in spec
                    else {}
                ),
                **(
                    {"quality_size_prices_usd": spec["quality_size_prices_usd"]}
                    if "quality_size_prices_usd" in spec
                    else {}
                ),
            }
            for model_id, spec in IMAGE_MODELS.items()
        }
        return info

    @staticmethod
    def _collect_sources(inputs: dict[str, Any]) -> list[str]:
        sources: list[str] = []
        if inputs.get("image_url"):
            sources.append(str(inputs["image_url"]))
        sources.extend(str(v) for v in (inputs.get("image_urls") or []) if v)
        if inputs.get("image_path"):
            sources.append(str(inputs["image_path"]))
        sources.extend(str(v) for v in (inputs.get("image_paths") or []) if v)
        return sources

    @staticmethod
    def _resolve_size(inputs: dict[str, Any]) -> str | None:
        raw_size = inputs.get("size")
        if raw_size is not None and str(raw_size).strip():
            return str(raw_size).strip().lower()
        width = inputs.get("width")
        height = inputs.get("height")
        if width is not None and height is not None:
            w = int(width)
            h = int(height)
            if w <= 0 or h <= 0:
                raise ValueError("width and height must be positive integers.")
            return f"{w}x{h}"
        return None

    def _build_request(
        self, inputs: dict[str, Any]
    ) -> tuple[str, str, dict[str, Any], list[str]]:
        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("Orvado image generation requires a non-empty prompt.")

        requested_model = str(inputs.get("model") or _DEFAULT_MODEL).strip()
        model, spec = resolve_image_model(requested_model)

        sources = self._collect_sources(inputs)
        explicit_mode = inputs.get("generation_mode")
        if explicit_mode is None:
            mode = "edit" if sources else "generate"
        else:
            mode = str(explicit_mode).strip().lower()
            if mode not in {"generate", "edit"}:
                raise ValueError(
                    f"Unsupported Orvado generation_mode {mode!r}; choose 'generate' or 'edit'."
                )
            if mode == "generate" and sources:
                mode = "edit"

        if mode == "edit":
            if not sources:
                raise ValueError(
                    "Orvado image edit requires at least one reference image "
                    "(image_path, image_paths, image_url, or image_urls)."
                )
            if len(sources) > _MAX_EDIT_INPUT_IMAGES:
                raise ValueError(
                    f"Orvado image editing supports up to {_MAX_EDIT_INPUT_IMAGES} reference images."
                )

        raw_n = inputs.get("n", 1)
        if isinstance(raw_n, bool):
            raise ValueError("n must be an integer between 1 and 4.")
        n = int(raw_n)
        if n < 1 or n > _MAX_IMAGE_COUNT:
            raise ValueError(f"Orvado image generation supports n between 1 and {_MAX_IMAGE_COUNT}.")

        style = spec["style"]
        size = self._resolve_size(inputs)
        raw_ratio = inputs.get("aspect_ratio")
        aspect_ratio = str(raw_ratio).strip() if raw_ratio is not None and str(raw_ratio).strip() else None
        raw_res = inputs.get("resolution")
        resolution = str(raw_res).strip().lower() if raw_res is not None and str(raw_res).strip() else None
        raw_quality = inputs.get("quality")
        quality = str(raw_quality).strip().lower() if raw_quality is not None and str(raw_quality).strip() else None
        raw_fmt = inputs.get("output_format")
        output_format = str(raw_fmt).strip().lower() if raw_fmt is not None and str(raw_fmt).strip() else None

        if style == "nano_banana":
            if aspect_ratio is not None and aspect_ratio not in IMAGE_ASPECT_RATIOS:
                raise ValueError(
                    f"Orvado {model} does not support aspect_ratio={aspect_ratio!r}. "
                    f"Supported aspect ratios: {list(IMAGE_ASPECT_RATIOS)}."
                )
            allowed_res = spec.get("resolutions") or ("1k",)
            if resolution is not None and resolution not in allowed_res:
                raise ValueError(
                    f"Orvado {model} does not support resolution={raw_res!r}. "
                    f"Supported resolutions: {list(allowed_res)}."
                )
            if (
                aspect_ratio is None
                and inputs.get("width") is not None
                and inputs.get("height") is not None
            ):
                aspect_ratio = orvado_client.aspect_ratio_from_size(
                    int(inputs["width"]), int(inputs["height"]), IMAGE_ASPECT_RATIOS
                )

            payload: dict[str, Any] = {
                "model": model,
                "prompt": prompt,
                "n": n,
                "response_format": "url",
            }
            if aspect_ratio:
                payload["aspect_ratio"] = aspect_ratio
            if resolution:
                payload["resolution"] = resolution
            if mode == "generate" and size and not aspect_ratio and not resolution:
                payload["size"] = size
            if output_format == "png":
                payload["output_format"] = "png"
        else:
            if quality is not None and quality not in GPT_IMAGE_QUALITIES:
                raise ValueError(
                    f"Orvado {model} does not support quality={raw_quality!r}. "
                    f"Supported qualities: {list(GPT_IMAGE_QUALITIES)}."
                )
            payload = {
                "model": model,
                "prompt": prompt,
                "n": n,
                "response_format": "url",
            }
            if size:
                payload["size"] = size
            elif mode == "generate":
                payload["size"] = _DEFAULT_GPT_SIZE
            if quality:
                payload["quality"] = quality

        return model, mode, payload, sources

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        model = str(inputs.get("model") or _DEFAULT_MODEL).strip()
        n = int(inputs.get("n", 1))
        size = self._resolve_size(inputs)
        resolution = str(inputs["resolution"]).strip() if inputs.get("resolution") else None
        quality = str(inputs["quality"]).strip() if inputs.get("quality") else None
        return estimate_image_cost(
            model,
            n=n,
            resolution=resolution,
            size=size,
            quality=quality,
        )

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 25.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()

        if inputs.get("dry_run"):
            try:
                model, mode, payload, sources = self._build_request(inputs)
            except ValueError as exc:
                return ToolResult(
                    success=False,
                    error=f"Orvado image validation failed: {exc}",
                    cost_usd=0.0,
                )
            quote_reason: str | None = None
            try:
                estimated: float | None = self.estimate_cost(inputs)
                cost_status = "estimated"
            except PriceQuoteRequired as exc:
                estimated = None
                cost_status = "quote_required"
                quote_reason = str(exc)
            return ToolResult(
                success=True,
                data={
                    "dry_run": True,
                    "provider": self.provider,
                    "model": model,
                    "generation_mode": mode,
                    "request_params": payload,
                    "reference_count": len(sources),
                    "estimated_cost_usd": estimated,
                    "cost_status": cost_status,
                    **({"quote_reason": quote_reason} if quote_reason else {}),
                    "status": self.get_status().value,
                    "would_execute": True,
                },
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model,
            )

        api_key = orvado_client.get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error="ORVADO_API_KEY not set. " + self.install_instructions,
                cost_usd=0.0,
            )

        model = str(inputs.get("model") or _DEFAULT_MODEL)
        mode = str(inputs.get("generation_mode") or "generate")
        try:
            model, mode, payload, sources = self._build_request(inputs)
            if mode == "edit":
                loaded_images = [
                    _load_edit_image(src, idx) for idx, src in enumerate(sources)
                ]
                fields = {k: str(v) for k, v in payload.items()}
                response = orvado_client.edit_images(fields, loaded_images, api_key)
            else:
                response = orvado_client.generate_images(payload, api_key)

            items = response.get("data")
            if not isinstance(items, list) or not items:
                raise orvado_client.OrvadoError(
                    "Orvado image response did not include generated image data."
                )

            requested = Path(inputs.get("output_path") or "orvado_image.png")
            output_paths: list[Path] = []
            source_urls: list[str] = []
            revised_prompts: list[str] = []

            for index, item in enumerate(items):
                if not isinstance(item, dict):
                    raise orvado_client.OrvadoError(
                        "Orvado image response contained a malformed image item."
                    )
                out_path = (
                    requested
                    if index == 0
                    else requested.with_name(f"{requested.stem}_{index + 1}{requested.suffix}")
                )
                url = str(item.get("url") or "").strip()
                b64 = str(item.get("b64_json") or "").strip()
                if url:
                    orvado_client.download_to_path(url, out_path)
                    source_urls.append(url)
                elif b64:
                    orvado_client.write_base64_to_path(b64, out_path)
                else:
                    raise orvado_client.OrvadoError(
                        "Orvado image item missing both 'url' and 'b64_json'."
                    )
                output_paths.append(out_path)
                if item.get("revised_prompt"):
                    revised_prompts.append(str(item["revised_prompt"]))
        except (orvado_client.OrvadoError, ValueError, KeyError) as exc:
            return ToolResult(
                success=False,
                error=f"Orvado image generation failed: {exc}",
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model,
            )
        except Exception as exc:  # noqa: BLE001
            return ToolResult(
                success=False,
                error=f"Orvado image generation failed: {exc}",
                cost_usd=0.0,
                duration_seconds=round(time.time() - started, 2),
                model=model,
            )

        try:
            cost_usd: float | None = self.estimate_cost(inputs)
            cost_status = "estimated"
        except PriceQuoteRequired:
            cost_usd = None
            cost_status = "unquoted"

        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "model": model,
                "prompt": inputs.get("prompt", ""),
                "generation_mode": mode,
                "output": str(output_paths[0]),
                "output_path": str(output_paths[0]),
                "outputs": [str(p) for p in output_paths],
                **({"source_url": source_urls[0]} if source_urls else {}),
                **({"source_urls": source_urls} if source_urls else {}),
                **({"revised_prompts": revised_prompts} if revised_prompts else {}),
                "request_params": payload,
                "cost_status": cost_status,
            },
            artifacts=[str(p) for p in output_paths],
            cost_usd=cost_usd,
            duration_seconds=round(time.time() - started, 2),
            model=model,
        )
