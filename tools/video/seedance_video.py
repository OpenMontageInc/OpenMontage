"""Seedance 2.0, 2.5 and 2.6 (ByteDance) video generation via fal.ai API.

Best for cinematic clips with native audio, director-level camera control,
and lip-sync from quoted dialogue in prompts.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

# Seedance 2.6 on fal bills per 1,000 output tokens, where
# tokens ~= width * height * seconds * 24 / 1024 (fal model pages, 2026-12-28).
# With a reference video the token count also includes the input video seconds
# and a lower per-token rate applies.
_SEEDANCE_26_PIXELS = {"720p": 1280 * 720, "1080p": 1920 * 1080, "4k": 3840 * 2160}
_SEEDANCE_26_RATES = {
    # variant -> resolution -> (rate without video input, rate with video input)
    "standard": {
        "720p": (0.0234, 0.0140),
        "1080p": (0.0256, 0.0154),
        "4k": (0.0104, 0.0064),
    },
    "flash": {"720p": (0.0094, 0.0056), "1080p": (0.0084, 0.0050)},
}
# fal caps combined reference-video input at 30.2 s; used as the conservative
# input length when estimating a request that carries reference videos.
_SEEDANCE_26_MAX_INPUT_VIDEO_SECONDS = 30.2
_SEEDANCE_26_REFERENCE_LIMITS = {
    # variant -> (images, videos, audio clips)
    "standard": (30, 10, 10),
    "flash": (10, 5, 5),
}

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)


class SeedanceVideo(BaseTool):
    name = "seedance_video"
    version = "0.4.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "seedance"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = []
    install_instructions = (
        "Set FAL_KEY to your fal.ai API key.\n"
        "  Get one at https://fal.ai/dashboard/keys"
    )
    agent_skills = ["seedance-2-0", "seedance-2-5", "ai-video-gen", "provider-model-refresh"]

    capabilities = ["text_to_video", "image_to_video", "reference_to_video"]
    supports = {
        "text_to_video": True,
        "image_to_video": True,
        "reference_to_video": True,
        "multiple_reference_images": True,
        "reference_image": True,
        "native_audio": True,
        "cinematic_quality": True,
        "camera_direction": True,
        "lip_sync": True,
        "multi_shot": True,
        "aspect_ratio": True,
        "seed": True,
    }
    best_for = [
        "preferred premium video gen when FAL_KEY is available",
        "cinematic trailers, teasers, and high-fidelity clips with native synchronized audio",
        "director-level camera control and multi-shot editing in a single generation",
        "lip-sync from quoted dialogue in prompts",
        "Seedance 2.5 reference generation (up to 30 images + 10 video + 10 audio clips)",
        "Seedance 2.6 at 720p, 1080p or 4K, plus reference-based video editing and extension",
        "consistent character identity across shots",
    ]
    not_good_for = ["offline generation", "budget-constrained projects"]
    fallback_tools = ["veo_video", "kling_video", "minimax_video"]
    # Premium model — beat out "experimental stability" baseline. The scoring
    # engine reads quality_score directly when present (see lib/scoring.py).
    quality_score = 0.95

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string"},
            "operation": {
                "type": "string",
                "enum": ["text_to_video", "image_to_video", "reference_to_video"],
                "default": "text_to_video",
            },
            "model_variant": {
                "type": "string",
                "enum": ["standard", "fast", "flash"],
                "default": "standard",
                "description": (
                    "standard = highest quality. fast = Seedance 2.0 Fast. "
                    "flash = Seedance 2.6 Flash (lower cost, 720p/1080p)."
                ),
            },
            "model_version": {
                "type": "string",
                "enum": ["2.0", "2.5", "2.6"],
                "default": "2.0",
                "description": (
                    "Seedance 2.6 is the newest model (720p/1080p/4K, Flash tier); "
                    "2.5 is 480p/720p; 2.0 retains fast-tier access."
                ),
            },
            "duration": {
                "type": "string",
                "enum": [
                    "auto",
                    "4",
                    "5",
                    "6",
                    "7",
                    "8",
                    "9",
                    "10",
                    "11",
                    "12",
                    "13",
                    "14",
                    "15",
                    "16",
                    "17",
                    "18",
                    "19",
                    "20",
                    "21",
                    "22",
                    "23",
                    "24",
                    "25",
                    "26",
                    "27",
                    "28",
                    "29",
                    "30",
                ],
                "default": "5",
                "description": "Duration in seconds. 'auto' lets the model decide.",
            },
            "aspect_ratio": {
                "type": "string",
                "enum": ["auto", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"],
                "default": "16:9",
            },
            "resolution": {
                "type": "string",
                "enum": ["480p", "720p", "1080p", "4k"],
                "default": "720p",
                "description": (
                    "2.0 and 2.5: 480p or 720p. 2.6: 720p, 1080p or 4k. "
                    "2.6 Flash: 720p or 1080p."
                ),
            },
            "generate_audio": {
                "type": "boolean",
                "default": True,
                "description": "Generate synchronized audio (speech, SFX, ambient)",
            },
            "image_url": {
                "type": "string",
                "description": "Start frame image URL for image_to_video (jpg, png, webp)",
            },
            "image_path": {
                "type": "string",
                "description": "Local start-frame path for image_to_video. Auto-uploaded to fal.ai storage.",
            },
            "end_image_url": {
                "type": "string",
                "description": "Optional end frame URL for image_to_video",
            },
            "reference_image_urls": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Up to 9 reference image URLs for reference_to_video (identity / wardrobe / setting / style anchors).",
            },
            "reference_image_paths": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Local reference image paths for reference_to_video. Auto-uploaded to fal.ai storage.",
            },
            "reference_video_urls": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Up to 3 reference video clip URLs for reference_to_video (motion / camera / pacing anchors).",
            },
            "reference_audio_urls": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Up to 3 reference audio clip URLs for reference_to_video (voice / music / ambience anchors).",
            },
            "reference_task": {
                "type": "string",
                "enum": ["auto", "reference", "editing", "extension"],
                "description": (
                    "Seedance 2.6 reference_to_video only. reference (fal default) guides "
                    "generation with the references; editing modifies a reference video; "
                    "extension continues one; auto lets the model decide."
                ),
            },
            "seed": {
                "type": "integer",
                "description": (
                    "Optional seed for reproducibility. Seedance 2.6 accepts it only "
                    "for reference_to_video."
                ),
            },
            "output_path": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=500, network_required=True
    )
    retry_policy = RetryPolicy(
        max_retries=2, retryable_errors=["rate_limit", "timeout"]
    )
    idempotency_key_fields = [
        "prompt",
        "model_version",
        "model_variant",
        "operation",
        "duration",
        "seed",
        "resolution",
        "reference_task",
    ]
    side_effects = ["writes video file to output_path", "calls fal.ai API"]
    user_visible_verification = [
        "Watch generated clip for motion coherence, audio sync, and visual quality"
    ]

    def _get_api_key(self) -> str | None:
        return os.environ.get("FAL_KEY") or os.environ.get("FAL_AI_API_KEY")

    def get_status(self) -> ToolStatus:
        if self._get_api_key():
            return ToolStatus.AVAILABLE
        return ToolStatus.UNAVAILABLE

    @staticmethod
    def _seconds(inputs: dict[str, Any]) -> int:
        duration = inputs.get("duration", "5")
        return 5 if duration == "auto" else int(duration)

    def _estimate_cost_26(self, inputs: dict[str, Any]) -> float:
        variant = "flash" if inputs.get("model_variant") == "flash" else "standard"
        resolution = inputs.get("resolution", "720p")
        rates = _SEEDANCE_26_RATES[variant].get(resolution)
        if rates is None:
            return 0.0  # unsupported combination; execute() rejects it before submit
        seconds = float(self._seconds(inputs))
        with_video = bool(inputs.get("reference_video_urls")) and (
            inputs.get("operation") == "reference_to_video"
        )
        if with_video:
            seconds += _SEEDANCE_26_MAX_INPUT_VIDEO_SECONDS
        tokens = _SEEDANCE_26_PIXELS[resolution] * seconds * 24 / 1024
        rate = rates[1] if with_video else rates[0]
        return round(tokens / 1000 * rate, 2)

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if inputs.get("model_version", "2.0") == "2.6":
            return self._estimate_cost_26(inputs)
        if inputs.get("model_version", "2.0") == "2.5":
            return round(
                0.30
                * (
                    5
                    if inputs.get("duration", "5") == "auto"
                    else int(inputs.get("duration", "5"))
                ),
                2,
            )
        variant = inputs.get("model_variant", "standard")
        duration = inputs.get("duration", "5")
        secs = 5 if duration == "auto" else int(duration)
        rate = 0.2419 if variant == "fast" else 0.3034
        return round(rate * secs, 2)

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        if inputs.get("model_version", "2.0") == "2.6":
            return 90.0 if inputs.get("model_variant") == "flash" else 150.0
        if inputs.get("model_version", "2.0") == "2.5":
            return 150.0
        variant = inputs.get("model_variant", "standard")
        return 60.0 if variant == "fast" else 120.0

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        api_key = self._get_api_key()
        if not api_key:
            return ToolResult(
                success=False,
                error="FAL_KEY not set. " + self.install_instructions,
            )

        import requests

        start = time.time()
        operation = inputs.get("operation", "text_to_video")
        model_version = inputs.get("model_version", "2.0")
        variant = inputs.get("model_variant", "standard")
        operation_path = operation.replace("_", "-")

        resolution = inputs.get("resolution")
        if inputs.get("reference_task") and not (
            model_version == "2.6" and operation == "reference_to_video"
        ):
            return ToolResult(
                success=False,
                error="reference_task applies to Seedance 2.6 reference_to_video only.",
            )
        if variant == "flash" and model_version != "2.6":
            return ToolResult(
                success=False,
                error="model_variant='flash' is Seedance 2.6 only; set model_version='2.6'.",
            )
        if model_version == "2.6":
            if variant == "fast":
                return ToolResult(
                    success=False,
                    error="Seedance 2.6 on fal.ai has no fast endpoint; use model_variant='flash'.",
                )
            allowed = ("720p", "1080p") if variant == "flash" else ("720p", "1080p", "4k")
            if resolution and resolution not in allowed:
                label = "Seedance 2.6 Flash" if variant == "flash" else "Seedance 2.6"
                return ToolResult(
                    success=False,
                    error=f"{label} supports resolution {', '.join(allowed)}; got {resolution}",
                )
            model_path = (
                f"bytedance/seedance-2.6/flash/{operation_path}"
                if variant == "flash"
                else f"bytedance/seedance-2.6/{operation_path}"
            )
        elif resolution in ("1080p", "4k"):
            return ToolResult(
                success=False,
                error=(
                    f"Seedance {model_version} on fal.ai supports 480p or 720p; "
                    "use model_version='2.6' for 1080p or 4k."
                ),
            )
        elif model_version == "2.5":
            if variant == "fast":
                return ToolResult(
                    success=False,
                    error="Seedance 2.5 on fal.ai has no fast endpoint; use model_variant='standard'.",
                )
            model_path = f"bytedance/seedance-2.5/{operation_path}"
        elif variant == "fast":
            model_path = f"bytedance/seedance-2.0/fast/{operation_path}"
        else:
            model_path = f"bytedance/seedance-2.0/{operation_path}"

        payload: dict[str, Any] = {"prompt": inputs["prompt"]}

        if inputs.get("duration"):
            payload["duration"] = inputs["duration"]
        if inputs.get("aspect_ratio"):
            payload["aspect_ratio"] = inputs["aspect_ratio"]
        if inputs.get("resolution"):
            payload["resolution"] = inputs["resolution"]
        if "generate_audio" in inputs:
            payload["generate_audio"] = inputs["generate_audio"]
        if inputs.get("seed") is not None and (
            model_version != "2.6" or operation == "reference_to_video"
        ):
            # fal's Seedance 2.6 text/image-to-video schemas have no seed field.
            payload["seed"] = inputs["seed"]

        if operation == "image_to_video":
            if inputs.get("image_url"):
                payload["image_url"] = inputs["image_url"]
            elif inputs.get("image_path"):
                from tools.video._shared import upload_image_fal

                payload["image_url"] = upload_image_fal(inputs["image_path"])
            if inputs.get("end_image_url"):
                payload["end_image_url"] = inputs["end_image_url"]
            if model_version in ("2.5", "2.6"):
                payload["aspect_ratio"] = "auto"

        if operation == "reference_to_video":
            ref_image_urls = list(inputs.get("reference_image_urls") or [])
            for local_path in inputs.get("reference_image_paths") or []:
                from tools.video._shared import upload_image_fal

                ref_image_urls.append(upload_image_fal(local_path))
            if model_version == "2.6":
                max_images, max_videos, max_audios = _SEEDANCE_26_REFERENCE_LIMITS[
                    "flash" if variant == "flash" else "standard"
                ]
            else:
                max_images = 30 if model_version == "2.5" else 9
                max_videos = 10 if model_version == "2.5" else 3
                max_audios = 10 if model_version == "2.5" else 3
            if len(ref_image_urls) > max_images:
                return ToolResult(
                    success=False,
                    error=f"Seedance {model_version} reference_to_video accepts at most {max_images} reference images; got {len(ref_image_urls)}",
                )
            ref_video_urls = list(inputs.get("reference_video_urls") or [])
            if len(ref_video_urls) > max_videos:
                return ToolResult(
                    success=False,
                    error=f"Seedance {model_version} reference_to_video accepts at most {max_videos} reference videos; got {len(ref_video_urls)}",
                )
            ref_audio_urls = list(inputs.get("reference_audio_urls") or [])
            if len(ref_audio_urls) > max_audios:
                return ToolResult(
                    success=False,
                    error=f"Seedance {model_version} reference_to_video accepts at most {max_audios} reference audio clips; got {len(ref_audio_urls)}",
                )
            # fal's 2.0 and 2.5 reference-to-video endpoints both read image_urls /
            # video_urls / audio_urls; reference_*_urls is silently dropped and the
            # request fails with "At least one reference image or video is required."
            if ref_image_urls:
                payload["image_urls"] = ref_image_urls
            if ref_video_urls:
                payload["video_urls"] = ref_video_urls
            if ref_audio_urls:
                payload["audio_urls"] = ref_audio_urls
            if model_version == "2.6":
                if not (ref_image_urls or ref_video_urls):
                    return ToolResult(
                        success=False,
                        error="Seedance 2.6 reference_to_video needs at least one reference image or video",
                    )
                total = len(ref_image_urls) + len(ref_video_urls) + len(ref_audio_urls)
                if total > 50:
                    return ToolResult(
                        success=False,
                        error=f"Seedance 2.6 reference_to_video accepts at most 50 reference files in total; got {total}",
                    )
                if inputs.get("reference_task"):
                    payload["task"] = inputs["reference_task"]

        headers = {
            "Authorization": f"Key {api_key}",
            "Content-Type": "application/json",
        }

        try:
            submit_resp = requests.post(
                f"https://queue.fal.run/{model_path}",
                headers=headers,
                json=payload,
                timeout=30,
            )
            submit_resp.raise_for_status()
            queue_data = submit_resp.json()
            status_url = queue_data["status_url"]
            response_url = queue_data["response_url"]

            while True:
                time.sleep(5)
                status_resp = requests.get(status_url, headers=headers, timeout=15)
                status_resp.raise_for_status()
                status = status_resp.json().get("status", "UNKNOWN")
                if status == "COMPLETED":
                    break
                if status in ("FAILED", "CANCELLED"):
                    return ToolResult(
                        success=False,
                        error=f"Seedance {model_version} video generation {status.lower()}",
                    )

            result_resp = requests.get(response_url, headers=headers, timeout=30)
            result_resp.raise_for_status()
            data = result_resp.json()

            video_url = data["video"]["url"]
            video_response = requests.get(video_url, timeout=120)
            video_response.raise_for_status()

            output_path = Path(inputs.get("output_path", "seedance_output.mp4"))
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(video_response.content)

        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Seedance {model_version} video generation failed: {e}",
            )

        from tools.video._shared import probe_output

        probed = probe_output(output_path)
        return ToolResult(
            success=True,
            data={
                "provider": "seedance",
                "model": model_path,
                "prompt": inputs["prompt"],
                "operation": operation,
                "variant": variant,
                "model_version": model_version,
                "aspect_ratio": inputs.get("aspect_ratio", "16:9"),
                "resolution": inputs.get("resolution", "720p"),
                "generate_audio": inputs.get("generate_audio", True),
                "seed": data.get("seed"),
                "output": str(output_path),
                "output_path": str(output_path),
                "format": "mp4",
                **probed,
            },
            artifacts=[str(output_path)],
            cost_usd=self.estimate_cost(inputs),
            duration_seconds=round(time.time() - start, 2),
            model=model_path,
        )
