"""Agent Reach: rank and deconstruct social video candidates from collected metadata."""

from __future__ import annotations

import math
import re
import time
from datetime import date, datetime
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolStability,
    ToolTier,
)


class AgentReach(BaseTool):
    name = "agent_reach"
    version = "0.1.0"
    tier = ToolTier.ANALYZE
    capability = "analysis"
    provider = "openmontage"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = []
    install_instructions = (
        "Ranking supplied candidate metadata requires no installation. For live "
        "public YouTube search, install yt-dlp: pip install yt-dlp."
    )
    agent_skills = ["video-understand", "video-download"]

    capabilities = [
        "rank_social_video_candidates",
        "search_public_youtube_videos",
        "collect_video_metadata",
        "normalize_engagement",
        "deconstruct_winners",
    ]

    best_for = [
        "ranking short-form videos in a niche",
        "identifying repeatable hooks and winners",
        "comparing performance across audience sizes",
    ]

    not_good_for = [
        "searching Instagram or TikTok without their supported public APIs",
        "treating platform search results as a complete niche census",
        "treating scraped counts as exact real-time analytics",
        "private or login-restricted content",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["rank", "search"],
                "default": "rank",
            },
            "query": {
                "type": "string",
                "description": "Niche or topic phrase for public YouTube search.",
            },
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": 50,
                "default": 10,
            },
            "candidates": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["title", "platform"],
                    "properties": {
                        "title": {"type": "string"},
                        "platform": {"type": "string"},
                        "url": {"type": "string"},
                        "views": {"type": "number", "minimum": 0},
                        "likes": {"type": "number", "minimum": 0},
                        "comments": {"type": "number", "minimum": 0},
                        "shares": {"type": "number", "minimum": 0},
                        "saves": {"type": "number", "minimum": 0},
                        "age_days": {"type": "number", "minimum": 0},
                        "audience_size": {"type": "number", "minimum": 0},
                        "hook": {"type": "string"},
                        "reusable_pattern": {"type": "string"},
                    },
                },
            },
            "baseline_engagement_rate": {
                "type": "number",
                "minimum": 0,
                "description": "Optional niche engagement baseline, as a fraction.",
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "ranked": {"type": "array"},
            "method": {"type": "string"},
            "caveat": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=128, disk_mb=1)
    idempotency_key_fields = [
        "operation",
        "query",
        "limit",
        "candidates",
        "baseline_engagement_rate",
    ]
    side_effects = []
    fallback_tools = []
    user_visible_verification = [
        "Spot-check candidate URLs and reported counts",
        "Confirm ranking signals match the niche baseline",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        operation = inputs.get("operation", "rank")
        if operation == "search":
            query = str(inputs.get("query") or "").strip()
            limit = inputs.get("limit", 10)
            if not query:
                return ToolResult(
                    success=False, error="YouTube search requires a query."
                )
            if re.match(r"^https?://", query, re.IGNORECASE):
                return ToolResult(
                    success=False,
                    error=(
                        "Search accepts a topic phrase, not a URL. Use "
                        "video_downloader for a known URL."
                    ),
                )
            if (
                not isinstance(limit, int)
                or isinstance(limit, bool)
                or not 1 <= limit <= 50
            ):
                return ToolResult(
                    success=False,
                    error="Search limit must be an integer from 1 to 50.",
                )
            try:
                candidates = self._discover_youtube(query, limit)
            except ImportError:
                return ToolResult(
                    success=False,
                    error="Live YouTube search requires yt-dlp. "
                    + self.install_instructions,
                )
            except Exception as exc:
                return ToolResult(
                    success=False,
                    error=f"Public YouTube search failed: {exc}",
                )
            if not candidates:
                return ToolResult(
                    success=True,
                    data={
                        "query": query,
                        "platform": "youtube",
                        "ranked": [],
                        "method": "No public search results were returned.",
                        "caveat": (
                            "Search results are a sample, not a complete view of "
                            "the niche."
                        ),
                    },
                    duration_seconds=round(time.time() - started, 4),
                )
        elif operation == "rank":
            candidates = inputs.get("candidates")
            if not isinstance(candidates, list) or not candidates:
                return ToolResult(
                    success=False,
                    error="Rank operation requires a non-empty candidates list.",
                )
        else:
            return ToolResult(
                success=False, error=f"Unknown Agent Reach operation: {operation}"
            )

        baseline = inputs.get("baseline_engagement_rate")
        if baseline is None:
            rates = []
            for candidate in candidates:
                views = float(candidate.get("views") or 0)
                if views > 0:
                    interactions = sum(
                        float(candidate.get(key) or 0)
                        for key in ("likes", "comments", "shares", "saves")
                    )
                    rates.append(interactions / views)
            baseline = sum(rates) / len(rates) if rates else 0.0

        ranked = []
        for candidate in candidates:
            views = float(candidate.get("views") or 0)
            interactions = sum(
                float(candidate.get(key) or 0)
                for key in ("likes", "comments", "shares", "saves")
            )
            engagement_rate = interactions / views if views > 0 else 0.0
            audience_size = float(candidate.get("audience_size") or 0)
            audience_adjusted = views / audience_size if audience_size > 0 else views
            age_days = float(candidate.get("age_days") or 0)
            velocity = views / max(age_days, 1.0) if views > 0 else 0.0
            relative_performance = engagement_rate / baseline if baseline > 0 else 1.0

            view_score = math.log10(max(views, 1))
            velocity_score = math.log10(max(velocity, 1))
            engagement_score = min(relative_performance, 5.0)
            audience_score = math.log10(max(audience_adjusted, 1))
            score = round(
                35 * engagement_score
                + 25 * min(view_score / 6, 1)
                + 25 * min(velocity_score / 6, 1)
                + 15 * min(audience_score / 6, 1),
                2,
            )

            ranked.append(
                {
                    **candidate,
                    "engagement_rate": round(engagement_rate, 6),
                    "relative_performance": round(relative_performance, 3),
                    "views_per_day": round(velocity, 2),
                    "reach_score": score,
                    "confidence": "high" if views > 0 and interactions > 0 else "low",
                }
            )

        ranked.sort(key=lambda item: item["reach_score"], reverse=True)
        for index, item in enumerate(ranked, start=1):
            item["rank"] = index

        data = {
            "ranked": ranked,
            "method": (
                "Relative engagement, views-per-day, raw reach, and audience-adjusted "
                "reach are combined; this is a ranking heuristic, not a causal "
                "forecast."
            ),
            "caveat": (
                "Counts and engagement may be incomplete or stale. Verify candidates "
                "before using them as production evidence."
            ),
        }
        if operation == "search":
            data["query"] = query
            data["platform"] = "youtube"
        return ToolResult(
            success=True,
            data=data,
            duration_seconds=round(time.time() - started, 4),
        )

    @staticmethod
    def _discover_youtube(query: str, limit: int) -> list[dict[str, Any]]:
        import yt_dlp

        options = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
        }
        with yt_dlp.YoutubeDL(options) as client:
            result = client.extract_info(f"ytsearch{limit}:{query}", download=False)
        entries = result.get("entries", []) if isinstance(result, dict) else []
        candidates = []
        for item in entries:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            published = item.get("upload_date")
            age_days = None
            if isinstance(published, str) and re.fullmatch(r"\d{8}", published):
                try:
                    age_days = max(
                        (
                            date.today() - datetime.strptime(published, "%Y%m%d").date()
                        ).days,
                        0,
                    )
                except ValueError:
                    age_days = None
            video_id = str(item["id"])
            candidates.append(
                {
                    "title": str(item.get("title") or video_id),
                    "platform": "youtube",
                    "url": item.get("webpage_url")
                    or f"https://www.youtube.com/watch?v={video_id}",
                    "views": item.get("view_count"),
                    "likes": item.get("like_count"),
                    "comments": item.get("comment_count"),
                    "age_days": age_days,
                    "audience_size": item.get("channel_follower_count"),
                    "uploader": item.get("uploader") or item.get("channel"),
                    "upload_date": published,
                }
            )
        return candidates
