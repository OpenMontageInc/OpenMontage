"""OpenRouter Image API helpers for AI-led Video Director scenes."""

from __future__ import annotations

import base64
import io
import math
import re
from collections import deque
from functools import lru_cache
from pathlib import Path

import httpx

_MODELS_URL = "https://openrouter.ai/api/v1/images/models"
_GENERATE_URL = "https://openrouter.ai/api/v1/images"


def _safe_error(response: httpx.Response) -> str:
    try:
        body = response.json()
    except (ValueError, TypeError):
        body = {}
    error = body.get("error", {}) if isinstance(body, dict) else {}
    message = error.get("message", "") if isinstance(error, dict) else str(error)
    message = re.sub(r"sk-[A-Za-z0-9_-]{8,}", "[đã ẩn API key]", str(message))
    message = re.sub(r"Bearer\s+\S+", "Bearer [đã ẩn]", message, flags=re.IGNORECASE)
    return message[:400]


@lru_cache(maxsize=1)
def _model_catalog() -> dict[str, dict]:
    """Fetch the public image catalog once per Backlot process."""
    with httpx.Client(timeout=30) as client:
        response = client.get(_MODELS_URL)
    if response.status_code != 200:
        raise RuntimeError(f"Không tải được danh sách model ảnh OpenRouter (HTTP {response.status_code}).")
    data = response.json()
    return {
        item["id"]: item
        for item in data.get("data", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }


def validate_image_model(model: str) -> dict:
    """Require a current OpenRouter image-output model before calling it."""
    if not model or len(model) > 160:
        raise RuntimeError("Chọn model tạo ảnh OpenRouter hợp lệ.")
    details = _model_catalog().get(model)
    outputs = (details or {}).get("architecture", {}).get("output_modalities", [])
    if not details or "image" not in outputs:
        raise RuntimeError("Model đã chọn không có đầu ra hình ảnh trên OpenRouter.")
    output_formats = details.get("supported_parameters", {}).get("output_format", {}).get("values", [])
    if output_formats and not any(value in {"png", "jpeg", "webp"} for value in output_formats):
        raise RuntimeError("Model ảnh đã chọn chỉ trả định dạng vector không phù hợp để dựng video.")
    return details


def generate_scene_image(
    api_key: str,
    model: str,
    prompt: str,
    output_path: Path,
    references: list[str] | None = None,
    preserve_alpha: bool = False,
) -> tuple[float | None, bool]:
    """Generate one image; returns reported USD cost and reference support."""
    if not api_key:
        raise RuntimeError("Thiếu OpenRouter inference API key để tạo ảnh.")
    details = validate_image_model(model)
    inputs = details.get("architecture", {}).get("input_modalities", [])
    supports_references = "image" in inputs
    payload: dict = {"model": model, "prompt": prompt}
    supported = details.get("supported_parameters", {})
    output_format = supported.get("output_format", {})
    format_values = output_format.get("values", []) if isinstance(output_format, dict) else []
    if preserve_alpha and "png" in format_values:
        payload["output_format"] = "png"
    aspect = supported.get("aspect_ratio", {})
    aspect_values = aspect.get("values", []) if isinstance(aspect, dict) else []
    if not aspect_values or "16:9" in aspect_values:
        payload["aspect_ratio"] = "16:9"
    resolution = supported.get("resolution", {})
    resolution_values = resolution.get("values", []) if isinstance(resolution, dict) else []
    if "1K" in resolution_values:
        payload["resolution"] = "1K"
    n_cap = supported.get("n", {})
    if not isinstance(n_cap, dict) or int(n_cap.get("max", 1)) >= 1:
        payload["n"] = 1
    ref_cap = supported.get("input_references", {})
    max_refs = int(ref_cap.get("max", 0)) if isinstance(ref_cap, dict) else 0
    if supports_references and max_refs > 0 and references:
        payload["input_references"] = [
            {"type": "image_url", "image_url": {"url": item}}
            for item in references[:max_refs]
        ]

    with httpx.Client(timeout=300) as client:
        response = client.post(
            _GENERATE_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
    if response.status_code != 200:
        detail = _safe_error(response)
        raise RuntimeError(
            f"OpenRouter không tạo được ảnh (HTTP {response.status_code})"
            + (f": {detail}" if detail else ".")
        )
    data = response.json()
    images = data.get("data", []) if isinstance(data, dict) else []
    if not images or not isinstance(images[0], dict) or not images[0].get("b64_json"):
        raise RuntimeError("OpenRouter không trả ảnh cho cảnh này.")
    try:
        raw = base64.b64decode(images[0]["b64_json"], validate=True)
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            image = image.convert("RGBA" if preserve_alpha else "RGB")
            image.thumbnail((1600, 900), Image.Resampling.LANCZOS)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if preserve_alpha:
                # Treat generated cutouts as a centered square sprite: crop the
                # center square, then remove the near-white edge-connected matte.
                side = min(image.width, image.height)
                left = (image.width - side) // 2
                top = (image.height - side) // 2
                image = image.crop((left, top, left + side, top + side)).resize((768, 768), Image.Resampling.LANCZOS)
                pixels = image.load()
                width, height = image.size
                border = [pixels[x, 0][:3] for x in range(0, width, max(1, width // 24))]
                border += [pixels[x, height - 1][:3] for x in range(0, width, max(1, width // 24))]
                border += [pixels[0, y][:3] for y in range(0, height, max(1, height // 24))]
                border += [pixels[width - 1, y][:3] for y in range(0, height, max(1, height // 24))]
                matte = tuple(sorted(color[channel] for color in border)[len(border) // 2] for channel in range(3))
                visited = bytearray(width * height)
                queue = deque()
                for x in range(width):
                    queue.append((x, 0)); queue.append((x, height - 1))
                for y in range(height):
                    queue.append((0, y)); queue.append((width - 1, y))
                removed = 0
                while queue:
                    x, y = queue.popleft()
                    pos = y * width + x
                    if visited[pos]:
                        continue
                    visited[pos] = 1
                    red, green, blue, alpha = pixels[x, y]
                    if math.sqrt((red - matte[0]) ** 2 + (green - matte[1]) ** 2 + (blue - matte[2]) ** 2) > 48:
                        continue
                    pixels[x, y] = (red, green, blue, 0)
                    removed += 1
                    if x: queue.append((x - 1, y))
                    if x + 1 < width: queue.append((x + 1, y))
                    if y: queue.append((x, y - 1))
                    if y + 1 < height: queue.append((x, y + 1))
                if removed < width * height * 0.05 or removed > width * height * 0.98:
                    raise RuntimeError("Model không tạo được lớp nhân vật tách nền; chọn model hỗ trợ nền trong suốt.")
                image.save(output_path, format="PNG", optimize=True)
            else:
                image.save(output_path, format="JPEG", quality=88, optimize=True)
    except Exception as exc:
        raise RuntimeError("Ảnh OpenRouter trả về không đọc được hoặc không hợp lệ.") from exc
    cost = (data.get("usage") or {}).get("cost") if isinstance(data, dict) else None
    try:
        cost = float(cost) if cost is not None else None
    except (TypeError, ValueError):
        cost = None
    return cost, supports_references
