"""dz_intake — validate a Montage DZ product folder before anything renders."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tools.base_tool import BaseTool, ToolResult, ToolRuntime, ToolStability, ToolTier

from tools.montage_dz._common import brand, resolve_product_dir


class DzIntake(BaseTool):
    name = "dz_intake"
    version = "1.0.0"
    tier = ToolTier.SOURCE
    capability = "product_brief"
    provider = "montage_dz"
    stability = ToolStability.BETA
    runtime = ToolRuntime.LOCAL
    agent_skills = ["montage-dz-darja-ads"]

    capabilities = ["product_intake", "photo_validation", "fact_validation"]
    supports = {
        "arabic": True,
        "algerian_darja": True,
        "photo_quality_check": True,
        "schema_validation": True,
    }
    best_for = [
        "first step of every DZ ad run",
        "catching a missing price or a blurry photo before a 3-minute render",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "product": {
                "type": "string",
                "description": "Product slug, absolute folder path, or empty for the newest product.",
            },
            "min_photo_width": {"type": "integer", "default": 720},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "product": {"type": "object"},
            "photos": {"type": "array"},
            "warnings": {"type": "array"},
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        from montage_dz import product as product_mod

        try:
            folder = resolve_product_dir(inputs.get("product"))
        except FileNotFoundError as exc:
            return ToolResult(success=False, error=str(exc))

        brand_kit = brand()
        try:
            loaded = product_mod.load_product(folder, brand_kit)
        except Exception as exc:  # schema or JSON problems belong in the result
            return ToolResult(success=False, error=f"{folder}: {exc}")

        min_width = int(inputs.get("min_photo_width", 720))
        photos = product_mod.photo_sizes(loaded.photos)
        warnings: list[str] = []
        for photo in photos:
            if photo.get("error"):
                warnings.append(f"{Path(photo['path']).name}: unreadable image ({photo['error']})")
                continue
            width, height = photo.get("size") or (0, 0)
            if width < min_width:
                warnings.append(
                    f"{Path(photo.get('path', '?')).name}: {width}x{height} is below "
                    f"{min_width}px wide — the product card will look soft"
                )
        facts = loaded.fact_map(brand_kit)
        if not facts.get("price"):
            warnings.append("no price in product.json — price beats will fall back to offer text")
        if not photos:
            return ToolResult(success=False, error=f"{folder}/photos contains no images")

        data = {
            "product_dir": str(folder),
            "product": loaded.as_brief(brand_kit),
            "facts": facts,
            "photos": photos,
            "warnings": warnings,
        }
        return ToolResult(success=True, data=data, artifacts=[str(folder)])


TOOL = DzIntake
