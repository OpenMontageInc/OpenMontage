"""One sound effect from a line of text, through the Wondercraft API."""

from __future__ import annotations

from tools.wondercraft_tool import JOB_PROPERTIES, WondercraftTool, number, price


class WondercraftSfx(WondercraftTool):
    name = "wondercraft_sfx"
    capability = "sound_effects"
    kind = "sound-effect"
    default_output = "wondercraft_sfx.mp3"
    agent_skills = ["sound-effects"]

    capabilities = ["generate_sfx"]
    supports = {"price_quote_before_run": True}
    best_for = [
        "one sound effect from a line of text, 1 to 10 seconds, at a flat price per sound",
        "paid runs that must show the price and wait for a yes",
    ]
    fallback_tools = ["minicut_sfx"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {
                "type": "string",
                "description": "The sound, in plain words: 'a heavy wooden door slams shut'",
            },
            "model": {"type": "string", "description": "Model id from the live list. Omit it for the default model."},
            "duration_seconds": {
                "type": "number",
                "minimum": 1,
                "maximum": 10,
                "description": "Length of the sound. Leave out to let the model choose.",
            },
            **JOB_PROPERTIES,
        },
    }
    user_visible_verification = ["Listen to the effect against the cut it is meant for"]

    def _body(self, inputs, model, media, seconds):
        length = number(inputs, "duration_seconds", 1, 10, whole=False)
        body = {} if length is None else {"duration_seconds": length}
        return body, price(model.get("credits_per_sound"), "a sound")
