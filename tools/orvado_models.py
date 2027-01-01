"""Authoritative Orvado model catalog and pricing metadata.

Models, endpoints, and USD rates are sourced from Orvado's live public pricing
catalog at https://orvado.dev/v1/pricing (verified 2027-01-01). Keeping each
model's supported durations, resolutions, aspect ratios, and media limits
explicit prevents invalid submissions before any paid request is sent.
"""

from __future__ import annotations

from typing import Any

from tools.provider_pricing import PriceQuoteRequired

PRICING_URL = "https://orvado.dev/v1/pricing"
PRICING_VERIFIED_ON = "2027-01-01"

STANDARD_VIDEO_ASPECT_RATIOS = ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9")
KLING_VIDEO_ASPECT_RATIOS = ("16:9", "9:16", "1:1", "21:9")
RUNWAY_TEXT_ASPECT_RATIOS = ("16:9", "9:16")

IMAGE_ASPECT_RATIOS = (
    "1:1",
    "16:9",
    "9:16",
    "4:3",
    "3:4",
    "3:2",
    "2:3",
    "5:4",
    "4:5",
    "21:9",
)
GPT_IMAGE_SIZES = (
    "1024x1024",
    "1024x1536",
    "1536x1024",
    "2048x2048",
    "2048x1152",
    "1152x2048",
    "3840x2160",
    "2160x3840",
)
GPT_IMAGE_QUALITIES = ("auto", "low", "medium", "high")


def _video_spec(
    *,
    vendor: str,
    family: str,
    durations: tuple[int, ...],
    default_duration: int,
    resolutions: tuple[str, ...],
    default_resolution: str,
    resolution_prices_usd: dict[str, float],
    text_aspect_ratios: tuple[str, ...],
    image_aspect_ratios: tuple[str, ...],
    supports_generate: bool,
    supports_audio: bool,
    image_roles: tuple[str, ...],
    max_input_images: int,
    supports_video_ref: bool = False,
    supports_audio_ref: bool = False,
) -> dict[str, Any]:
    operations: list[str] = []
    if supports_generate:
        operations.append("text_to_video")
    if max_input_images > 0:
        operations.append("image_to_video")
    if "first_frame" in image_roles and "last_frame" in image_roles and max_input_images >= 2:
        operations.append("first_last_frame_to_video")
    if "reference_image" in image_roles or supports_video_ref or supports_audio_ref:
        operations.append("reference_to_video")

    return {
        "vendor": vendor,
        "family": family,
        "durations": durations,
        "default_duration": default_duration,
        "resolutions": resolutions,
        "default_resolution": default_resolution,
        "resolution_prices_usd": dict(resolution_prices_usd),
        "text_aspect_ratios": text_aspect_ratios,
        "image_aspect_ratios": image_aspect_ratios,
        "default_aspect_ratio": "16:9",
        "supports_generate": supports_generate,
        "supports_audio": supports_audio,
        "image_roles": image_roles,
        "max_input_images": max_input_images,
        "supports_video_ref": supports_video_ref,
        "supports_audio_ref": supports_audio_ref,
        "operations": tuple(operations),
    }


_SEEDANCE_26_SPEC = _video_spec(
    vendor="bytedance",
    family="seedance-2.6",
    durations=tuple(range(4, 31)),
    default_duration=5,
    resolutions=("720p", "1080p", "4k"),
    default_resolution="720p",
    resolution_prices_usd={
        "720p": 0.222,
        "720p+vin": 0.133,
        "1080p": 0.549,
        "1080p+vin": 0.329,
        "4k": 0.882,
        "4k+vin": 0.545,
    },
    text_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    supports_generate=True,
    supports_audio=True,
    image_roles=("first_frame", "last_frame", "reference_image"),
    max_input_images=4,
    supports_video_ref=True,
    supports_audio_ref=True,
)

_SEEDANCE_26_FLASH_SPEC = _video_spec(
    vendor="bytedance",
    family="seedance-2.6-flash",
    durations=tuple(range(4, 31)),
    default_duration=5,
    resolutions=("720p", "1080p"),
    default_resolution="720p",
    resolution_prices_usd={
        "720p": 0.079,
        "720p+vin": 0.047,
        "1080p": 0.157,
        "1080p+vin": 0.094,
    },
    text_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    supports_generate=True,
    supports_audio=True,
    image_roles=("first_frame", "last_frame", "reference_image"),
    max_input_images=4,
    supports_video_ref=True,
    supports_audio_ref=True,
)

_SEEDANCE_25_SPEC = _video_spec(
    vendor="bytedance",
    family="seedance-2.5",
    durations=tuple(range(4, 31)),
    default_duration=5,
    resolutions=("480p", "720p", "1080p"),
    default_resolution="480p",
    resolution_prices_usd={"480p": 0.093, "720p": 0.194, "1080p": 0.449},
    text_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    supports_generate=True,
    supports_audio=True,
    image_roles=("first_frame", "last_frame"),
    max_input_images=2,
)

