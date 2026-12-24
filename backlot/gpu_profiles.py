"""Read-only execution profiles for the existing customer Montage pipelines.

GPU is a compute mode for a pipeline manifest, not a second content pipeline.
Routes below use the real Bao WanGP ``model_type`` identifiers that the
agent submits through the shared queue. ``verified`` is only true for a
route that has been exercised end-to-end with a real job/output; a route
that merely exists in the catalog stays unverified.
"""

from __future__ import annotations

from typing import Any

from lib.pipeline_loader import list_pipelines, load_pipeline_readonly

PROFILE_VERSION = "montage-gpu-profile-v2"
INTERNAL_PIPELINES = {"framework-smoke"}

_STAGE_ROLES = {
    "research": "agent",
    "idea": "agent",
    "proposal": "agent",
    "script": "agent",
    "character_design": "agent",
    "rig_plan": "agent",
    "scene_plan": "agent",
    "assets": "media_generation_if_required",
    "edit": "timeline_edit",
    "compose": "video_compose",
    "publish": "export",
}

_UNVERIFIED_NOTE = (
    "Chưa benchmark end-to-end bằng job Pod thật; chỉ đặt verified=True "
    "sau khi có output thật (file/ffprobe) cho route này."
)

# Bao-only bindings: upstream selector tools are executed by Bao WanGP (or
# the local registry for diagram/character work). ``model`` keeps the real
# WanGP model_type for queue routes so the catalog cannot drift into
# display names that no code submits.
_GPU_TOOL_BINDINGS = {
    "video_selector": {
        "provider": "Bao WanGP",
        "model": "ltx2_25_22B",
        "model_type": "ltx2_25_22B",
        "modality": "video",
        "verified": False,
        "verification_note": _UNVERIFIED_NOTE,
        "skill": ".agents/skills/wan2gp-api/SKILL.md",
    },
    "image_selector": {
        "provider": "Bao WanGP",
        "model": "flux",
        "model_type": "flux",
        "modality": "image",
        "verified": False,
        "verification_note": _UNVERIFIED_NOTE,
        "skill": ".agents/skills/wan2gp-api/SKILL.md",
    },
    "music_gen": {
        "provider": "Bao WanGP",
        "model": "ace_step_v1",
        "model_type": "ace_step_v1",
        "modality": "music",
        "verified": False,
        "verification_note": _UNVERIFIED_NOTE,
        "skill": ".agents/skills/wan2gp-api/SKILL.md",
    },
    "lip_sync": {
        "provider": "Bao WanGP",
        "model": "hunyuan_avatar",
        "model_type": "hunyuan_avatar",
        "modality": "avatar_video",
        "verified": False,
        "verification_note": _UNVERIFIED_NOTE,
        "skill": ".agents/skills/wan2gp-api/SKILL.md",
    },
    "heygen_avatar": {
        "provider": "Bao WanGP (substitute)",
        "model": "hunyuan_avatar",
        "model_type": "hunyuan_avatar",
        "modality": "avatar_video",
        "verified": False,
        "verification_note": _UNVERIFIED_NOTE,
        "skill": ".agents/skills/wan2gp-api/SKILL.md",
    },
    "talking_head": {
        "provider": "Bao WanGP (substitute)",
        "model": "hunyuan_avatar",
        "model_type": "hunyuan_avatar",
        "modality": "avatar_video",
        "verified": False,
        "verification_note": _UNVERIFIED_NOTE,
        "skill": ".agents/skills/wan2gp-api/SKILL.md",
    },
    "tts_selector": {
        "provider": "VieNeu-TTS",
        "model": "vieneu-v3-turbo",
        "model_type": "vieneu-v3-turbo",
        "modality": "Vietnamese speech",
        "verified": True,
        "verification_note": "Đã có job thật VieNeu TTS trong ledger/project assets.",
        "skill": ".agents/skills/vieneu-tts/SKILL.md",
    },
    "diagram_gen": {
        "provider": "Local registry",
        "model": "diagram_gen",
        "model_type": "diagram_gen",
        "modality": "diagram_image",
        "verified": False,
        "verification_note": _UNVERIFIED_NOTE,
        "skill": ".agents/skills/diagram-gen/SKILL.md",
    },
    "character_rig_renderer": {
        "provider": "Local registry",
        "model": "character_rig_renderer",
        "model_type": "character_rig_renderer",
        "modality": "character_video",
        "verified": False,
        "verification_note": _UNVERIFIED_NOTE,
        "skill": ".agents/skills/character-animation/SKILL.md",
    },
}


