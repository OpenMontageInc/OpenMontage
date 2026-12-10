"""dz_schedule — Algerian peak-hour posting plan"""

from __future__ import annotations

from typing import Any

from tools.base_tool import BaseTool, ToolResult, ToolRuntime, ToolStability, ToolTier

from tools.montage_dz._common import brand, resolve_product_dir


class DzSchedule(BaseTool):
    name = "dz_schedule"
    version = "1.0.0"
    tier = ToolTier.PUBLISH
    capability = "scheduling"
    provider = "montage_dz"
    stability = ToolStability.BETA
    runtime = ToolRuntime.LOCAL
    agent_skills = ["montage-dz-darja-ads"]

    capabilities = ["peak_hour_scheduling", "analytics_blend", "ramadan_shift"]
    supports = {
        "algeria_timezone": True,
        "local_analytics_ingest": True,
        "minimum_gap": True,
        "explains_score": True,
    }
    best_for = ["choosing when each finished video posts"]

    input_schema = {
        "type": "object",
        "properties": {
            "count": {"type": "integer", "default": 3, "minimum": 1, "maximum": 20},
            "days": {"type": "integer", "default": 2, "minimum": 1, "maximum": 14},
            "product": {"type": "string"},
            "forced_slot": {"type": "string", "description": "HH:MM local override"},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "slots": {"type": "array"},
            "unscheduled": {"type": "array"},
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        from montage_dz import audience

        try:
            folder = resolve_product_dir(inputs.get("product"))
        except FileNotFoundError as exc:
            return ToolResult(success=False, error=str(exc))
        slug = folder.name

        plan = audience.plan_schedule(
            int(inputs.get("count", 3)),
            days=audience.next_days(int(inputs.get("days", 2))),
            product_slug=slug,
            forced_slot=inputs.get("forced_slot"),
        )
        scheduled = [p for p in plan if p.get("status") == "scheduled"]
        data = {
            "product_slug": slug,
            "slots": scheduled,
            "unscheduled": [p for p in plan if p.get("status") != "scheduled"],
            "timezone": "Africa/Algiers",
        }
        return ToolResult(success=bool(scheduled), data=data)


TOOL = DzSchedule
