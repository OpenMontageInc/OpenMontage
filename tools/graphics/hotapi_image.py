"""Image generation and editing via HotAPI (https://api.hotapi.ai)."""

from tools.hotapi_media import HotapiMedia


class HotapiImage(HotapiMedia):
    name = "hotapi_image"
    capability = "image_generation"
    catalog_file = "hotapi_models.json"
    capabilities = ["text_to_image", "image_to_image"]
    supports = {
        "text_to_image": True,
        "image_to_image": True,
        "image_edit": True,
        "multiple_reference_images": True,
        "async_resume": True,
    }
    best_for = [
        "Opt-in multi-model image generation and editing via HOTAPI_API_KEY",
        "Pay-as-you-go Seedream 5.5, Qwen Image 3.0, and Z-Image Pro access",
    ]
    models = {
        "seedream-5.5-spicy": {
            "text_to_image": "seedream-5.5-spicy/text-to-image",
            "image_to_image": "seedream-5.5-spicy/image-edit",
        },
        "qwen-image-3.0-spicy": {
            "text_to_image": "qwen-image-3.0-spicy/text-to-image",
            "image_to_image": "qwen-image-3.0-spicy/image-edit",
        },
        "z-image-spicy-pro": {
            "text_to_image": "z-image-spicy-pro",
        },
    }
