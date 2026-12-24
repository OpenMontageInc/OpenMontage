"""Schema-backed flux3_video on fal; no automatic host/model fallback."""

from tools.fal_media import FalMedia

_FLUX31 = "blackforestlabs/flux-3.1"
_FLUX31_REF = f"{_FLUX31}/reference-to-video"
# Public reference names other video tools use -> FLUX 3.1's native lists.
_REFERENCE_KEYS = {
    "reference_image_urls": "image_urls",
    "reference_video_urls": "video_urls",
    "reference_audio_urls": "audio_urls",
}


class Flux3Video(FalMedia):
    name = "flux3_video"
    capability = "video_generation"
    routes = {
        "flux-3-max": {
            "text_to_video": "blackforestlabs/flux-3-max/text-to-video",
            "image_to_video": "blackforestlabs/flux-3-max/image-to-video",
        },
        "flux-3.1": {
            "text_to_video": f"{_FLUX31}/text-to-video",
            "image_to_video": f"{_FLUX31}/image-to-video",
            "reference_to_video": _FLUX31_REF,
        },
    }
    capabilities = ["text_to_video", "image_to_video", "reference_to_video"]
    supports = dict.fromkeys(
        [
            "text_to_video",
            "image_to_video",
            "reference_to_video",
            "native_audio",
            "reference_video",
            "reference_audio",
        ],
        True,
    )
    best_for = [
        "flux3_video",
        "FLUX 3.1 Video: 5-20 s clips with native audio from text, a first frame, "
        "or up to 8 image/video/audio references, using a fal account",
    ]

    def build_request(self, inputs):
        inputs = dict(inputs)
        requested = inputs.get("generation_mode") or inputs.get("operation")
        if not inputs.get("model") and (
            requested == "reference_to_video"
            or (not requested and any(inputs.get(k) for k in _REFERENCE_KEYS))
        ):
            # Only FLUX 3.1 has a reference route; flux-3-max stays the default otherwise.
            inputs["model"] = "flux-3.1"
        if inputs.get("model") == "flux-3.1":
            if inputs.get("generate_audio") is False:
                raise ValueError(
                    "FLUX 3.1 Video always returns audio; generate_audio=false is not supported"
                )
            operation = inputs.get("generation_mode") or inputs.get("operation")
            if not operation and any(inputs.get(k) for k in _REFERENCE_KEYS):
                operation = inputs["operation"] = "reference_to_video"
            if operation == "reference_to_video":
                for public, native in _REFERENCE_KEYS.items():
                    if inputs.get(public):
                        inputs[native] = [
                            *(inputs.get(native) or []),
                            *inputs.pop(public),
                        ]
        model, operation, endpoint, payload = super().build_request(inputs)
        if endpoint == _FLUX31_REF:
            total = sum(len(payload.get(k) or []) for k in _REFERENCE_KEYS.values())
            if not 1 <= total <= 8:
                raise ValueError(
                    "FLUX 3.1 reference_to_video needs 1-8 references in total "
                    f"across image_urls, video_urls and audio_urls (got {total})"
                )
        return model, operation, endpoint, payload
