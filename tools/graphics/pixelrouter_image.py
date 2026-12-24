"""Pixel Router text-to-image and multi-reference image editing."""

from typing import ClassVar

from tools._pixelrouter import (
    URL,
    URLS,
    PixelRouterError,
    PixelRouterTool,
    media_url,
    schema,
)


class PixelRouterImage(PixelRouterTool):
    kind = "image"
    name = "pixelrouter_image"
    capability = "image_generation"
    default_output = "pixelrouter.png"
    capabilities: ClassVar[list[str]] = ["text_to_image", "image_edit"]
    supports: ClassVar[dict] = {"image_edit": True, "multiple_reference_images": True}
    best_for: ClassVar[list[str]] = ["price-capped image generation", "ordered image references"]
    input_schema = schema(
        [
            "bytedance/seedream-5-5",
            "bytedance/seedream-5",
            "alibaba/qwen-image-2-1",
            "bytedance/seedream-4",
            "minimax/minimax-h3-image",
            "google/google-nano-banana",
            "flux/flux-3-image-klein",
            "pruna/p-image",
            "flux/flux-3-1-image",
            "alibaba/wan-2.7-image",
            "alibaba/qwen-image-2-0",
            "google/nano-banana-3",
            "meta/muse-image-2",
        ],
        operation={"const": "generate"},
        generation_mode={"enum": ["generate", "edit"]},
        image_url=URL,
        image_urls=URLS,
        n={"const": 1},
    )

    def media_parameters(self, inputs):
        images = ([inputs["image_url"]] if "image_url" in inputs else []) + inputs.get("image_urls", [])
        if inputs.get("generation_mode") == "edit" and not images:
            raise PixelRouterError("An edit requires image_url or image_urls.")
        return {"reference_images": [media_url(url) for url in images]} if images else {}
