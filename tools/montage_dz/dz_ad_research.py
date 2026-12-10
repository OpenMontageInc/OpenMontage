"""dz_ad_research — teardown a reference ad into numbers the planner can use"""

from __future__ import annotations

from typing import Any

from tools.base_tool import BaseTool, ToolResult, ToolRuntime, ToolStability, ToolTier

from pathlib import Path


class DzAdResearch(BaseTool):
    name = "dz_ad_research"
    version = "1.0.0"
    tier = ToolTier.ANALYZE
    capability = "research"
    provider = "montage_dz"
    stability = ToolStability.EXPERIMENTAL
    runtime = ToolRuntime.LOCAL
    agent_skills = ["montage-dz-darja-ads"]

    capabilities = ["ad_teardown", "rhythm_measurement", "corpus_summary"]
    supports = {"offline": True, "learns_preferences": True}
    best_for = ["learning from real high-view ads before planning"]

    input_schema = {
        "type": "object",
        "properties": {
            "video_path": {"type": "string", "description": "local ad file (empty = just summarise the corpus)"},
            "title": {"type": "string"},
            "platform": {"type": "string", "default": "tiktok"},
            "note": {"type": "string"},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "teardown": {"type": "object"},
            "learned": {"type": "object"},
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        from montage_dz import research

        video = inputs.get("video_path")
        teardown = None
        if video:
            path = Path(video)
            if not path.exists():
                return ToolResult(success=False, error=f"{video} does not exist")
            teardown = research.ingest_teardown(
                research.analyze_local_video(path, title=inputs.get("title") or path.stem)
            )
        learned = research.learned_preferences()
        return ToolResult(success=True, data={"teardown": teardown, "learned": learned})


TOOL = DzAdResearch
