"""PixVerse V7 hosted by fal."""

from tools.fal_media import FalMedia


class PixVerseFalVideo(FalMedia):
    name = "pixverse_fal_video"
    capability = "video_generation"
    capabilities = ["text_to_video", "image_to_video"]
    supports = dict.fromkeys(["text_to_video", "image_to_video", "native_audio"], True)
    best_for = [
        "PixVerse V7 clips of 3-60 seconds with optional dialogue, music and SFX, "
        "using a fal account"
    ]
    routes = {
        "pixverse-v7": {
            "text_to_video": "pixverse/v7/text-to-video",
            "image_to_video": "pixverse/v7/image-to-video",
        }
    }

    def build_request(self, inputs):
        inputs = dict(inputs)
        # fal names PixVerse's audio toggle generate_audio_switch; accept the
        # generate_audio name other video tools use.
        audio = inputs.pop("generate_audio", None)
        if audio is not None:
            inputs.setdefault("generate_audio_switch", audio)
        if inputs.get("aspect_ratio") and (
            inputs.get("image_url") or inputs.get("image_path")
        ):
            raise ValueError(
                "PixVerse V7 image_to_video takes its aspect ratio from the input image"
            )
        return super().build_request(inputs)
