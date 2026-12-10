"""dz_creative_plan — plan N distinct Darja ad variants for a product"""

from __future__ import annotations

from typing import Any

from tools.base_tool import BaseTool, ToolResult, ToolRuntime, ToolStability, ToolTier

from tools.montage_dz._common import brand, plan_dict, resolve_product_dir


class DzCreativePlan(BaseTool):
    name = "dz_creative_plan"
    version = "1.0.0"
    tier = ToolTier.CORE
    capability = "creative_planning"
    provider = "montage_dz"
    stability = ToolStability.BETA
    runtime = ToolRuntime.LOCAL
    agent_skills = ["montage-dz-darja-ads"]

    capabilities = ["variant_planning", "hook_generation", "claim_checking", "darja_lint"]
    supports = {
        "algerian_darja": True,
        "deterministic": True,
        "offline": True,
        "seed_control": True,
    }
    best_for = ["planning 3 daily variants", "previewing hooks without rendering"]

    input_schema = {
        "type": "object",
        "properties": {
            "product": {"type": "string", "description": "slug, folder path, or empty for newest"},
            "variants": {"type": "integer", "default": 3, "minimum": 1, "maximum": 12},
            "target_seconds": {"type": "number", "default": 1200} if False else {"type": "number", "default": 120},
            "seed": {"type": "integer", "description": "omit for a fresh draw each run"},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "plans": {"type": "array"},
            "campaign": {"type": "object"},
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        from montage_dz import creative
        from montage_dz.product import load_product

        brand_kit = brand()
        try:
            folder = resolve_product_dir(inputs.get("product"))
            loaded = load_product(folder, brand_kit)
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))

        campaign = creative.plan_campaign(
            loaded,
            brand_kit,
            count=int(inputs.get("variants", 3)),
            target_seconds=float(inputs.get("target_seconds", 120)),
            seed=inputs.get("seed"),
        )
        plans = [plan_dict(p) for p in campaign["plans"]]
        data = {
            "product": loaded.slug,
            "plans": plans,
            "campaign": {k: v for k, v in campaign.items() if k != "plans"},
        }
        return ToolResult(success=True, data=data)


TOOL = DzCreativePlan
