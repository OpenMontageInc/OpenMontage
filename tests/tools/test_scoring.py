"""Regression tests for provider scoring tokenization."""

from __future__ import annotations

from lib.scoring import _is_stock_like_provider, _tokenize_text, score_provider
from tools.base_tool import ToolStatus
from tools.video.kling_video import KlingVideo
from tools.video.minimax_video import MiniMaxVideo
from tools.video.pexels_video import PexelsVideo


class _FakeVideoTool:
    name = "fake-video"

    def get_info(self) -> dict[str, object]:
        return {
            "name": "fake-video",
            "provider": "fake",
            "best_for": ["cinematic video"],
            "supports": {
                "native_audio": True,
                "multi_shot": True,
                "camera_direction": True,
                "lip_sync": True,
                "cinematic_quality": True,
            },
            "stability": "production",
            "runtime": "api",
        }

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE

    def estimate_cost(self, inputs: dict[str, object]) -> float:
        return 0.0


def test_generators_that_mention_footage_are_not_stock() -> None:
    assert not _is_stock_like_provider(KlingVideo().get_info())
    assert not _is_stock_like_provider(MiniMaxVideo().get_info())
    assert _is_stock_like_provider(PexelsVideo().get_info())
    assert _is_stock_like_provider({"provider": "other", "best_for": ["free stock video"]})


def test_tokenize_text_strips_trailing_punctuation() -> None:
    assert _tokenize_text("cinematic.") == ["cinematic"]
    assert _tokenize_text("v1.5.") == ["v1.5"]
    assert _tokenize_text("gpt-4.1") == ["gpt-4.1"]


def test_cinematic_bonus_ignores_adjacent_punctuation() -> None:
    tool = _FakeVideoTool()
    plain = score_provider(tool, {"asset_type": "video", "intent": "make it cinematic and fast"})
    punctuated = score_provider(tool, {"asset_type": "video", "intent": "make it cinematic, and fast"})

    assert punctuated.task_fit == plain.task_fit
    assert punctuated.output_quality == plain.output_quality
