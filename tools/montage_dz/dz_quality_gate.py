"""dz_quality_gate — measured QA for a DZ plan + render (blocks, never waives)"""

from __future__ import annotations

from typing import Any

from tools.base_tool import BaseTool, ToolResult, ToolRuntime, ToolStability, ToolTier

from tools.montage_dz._common import brand, resolve_product_dir


class DzQualityGate(BaseTool):
    name = "dz_quality_gate"
    version = "1.0.0"
    tier = ToolTier.ANALYZE
    capability = "quality_gate"
    provider = "montage_dz"
    stability = ToolStability.BETA
    runtime = ToolRuntime.LOCAL
    agent_skills = ["montage-dz-darja-ads"]

    capabilities = ["quality_review", "darja_check", "pacing_check", "claims_check", "variety_check"]
    supports = {
        "blocking_findings": True,
        "json_report": True,
        "offline": True,
    }
    best_for = ["deciding ship/review/block before publishing"]

    input_schema = {
        "type": "object",
        "required": ["plan"],
        "properties": {
            "plan": {"type": "object"},
            "product": {"type": "string"},
            "siblings": {"type": "array", "description": "other plans in the set (variety check)"},
            "write_report": {"type": "boolean", "default": True},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "verdict": {"type": "string"},
            "score": {"type": "number"},
            "findings": {"type": "array"},
            "gate_passed": {"type": "boolean"},
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        from montage_dz import quality
        from montage_dz.product import load_product

        plan = inputs.get("plan")
        if not isinstance(plan, dict):
            return ToolResult(success=False, error="input 'plan' must be a dict")

        brand_kit = brand()
        try:
            loaded = load_product(resolve_product_dir(inputs.get("product")), brand_kit)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))

        report = quality.review_plan(
            plan,
            loaded,
            brand_kit,
            siblings=inputs.get("siblings"),
            write=bool(inputs.get("write_report", True)),
        )
        data = {
            "verdict": report.verdict,
            "score": report.score,
            "findings": [f.as_dict() if hasattr(f, "as_dict") else vars(f) for f in report.findings],
            "gate_passed": quality.gate_passed(report),
            "blocking": [f.message for f in report.findings if getattr(f, "status", "") == "block"],
        }
        return ToolResult(success=quality.gate_passed(report), data=data)


TOOL = DzQualityGate
