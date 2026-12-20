"""Contract and checkpoint gate tests for 2-phase YouTube packaging & publish stage."""

from __future__ import annotations

from pathlib import Path

import pytest

from lib.checkpoint import CheckpointValidationError, write_checkpoint
from lib.pipeline_loader import (
    get_stage_human_approval_default,
    get_stage_order,
    get_stage_tools,
    load_pipeline,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
YOUTUBE_PACKAGING_SKILL = REPO_ROOT / "skills" / "core" / "youtube-packaging.md"
COOKING_PUBLISH_DIRECTOR = (
    REPO_ROOT / "skills" / "pipelines" / "cooking-asmr" / "publish-director.md"
)


def _stage_map(manifest: dict) -> dict[str, dict]:
    return {stage["name"]: stage for stage in manifest["stages"]}


def _valid_publish_log(status: str = "pending_review") -> dict:
    return {
        "version": "1.0",
        "entries": [
            {
                "platform": "youtube",
                "status": status,
                "timestamp": "2026-12-20T12:00:00Z",
                "metadata_used": {
                    "title": "Cách làm Bò Lúc Lắc 10 phút giòn mềm",
                    "description": "Cách làm Bò Lúc Lắc chuẩn vị nhà hàng chỉ trong 10 phút.",
                    "hashtags": ["#cooking", "#asmr", "#boluclac"],
                },
            }
        ],
    }


def _seed_predecessor_checkpoints(pipeline_dir: Path, project_id: str) -> None:
    """Write minimal valid completed checkpoints for idea..review."""
    from tests.contracts.test_phase0_contracts import sample_artifact

    edit_decisions = sample_artifact("edit_decisions")
    edit_decisions["render_runtime"] = "remotion"

    stages = [
        ("idea", {"brief": sample_artifact("brief")}),
        ("script", {"script": sample_artifact("script")}),
        ("scene_plan", {"scene_plan": sample_artifact("scene_plan")}),
        ("assets", {"asset_manifest": sample_artifact("asset_manifest")}),
        ("edit", {"edit_decisions": edit_decisions}),
        ("compose", {"render_report": sample_artifact("render_report")}),
        (
            "review",
            {
                "final_review": {
                    "version": "1.0",
                    "output_path": "output/demo/final.mp4",
                    "status": "pass",
                    "checks": {
                        "technical_probe": {"valid_container": True},
                        "visual_spotcheck": {"frames_sampled": 4},
                        "audio_spotcheck": {"music_present": True},
                        "promise_preservation": {"delivery_promise_honored": True},
                        "subtitle_check": {},
                    },
                }
            },
        ),
    ]
    for stage, artifacts in stages:
        approved = stage in {"idea", "script", "scene_plan", "assets"}
        write_checkpoint(
            pipeline_dir,
            project_id,
            stage,
            "completed",
            artifacts,
            pipeline_type="cooking-asmr",
            style_playbook="clean-professional",
            human_approved=approved,
        )


def test_cooking_asmr_manifest_has_8_stages_and_clean_publish_ownership() -> None:
    manifest = load_pipeline("cooking-asmr")
    assert manifest["extensions"]["custom_tools"] is True

    stages = get_stage_order(manifest)
    assert len(stages) == 8
    assert stages[-1] == "publish"
    assert get_stage_human_approval_default(manifest, "publish") is True

    by_name = _stage_map(manifest)
    assert by_name["compose"]["produces"] == ["render_report"]
    assert by_name["review"]["produces"] == ["final_review", "video_metadata"]
    assert by_name["publish"]["produces"] == ["publish_log"]
    assert set(by_name["publish"]["required_artifacts_in"]) == {
        "render_report",
        "final_review",
        "video_metadata",
    }

    # No duplicate artifact production across compose / review / publish
    produced_tail = (
        by_name["compose"]["produces"]
        + by_name["review"]["produces"]
        + by_name["publish"]["produces"]
    )
    assert len(produced_tail) == len(set(produced_tail))

    publish_tools = set(get_stage_tools(manifest, "publish"))
    assert {"title_scorer", "muse2api_image", "thumbnail_compositor"}.issubset(
        publish_tools
    )


def test_youtube_packaging_skill_enforces_2_phase_contract() -> None:
    assert YOUTUBE_PACKAGING_SKILL.is_file(), "Missing skills/core/youtube-packaging.md"
    text = YOUTUBE_PACKAGING_SKILL.read_text(encoding="utf-8")

    required_tokens = [
        "Phase 1",
        "Phase 2",
        "muse2api_image",
        "thumbnail_compositor",
        "title_scorer",
        "120",
        "hashtags",
        "<= 3",
        "tags",
        "500",
        "9:16",
        "16:9",
        "thumbnail_text",
        "English",
        "thumbnail_bg.png",
        "thumbnail.png",
        "title_selection",
        "decision_log",
        "ship it, or change it?",
        "metadata.json",
    ]
    for token in required_tokens:
        assert token in text, f"youtube-packaging.md missing required token: {token!r}"


def test_cooking_publish_director_delegates_to_shared_skill() -> None:
    assert COOKING_PUBLISH_DIRECTOR.is_file(), (
        "Missing skills/pipelines/cooking-asmr/publish-director.md"
    )
    text = COOKING_PUBLISH_DIRECTOR.read_text(encoding="utf-8")
    assert "skills/core/youtube-packaging.md" in text
    assert "publish_log" in text


def test_publish_checkpoint_gate_enforced(tmp_path: Path) -> None:
    pipeline_dir = tmp_path / "projects"
    project_id = "demo-cooking-publish"
    _seed_predecessor_checkpoints(pipeline_dir, project_id)

    # Skipping human approval on gated publish stage MUST raise GATE VIOLATION
    with pytest.raises(CheckpointValidationError, match="GATE VIOLATION"):
        write_checkpoint(
            pipeline_dir,
            project_id,
            "publish",
            "completed",
            {"publish_log": _valid_publish_log("exported")},
            pipeline_type="cooking-asmr",
            style_playbook="clean-professional",
            human_approved=False,
        )

    # Phase 1: awaiting_human succeeds
    awaiting_path = write_checkpoint(
        pipeline_dir,
        project_id,
        "publish",
        "awaiting_human",
        {"publish_log": _valid_publish_log("pending_review")},
        pipeline_type="cooking-asmr",
        style_playbook="clean-professional",
    )
    assert awaiting_path.is_file()

    # Phase 2: completed with human_approved=True succeeds
    completed_path = write_checkpoint(
        pipeline_dir,
        project_id,
        "publish",
        "completed",
        {"publish_log": _valid_publish_log("exported")},
        pipeline_type="cooking-asmr",
        style_playbook="clean-professional",
        human_approved=True,
    )
    assert completed_path.is_file()
