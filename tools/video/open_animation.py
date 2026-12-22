"""Unified entry point for OpenMontage's open animation and composition engines."""

from __future__ import annotations

import time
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


class OpenAnimation(BaseTool):
    name = "open_animation"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "animation"
    provider = "openmontage"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = []
    install_instructions = (
        "Install the selected runtime: FFmpeg for composition, Node.js/HyperFrames "
        "or Remotion for authored compositions, ManimCE for math scenes. See "
        "skills/creative/open-animation.md."
    )
    agent_skills = ["remotion-best-practices", "hyperframes", "manim-composer"]
    capabilities = [
        "inspect_open_animation_engines",
        "render_locked_composition",
        "build_threejs_world",
        "render_manim_scene",
    ]
    best_for = [
        "one consistent interface for existing open animation runtimes",
        "routing a locked pipeline composition to video_compose",
        "building Three.js worlds or Manim scenes through their existing tools",
    ]
    not_good_for = [
        "silently selecting or changing a pipeline render runtime",
        "replacing the dedicated character-animation workflow",
        "proprietary or cloud-only animation services",
    ]
    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "capabilities",
                    "render_composition",
                    "build_world",
                    "render_math",
                ],
            },
            "edit_decisions": {"type": "object"},
            "asset_manifest": {"type": "object"},
            "proposal_packet": {"type": "object"},
            "output_path": {"type": "string"},
            "profile": {"type": "string"},
            "world_spec": {"type": "object"},
            "duration_seconds": {"type": "number", "minimum": 1, "maximum": 600},
            "width": {"type": "integer", "minimum": 320, "maximum": 7680},
            "height": {"type": "integer", "minimum": 240, "maximum": 4320},
            "quality_tier": {"type": "string", "enum": ["blockout", "production"]},
            "scene_code": {
                "type": "string",
                "description": (
                    "Manim scene code. It is executed locally and must pass "
                    "MathAnimate's safety scan; never enable unsafe execution."
                ),
            },
            "scene_name": {"type": "string"},
            "quality": {
                "type": "string",
                "enum": ["low", "medium", "high", "4k", "preview"],
            },
            "format": {"type": "string", "enum": ["mp4", "gif", "png", "webm"]},
            "transparent": {"type": "boolean"},
            "background_color": {"type": "string"},
        },
    }
    output_schema = {
        "type": "object",
        "properties": {
            "engines": {"type": "array"},
            "selected_runtime": {"type": "string"},
            "artifacts": {"type": "array"},
        },
    }
    resource_profile = ResourceProfile(
        cpu_cores=4, ram_mb=4096, vram_mb=0, disk_mb=5000, network_required=False
    )
    idempotency_key_fields = ["operation", "edit_decisions", "world_spec", "scene_code"]
    side_effects = ["delegates file generation to the selected local runtime"]
    fallback_tools = ["video_compose", "threejs_world", "math_animate"]
    user_visible_verification = [
        "Inspect outputs using the selected runtime's QA workflow",
        "Confirm the approved render_runtime did not change",
    ]

    def get_status(self) -> ToolStatus:
        from tools.graphics.math_animate import MathAnimate
        from tools.graphics.threejs_world import ThreeJSWorld
        from tools.video.video_compose import VideoCompose

        if (
            VideoCompose().get_status() == ToolStatus.AVAILABLE
            or ThreeJSWorld().get_status() == ToolStatus.AVAILABLE
            or MathAnimate().get_status() == ToolStatus.AVAILABLE
        ):
            return ToolStatus.AVAILABLE
        return ToolStatus.UNAVAILABLE

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        operation = inputs["operation"]
        if operation == "capabilities":
            from tools.graphics.math_animate import MathAnimate
            from tools.graphics.threejs_world import ThreeJSWorld
            from tools.video.video_compose import VideoCompose

            engine_tools = [
                VideoCompose(),
                ThreeJSWorld(),
                MathAnimate(),
            ]
            engines = []
            for tool in engine_tools:
                status = tool.get_status()
                info = tool.get_info()
                engines.append(
                    {
                        "tool": tool.name,
                        "provider": tool.provider,
                        "available": status == ToolStatus.AVAILABLE,
                        "status": status.value,
                        "install_instructions": tool.install_instructions,
                        "agent_skills": info.get("agent_skills", []),
                    }
                )
            return ToolResult(
                success=True,
                data={"operation": operation, "engines": engines},
                duration_seconds=round(time.time() - started, 3),
            )

        if operation == "render_composition":
            edit_decisions = inputs.get("edit_decisions") or {}
            proposal_packet = inputs.get("proposal_packet") or {}
            selected = str(edit_decisions.get("render_runtime") or "").lower()
            approved = str(
                (proposal_packet.get("production_plan") or {}).get("render_runtime")
                or ""
            ).lower()
            if not selected or not approved:
                return ToolResult(
                    success=False,
                    error=(
                        "render_composition requires both "
                        "proposal_packet.production_plan."
                        "render_runtime and edit_decisions.render_runtime."
                    ),
                )
            if selected != approved:
                return ToolResult(
                    success=False,
                    error=(
                        f"Approved runtime {approved!r} does not match edit runtime "
                        f"{selected!r}; return to proposal and log an approved "
                        "runtime change."
                    ),
                )
            if selected not in {"remotion", "hyperframes", "ffmpeg"}:
                return ToolResult(
                    success=False,
                    error=(
                        "Unsupported composition runtime for this bridge: "
                        f"{selected!r}."
                    ),
                )

            from tools.video.video_compose import VideoCompose

            delegated = dict(inputs)
            delegated["operation"] = "render"
            result = VideoCompose().execute(delegated)
            result.data.setdefault("selected_runtime", selected)
            result.data.setdefault("selected_tool", "video_compose")
            return result

        if operation == "build_world":
            if not isinstance(inputs.get("world_spec"), dict):
                return ToolResult(
                    success=False,
                    error="build_world requires a structured world_spec.",
                )
            from tools.graphics.threejs_world import ThreeJSWorld

            delegated = {
                key: value
                for key, value in inputs.items()
                if key
                in {
                    "world_spec",
                    "output_path",
                    "duration_seconds",
                    "width",
                    "height",
                    "quality_tier",
                }
            }
            delegated["operation"] = "build"
            result = ThreeJSWorld().execute(delegated)
            result.data.setdefault("selected_runtime", "threejs")
            result.data.setdefault("selected_tool", "threejs_world")
            return result

        if operation == "render_math":
            if (
                not isinstance(inputs.get("scene_code"), str)
                or not inputs["scene_code"].strip()
            ):
                return ToolResult(
                    success=False,
                    error="render_math requires scene_code.",
                )
            from tools.graphics.math_animate import MathAnimate

            delegated = {
                key: value
                for key, value in inputs.items()
                if key
                in {
                    "scene_code",
                    "scene_name",
                    "quality",
                    "format",
                    "output_path",
                    "transparent",
                    "background_color",
                }
            }
            delegated["allow_unsafe_code"] = False
            result = MathAnimate().execute(delegated)
            result.data.setdefault("selected_runtime", "manim")
            result.data.setdefault("selected_tool", "math_animate")
            return result

        return ToolResult(
            success=False, error=f"Unknown open animation operation: {operation}"
        )
