"""dz_render — render one planned Darja variant to 1080x1920 MP4 + SRT"""

from __future__ import annotations

from typing import Any

from tools.base_tool import BaseTool, ToolResult, ToolRuntime, ToolStability, ToolTier

from tools.montage_dz._common import brand, env_flag


class DzRender(BaseTool):
    name = "dz_render"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "video_compose"
    provider = "montage_dz"
    stability = ToolStability.BETA
    runtime = ToolRuntime.LOCAL
    agent_skills = ["montage-dz-darja-ads", "ffmpeg"]

    capabilities = ["vertical_render", "arabic_typography", "caption_track", "contact_sheet"]
    supports = {
        "vertical_1080x1920": True,
        "arabic_rtl_shaping": True,
        "srt_output": True,
        "burned_captions_optional": True,
        "deterministic": True,
    }
    best_for = ["turning a plan into a platform-ready MP4"]

    input_schema = {
        "type": "object",
        "required": ["plan"],
        "properties": {
            "plan": {"type": "object"},
            "output_path": {"type": "string", "description": "empty → jobs/<stamp>/<variant>/final.mp4"},
            "crf": {"type": "integer", "default": 16},
            "preset": {"type": "string", "default": "medium"},
            "burn_captions": {"type": "boolean", "default": False},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "video_path": {"type": "string"},
            "srt_path": {"type": "string"},
            "contact_sheet": {"type": "string"},
            "report": {"type": "object"},
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        import tempfile
        from pathlib import Path

        from montage_dz import render

        plan = inputs.get("plan")
        if not isinstance(plan, dict) or not plan.get("shots"):
            return ToolResult(success=False, error="input 'plan' must contain shots")

        brand_kit = brand()
        burn = inputs.get("burn_captions")
        if burn is None:
            burn = env_flag("MONTAGE_DZ_BURN_CAPTIONS", False)

        output = inputs.get("output_path") or str(
            Path(tempfile.mkdtemp(prefix="dz_render_")) / "final.mp4"
        )
        options = render.RenderOptions(
            crf=int(inputs.get("crf", 16)),
            preset=str(inputs.get("preset", "medium")),
            burn_captions=bool(burn),
        )
        report = render.render_video(plan, brand_kit, output, options=options)
        srt_path = report.get("captions_srt") or str(Path(output).with_suffix(".srt"))
        sheet = None
        try:
            sheet = render.make_contact_sheet(plan, brand_kit, Path(output).with_suffix(".sheet.png"))
        except Exception:  # the sheet is a review aid, not a deliverable
            sheet = None

        artifacts = [p for p in (output, srt_path, sheet) if p]
        return ToolResult(
            success=Path(output).exists(),
            data={
                "video_path": output,
                "srt_path": srt_path,
                "contact_sheet": sheet,
                "report": report,
            },
            artifacts=artifacts,
            error=None if Path(output).exists() else "render produced no file",
        )


TOOL = DzRender
