"""Video generation and upscaling via HotAPI (https://api.hotapi.ai)."""

from tools.hotapi_media import HotapiMedia


class HotapiVideo(HotapiMedia):
    name = "hotapi_video"
    capability = "video_generation"
    catalog_file = "hotapi_models.json"
    capabilities = [
        "text_to_video",
        "image_to_video",
        "video_to_video",
        "video_upscale",
    ]
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "video_to_video": True,
        "video_upscale": True,
        "last_frame": True,
        "native_audio": True,
        "async_resume": True,
    }
    best_for = [
        "Opt-in multi-model video generation and FlashVSR upscaling via HOTAPI_API_KEY",
        "Pay-as-you-go Seedance 2.6, W3.0, HappyWan, MiniMax H3 Recast, and FlashVSR access",
    ]
    models = {
        "seedance-2.6-spicy": {
            "text_to_video": "seedance-2.6-spicy/text-to-video",
            "image_to_video": "seedance-2.6-spicy/image-to-video",
        },
        "seedance-2.6-flash-spicy": {
            "text_to_video": "seedance-2.6-flash-spicy/text-to-video",
            "image_to_video": "seedance-2.6-flash-spicy/image-to-video",
        },
        "w3.0-spicy": {
            "text_to_video": "w3.0-spicy/text-to-video",
            "image_to_video": "w3.0-spicy/image-to-video",
        },
        "happywan-unrestricted-spicy": {
            "text_to_video": "happywan-unrestricted-spicy/text-to-video",
            "image_to_video": "happywan-unrestricted-spicy/image-to-video",
        },
        "minimax-h3-recast-spicy": {
            "video_to_video": "minimax-h3-recast-spicy",
        },
        "flashvsr-spicy": {
            "video_upscale": "flashvsr-spicy",
        },
    }
