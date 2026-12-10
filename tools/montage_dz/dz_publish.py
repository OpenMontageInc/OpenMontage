"""dz_publish — publish to TikTok, or hand over a complete queue package"""

from __future__ import annotations

from typing import Any

from tools.base_tool import BaseTool, ToolResult, ToolRuntime, ToolStability, ToolTier

from tools.montage_dz._common import brand


class DzPublish(BaseTool):
    name = "dz_publish"
    version = "1.0.0"
    tier = ToolTier.PUBLISH
    capability = "publish"
    provider = "montage_dz"
    stability = ToolStability.BETA
    runtime = ToolRuntime.API
    agent_skills = ["montage-dz-darja-ads"]

    capabilities = ["tiktok_publish", "tiktok_inbox_draft", "queue_package"]
    supports = {
        "direct_post_when_audited": True,
        "draft_fallback": True,
        "queue_fallback": True,
        "is_aigc_flag": True,
    }
    best_for = ["shipping a passing video to TikTok", "handing a human a ready-to-post package"]

    input_schema = {
        "type": "object",
        "required": ["video_path", "plan"],
        "properties": {
            "video_path": {"type": "string"},
            "plan": {"type": "object"},
            "scheduled_utc": {"type": "string", "description": "ISO timestamp of the chosen slot"},
            "mode": {"type": "string", "enum": ["auto", "direct", "draft", "queue"], "default": "auto"},
            "use_url": {"type": "boolean", "default": False},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "status": {"type": "string"},
            "mode": {"type": "string"},
            "message": {"type": "string"},
            "publish_id": {"type": "string"},
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        from montage_dz import publish

        plan = inputs.get("plan")
        video = inputs.get("video_path")
        if not isinstance(plan, dict) or not video:
            return ToolResult(success=False, error="video_path and plan are required")

        brand_kit = brand()
        caption, tags = publish.build_caption(plan, brand_kit, plan.get("variant_id", "variant"))
        package = publish.PublishPackage(
            video_path=video,
            caption=caption,
            hashtags=tags,
            scheduled_utc=inputs.get("scheduled_utc") or "",
            variant_id=plan.get("variant_id", "variant"),
            product_slug=plan.get("product_slug", "product"),
            score=float(plan.get("qa_score") or 0.0),
        )
        result = publish.publish(
            package,
            mode=inputs.get("mode", "auto"),
            use_url=bool(inputs.get("use_url", False)),
        )
        data = {
            "status": result.status,
            "mode": result.mode,
            "message": result.message,
            "publish_id": result.publish_id,
            "post_url": result.post_url,
            "details": result.details,
        }
        return ToolResult(success=result.status in {"published", "draft_sent", "queued"}, data=data)


TOOL = DzPublish
