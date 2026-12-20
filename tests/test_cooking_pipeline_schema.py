"""Schema, tool-wiring, and stage-director skill tests for the cooking-asmr pipeline."""

from __future__ import annotations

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
PIPELINE_NAME = "cooking-asmr"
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

FORBIDDEN_PAID_OR_TTS_TOOLS = {
    "tts_selector",
    "openai_tts",
    "elevenlabs_tts",
    "inworld_tts",
    "kling_tts",
    "video_selector",
    "image_selector",
}


def test_cooking_manifest_loads_and_validates() -> None:
    manifest = load_pipeline(PIPELINE_NAME)
    assert manifest["name"] == PIPELINE_NAME
    assert manifest["orchestration"]["budget_default_usd"] == 0.0
    assert pipeline_supports_reference_input(manifest) is True


def test_cooking_manifest_stage_order_and_approval_gates() -> None:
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


def test_cooking_manifest_tools_declared_and_registered() -> None:
    manifest = load_pipeline(PIPELINE_NAME)
    registry.discover()

    assert {"muse2api_image", "muse2api_video"}.issubset(
        get_stage_tools(manifest, "assets")
    )
    assert "cooking_editor" in get_stage_tools(manifest, "edit")
    assert {"cooking_audio_mixer", "remotion_overlay"}.issubset(
        get_stage_tools(manifest, "compose")
    )
    assert {"title_scorer", "muse2api_image", "thumbnail_compositor"}.issubset(
        get_stage_tools(manifest, "publish")
    )

    all_declared = set(get_required_tools(manifest))
    for stage in EXPECTED_STAGES:
        all_declared.update(get_stage_tools(manifest, stage))

    assert not (all_declared & FORBIDDEN_PAID_OR_TTS_TOOLS)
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

    # idea-director: overlay mode choice, vertical 9:16, bgm_mood, runtime contract
    for token in (
        "text_overlay_mode",
        "vi",
        "en",
        "none",
        "9:16",
        "bgm_mood",
        "render_runtime",
        "hyperframes",
        "render_runtime_selection",
    ):
        assert token in contents["idea"], f"idea-director.md missing {token!r}"

    # script-director: no TTS / voiceover, ingredients, step_label, text_overlay_mode
    for token in ("TTS", "ingredients", "step_label", "text_overlay_mode"):
        assert token in contents["script"], f"script-director.md missing {token!r}"

    # scene-plan-director: 6-12 scenes, 30-60s, <= 10s, style_blueprint.json, sfx_cues, keep_clip_audio, muse-video clean audio prompt
    for token in (
        "6–12",
        "30–60",
        "10s",
        "style_blueprint.json",
        "sfx_cues",
        "bgm_mood",
        "keep_clip_audio",
        "muse-video",
        "no background music",
    ):
        assert token in contents["scene_plan"], (
            f"scene-plan-director.md missing {token!r}"
        )

    # assets-director: check_ready, start_all.py, 18610/admin, muse2api tools, concurrency <= 2, keep_clip_audio
    for token in (
        "check_ready",
        "start_all.py",
        "18610/admin",
        "muse2api_image",
        "muse2api_video",
        "<= 2",
        "keep_clip_audio",
    ):
        assert token in contents["assets"], f"assets-director.md missing {token!r}"

    # edit-director: cooking_editor, duration_sec, 1080x1920, 30fps, yuv420p, edited_video.mp4, base_audio.wav
    for token in (
        "cooking_editor",
        "duration_sec",
        "1080x1920",
        "30fps",
        "yuv420p",
        "edited_video.mp4",
        "base_audio.wav",
        "keep_clip_audio",
    ):
        assert token in contents["edit"], f"edit-director.md missing {token!r}"

    # compose-director: select_bgm, cooking_audio_mixer, 48kHz, remotion_overlay, final.mp4, runtime routing
    for token in (
        "select_bgm",
        "cooking_audio_mixer",
        "48kHz",
        "remotion_overlay",
        "final.mp4",
        "render_runtime",
        "hyperframes",
    ):
        assert token in contents["compose"], f"compose-director.md missing {token!r}"

    # review-director: ffprobe, specs, metadata.json schema keys, video_metadata
    for token in (
        "ffprobe",
        "1080x1920",
        "30fps",
        "48kHz",
        "metadata.json",
        "video_metadata",
        "title_candidates",
        "dish_name",
        "ingredients",
        "text_overlay_mode",
        "duration_sec",
        "scenes",
    ):
        assert token in contents["review"], f"review-director.md missing {token!r}"

    # publish-director: delegates to shared youtube-packaging skill
    for token in ("youtube-packaging.md", "publish_log", "thumbnail.png"):
        assert token in contents["publish"], f"publish-director.md missing {token!r}"


def test_agent_guide_routes_to_cooking_asmr() -> None:
    guide = (REPO_ROOT / "AGENT_GUIDE.md").read_text(encoding="utf-8")
    assert "cooking-asmr" in guide
    assert "pipeline_defs/cooking-asmr.yaml" in guide
    assert "skills/pipelines/cooking-asmr/" in guide
