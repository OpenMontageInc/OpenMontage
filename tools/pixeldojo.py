"""PixelDojo image and video providers for the OpenMontage selectors."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator
from PIL import Image

from tools.base_tool import (
    BaseTool,
    Determinism,
    ResourceProfile,
    ResumeSupport,
    ToolResult,
    ToolRuntime,
    ToolTier,
)
from tools.pixeldojo_client import PixelDojo
from tools.provider_pricing import PriceQuoteRequired


def schema(video):
    url = {"type": "string", "pattern": "^https://"}
    path = {"type": "string", "minLength": 1}
    properties = {
        "prompt": {"type": "string", "pattern": r"\S"},
        "aspect_ratio": {"enum": ["16:9", "9:16", "1:1", "4:3", "3:4"]},
        "output_path": path,
        "job_id": {"type": "string", "pattern": "^job_[a-zA-Z0-9_-]+$"},
    }
    if video:
        # Declaring image_url here would make the video selector stage local files on fal.
        properties.update(
            operation={"enum": ["text_to_video", "image_to_video"]},
            model={"enum": ["p-video"]},
            reference_image_path=path,
            reference_image_url=url,
            duration={
                "oneOf": [
                    {"type": "integer", "minimum": 1, "maximum": 20},
                    {"type": "string", "pattern": "^([1-9]|1[0-9]|20)$"},
                ]
            },
            resolution={"enum": ["720p", "1080p"]},
        )
    else:
        properties.update(
            operation={"const": "generate"},
            generation_mode={"enum": ["generate", "edit"]},
            model={"enum": ["p-image", "p-image-edit"]},
            n={"const": 1},
            image_url=url,
            image_path=path,
            image_urls={"type": "array", "items": url, "maxItems": 1},
            image_paths={"type": "array", "items": path, "maxItems": 1},
        )
    return {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
        "oneOf": [{"required": ["prompt"]}, {"required": ["job_id"]}],
    }


def reference(api, paths, urls):
    if urls:
        url = urlsplit(urls[0])
        if not url.hostname or url.username or url.password:
            raise ValueError("Invalid image URL")
        return urls[0]
    with Path(paths[0]).open("rb") as source:
        data = source.read(50 * 1024**2 + 1)
    if len(data) > 50 * 1024**2:
        raise ValueError("Reference exceeds 50 MB")
    with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
        suffix = image.format.lower()
        image.verify()
    return api.upload_bytes("reference." + suffix, data)


def save_media(api, url, path, video):
    # Validate before publishing. A concurrent render must never overwrite an asset.
    with TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / "result"
        api.download(url, staged)
        if video:
            with staged.open("rb") as stream:
                if stream.read(12)[4:8] != b"ftyp":
                    raise ValueError("Expected an MP4 file")
        else:
            with Image.open(staged, formats=("JPEG", "PNG", "WEBP")) as image:
                expected = Image.registered_extensions().get(path.suffix.lower())
                if expected in {"JPEG", "PNG", "WEBP"} and expected != image.format:
                    converted = Path(folder) / "converted"
                    image.convert("RGB").save(converted, format=expected)
                    staged = converted
                else:
                    image.verify()
        path.hardlink_to(staged)


class PixelDojoImage(BaseTool):
    name = "pixeldojo_image"
    provider = "pixeldojo"
    capability = "image_generation"
    capabilities: ClassVar[list[str]] = ["text_to_image", "image_edit"]
    supports: ClassVar[dict] = {"image_edit": True}
    tier = ToolTier.GENERATE
    runtime = ToolRuntime.API
    determinism = Determinism.STOCHASTIC
    resource_profile = ResourceProfile(network_required=True)
    resume_support = ResumeSupport.FROM_CHECKPOINT
    agent_skills: ClassVar[list[str]] = ["pixeldojo"]
    dependencies: ClassVar[list[str]] = ["env:PIXELDOJO_API_KEY"]
    install_instructions = (
        "Set PIXELDOJO_API_KEY from https://pixeldojo.ai/api-platform."
    )
    side_effects: ClassVar[list[str]] = [
        "Uses PixelDojo credits on submission",
        "Uploads selected references",
        "Writes media",
    ]
    input_schema = schema(False)
    output_schema: ClassVar[dict] = {
        "type": "object",
        "properties": {"output": {"type": "string"}, "job_id": {"type": "string"}},
    }

    def estimate_cost(self, inputs):
        if inputs.get("job_id"):
            return 0.0
        raise PriceQuoteRequired("Check PixelDojo credits before generation.")

    def execute(self, inputs):
        routing = {
            "preferred_tool",
            "preferred_provider",
            "hosting_provider",
            "allowed_providers",
            "task_context",
            "preferred_provider_gap",
            "scene_id",
            "project_dir",
        }
        inputs = {k: v for k, v in inputs.items() if k not in routing}
        video = self.capability == "video_generation"
        if video and "image_url" in inputs and "reference_image_url" not in inputs:
            inputs["reference_image_url"] = inputs.pop("image_url")
        if not Draft202012Validator(self.input_schema).is_valid(inputs):
            return ToolResult(success=False, error="Check the PixelDojo tool schema.")
        path = Path(
            inputs.get("output_path") or ("pixeldojo.mp4" if video else "pixeldojo.jpg")
        )
        if path.exists() or path.is_symlink():
            return ToolResult(success=False, error="Choose a new output path.")
        job_id = inputs.get("job_id")
        resume = bool(job_id)
        try:
            api = PixelDojo()
            path.parent.mkdir(parents=True, exist_ok=True)
            if resume:
                job = api.status(job_id)
                model = job.get("apiId")
                if (
                    model not in self.input_schema["properties"]["model"]["enum"]
                    or job.get("jobId") != job_id
                ):
                    return ToolResult(success=False, error="Wrong job ID or type.")
            else:
                urls = [
                    inputs[k]
                    for k in ("image_url", "reference_image_url")
                    if k in inputs
                ] + inputs.get("image_urls", [])
                paths = [
                    inputs[k]
                    for k in ("image_path", "reference_image_path")
                    if k in inputs
                ] + inputs.get("image_paths", [])
                has_image = bool(paths or urls)
                if len(paths) + len(urls) > 1:
                    return ToolResult(
                        success=False, error="Supply only one reference image."
                    )
                if (
                    inputs.get("operation") == "image_to_video"
                    or inputs.get("generation_mode") == "edit"
                ) and not has_image:
                    return ToolResult(
                        success=False, error="A reference image is required."
                    )
                model = (
                    "p-video" if video else "p-image-edit" if has_image else "p-image"
                )
                if inputs.get("model", model) != model or (
                    inputs.get("operation") == "text_to_video" and has_image
                ):
                    return ToolResult(
                        success=False,
                        error="Reference does not match the requested mode.",
                    )
                params = {
                    "prompt": inputs["prompt"],
                    "aspect_ratio": inputs.get("aspect_ratio", "16:9"),
                }
                if video:
                    params.update(
                        duration=int(inputs.get("duration", 5)),
                        resolution=inputs.get("resolution", "720p"),
                    )
                if has_image:
                    image = reference(api, paths, urls)
                    if video:
                        params["image"] = image
                    else:
                        params["images"] = [image]
                job = api.submit(model, **params)
                job_id = job["jobId"]
            save_media(api, api.wait(job), path, video)
            return ToolResult(
                success=True,
                data={"job_id": job_id, "output": str(path)},
                artifacts=[str(path)],
                model=model,
                cost_usd=0.0 if resume else job.get("priceUsd"),
            )
        except (
            OSError,
            ValueError,
            KeyError,
            RuntimeError,
            Image.DecompressionBombError,
        ):
            return ToolResult(
                success=False,
                error="Check PixelDojo activity before retrying.",
                data={"job_id": job_id},
                cost_usd=None,
            )


class PixelDojoVideo(PixelDojoImage):
    name = "pixeldojo_video"
    capability = "video_generation"
    capabilities: ClassVar[list[str]] = ["text_to_video", "image_to_video"]
    supports: ClassVar[dict] = {"text_to_video": True, "image_to_video": True}
    input_schema = schema(True)
