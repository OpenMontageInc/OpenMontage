"""Meta Muse Image 2 generation and editing on fal."""

from tools.fal_media import FalMedia


class MuseFalImage(FalMedia):
    name = "muse_fal_image"
    capability = "image_generation"
    capabilities = ["text_to_image", "image_edit"]
    supports = {"image_edit": True, "multiple_reference_images": True}
    best_for = [
        "Meta Muse Image 2: photos, illustrations, posters and graphics with text, "
        "or edits combining up to 10 reference images, using a fal account"
    ]
    routes = {
        "muse-image-2": {
            "generate": "meta/muse-image-2",
            "edit": "meta/muse-image-2/edit",
        }
    }