_SEEDANCE_20_SPEC = _video_spec(
    vendor="bytedance",
    family="seedance-2.0",
    durations=tuple(range(5, 16)),
    default_duration=5,
    resolutions=("480p", "720p", "1080p", "4k"),
    default_resolution="480p",
    resolution_prices_usd={"480p": 0.063, "720p": 0.136, "1080p": 0.296, "4k": 0.7},
    text_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    supports_generate=True,
    supports_audio=True,
    image_roles=("first_frame", "last_frame"),
    max_input_images=2,
)

_SEEDANCE_20_FAST_SPEC = _video_spec(
    vendor="bytedance",
    family="seedance-2.0-fast",
    durations=tuple(range(4, 16)),
    default_duration=5,
    resolutions=("480p", "720p"),
    default_resolution="480p",
    resolution_prices_usd={"480p": 0.0506, "720p": 0.1089},
    text_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    supports_generate=True,
    supports_audio=True,
    image_roles=("first_frame", "last_frame"),
    max_input_images=2,
)

_SEEDANCE_20_MINI_SPEC = _video_spec(
    vendor="bytedance",
    family="seedance-2.0-mini",
    durations=tuple(range(4, 16)),
    default_duration=5,
    resolutions=("480p", "720p"),
    default_resolution="480p",
    resolution_prices_usd={"480p": 0.0317, "720p": 0.068},
    text_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
    supports_generate=True,
    supports_audio=True,
    image_roles=("first_frame", "last_frame"),
    max_input_images=2,
)

VIDEO_MODELS: dict[str, dict[str, Any]] = {
    "kling-4.0": _video_spec(
        vendor="kling",
        family="kling-4.0",
        durations=tuple(range(3, 31)),
        default_duration=5,
        resolutions=("720p", "1080p"),
        default_resolution="720p",
        resolution_prices_usd={"720p": 0.107, "1080p": 0.15},
        text_aspect_ratios=KLING_VIDEO_ASPECT_RATIOS,
        image_aspect_ratios=KLING_VIDEO_ASPECT_RATIOS,
        supports_generate=True,
        supports_audio=False,
        image_roles=("first_frame", "last_frame"),
        max_input_images=2,
    ),
    "kling-4.0-flash": _video_spec(
        vendor="kling",
        family="kling-4.0-flash",
        durations=tuple(range(3, 21)),
        default_duration=5,
        resolutions=("720p",),
        default_resolution="720p",
        resolution_prices_usd={"720p": 0.071},
        text_aspect_ratios=KLING_VIDEO_ASPECT_RATIOS,
        image_aspect_ratios=(),
        supports_generate=True,
        supports_audio=False,
        image_roles=(),
        max_input_images=0,
    ),
    "kling-4.5-preview": _video_spec(
        vendor="kling",
        family="kling-4.5-preview",
        durations=tuple(range(3, 16)),
        default_duration=5,
        resolutions=("480p",),
        default_resolution="480p",
        resolution_prices_usd={"480p": 0.047},
        text_aspect_ratios=KLING_VIDEO_ASPECT_RATIOS,
        image_aspect_ratios=KLING_VIDEO_ASPECT_RATIOS,
        supports_generate=True,
        supports_audio=False,
        image_roles=("first_frame", "last_frame"),
        max_input_images=2,
    ),
    "kling-4.5-multi": _video_spec(
        vendor="kling",
        family="kling-4.5-multi",
        durations=tuple(range(3, 16)),
        default_duration=5,
        resolutions=("480p",),
        default_resolution="480p",
        resolution_prices_usd={"480p": 0.05},
        text_aspect_ratios=KLING_VIDEO_ASPECT_RATIOS,
        image_aspect_ratios=KLING_VIDEO_ASPECT_RATIOS,
        supports_generate=True,
        supports_audio=False,
        image_roles=("first_frame", "last_frame"),
        max_input_images=2,
    ),
    "seedance-2.6": dict(_SEEDANCE_26_SPEC),
    "seedance-2.6-flash": dict(_SEEDANCE_26_FLASH_SPEC),
    "seedance-2.5": dict(_SEEDANCE_25_SPEC),
    "seedance-2.0": dict(_SEEDANCE_20_SPEC),
    "seedance-2.0-fast": dict(_SEEDANCE_20_FAST_SPEC),
    "seedance-2.0-mini": dict(_SEEDANCE_20_MINI_SPEC),
    "dreamina-seedance-2-6-261215": dict(_SEEDANCE_26_SPEC),
    "dreamina-seedance-2-5-260628": dict(_SEEDANCE_25_SPEC),
    "dreamina-seedance-2-0-260128": dict(_SEEDANCE_20_SPEC),
    "dreamina-seedance-2-0-fast-260128": dict(_SEEDANCE_20_FAST_SPEC),
    "dreamina-seedance-2-0-mini-260615": dict(_SEEDANCE_20_MINI_SPEC),
    "magi-2": _video_spec(
        vendor="sand-ai",
        family="magi-2",
        durations=tuple(range(4, 31)),
        default_duration=5,
        resolutions=("1080p",),
        default_resolution="1080p",
        resolution_prices_usd={"1080p": 0.072, "1080p+vin": 0.08},
        text_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
        image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
        supports_generate=True,
        supports_audio=True,
        image_roles=("first_frame", "last_frame", "reference_image"),
        max_input_images=4,
        supports_video_ref=True,
        supports_audio_ref=False,
    ),
    "runway-gen-4.5": _video_spec(
        vendor="runway",
        family="runway-gen-4.5",
        durations=(5, 10),
        default_duration=5,
        resolutions=("720p",),
        default_resolution="720p",
        resolution_prices_usd={"720p": 0.085},
        text_aspect_ratios=RUNWAY_TEXT_ASPECT_RATIOS,
        image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
        supports_generate=True,
        supports_audio=False,
        image_roles=("first_frame",),
        max_input_images=1,
    ),
    "runway-gen-4-turbo": _video_spec(
        vendor="runway",
        family="runway-gen-4-turbo",
        durations=tuple(range(2, 11)),
        default_duration=5,
        resolutions=("720p",),
        default_resolution="720p",
        resolution_prices_usd={"720p": 0.032},
        text_aspect_ratios=(),
        image_aspect_ratios=STANDARD_VIDEO_ASPECT_RATIOS,
        supports_generate=False,
        supports_audio=False,
        image_roles=("first_frame",),
        max_input_images=1,
    ),
}

