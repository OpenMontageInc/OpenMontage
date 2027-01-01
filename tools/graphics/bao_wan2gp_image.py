"""Text-to-image generation using Bao WanGP (customer credit via Worker or Pod lease).

Restored 2026-12-10: the original module was lost (only a stale .pyc remained,
which the current interpreter cannot import). This implementation delegates to
Wan2GPApiVideo.generate against the active Montage GPU lease / WanGP API, the
same submit->poll->download path the video tool already uses successfully.
"""
from __future__ import annotations

import os
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.video.wan2gp_api_video import Wan2GPApiVideo

DEFAULT_IMAGE_MODEL = "flux"


class BaoWan2gpImage(BaseTool):
    name = "bao_wan2gp_image"
    version = "0.2.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "bao_wan2gp"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["active RunPod GPU lease or WanGP API", "env:WANGP_API_TOKEN or customer BAO_WANGP_MEDIA_API_KEY"]
    install_instructions = (
        "Bao WanGP API key (BAO_WANGP_MEDIA_API_KEY per customer, or server WANGP_API_TOKEN) "
        "with an active GPU lease for direct Pod rendering."
    )
    agent_skills = ["wan2gp-api"]
    capabilities = ["text_to_image", "image_generation"]
    supports = {"customer_credit": True, "project_artifact": True}
    best_for = ["Bao Studio image generation through the unified WanGP API"]
    not_good_for = ["Offline slide rendering"]
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=512, network_required=True)
    idempotency_key_fields = ["prompt", "model_type", "output_path", "seed"]
    side_effects = ["may incur WanGP GPU/credit charges", "writes image under a Backlot project"]
    user_visible_verification = ["Open the generated image in the project board and confirm it is non-blank."]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "maxLength": 12000},
            "model_type": {"type": "string", "description": "Exact WanGP image model id, e.g. flux."},
            "output_path": {"type": "string", "description": "Output directory or file path inside a project."},
            "width": {"type": "integer", "minimum": 256, "maximum": 1920},
            "height": {"type": "integer", "minimum": 256, "maximum": 1920},
            "seed": {"type": "integer", "minimum": -1, "maximum": 2147483647},
            "settings": {"type": "object"},
        },
    }

    def get_status(self) -> ToolStatus:
        customer_key = os.environ.get("BAO_WANGP_MEDIA_API_KEY", "").strip()
        server_token = os.environ.get("WANGP_API_TOKEN", "").strip()
        enabled = os.environ.get("MONTAGE_WANGP_DIRECT_RENDER_ENABLED", "").strip() == "1"
        if customer_key:
            return ToolStatus.AVAILABLE
        if enabled and server_token:
            try:
                return Wan2GPApiVideo().get_status()
            except Exception:
                return ToolStatus.UNAVAILABLE
        return ToolStatus.UNAVAILABLE

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        prompt = str(inputs.get("prompt") or "").strip()
        if not prompt:
            return ToolResult(success=False, error="Thiếu prompt để tạo ảnh.")
        model_type = str(inputs.get("model_type") or DEFAULT_IMAGE_MODEL).strip() or DEFAULT_IMAGE_MODEL
        gen_inputs: dict[str, Any] = {
            "operation": "generate",
            "model_type": model_type,
            "prompt": prompt,
        }
        for k in ("output_path", "width", "height", "seed", "settings", "max_wait_seconds"):
            if inputs.get(k) is not None:
                gen_inputs[k] = inputs[k]
        if "_event_callback" in inputs:
            gen_inputs["_event_callback"] = inputs["_event_callback"]
        if "_cancel_requested" in inputs:
            gen_inputs["_cancel_requested"] = inputs["_cancel_requested"]
        try:
            result = Wan2GPApiVideo().execute(gen_inputs)
        except Exception as exc:  # keep upstream detail server-side; never echo keys
            return ToolResult(success=False, error=f"Bao WanGP image failed: {exc}", model=model_type)
        if not result.success:
            return ToolResult(success=False, error=result.error, data=result.data or {}, model=model_type)
        return ToolResult(success=True, data={"output": result.data, "provider": "bao_wan2gp"}, model=model_type)
