"""Schema, tool-wiring, and stage-director skill tests for the storytelling-shorts pipeline."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from lib.pipeline_loader import (
    get_required_tools,
    get_stage_human_approval_default,
    get_stage_order,
    get_stage_skill,
    get_stage_tools,
    load_pipeline,
    pipeline_supports_reference_input,
)
from tools.tool_registry import registry

REPO_ROOT = Path(__file__).resolve().parent.parent
PIPELINE_NAME = "storytelling-shorts"
SKILLS_DIR = REPO_ROOT / "skills" / "pipelines" / PIPELINE_NAME

EXPECTED_STAGES = [
    "idea",
    "script",
    "scene_plan",
    "assets",
    "edit",
    "compose",
    "review",
    "publish",
]

EXPECTED_DIRECTOR_FILES = {
    "idea": "idea-director.md",
    "script": "script-director.md",
    "scene_plan": "scene-plan-director.md",
    "assets": "assets-director.md",
    "edit": "edit-director.md",
    "compose": "compose-director.md",
    "review": "review-director.md",
    "publish": "publish-director.md",
}

FORBIDDEN_PAID_CLOUD_TOOLS = {
    "openai_tts",
    "elevenlabs_tts",
    "inworld_tts",
    "kling_tts",
    "tts_selector",
    "video_selector",
    "image_selector",
}


def test_storytelling_manifest_loads_and_validates() -> None:
    manifest = load_pipeline(PIPELINE_NAME)
    assert manifest["name"] == PIPELINE_NAME
    assert manifest["stability"] == "beta"
    assert manifest["orchestration"]["budget_default_usd"] == 0.0
    assert manifest["orchestration"]["max_wall_time_minutes"] == 30
    assert manifest["extensions"]["custom_tools"] is True
    assert pipeline_supports_reference_input(manifest) is True

    mode_names = [m["name"] for m in manifest.get("production_modes", [])]
    assert "cartoon-3d" in mode_names
    assert "hybrid-2d" in mode_names


def test_storytelling_manifest_stage_order_and_approval_gates() -> None:
    manifest = load_pipeline(PIPELINE_NAME)
    assert get_stage_order(manifest) == EXPECTED_STAGES

    expected_approvals = {
        "idea": True,
        "script": True,
        "scene_plan": True,
        "assets": True,
        "edit": False,
        "compose": False,
        "review": False,
        "publish": True,
    }
    for stage, expected in expected_approvals.items():
        assert get_stage_human_approval_default(manifest, stage) is expected


def test_storytelling_manifest_no_duplicate_artifact_production() -> None:
    manifest = load_pipeline(PIPELINE_NAME)
    produced_by_stage = {
        s["name"]: s.get("produces", []) for s in manifest["stages"]
    }
    assert produced_by_stage["compose"] == ["render_report"]
    assert produced_by_stage["review"] == ["final_review", "video_metadata"]
    assert produced_by_stage["publish"] == ["publish_log"]

    counts = Counter(
        artifact
        for artifacts in produced_by_stage.values()
        for artifact in artifacts
    )
    duplicates = {a: c for a, c in counts.items() if c > 1}
    assert not duplicates, f"Duplicate artifact production across stages: {duplicates}"


def test_storytelling_manifest_tools_declared_and_registered() -> None:
    manifest = load_pipeline(PIPELINE_NAME)
    registry.discover()

    assert "hook_scorer" in get_stage_tools(manifest, "script")
    assert "voicestudio_tts" in get_stage_tools(manifest, "scene_plan")
    assert {"muse2api_image", "muse2api_video"}.issubset(
        get_stage_tools(manifest, "assets")
    )
    assert "cartoon3d_renderer" in get_stage_tools(manifest, "edit")
    assert {"short_audio_mixer", "story_short_renderer"}.issubset(
        get_stage_tools(manifest, "compose")
    )
    assert {"title_scorer", "muse2api_image", "thumbnail_compositor"}.issubset(
        get_stage_tools(manifest, "publish")
    )

    all_declared = set(get_required_tools(manifest))
    for stage in EXPECTED_STAGES:
        all_declared.update(get_stage_tools(manifest, stage))

    assert not (all_declared & FORBIDDEN_PAID_CLOUD_TOOLS)
    for tool_name in sorted(all_declared):
        assert registry.get(tool_name) is not None, (
            f"Declared tool {tool_name!r} is missing from ToolRegistry"
        )


@pytest.mark.parametrize("stage", EXPECTED_STAGES)
def test_stage_skill_files_exist_and_match_manifest(stage: str) -> None:
    manifest = load_pipeline(PIPELINE_NAME)
    expected_file = EXPECTED_DIRECTOR_FILES[stage]
    expected_skill_ref = f"pipelines/{PIPELINE_NAME}/{expected_file[:-3]}"

    assert get_stage_skill(manifest, stage) == expected_skill_ref
    skill_path = SKILLS_DIR / expected_file
    assert skill_path.is_file(), f"Missing director skill: {skill_path}"
    content = skill_path.read_text(encoding="utf-8").strip()
    assert len(content) > 100, f"Director skill {skill_path} is too short / empty"


def test_director_skills_contain_required_contracts() -> None:
    contents = {
        stage: (SKILLS_DIR / filename).read_text(encoding="utf-8")
        for stage, filename in EXPECTED_DIRECTOR_FILES.items()
    }

    # idea-director
    for token in (
        "render_runtime",
        "hyperframes",
        "Present both",
        "render_runtime_selection",
        "composition_mode",
        "templated",
        "visual_mode_selection",
        "cartoon-3d",
        "hybrid-2d",
        "voicestudio_tts",
    ):
        assert token in contents["idea"], f"idea-director.md missing {token!r}"

    # script-director
    for token in ("hook_scorer", "hook_selection", "45–90"):
        assert token in contents["script"], f"script-director.md missing {token!r}"

    # scene-plan-director
    for token in (
        "voicestudio_tts",
        "flush-memory",
        "faster-whisper",
        "vi_alignment",
        "10–16",
        "English",
        "hybrid-2d",
    ):
        assert token in contents["scene_plan"], (
            f"scene-plan-director.md missing {token!r}"
        )

    # assets-director
    for token in (
        "C3DSceneSpec",
        "Character Sheet",
        "muse2api_image",
        "muse2api_video",
        "<= 2",
        "English",
    ):
        assert token in contents["assets"], f"assets-director.md missing {token!r}"

    # edit-director
    for token in (
        "cartoon3d_renderer",
        "render_scene",
        "REMOTION_TMP",
        "swangle",
        "render_runtime_selection",
    ):
        assert token in contents["edit"], f"edit-director.md missing {token!r}"

    # compose-director
    for token in (
        "render_runtime",
        "HyperFrames",
        "short_audio_mixer",
        "48kHz",
        "final_mix.m4a",
        "StoryShort916",
        "concat_scenes",
        "concat_scenes_safe",
        "final.mp4",
    ):
        assert token in contents["compose"], f"compose-director.md missing {token!r}"

    # review-director
    for token in (
        "ffprobe",
        "1080x1920",
        "30fps",
        "48kHz",
        "video_metadata",
        "metadata.json",
    ):
        assert token in contents["review"], f"review-director.md missing {token!r}"

    # publish-director
    for token in (
        "youtube-packaging.md",
        "title_scorer",
        "thumbnail_compositor",
        "title_selection",
    ):
        assert token in contents["publish"], f"publish-director.md missing {token!r}"


def test_skills_index_registers_storytelling_and_cartoon3d() -> None:
    index_text = (REPO_ROOT / "skills" / "INDEX.md").read_text(encoding="utf-8")
    assert "cartoon-3d/SKILL.md" in index_text
    assert "pipelines/storytelling-shorts/" in index_text