_GPT_IMAGE_26_QUALITY_SIZE_PRICES: dict[str, dict[str, float]] = {
    "auto": {"1k": 0.02, "2k": 0.054, "4k": 0.054},
    "low": {"1k": 0.02, "2k": 0.031, "4k": 0.031},
    "medium": {"1k": 0.02, "2k": 0.054, "4k": 0.054},
    "high": {"1k": 0.02, "2k": 0.065, "4k": 0.065},
}

IMAGE_MODELS: dict[str, dict[str, Any]] = {
    "gpt-image-2.6-sunburst": {
        "vendor": "openai",
        "family": "gpt-image-2.6",
        "style": "gpt_image",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "pricing_unit": "per_image",
        "size_prices_usd": {"1k": 0.02},
        "quality_size_prices_usd": _GPT_IMAGE_26_QUALITY_SIZE_PRICES,
    },
    "gpt-image-2.6-flare": {
        "vendor": "openai",
        "family": "gpt-image-2.6",
        "style": "gpt_image",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "pricing_unit": "per_image",
        "size_prices_usd": {"1k": 0.02},
        "quality_size_prices_usd": _GPT_IMAGE_26_QUALITY_SIZE_PRICES,
    },
    "gpt-image-2.5-sunburst": {
        "vendor": "openai",
        "family": "gpt-image-2.5",
        "style": "gpt_image",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "pricing_unit": "per_1m_tokens",
        "input_per_1m_usd": 0.75,
        "output_per_1m_usd": 4.5,
    },
    "gpt-image-2.5-flare": {
        "vendor": "openai",
        "family": "gpt-image-2.5",
        "style": "gpt_image",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "pricing_unit": "per_1m_tokens",
        "input_per_1m_usd": 0.75,
        "output_per_1m_usd": 4.5,
    },
    "nano-banana-3": {
        "vendor": "google",
        "family": "nano-banana-3",
        "style": "nano_banana",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "resolutions": ("1k", "2k", "4k"),
        "pricing_unit": "per_image",
        "size_prices_usd": {"1k": 0.025, "2k": 0.03, "4k": 0.0565},
    },
    "nano-banana-pro": {
        "vendor": "google",
        "family": "nano-banana-pro",
        "style": "nano_banana",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "resolutions": ("1k", "2k", "4k"),
        "pricing_unit": "per_image",
        "size_prices_usd": {"1k": 0.06, "2k": 0.06, "4k": 0.100002},
    },
    "nano-banana-2.1": {
        "vendor": "google",
        "family": "nano-banana-2.1",
        "style": "nano_banana",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "resolutions": ("1k", "2k", "4k"),
        "pricing_unit": "per_image",
        "size_prices_usd": {"1k": 0.02, "2k": 0.03, "4k": 0.065},
    },
    "nano-banana-2": {
        "vendor": "google",
        "family": "nano-banana-2",
        "style": "nano_banana",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "resolutions": ("1k", "2k", "4k"),
        "pricing_unit": "per_image",
        "size_prices_usd": {"1k": 0.03, "2k": 0.039999, "4k": 0.050001},
    },
    "nano-banana-2-lite": {
        "vendor": "google",
        "family": "nano-banana-2-lite",
        "style": "nano_banana",
        "operations": ("generate", "edit"),
        "max_count": 4,
        "max_input_images": 4,
        "resolutions": ("1k",),
        "pricing_unit": "per_image",
        "size_prices_usd": {"1k": 0.02},
    },
}

