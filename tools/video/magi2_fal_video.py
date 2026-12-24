"""Sand AI MAGI-2 hosted by fal."""

from tools.fal_media import FalMedia

_OPERATIONS = ("text_to_video", "image_to_video", "reference_to_video")


class Magi2FalVideo(FalMedia):
    name = "magi2_fal_video"
    capability = "video_generation"
    capabilities = list(_OPERATIONS)
    supports = dict.fromkeys(
        [
            *_OPERATIONS,
            "native_audio",
            "reference_video",
            "reference_audio",
            "last_frame",
        ],
        True,
    )
    best_for = ["MAGI-2 1080p clips up to 30 seconds with native audio, using a fal account"]
    routes = {
        "magi-2": {
            op: f"sand-ai/magi-2/{op.replace('_', '-')}" for op in _OPERATIONS
        }
    }
