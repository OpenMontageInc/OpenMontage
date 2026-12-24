"""Tests for additive footage-selection policy gates.

Covers: visual_beat/query_variants multi-query in selectors, blocking safety
gate (people/logo/watermark, fail-closed), hash dedup, proposal hook_15s +
central_question, scene visual_mode + B-roll/focus limits, and manifest checks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

from lib.editorial_gates import (
    validate_asset_manifest_policy,
    validate_proposal_packet,
    validate_scene_plan_policy,
)
from lib.footage_dedup import (
    FootageDuplicateError,
    compute_footage_fingerprint,
    register_footage_asset,
)
from lib.footage_safety import (
    FootageSafetyError,
    assert_footage_safe,
    evaluate_footage_safety,
)
from lib.footage_selection import (
    VisualBeatError,
    build_query_variants,
    normalize_visual_beat,
)
from tools.analysis.editorial_gate import EditorialGate
from tools.base_tool import ToolResult, ToolStatus
from tools.graphics.image_selector import ImageSelector
from tools.video.video_selector import VideoSelector

REVIEW = {
    "reviewed_by": "test-reviewer",
    "reviewed_at": "2026-12-18T00:00:00Z",
    "method": "contact_sheet_review",
    "contains_identifiable_people": False,
    "contains_logos_or_trademarks": False,
    "contains_watermark_or_foreign_text": False,
}


def _pattern_image(path: Path, seed: int, size: tuple[int, int] = (96, 96)) -> Path:
    import random

    rnd = random.Random(seed)
    im = Image.new("RGB", size, (20, 25, 35))
    draw = ImageDraw.Draw(im)
    for _ in range(25):
        x = rnd.randrange(size[0])
        y = rnd.randrange(size[1])
        draw.rectangle(
            [x, y, x + rnd.randrange(8, 35), y + rnd.randrange(8, 35)],
            fill=(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)),
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


class _Score:
    def __init__(self, tool: Any) -> None:
        self.provider = tool.provider
        self.tool_name = tool.name

    def explain(self) -> str:
        return self.tool_name

    def to_dict(self) -> dict[str, Any]:
        return {"provider": self.provider, "tool_name": self.tool_name}


class _StockStub:
    def __init__(
        self,
        *,
        name: str = "stub_pexels_image",
        capability: str = "image_generation",
        capabilities: list[str] | None = None,
        provider: str = "pexels",
        fail_queries: set[str] | None = None,
        image_seed: int = 1,
        template_path: Path | None = None,
    ) -> None:
        self.name = name
        self.provider = provider
        self.capability = capability
        self.capabilities = capabilities or ["search_image", "stock_image"]
        self.supports: dict[str, Any] = {}
        self.input_schema = {
            "properties": {"query": {}, "prompt": {}, "output_path": {}},
            "required": ["query"],
        }
        self.fail_queries = fail_queries or set()
        self.image_seed = image_seed
        self.template_path = template_path
        self.calls: list[dict[str, Any]] = []

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE

    def is_operation_available(self, operation: str) -> bool:
        return True

    def get_info(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "provider": self.provider,
            "agent_skills": [],
            "best_for": ["stub stock"],
            "supports": self.supports,
        }

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 0.1

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        self.calls.append(dict(inputs))
        query = str(inputs.get("query") or inputs.get("prompt") or "")
        if query in self.fail_queries:
            return ToolResult(success=False, error=f"No media found for query: {query}")
        out = Path(inputs.get("output_path") or "stub_stock.png")
        out.parent.mkdir(parents=True, exist_ok=True)
        if self.template_path is not None:
            out.write_bytes(self.template_path.read_bytes())
        else:
            _pattern_image(out, self.image_seed)
        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "query": query,
                "output": str(out),
                "tags": "empty parking lot",
            },
            artifacts=[str(out)],
        )


@pytest.fixture
def image_selector_with(monkeypatch):
    def _make(tool: Any) -> ImageSelector:
        sel = ImageSelector()
        monkeypatch.setattr(sel, "_providers", lambda: [tool])
        monkeypatch.setattr("lib.scoring.rank_providers", lambda candidates, ctx: [_Score(t) for t in candidates])
        return sel

    return _make


@pytest.fixture
def video_selector_with(monkeypatch):
    def _make(tool: Any) -> VideoSelector:
        sel = VideoSelector()
        monkeypatch.setattr(sel, "_providers", lambda: [tool])
        monkeypatch.setattr("lib.scoring.rank_providers", lambda candidates, ctx: [_Score(t) for t in candidates])
        return sel

    return _make


# ---------------------------------------------------------------------------
# visual_beat / multi-query
# ---------------------------------------------------------------------------

def test_visual_beat_and_query_variants_order():
    beat = {
        "subject": "empty boardroom",
        "action": "fluorescent lights shutting off",
        "setting": "night office",
        "must_avoid": ["person", "logo"],
        "query_variants": ["empty office at night", "abandoned cubicles"],
    }
    normalized = normalize_visual_beat(beat)
    assert normalized["subject"] == "empty boardroom"
    queries = build_query_variants({"visual_beat": beat, "prompt": "office"})
    assert queries == [
        "empty office at night",
        "abandoned cubicles",
        "office",
    ]


def test_visual_beat_invalid_raises():
    with pytest.raises(VisualBeatError):
        normalize_visual_beat({"must_avoid": ["logo"]})
    with pytest.raises(VisualBeatError):
        build_query_variants({"visual_beat": "not-an-object"})


def test_image_selector_tries_query_variants_and_passes_clean_stock(
    tmp_path, image_selector_with
):
    tool = _StockStub(fail_queries={"bad query"})
    sel = image_selector_with(tool)
    out = tmp_path / "clean.png"
    result = sel.execute(
        {
            "prompt": "bad query",
            "visual_beat": {
                "subject": "empty parking lot",
                "query_variants": ["bad query", "empty parking lot"],
            },
            "safety_review": REVIEW,
            "dedup_registry_path": str(tmp_path / "dedup.json"),
            "output_path": str(out),
        }
    )
    assert result.success, result.error
    assert result.data["query_used"] == "empty parking lot"
    assert result.data["attempted_queries"] == ["bad query", "empty parking lot"]
    assert result.data["safety_gate_passed"] is True
    assert result.data["dedup_fingerprint"]
    assert out.is_file()
    assert tool.calls[0].get("query") == "bad query"
    assert tool.calls[1].get("query") == "empty parking lot"


def test_image_selector_blocks_people_and_removes_asset(
    tmp_path, image_selector_with
):
    tool = _StockStub()
    sel = image_selector_with(tool)
    out = tmp_path / "person.png"
    result = sel.execute(
        {
            "prompt": "businessman portrait",
            "safety_review": REVIEW,
            "dedup_registry_path": str(tmp_path / "dedup.json"),
            "output_path": str(out),
        }
    )
    assert result.success is False
    assert "FOOTAGE_SAFETY_BLOCKED" in (result.error or "")
    assert "banned people" in (result.error or "")
    assert result.data["code"] == "FOOTAGE_SAFETY_BLOCKED"
    assert not out.exists()
    assert len(tool.calls) == 1  # no silent retry/replacement after safety block


def test_image_selector_blocks_unverified_stock(
    tmp_path, image_selector_with
):
    tool = _StockStub()
    sel = image_selector_with(tool)
    out = tmp_path / "unverified.png"
    result = sel.execute(
        {
            "prompt": "empty parking lot",
            "dedup_registry_path": str(tmp_path / "dedup.json"),
            "output_path": str(out),
        }
    )
    assert result.success is False
    assert "FOOTAGE_SAFETY_UNVERIFIED" in (result.error or "")
    assert result.data["code"] == "FOOTAGE_SAFETY_UNVERIFIED"
    assert not out.exists()


def test_image_selector_blocks_duplicate_by_hash(tmp_path, image_selector_with):
    tool = _StockStub(image_seed=7)
    sel = image_selector_with(tool)
    reg = tmp_path / "dedup.json"
    first = sel.execute(
        {
            "prompt": "empty parking lot",
            "safety_review": REVIEW,
            "dedup_registry_path": str(reg),
            "output_path": str(tmp_path / "one.png"),
        }
    )
    assert first.success, first.error
    second_out = tmp_path / "two.png"
    second = sel.execute(
        {
            "prompt": "empty parking lot",
            "safety_review": REVIEW,
            "dedup_registry_path": str(reg),
            "output_path": str(second_out),
        }
    )
    assert second.success is False
    assert "FOOTAGE_DUPLICATE_BLOCKED" in (second.error or "")
    assert second.data["code"] == "FOOTAGE_DUPLICATE_BLOCKED"
    assert not second_out.exists()


def test_video_selector_multi_query_and_safety_block(tmp_path, video_selector_with):
    import subprocess

    template = tmp_path / "template.mp4"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=64x64:d=1",
            "-pix_fmt", "yuv420p", "-y", str(template),
        ],
        check=True,
    )
    tool = _StockStub(
        name="stub_pexels_video",
        capability="video_generation",
        capabilities=["search_video", "stock_video"],
        fail_queries={"miss"},
        template_path=template,
    )
    sel = video_selector_with(tool)
    out = tmp_path / "clip.mp4"
    result = sel.execute(
        {
            "prompt": "miss",
            "operation": "text_to_video",
            "visual_beat": {"subject": "empty warehouse", "query_variants": ["miss", "empty warehouse"]},
            "safety_review": REVIEW,
            "dedup_registry_path": str(tmp_path / "dedup.json"),
            "output_path": str(out),
        }
    )
    assert result.success, result.error
    assert result.data["query_used"] == "empty warehouse"
    # Safety failure blocks immediately and returns a clear error.
    blocked = sel.execute(
        {
            "prompt": "person portrait",
            "operation": "text_to_video",
            "safety_review": REVIEW,
            "dedup_registry_path": str(tmp_path / "dedup.json"),
            "output_path": str(tmp_path / "blocked.mp4"),
        }
    )
    assert blocked.success is False
    assert "FOOTAGE_SAFETY_BLOCKED" in (blocked.error or "")


# ---------------------------------------------------------------------------
# safety gate direct tests
# ---------------------------------------------------------------------------

def test_safety_gate_passes_with_explicit_review(tmp_path):
    img = _pattern_image(tmp_path / "clean.png", 1)
    report = evaluate_footage_safety(
        asset_path=img,
        metadata={"provider": "pexels", "query": "empty parking lot"},
        safety_review=REVIEW,
        force=True,
    )
    assert report["passed"] is True
    assert report["review_method"] == "contact_sheet_review"


def test_safety_gate_blocks_bad_review_flag(tmp_path):
    img = _pattern_image(tmp_path / "bad.png", 1)
    bad = dict(REVIEW)
    bad["contains_logos_or_trademarks"] = True
    report = evaluate_footage_safety(
        asset_path=img,
        metadata={"provider": "pexels", "query": "empty parking lot"},
        safety_review=bad,
        force=True,
    )
    assert report["passed"] is False
    assert report["code"] == "FOOTAGE_SAFETY_BLOCKED"
    with pytest.raises(FootageSafetyError):
        assert_footage_safe(
            asset_path=img,
            metadata={"provider": "pexels"},
            safety_review=bad,
            force=True,
        )


def test_safety_gate_blocks_metadata_flag_and_detector(tmp_path):
    img = _pattern_image(tmp_path / "bad.png", 1)
    report = evaluate_footage_safety(
        asset_path=img,
        metadata={"provider": "pexels", "contains_identifiable_people": True},
        safety_review=REVIEW,
        force=True,
    )
    assert report["passed"] is False and "metadata flag" in report["error"]
    report2 = evaluate_footage_safety(
        asset_path=img,
        metadata={"provider": "pexels", "query": "empty office"},
        safety_review=REVIEW,
        detector_results={"backend": "test", "complete": True, "watermark_count": 1},
        force=True,
    )
    assert report2["passed"] is False and "detector:watermarks" in report2["error"]


def test_safety_gate_sidecar_review(tmp_path):
    img = _pattern_image(tmp_path / "clean.png", 1)
    Path(str(img) + ".safety.json").write_text(json.dumps(REVIEW), encoding="utf-8")
    report = evaluate_footage_safety(
        asset_path=img,
        metadata={"provider": "pexels", "query": "empty street"},
        force=True,
    )
    assert report["passed"] is True


# ---------------------------------------------------------------------------
# dedup
# ---------------------------------------------------------------------------

def test_dedup_blocks_exact_and_near_duplicate(tmp_path):
    a = _pattern_image(tmp_path / "a.png", 11)
    dup = tmp_path / "dup.png"
    dup.write_bytes(a.read_bytes())
    other = _pattern_image(tmp_path / "b.png", 22)
    reg = tmp_path / "registry.json"
    fp = compute_footage_fingerprint(a)
    assert fp["sha256"] and fp["dhashes"]
    out = register_footage_asset(a, reg, metadata={"asset_id": "a"})
    assert out["passed"] is True
    with pytest.raises(FootageDuplicateError) as exc:
        register_footage_asset(dup, reg, metadata={"asset_id": "dup"})
    assert exc.value.code == "FOOTAGE_DUPLICATE_BLOCKED"
    out2 = register_footage_asset(other, reg, metadata={"asset_id": "b"})
    assert out2["passed"] is True


# ---------------------------------------------------------------------------
# proposal gate
# ---------------------------------------------------------------------------

def _valid_proposal() -> dict[str, Any]:
    return {
        "version": "1.0",
        "central_question": "Почему прибыльный лидер потерял рынок за три года?",
        "metadata": {
            "hook_15s": {
                "beat_0_5": "В 2019 году выручка компании упала на 40%.",
                "beat_5_15": "Что случилось с бизнесом, который ещё вчера был лидером?",
                "source_claim_id": "claim-revenue-drop",
            }
        },
        "concept_options": [],
        "selected_concept": {},
        "production_plan": {},
        "cost_estimate": {},
        "approval": {"status": "pending"},
    }


def test_proposal_gate_requires_hook_and_question():
    ok = validate_proposal_packet(_valid_proposal())
    assert ok["passed"] is True

    missing = _valid_proposal()
    del missing["central_question"]
    del missing["metadata"]["hook_15s"]
    report = validate_proposal_packet(missing)
    assert report["passed"] is False
    assert any("central_question" in f for f in report["failures"])
    assert any("hook_15s" in f for f in report["failures"])

    banned = _valid_proposal()
    banned["metadata"]["hook_15s"]["beat_0_5"] = "В этом видео мы разберём компанию."
    report = validate_proposal_packet(banned)
    assert report["passed"] is False
    assert any("banned phrase" in f for f in report["failures"])

    no_source = _valid_proposal()
    no_source["metadata"]["hook_15s"]["source_claim_id"] = ""
    assert validate_proposal_packet(no_source)["passed"] is False


# ---------------------------------------------------------------------------
# scene plan policy
# ---------------------------------------------------------------------------

def _scene_plan() -> dict[str, Any]:
    return {
        "version": "1.0",
        "scenes": [
            {"id": "s1", "type": "broll", "description": "empty lot", "start_seconds": 0, "end_seconds": 5},
            {"id": "s2", "type": "diagram", "description": "chart", "start_seconds": 5, "end_seconds": 10},
        ],
        "metadata": {
            "visual_modes": {"s1": "real_stock", "s2": "generated_2d"},
            "focus_changes": {},
        },
    }


def test_scene_policy_requires_modes_and_limits():
    assert validate_scene_plan_policy(_scene_plan())["passed"] is True

    missing_mode = _scene_plan()
    del missing_mode["metadata"]["visual_modes"]["s1"]
    assert validate_scene_plan_policy(missing_mode)["passed"] is False

    broll_too_long = _scene_plan()
    broll_too_long["scenes"][0]["end_seconds"] = 7
    broll_too_long["scenes"][1]["start_seconds"] = 7
    broll_too_long["scenes"][1]["end_seconds"] = 12
    report = validate_scene_plan_policy(broll_too_long)
    assert report["passed"] is False
    assert any("b-roll/archive hold" in f for f in report["failures"])

    flash = _scene_plan()
    flash["scenes"][0]["end_seconds"] = 0.8
    flash["scenes"][1]["start_seconds"] = 0.8
    flash["scenes"][1]["end_seconds"] = 5
    assert validate_scene_plan_policy(flash)["passed"] is False

    no_focus = _scene_plan()
    no_focus["scenes"][1]["end_seconds"] = 12
    no_focus["scenes"][1]["start_seconds"] = 5
    assert validate_scene_plan_policy(no_focus)["passed"] is False
    no_focus["metadata"]["focus_changes"] = {"s2": [3.5]}
    assert validate_scene_plan_policy(no_focus)["passed"] is True

    ai = _scene_plan()
    ai["metadata"]["visual_modes"]["s2"] = "generated_ai"
    assert validate_scene_plan_policy(ai)["passed"] is False
    ai["metadata"]["ai_disclosure"] = {"s2": True}
    assert validate_scene_plan_policy(ai)["passed"] is True


# ---------------------------------------------------------------------------
# asset manifest + tool
# ---------------------------------------------------------------------------

def test_asset_manifest_safety_and_dedup(tmp_path):
    a = _pattern_image(tmp_path / "assets/a.png", 31)
    b = tmp_path / "assets/b.png"
    b.write_bytes(a.read_bytes())
    manifest = {
        "assets": [
            {"id": "a", "type": "image", "path": "assets/a.png", "provider": "pexels"},
        ]
    }
    report = validate_asset_manifest_policy(manifest, project_dir=tmp_path)
    assert report["passed"] is False
    assert any("FOOTAGE_SAFETY_UNVERIFIED" in f for f in report["failures"])

    manifest["assets"][0]["safety_review"] = REVIEW
    report = validate_asset_manifest_policy(manifest, project_dir=tmp_path)
    assert report["passed"] is True, report["failures"]

    manifest["assets"].append(
        {"id": "b", "type": "image", "path": "assets/b.png", "provider": "pexels", "safety_review": REVIEW}
    )
    report = validate_asset_manifest_policy(manifest, project_dir=tmp_path)
    assert report["passed"] is False
    assert any("duplicate" in f for f in report["failures"])


def test_editorial_gate_tool_operations(tmp_path):
    tool = EditorialGate()
    ok = tool.execute({"operation": "validate_proposal", "proposal_packet": _valid_proposal()})
    assert ok.success, ok.error
    bad = tool.execute({"operation": "validate_proposal", "proposal_packet": {"metadata": {}}})
    assert bad.success is False
    assert "PROPOSAL_GATE_FAILED" in (bad.error or "")

    img = _pattern_image(tmp_path / "clean.png", 5)
    blocked = tool.execute({
        "operation": "check_footage",
        "asset_path": str(img),
        "metadata": {"provider": "pexels", "query": "empty office"},
    })
    assert blocked.success is False
    assert "FOOTAGE_SAFETY_UNVERIFIED" in (blocked.error or "")
    clean = tool.execute({
        "operation": "check_footage",
        "asset_path": str(img),
        "metadata": {"provider": "pexels", "query": "empty office"},
        "safety_review": REVIEW,
    })
    assert clean.success, clean.error
