"""Pixel Router text, first/last frame and reference-conditioned video."""

from typing import ClassVar

from tools._pixelrouter import (
    URL,
    URLS,
    PixelRouterError,
    PixelRouterTool,
    media_url,
    schema,
)


class PixelRouterVideo(PixelRouterTool):
    kind = "video"
    name = "pixelrouter_video"
    capability = "video_generation"
    default_output = "pixelrouter.mp4"
    capabilities: ClassVar[list[str]] = ["text_to_video", "image_to_video", "reference_to_video"]
    supports: ClassVar[dict] = {
        "text_to_video": True,
        "image_to_video": True,
        "reference_to_video": True,
    }
    best_for: ClassVar[list[str]] = [
        "price-capped video generation",
        "first and last frames",
        "multimodal references",
    ]
    input_schema = schema(
        [
            "minimax/minimax-h3-turbo",
            "alibaba/wan-3-0-video",
            "flux/flux-3-1-video",
            "alibaba/happywan-video",
            "kling/kling-4-5-preview",
            "bytedance/seedance-2-5",
            "bytedance/seedance-2-6",
            "bytedance/seedance-2-6-flash",
            "sandai/magi-2",
            "pixverse/pixverse-v7",
            "meta/muse-video-2",
        ],
        operation={"enum": capabilities},
        duration={
            "oneOf": [
                {"type": "integer", "minimum": 2, "maximum": 60},
                {"type": "string", "pattern": r"^([2-9]|[1-5][0-9]|60)$"},
            ]
        },
        # Declare reference_image_url, not image_url. The latter tells the
        # selector to upload local files to a different provider.
        reference_image_url=URL,
        last_image_url=URL,
        reference_image_urls=URLS,
        reference_video_urls=URLS,
        reference_audio_urls=URLS,
    )

    def is_operation_available(self, operation):
        return operation in self.capabilities and self.get_status().value == "available"

    def media_parameters(self, inputs):
        fields = {}
        operation = inputs.get("operation")
        if "duration" in inputs:
            fields["duration"] = int(inputs["duration"])
        if "reference_image_url" in inputs:
            fields["first_frame"] = media_url(inputs["reference_image_url"])
        if "last_image_url" in inputs:
            fields["last_frame"] = media_url(inputs["last_image_url"])
        if ("last_frame" in fields or operation == "image_to_video") and "first_frame" not in fields:
            raise PixelRouterError("Provide reference_image_url for the first frame.")
        for source, target in (
            ("reference_image_urls", "reference_images"),
            ("reference_video_urls", "reference_videos"),
            ("reference_audio_urls", "reference_audio"),
        ):
            if source in inputs:
                fields[target] = [media_url(url) for url in inputs[source]]
        if operation == "reference_to_video" and not any(k.startswith("reference_") for k in fields):
            raise PixelRouterError("Provide reference media for reference_to_video.")
        if operation == "text_to_video" and set(fields) - {"duration"}:
            raise PixelRouterError("Select image_to_video or reference_to_video to use references.")
        return fields
