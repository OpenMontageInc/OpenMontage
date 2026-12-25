"""Images through the Wondercraft API (price first, then one yes)."""

from __future__ import annotations

from typing import Any

from tools.wondercraft_tool import JOB_PROPERTIES, WondercraftTool, choice, number, price


class WondercraftImage(WondercraftTool):
    name = "wondercraft_image"
    capability = "image_generation"
    kind = "image"
    default_output = "wondercraft_image.png"
    agent_skills: list[str] = []

    capabilities = ["text_to_image", "image_to_image"]
    supports = {
        "reference_images": True,
        "image_edit": True,
        "aspect_ratio": True,
        "price_quote_before_run": True,
    }
    best_for = [
        "stills and image edits on the same credit balance as Wondercraft video, music and sound effects",
        "paid runs that must show the price and wait for a yes",
    ]
    fallback_tools = ["openai_image", "flux_image"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {
                "type": "string",
                "description": "What to generate. Refer to input images as '@Image 1', '@Image 2'.",
            },
            "model": {
                "type": "string",
                "description": (
                    "Model id from the live list. Omit it for the lowest price that fits; "
                    "dry_run()['credits_by_model'] shows the others."
                ),
            },
            "model_name": {"type": "string", "description": "Same as model; the name selectors pass on."},
            "resolution": {"type": "string", "description": "480p, 720p, 1080p, 2k or 4k, as the model offers"},
            "aspect_ratio": {"type": "string", "description": "16:9, 9:16 or 1:1, as the model offers"},
            "number_of_images": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1},
            "image_path": {"type": "string", "description": "Image to edit: local path or Wondercraft image id"},
            "image_paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Images in prompt order; the first is edited, the rest are references",
            },
            **JOB_PROPERTIES,
        },
    }
    user_visible_verification = ["Look at each image for the subject, text and framing asked for"]

    def _media(self, inputs: dict[str, Any]) -> dict[str, Any]:
        images = [inputs.get("image_path"), *(inputs.get("image_paths") or [])]
        images = list(dict.fromkeys(i for i in images if i))
        return {"reference_image_ids": images} if images else {}

    def _body(self, inputs, model, media, seconds):
        images, most = len(media.get("reference_image_ids", [])), model.get("max_reference_images")
        if images and not model["supports_reference_images"]:
            raise ValueError("does not take input images")
        if most is not None and images > most:
            raise ValueError(f"takes at most {most} input images")
        body = {
            "resolution": choice(inputs, "resolution", model["resolutions"], model["default_resolution"]),
            "number_of_images": number(inputs, "number_of_images", 1, 4) or 1,
        }
        if ratio := choice(inputs, "aspect_ratio", model["aspect_ratios"]):
            body["aspect_ratio"] = ratio
        rate = price(model["credits_by_resolution"].get(body["resolution"]), f"{body['resolution']} images")
        return body, rate * body["number_of_images"]