# Orvado also accepts these Google-prefixed aliases for the Nano Banana image models.
# Kept outside IMAGE_MODELS so selector auto-routing does not shadow fal's
# gemini-nano-banana-* routes unless Orvado is targeted directly.
IMAGE_MODEL_ALIASES: dict[str, str] = {
    "gemini-nano-banana-3": "nano-banana-3",
    "gemini-3-pro-image": "nano-banana-pro",
    "gemini-nano-banana-2.1": "nano-banana-2.1",
    "gemini-3.1-flash-image": "nano-banana-2",
    "gemini-3.1-flash-lite-image": "nano-banana-2-lite",
}


def resolve_image_model(model: str) -> tuple[str, dict[str, Any]]:
    """Return the exact wire model id and catalog spec for an Orvado image model."""
    if model in IMAGE_MODELS:
        return model, IMAGE_MODELS[model]
    canonical = IMAGE_MODEL_ALIASES.get(model)
    if canonical and canonical in IMAGE_MODELS:
        return model, IMAGE_MODELS[canonical]
    raise ValueError(
        f"Unsupported Orvado image model id {model!r}. "
        f"Supported models: {', '.join(sorted(IMAGE_MODELS))}."
    )


def _size_tier(size: str | None, resolution: str | None) -> str:
    if resolution:
        norm = resolution.strip().lower()
        if norm in {"1k", "2k", "4k"}:
            return norm
    if size and "x" in size.lower():
        left, _, right = size.lower().partition("x")
        try:
            longest = max(int(left), int(right))
        except ValueError:
            return "1k"
        if longest >= 3000:
            return "4k"
        if longest >= 1800:
            return "2k"
    return "1k"


def estimate_video_cost(
    model: str,
    duration: int,
    resolution: str | None = None,
    *,
    has_video_ref: bool = False,
) -> float:
    """Estimate USD cost for an Orvado video call from live per-second rates."""
    spec = VIDEO_MODELS.get(model)
    if spec is None:
        raise ValueError(
            f"Unsupported Orvado video model id {model!r}. "
            f"Supported models: {', '.join(sorted(VIDEO_MODELS))}."
        )
    res = (resolution or spec["default_resolution"]).strip().lower()
    prices = spec["resolution_prices_usd"]
    rate = prices.get(f"{res}+vin") if has_video_ref else None
    if rate is None:
        rate = prices.get(res)
    if rate is None:
        rate = prices[spec["default_resolution"]]
    return round(float(rate) * max(int(duration), 0), 6)


def estimate_image_cost(
    model: str,
    *,
    n: int = 1,
    resolution: str | None = None,
    size: str | None = None,
    quality: str | None = None,
) -> float:
    """Estimate USD cost for an Orvado image call.

    Raises PriceQuoteRequired for token-billed models (gpt-image-2.5-*) whose
    charge depends on runtime image/text token counts.
    """
    _, spec = resolve_image_model(model)
    if spec.get("pricing_unit") != "per_image":
        raise PriceQuoteRequired(
            f"Orvado model {model!r} is billed per token "
            f"(${spec.get('input_per_1m_usd')}/1M input, "
            f"${spec.get('output_per_1m_usd')}/1M output); check {PRICING_URL}."
        )
    tier = _size_tier(size, resolution)
    quality_table = spec.get("quality_size_prices_usd")
    if isinstance(quality_table, dict):
        q = (quality or "auto").strip().lower()
        tier_map = quality_table.get(q) or quality_table.get("auto") or {}
        unit_price = tier_map.get(tier) or tier_map.get("1k")
    else:
        size_prices = spec.get("size_prices_usd") or {}
        unit_price = size_prices.get(tier) or size_prices.get("1k")
    if unit_price is None:
        raise PriceQuoteRequired(f"No published per-image rate for {model!r} at {tier!r}.")
    return round(float(unit_price) * max(int(n), 1), 6)


VIDEO_ROUTES: dict[str, dict[str, str]] = {
    model_id: {op: model_id for op in spec["operations"]}
    for model_id, spec in VIDEO_MODELS.items()
}

IMAGE_ROUTES: dict[str, dict[str, str]] = {
    model_id: {op: model_id for op in spec["operations"]}
    for model_id, spec in IMAGE_MODELS.items()
}