def _gpu_lock() -> dict[str, str]:
    """Return the hard-locked pilot GPU/template from the lease module."""
    try:
        from backlot.gpu_sessions import PILOT_GPU_TYPE, PILOT_TEMPLATE_ID
    except Exception:
        try:
            from gpu_sessions import PILOT_GPU_TYPE, PILOT_TEMPLATE_ID  # type: ignore
        except Exception:
            PILOT_GPU_TYPE = "NVIDIA RTX A5000"
            PILOT_TEMPLATE_ID = "m0g99a9469"
    return {"gpu_type": PILOT_GPU_TYPE, "template_id": PILOT_TEMPLATE_ID}


def customer_pipeline_names() -> list[str]:
    """Return shipped customer pipelines, excluding internal test manifests."""
    return sorted(name for name in list_pipelines() if name not in INTERNAL_PIPELINES)


def build_pipeline_profile(pipeline: str) -> dict[str, Any]:
    """Project the selected manifest into an ordered GPU execution plan."""
    if pipeline not in customer_pipeline_names():
        raise ValueError("Pipeline khách hàng không hợp lệ")
    manifest = load_pipeline_readonly(pipeline)
    stages = []
    unverified_routes: list[str] = []
    for stage in manifest.get("stages", []):
        name = str(stage["name"])
        tools = sorted(set(
            str(tool)
            for field in ("tools_available", "required_tools", "optional_tools", "fallback_tools")
            for tool in stage.get(field, [])
            if tool
        ))
        gpu_routes = [
            {"tool": tool, **_GPU_TOOL_BINDINGS[tool]}
            for tool in tools
            if tool in _GPU_TOOL_BINDINGS
        ]
        for route in gpu_routes:
            if not route["verified"]:
                unverified_routes.append(str(route["tool"]))
        stages.append({
            "name": name,
            "skill": stage.get("skill"),
            "role": "gpu_media_generation_if_required" if gpu_routes else _STAGE_ROLES.get(name, "cpu_tool"),
            "compute": "gpu_on_demand" if gpu_routes else "cpu",
            "gpu_routes": gpu_routes,
            "required_artifacts_in": list(stage.get("required_artifacts_in", [])),
            "optional_artifacts_in": list(stage.get("optional_artifacts_in", [])),
            "produces": list(stage.get("produces", [])),
            "tools": tools,
            "approval_required": bool(stage.get("human_approval_default", False)),
        })
    unique_unverified = sorted(set(unverified_routes))
    blockers = [
        f"Route chưa benchmark end-to-end: {', '.join(unique_unverified)}."
        for _ in [0]
    ] if unique_unverified else []
    return {
        "version": PROFILE_VERSION,
        "pipeline": pipeline,
        "manifest_version": str(manifest.get("version", "")),
        "stages": stages,
        "execution_ready": not unique_unverified,
        "blockers": blockers,
        "gpu_lock": _gpu_lock(),
    }


def build_pipeline_catalog() -> dict[str, Any]:
    """Return profiles for all customer pipelines without touching RunPod."""
    pipelines = [build_pipeline_profile(name) for name in customer_pipeline_names()]
    return {
        "version": PROFILE_VERSION,
        "ready": all(bool(p.get("execution_ready")) for p in pipelines),
        "gpu_lock": _gpu_lock(),
        "pipelines": pipelines,
    }
