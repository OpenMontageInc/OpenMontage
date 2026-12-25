"""Music through the Wondercraft API (price first, then one yes)."""

from __future__ import annotations

import math

from tools.wondercraft_tool import JOB_PROPERTIES, WondercraftTool, number, price


class WondercraftMusic(WondercraftTool):
    name = "wondercraft_music"
    capability = "music_generation"
    kind = "music"
    default_output = "wondercraft_music.mp3"
    agent_skills = ["music"]

    capabilities = ["generate_background_music", "generate_song"]
    supports = {"style_control": True, "exact_duration": False, "price_quote_before_run": True}
    best_for = [
        "music beds and songs on the same credit balance as Wondercraft video, images and sound effects",
        "paid runs that must show the price and wait for a yes",
    ]
    fallback_tools = ["music_gen", "google_music"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {
                "type": "string",
                "maxLength": 2000,
                "description": "Genre, mood, instruments, tempo, and lyrics if any",
            },
            "model": {"type": "string", "description": "Model id from the live list. Omit it for the default model."},
            "duration_seconds": {
                "type": "integer",
                "minimum": 10,
                "maximum": 300,
                "description": (
                    "Length of the track. Needed when the model charges by length; "
                    "leave it out for a model with a fixed length."
                ),
            },
            **JOB_PROPERTIES,
        },
    }
    user_visible_verification = ["Listen for the mood and instruments asked for"]

    def _body(self, inputs, model, media, seconds):
        length = number(inputs, "duration_seconds", 10, 300)
        fixed = model.get("fixed_duration_seconds")
        if fixed and length is not None:
            raise ValueError(f"always makes {fixed} s; leave out duration_seconds")
        body = {} if length is None else {"duration_seconds": length}
        unit = model["billing_unit"]
        if unit == "generation":
            return body, price(model.get("credits_per_generation"), "a track")
        if unit not in ("second", "started_minute"):
            raise ValueError(f"charges by {unit}, which this tool can't price")
        length = length or fixed
        if not length:
            raise ValueError("charges by length; pass duration_seconds to get a price")
        minutes = math.ceil(length / 60) if unit == "started_minute" else length / 60
        return body, price(model.get("credits_per_minute"), "a minute of music") * minutes
