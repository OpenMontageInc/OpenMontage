"""Video clips through the Wondercraft API (price first, then one yes)."""

from __future__ import annotations

import math
from typing import Any

from tools.wondercraft_tool import JOB_PROPERTIES, WondercraftTool, choice, number, price

# What the inputs ask for -> the name the API gives that mode in GET /video/models.
OPERATION_MODES = {
    "text_to_video": ("text",),
    "image_to_video": ("image", "frames"),
    "reference_to_video": ("references",),
    "video_edit": ("video_to_video",),
    "video_to_video_edit": ("video_to_video",),
}


class WondercraftVideo(WondercraftTool):
    name = "wondercraft_video"
    capability = "video_generation"
    kind = "video"
    default_output = "wondercraft_video.mp4"
    agent_skills = ["ai-video-gen"]

    capabilities = ["text_to_video", "image_to_video", "reference_to_video", "video_edit"]
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "first_last_frame": True,
        "reference_to_video": True,
        "reference_image": True,
        "video_edit": True,
        "aspect_ratio": True,
        "price_quote_before_run": True,
    }
    best_for = [
        "Gemini Omni Flash, Kling, Seedance and MiniMax clips on one key and one credit balance",
        "paid runs that must show the price and wait for a yes",
    ]
    fallback_tools = ["kling_video", "seedance_video", "minimax_video"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {
                "type": "string",
                "description": "What to generate. Refer to reference images as '@Image 1', '@Image 2'.",
            },
            "operation": {
                "type": "string",
                "enum": list(OPERATION_MODES),
                "description": "Optional. Follows from the files given; a mismatch is refused.",
            },
            "model": {
                "type": "string",
                "description": (
                    "Model id from the live list. Omit it for the lowest price that fits; "
                    "dry_run()['credits_by_model'] shows the others."
                ),
            },
            "model_name": {"type": "string", "description": "Same as model; the name selectors pass on."},
            "duration": {
                "type": ["integer", "string"],
                "description": "Whole seconds the model offers. For an edit, leave it out to keep the clip's length.",
            },
            "resolution": {"type": "string", "description": "480p, 720p, 1080p, 2k or 4k, as the model offers"},
            "aspect_ratio": {"type": "string", "description": "16:9, 9:16 or 1:1, as the model offers"},
            "reference_image_path": {"type": "string", "description": "Start image: local path or Wondercraft image id"},
            "last_image_path": {"type": "string", "description": "End image; needs reference_image_path"},
            "reference_image_paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Subject or style images, in prompt order",
            },
            "video_path": {"type": "string", "description": "Local MP4 or MOV clip to edit, up to 60 s"},
            **JOB_PROPERTIES,
        },
    }
    user_visible_verification = ["Watch the clip for motion, subject and framing, with sound"]

    def is_operation_available(self, operation: str) -> bool:
        """video_selector asks this before it offers the tool."""
        return operation in OPERATION_MODES

    def _media(self, inputs: dict[str, Any]) -> dict[str, Any]:
        if any(v for k, v in inputs.items() if k.startswith(("reference_video", "reference_audio"))):
            raise ValueError(
                "Reference clips and reference audio are not supported: some models also bill "
                "reference clips and the live price list does not say which"
            )
        media = {
            "start_frame_image_id": inputs.get("reference_image_path"),
            "end_frame_image_id": inputs.get("last_image_path"),
            "reference_image_ids": list(inputs.get("reference_image_paths") or []),
            "source_video_id": inputs.get("video_path"),
        }
        media = {field: value for field, value in media.items() if value}
        if "end_frame_image_id" in media and "start_frame_image_id" not in media:
            raise ValueError("last_image_path needs reference_image_path as the start image")
        if len(media.keys() - {"end_frame_image_id"}) > 1:
            raise ValueError("Use only one of: start/end image, reference images, or a clip to edit")
        operation = inputs.get("operation")
        if operation and self._mode(media) not in OPERATION_MODES.get(operation, ()):
            raise ValueError(f"The files given do not match operation {operation}")
        return media

    @staticmethod
    def _mode(media: dict[str, Any]) -> str:
        for field, mode in (
            ("end_frame_image_id", "frames"),
            ("start_frame_image_id", "image"),
            ("reference_image_ids", "references"),
            ("source_video_id", "video_to_video"),
        ):
            if field in media:
                return mode
        return "text"

    def _body(self, inputs, model, media, seconds):
        mode = self._mode(media)
        if mode not in model["modes"]:
            raise ValueError(f"does not offer {mode} mode")
        images = len(media.get("reference_image_ids", []))
        if images > (model.get("max_reference_images") or 0):
            raise ValueError(f"takes at most {model.get('max_reference_images') or 0} reference images")
        rates = {r["resolution"]: r.get("credits_per_second") for r in model["resolutions"]}
        body = {"resolution": choice(inputs, "resolution", list(rates), model["default_resolution"])}
        if ratio := choice(inputs, "aspect_ratio", model["aspect_ratios"]):
            body["aspect_ratio"] = ratio
        duration = number(inputs, "duration", 1, 30)
        edit = mode == "video_to_video"
        follows = edit and model["output_duration_follows_source"]
        bills_clip = edit and model["bills_source_video_seconds"]
        if (follows or bills_clip) and not seconds:
            raise ValueError(
                "the price follows the length of the clip, which is not known. Pass a local "
                "video_path and install ffprobe (part of ffmpeg)"
            )
        if follows:
            if duration is not None:
                raise ValueError("keeps the length of the clip; leave out duration")
            billed = math.ceil(seconds)  # as the API estimates it; the charge follows the real length
        else:
            if edit and duration is None:
                raise ValueError(f"needs duration for an edit; choose from {model['durations']}")
            billed = duration or model["default_duration"]
            if billed not in model["durations"]:
                raise ValueError(f"duration {billed} is not offered; choose from {model['durations']}")
            body["duration"] = billed
        if bills_clip:  # every second of the clip, on top of every new second
            billed += seconds
        rate = price(rates.get(body["resolution"]), f"{body['resolution']} video")
        return body, rate * billed
