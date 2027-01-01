"""Upgrade wiring tests for the Backlot synth-first agent.

The synth path must behave like upstream OpenMontage at the contract
level: the proposal locks a render_runtime + renderer_family chosen
from the real registry engines (Remotion/HyperFrames/FFmpeg), stage
tool lists come from pipeline_defs, and compose renders through
video_compose with the locked runtime instead of silently swapping.
"""
from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# The agent binds job constants from the environment at import time.
os.environ.setdefault("OPENMONTAGE_PIPELINE", "animated-explainer")
os.environ.setdefault("OPENMONTAGE_PROJECT_ID", "test-upgrade-project")
os.environ.setdefault("OPENMONTAGE_PROMPT", "Cách làm bánh mì tại nhà cho người mới")
os.environ.setdefault("OPENMONTAGE_PROJECTS_DIR", str(REPO_ROOT / ".backlot" / "test-projects"))
os.environ.setdefault("OPENMONTAGE_DURATION", "30")
os.environ.setdefault("OPENMONTAGE_VISUAL_STYLE", "clean-professional")
os.environ.setdefault("OPENROUTER_MODEL", "openrouter/free")
os.environ.setdefault("OPENROUTER_API_KEY", "test-dummy-key")

import backlot.openrouter_pipeline_agent as agent  # noqa: E402


@pytest.fixture()
def agent_module(monkeypatch, tmp_path):
    """Reload the agent with a deterministic job env (no GPU, no keys)."""

    def _load(pipeline: str = "animated-explainer", runtime: str = "remotion"):
        monkeypatch.setenv("OPENMONTAGE_PIPELINE", pipeline)
        monkeypatch.setenv("OPENMONTAGE_PROJECT_ID", "test-upgrade-project")
        monkeypatch.setenv("OPENMONTAGE_PROMPT", "Cách làm bánh mì tại nhà cho người mới")
        monkeypatch.setenv("OPENMONTAGE_PROJECTS_DIR", str(tmp_path / "projects"))
        monkeypatch.setenv("OPENMONTAGE_DURATION", "30")
        monkeypatch.setenv("OPENMONTAGE_VISUAL_STYLE", "clean-professional")
        monkeypatch.setenv("OPENMONTAGE_RENDER_RUNTIME", runtime)
        monkeypatch.delenv("OPENMONTAGE_RENDERER_FAMILY", raising=False)
        module = importlib.reload(agent)
        module._RUNTIME_ENGINES_CACHE = {"remotion": True, "hyperframes": True, "ffmpeg": True}
        module._REGISTRY_TOOL_CACHE = {}
        monkeypatch.setattr(
            module, "_tool_available",
            lambda name: name in {"video_compose", "hyperframes_compose", "tts_selector", "vieneu_tts"},
        )
        monkeypatch.setattr(module, "_tool_provider", lambda name: "local")
        return module

    return _load


def test_synth_proposal_locks_runtime_family_and_stage_tools(agent_module):
    module = agent_module()
    artifacts = module._synthesize_stage_artifacts("proposal")
    proposal = artifacts["proposal_packet"]
    plan = proposal["production_plan"]

    assert plan["render_runtime"] == "remotion"
    assert plan["renderer_family"] == "explainer-teacher"

    compose_stage = next(s for s in plan["stages"] if s["stage"] == "compose")
    tool_names = [t["tool_name"] for t in compose_stage["tools"]]
    assert "video_compose" in tool_names
    assert compose_stage["approach"] == "video_compose render (remotion)"

    decisions = {d["decision_id"]: d for d in artifacts["decision_log"]["decisions"]}
    runtime_decision = decisions["d-002"]
    assert runtime_decision["category"] == "render_runtime_selection"
    assert runtime_decision["selected"] == "remotion"
    assert {o["option_id"] for o in runtime_decision["options_considered"]} == {
        "remotion", "hyperframes", "ffmpeg",
    }
    assert decisions["d-003"]["selected"] == "templated"


def test_manifest_stage_tools_and_family_mapping(agent_module):
    module = agent_module(pipeline="documentary-montage")
    assert module._PIPELINE_RENDERER_FAMILY["documentary-montage"] == "documentary-montage"
    assert "video_compose" in module._manifest_stage_tools("compose")
    assert module._PIPELINE_RUNTIME_PREFERENCE["documentary-montage"][0] == "remotion"


def test_locked_selection_honours_job_env_override(agent_module):
    module = agent_module(runtime="hyperframes")
    runtime, _family = module._locked_render_selection()
    assert runtime == "hyperframes"


def test_compose_delegates_to_video_compose_helper(agent_module, monkeypatch, tmp_path):
    module = agent_module()
    sentinel = {"render_report": {"version": "1.0"}, "final_review": {"version": "1.0"}}
    monkeypatch.setattr(module, "_compose_via_video_compose", lambda *a, **k: sentinel)
    result = module._synthesize_stage_artifacts("compose")
    assert result is sentinel


def test_video_compose_helper_defers_to_local_ffmpeg_when_locked_ffmpeg(agent_module, monkeypatch, tmp_path):
    module = agent_module()
    monkeypatch.setattr(module, "_locked_render_selection", lambda: ("ffmpeg", "explainer-teacher"))
    result = module._compose_via_video_compose(
        {"assets": []}, [], {}, {}, tmp_path, tmp_path / "renders",
    )
    assert result is None


def test_build_cinematic_prompt_is_defined_and_director_styled(agent_module):
    module = agent_module()
    prompt = module.build_cinematic_prompt("ancient temple ruins at sunset")
    assert "ancient temple ruins at sunset" in prompt
    assert "cinematic" in prompt.lower()
    assert module.build_cinematic_prompt("").strip()


# ---------------------------------------------------------------------------
# P0 (Bao-only): server whitelist, customer uploads, source slicing,
# transcript subtitles, music bed, and safer compose handling.
# ---------------------------------------------------------------------------

def test_bao_only_media_whitelist_rejects_third_party():
    from fastapi import HTTPException

    import backlot.server as server

    assert server._MEDIA_SECRET_NAMES == {
        "BAO_WANGP_MEDIA_API_KEY", "VIENEU_TTS_API_KEY",
    }
    cleaned = server._media_secrets(
        {"media_keys": {"BAO_WANGP_MEDIA_API_KEY": "bao-key-123"}}
    )
    assert cleaned == {"BAO_WANGP_MEDIA_API_KEY": "bao-key-123"}
    with pytest.raises(HTTPException) as exc_info:
        server._media_secrets({"media_keys": {"FAL_KEY": "fal-secret"}})
    assert exc_info.value.status_code == 400


def _fake_upload(tmp_path: Path, name: str, data: bytes = b"x") -> Path:
    path = tmp_path / "incoming" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_materialize_and_split_uploads_by_role(agent_module, monkeypatch, tmp_path):
    module = agent_module(pipeline="talking-head")
    files = [
        {"path": str(_fake_upload(tmp_path, "source.mp4")), "name": "source.mp4", "role": "source"},
        {"path": str(_fake_upload(tmp_path, "bed.mp3")), "name": "bed.mp3", "role": "music"},
        {"path": str(_fake_upload(tmp_path, "voice.wav")), "name": "voice.wav", "role": "narration"},
        {"path": str(_fake_upload(tmp_path, "subs.srt")), "name": "subs.srt", "role": "transcript"},
        {"path": str(_fake_upload(tmp_path, "pic.png")), "name": "pic.png", "role": "reference"},
    ]
    monkeypatch.setenv("OPENMONTAGE_UPLOADED_FILES", json.dumps(files))
    project_dir = tmp_path / "projects" / "test-upgrade-project"
    entries = module._materialize_uploads(project_dir)
    assert (project_dir / "uploaded_media" / "_uploads_manifest.json").is_file()
    buckets = module._split_uploads(entries)
    assert buckets["source_videos"][0]["path"].name == "source.mp4"
    assert buckets["music"][0]["path"].name == "bed.mp3"
    assert buckets["narration_audios"][0]["path"].name == "voice.wav"
    assert buckets["transcripts"][0]["path"].name == "subs.srt"
    assert buckets["images"][0]["path"].name == "pic.png"


def test_parse_transcript_srt_and_txt_and_write_subtitles(agent_module, tmp_path):
    module = agent_module()
    srt = tmp_path / "t.srt"
    srt.write_text(
        "1\n00:00:01,000 --> 00:00:03,500\nXin chào Việt Nam\n\n"
        "2\n00:00:04,000 --> 00:00:06,000\nDòng hai\n",
        encoding="utf-8",
    )
    segments = module._parse_transcript(srt)
    assert [s["text"] for s in segments] == ["Xin chào Việt Nam", "Dòng hai"]
    assert segments[0]["start"] == 1.0 and segments[0]["end"] == 3.5

    txt = tmp_path / "t.txt"
    txt.write_text("Câu một. Câu hai! Câu ba?", encoding="utf-8")
    txt_segments = module._parse_transcript(txt, total_seconds=12.0)
    assert len(txt_segments) == 3 and txt_segments[1]["start"] == 4.0

    out = module._write_subtitles(segments, tmp_path / "subs.srt")
    assert out is not None and "-->" in out.read_text(encoding="utf-8")


def _make_source_video(tmp_path: Path, seconds: int = 12) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None
    src = tmp_path / "src.mp4"
    subprocess.run(
        [ffmpeg, "-y",
         "-f", "lavfi", "-i", f"testsrc=size=320x180:rate=10:duration={seconds}",
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
         "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
         "-pix_fmt", "yuv420p", "-c:a", "aac", str(src)],
        check=True, capture_output=True, timeout=180,
    )
    return src


def test_slice_source_video_cuts_per_scene(agent_module, tmp_path):
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not available")
    module = agent_module(pipeline="talking-head")
    src = _make_source_video(tmp_path)
    scenes = [
        {"id": "scene-1", "start_seconds": 0, "end_seconds": 5},
        {"id": "scene-2", "start_seconds": 5, "end_seconds": 10},
    ]
    clips = module._slice_source_video(src, scenes, tmp_path / "cuts")
    assert len(clips) == 2
    assert all(module._probe_duration(clip) > 3 for clip in clips)
    assert module._probe_has_audio(clips[0])


def test_scene_video_gated_without_backend_flag(agent_module, monkeypatch, tmp_path):
    module = agent_module()
    monkeypatch.delenv("OPENMONTAGE_ALLOW_WANGP_MEDIA", raising=False)
    assert module._try_scene_video(tmp_path / "a.png", "prompt", tmp_path / "v", 1) is None


def test_assets_and_compose_use_source_cuts_music_and_subtitles(agent_module, monkeypatch, tmp_path):
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not available")
    module = agent_module(pipeline="talking-head", runtime="ffmpeg")
    monkeypatch.delenv("OPENMONTAGE_ALLOW_WANGP_MEDIA", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    short_scenes = [
        {"id": "scene-1", "start_seconds": 0, "end_seconds": 3,
         "description": "Mở đầu", "script_section_id": "s1"},
        {"id": "scene-2", "start_seconds": 3, "end_seconds": 6,
         "description": "Kết luận", "script_section_id": "s2"},
    ]
    monkeypatch.setattr(module, "_fallback_scenes", lambda: [dict(s) for s in short_scenes])

    src = _make_source_video(tmp_path)
    music = tmp_path / "incoming" / "bed.mp3"
    music.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = shutil.which("ffmpeg")
    assert ffmpeg_bin is not None
    subprocess.run(
        [ffmpeg_bin, "-y", "-f", "lavfi", "-i",
         "sine=frequency=220:duration=8", "-c:a", "libmp3lame", str(music)],
        check=True, capture_output=True, timeout=120,
    )
    srt = tmp_path / "incoming" / "subs.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:03,000\nXin chào\n\n"
        "2\n00:00:03,000 --> 00:00:06,000\nTạm biệt\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENMONTAGE_UPLOADED_FILES", json.dumps([
        {"path": str(src), "name": "src.mp4", "role": "source"},
        {"path": str(music), "name": "bed.mp3", "role": "music"},
        {"path": str(srt), "name": "subs.srt", "role": "transcript"},
    ]))

    assets_artifacts = module._synthesize_stage_artifacts("assets")
    manifest = assets_artifacts["asset_manifest"]
    by_tool = {a["source_tool"] for a in manifest["assets"]}
    assert "uploaded_source_cut" in by_tool
    assert "uploaded_music" in by_tool
    subtitles = [a for a in manifest["assets"] if a["type"] == "subtitle"]
    assert subtitles and subtitles[0]["source_tool"] == "subtitle_gen"
    # Source clips carry original audio: no TTS narration should be added.
    assert not any(a["type"] == "narration" for a in manifest["assets"])

    monkeypatch.setattr(
        module, "_prior_artifact",
        lambda stage, key: manifest if stage == "assets" else None,
    )
    module._synthesize_stage_artifacts("edit")
    compose = module._synthesize_stage_artifacts("compose")
    output_rel = compose["render_report"]["outputs"][0]["path"]
    output = tmp_path / "projects" / "test-upgrade-project" / output_rel
    assert output.is_file() and output.stat().st_size > 0
    assert module._probe_has_audio(output)
    checks = compose["final_review"]["checks"]
    assert checks["audio_spotcheck"]["music_present"] is True
    assert checks["subtitle_check"]["subtitles_present"] is True


def test_try_transcribe_missing_file_returns_empty(agent_module, tmp_path):
    module = agent_module()
    assert module._try_transcribe(tmp_path / "does-not-exist.wav", tmp_path / "t") == []


def test_transcriber_available_when_faster_whisper_installed():
    pytest.importorskip("faster_whisper")
    from tools.base_tool import ToolStatus
    from tools.tool_registry import registry

    registry.discover()
    tool = registry.get("transcriber")
    assert tool is not None
    assert tool.get_status() == ToolStatus.AVAILABLE


def test_try_transcribe_real_speech_when_sample_provided(agent_module, monkeypatch, tmp_path):
    sample = os.environ.get("OPENMONTAGE_WHISPER_TEST_AUDIO", "")
    if not sample or not Path(sample).is_file():
        pytest.skip("set OPENMONTAGE_WHISPER_TEST_AUDIO to a speech wav to run")
    # tests/conftest.py blocks sockets; the shared HF cache (HF_HOME,
    # pre-downloaded in the job env) must be used fully offline.
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    module = agent_module()
    segments = module._try_transcribe(Path(sample), tmp_path / "transcripts")
    assert segments
    assert all(seg["text"].strip() for seg in segments)


def test_stock_query_uses_short_topic_keywords(agent_module):
    module = agent_module(pipeline="documentary-montage")
    scene = {"id": "scene-1", "description": "Qua lời kể của những người trong nghề, hình ảnh hiện lên thật sống động và gần gũi với khán giả mọi miền."}
    query = module._stock_query_for_scene(scene)
    # Fixture prompt is the bread topic; query must be short keywords
    # derived from it, not the long narration-style description. Keyless
    # adapters are English-indexed, so Vietnamese visual phrases are
    # translated first (banh mi -> bread bakery baking).
    assert "bread" in query
    assert len(query.split()) <= 8
    assert "khán giả" not in query


class _FakeStockResult:
    def __init__(self, success, clips=None, error=None):
        self.success = success
        self.data = {"clips": clips or []}
        self.error = error


def test_stock_per_scene_queries_assign_distinct_clips(agent_module, monkeypatch, tmp_path):
    """Each scene gets its own query and a distinct clip file.

    Regression: per-scene first-result selection produced 4 identical
    files (same MD5) in a real documentary-montage job. Per-scene
    multi-clip fetches also timed out, so the design is one clip per
    scene query with unused-candidate selection.
    """
    module = agent_module(pipeline="documentary-montage")
    project_dir = tmp_path / "proj"
    (project_dir / "assets").mkdir(parents=True)
    shared = []
    for i in range(3):
        clip = tmp_path / f"shared-{i}.mp4"
        clip.write_bytes(f"clip-{i}".encode())
        shared.append({"path": str(clip)})
    calls = []

    class PerSceneStockTool:
        def execute(self, inputs):
            calls.append(inputs)
            assert inputs["clips_per_query"] == 1
            assert inputs["timeout_seconds"] == 60
            return _FakeStockResult(True, clips=shared)

    monkeypatch.setattr(module, "_registry_tool", lambda name: PerSceneStockTool())
    monkeypatch.setattr(module, "_tool_available", lambda name: isinstance(name, str))
    scenes = [
        {"id": "scene-1", "description": "bánh mì nướng trong lò củi lửa", "texture_keywords": ["warm light", "fresh bread"]},
        {"id": "scene-2", "description": "thợ nhào bột buổi sáng sớm", "texture_keywords": ["warm light", "fresh bread"]},
        {"id": "scene-3", "description": "chợ đông khách mua bánh mì", "texture_keywords": ["warm light", "fresh bread"]},
    ]
    mapping = module._try_stock_clips(scenes, project_dir)
    assert set(mapping) == {"scene-1", "scene-2", "scene-3"}
    assert len({p.read_bytes() for p in mapping.values()}) == 3
    assert len(calls) == 3
    queries = [c["queries"][0]["query"] for c in calls]
    assert len(set(queries)) == 3


def test_stock_salvages_partial_clips_and_isolates_failures(agent_module, monkeypatch, tmp_path):
    """A timed-out adapter result may still carry downloaded clips.

    direct_clip_search returns clips already fetched in data on deadline;
    the agent must salvage them instead of discarding the whole scene.
    A scene with no clip at all stays isolated without affecting others.
    """
    module = agent_module(pipeline="documentary-montage")
    project_dir = tmp_path / "proj"
    (project_dir / "assets").mkdir(parents=True)
    calls = []

    class SalvageStockTool:
        def execute(self, inputs):
            calls.append(inputs)
            slot = inputs["queries"][0]["slot_id"]
            assert inputs["timeout_seconds"] == (150 if slot == "shared" else 60)
            assert inputs["clips_per_query"] >= 4 if slot == "shared" else inputs["clips_per_query"] == 1
            assert len(inputs["queries"][0]["query"].split()) <= 8
            if slot == "shared":
                return _FakeStockResult(False, error="shared fetch timed out")
            if "scene-2" in slot:
                return _FakeStockResult(False, error="Direct clip search timed out")
            clip = tmp_path / f"{slot.replace('/', '-')}-clip.mp4"
            clip.write_bytes(b"fake-mp4-" + slot.encode())
            if slot == "scene-1":
                return _FakeStockResult(False, clips=[{"path": str(clip), "slot_id": slot}], error="deadline after download")
            return _FakeStockResult(True, clips=[{"path": str(clip), "slot_id": slot}])

    monkeypatch.setattr(module, "_registry_tool", lambda name: SalvageStockTool())
    monkeypatch.setattr(module, "_tool_available", lambda name: isinstance(name, str))
    scenes = [{"id": f"scene-{i}", "description": "mô tả cảnh riêng"} for i in (1, 2, 3)]
    mapping = module._try_stock_clips(scenes, project_dir)
    assert set(mapping) == {"scene-1", "scene-3"}
    assert all(p.is_file() for p in mapping.values())
    # 3 per-scene calls + 1 shared fetch + 1 topic retry for scene-2.
    assert len(calls) == 5


def test_stock_rejects_stub_downloads_and_duplicate_content(agent_module, monkeypatch, tmp_path):
    """Partial downloads must not become scene clips.

    Regression from a real prompt-only hybrid job: three scenes received
    the same 4.2KB / 0.04s stub MP4 under different paths. The agent must
    skip sub-second stub containers and never reuse identical content
    for two scenes, even when the retry download lands at a new path.
    """
    module = agent_module(pipeline="documentary-montage")
    project_dir = tmp_path / "proj"
    (project_dir / "assets").mkdir(parents=True)
    stub = tmp_path / "stub.mp4"
    stub.write_bytes(b"\0" * 4096)
    good_one = tmp_path / "good-one.mp4"
    good_one.write_bytes(b"good-one")
    good_one_copy = tmp_path / "good-one-copy.mp4"
    good_one_copy.write_bytes(b"good-one")
    good_two = tmp_path / "good-two.mp4"
    good_two.write_bytes(b"good-two")

    class StubAndDuplicateTool:
        def execute(self, inputs):
            slot = inputs["queries"][0]["slot_id"]
            if slot == "scene-1":
                return _FakeStockResult(True, clips=[{"path": str(stub)}, {"path": str(good_one)}])
            if slot == "scene-2":
                return _FakeStockResult(True, clips=[{"path": str(good_one_copy)}])
            return _FakeStockResult(True, clips=[{"path": str(good_two)}])

    monkeypatch.setattr(module, "_registry_tool", lambda name: StubAndDuplicateTool())
    monkeypatch.setattr(module, "_tool_available", lambda name: isinstance(name, str))
    scenes = [{"id": "scene-1", "description": "cảnh một"}, {"id": "scene-2", "description": "cảnh hai"}]
    mapping = module._try_stock_clips(scenes, project_dir)
    assert mapping["scene-1"].read_bytes() == b"good-one"
    assert mapping["scene-2"].read_bytes() == b"good-two"


def test_prompt_only_stock_fallback_covers_slide_pipelines(agent_module):
    """Prompt-only jobs must search stock instead of defaulting to slides.

    Regression: only documentary-montage/topic-broll called
    _try_stock_clips, so the other eight non-GPU pipelines rendered PIL
    text slides even though keyless stock search was available. Uploaded
    source slices still take precedence in the assets loop, and stock is
    fetched only when those slices do not cover every scene.
    """
    module = agent_module(pipeline="hybrid")
    expected = {
        "animated-explainer", "animation", "clip-factory",
        "documentary-montage", "hybrid", "localization-dub",
        "podcast-repurpose", "screen-demo", "talking-head", "topic-broll",
    }
    assert expected <= module._STOCK_FALLBACK_PIPELINES
    src = (REPO_ROOT / "backlot" / "openrouter_pipeline_agent.py").read_text(encoding="utf-8")
    assert "if PIPELINE in _STOCK_FALLBACK_PIPELINES and len(source_slices) < len(scenes)" in src
    assert '"Prompt-only stock fallback before slide renderer"' in src


def test_queue_scene_jobs_request_immediate_dispatch():
    """Agent scene media must dispatch now, not wait for the 20-job batch.

    GPU-mode jobs opt in via OPENMONTAGE_ALLOW_WANGP_MEDIA; a handful of
    scene jobs would otherwise sit in the queue below the provisioning
    threshold until they timed out and fell back to slides.
    """
    src = (REPO_ROOT / "backlot" / "openrouter_pipeline_agent.py").read_text(encoding="utf-8")
    assert src.count('"dispatch_now": True,') == 3
    tool_src = (REPO_ROOT / "tools" / "video" / "wan2gp_api_video.py").read_text(encoding="utf-8")
    assert 'bool(inputs.get("dispatch_now", False))' in tool_src
    server_src = (REPO_ROOT / "backlot" / "server.py").read_text(encoding="utf-8")
    assert '"OPENMONTAGE_ALLOW_WANGP_MEDIA": "1",' in server_src


def _install_fake_wangp(monkeypatch, fake_cls):
    fake_module = types.ModuleType("tools.video.wan2gp_api_video")
    fake_module.Wan2GPApiVideo = fake_cls  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "tools.video.wan2gp_api_video", fake_module)


def _fake_wangp_result(success=True, data=None, error=None):
    return types.SimpleNamespace(success=success, data=data or {}, error=error)


def test_scene_prompt_uses_scene_fields_not_only_narration(agent_module):
    module = agent_module(pipeline="cinematic")
    scene = {
        "id": "scene-1",
        "description": "temple gate at sunrise with mist in the courtyard",
        "texture_keywords": ["golden backlight", "wet stone"],
        "framing": "wide establishing shot",
        "movement": "slow dolly-in",
        "character_actions": "a monk walks toward the gate",
        "characters": ["a monk in saffron robe"],
    }
    prompt = module._build_scene_prompt(scene, narration_text="ignored narration", pipeline="cinematic", kind="video")
    assert "temple gate at sunrise" in prompt
    assert "golden backlight" in prompt
    assert "wide establishing shot" in prompt
    assert "slow dolly-in" in prompt
    assert "monk walks toward the gate" in prompt
    assert "cinematic" in prompt.lower()
    assert "ignored narration" not in prompt


def test_fallback_scenes_character_actions_match_schema(agent_module, monkeypatch):
    module = agent_module(pipeline="character-animation")
    script = {"sections": [
        {"id": "s1", "text": "hero enters", "start_seconds": 0, "end_seconds": 5},
        {"id": "s2", "text": "hero waves", "start_seconds": 5, "end_seconds": 10,
         "characters": ["hero"], "action": "waves at the station"},
    ]}
    monkeypatch.setattr(module, "_prior_artifact", lambda *args, **kwargs: script)
    scenes = module._fallback_scenes()
    assert scenes[0]["character_actions"] == []
    assert scenes[1]["character_actions"] == [
        {"character_id": "hero", "action_sequence": ["waves at the station"]}
    ]
    schema = json.loads((REPO_ROOT / "schemas" / "artifacts" / "scene_plan.schema.json").read_text(encoding="utf-8"))
    allowed = set(schema["properties"]["scenes"]["items"]["properties"])
    assert all(set(scene) <= allowed for scene in scenes)


def test_scene_video_avatar_payload_uses_audio_and_reference(agent_module, monkeypatch, tmp_path):
    module = agent_module(pipeline="avatar-spokesperson")
    monkeypatch.setenv("OPENMONTAGE_ALLOW_WANGP_MEDIA", "1")
    captured = {}
    from tools.base_tool import ToolStatus

    class FakeWanGP:
        def get_status(self):
            return ToolStatus.AVAILABLE

        def execute(self, payload):
            captured.update(payload)
            out = Path(payload["output_path"])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"mp4")
            return _fake_wangp_result(True, {"outputs": [str(out)]})

    _install_fake_wangp(monkeypatch, FakeWanGP)
    image = tmp_path / "face.jpg"
    image.write_bytes(b"jpg")
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"wav")
    result = module._try_scene_video(
        image, {"description": "presenter greeting camera"}, tmp_path / "vids", 1,
        narration_text="xin chào", audio_path=audio, reference_image_path=image,
        pipeline="avatar-spokesperson",
    )
    assert result is not None and result.is_file()
    assert captured["operation"] == "audio_to_video"
    assert captured["model_type"] == "hunyuan_avatar"
    assert captured["audio_path"] == str(audio)
    assert captured["reference_image_path"] == str(image)
    assert captured["settings"]["audio_prompt_type"] == "A"


def test_generated_music_uses_ace_step_queue_payload(agent_module, monkeypatch, tmp_path):
    module = agent_module(pipeline="animated-explainer")
    monkeypatch.setenv("OPENMONTAGE_ALLOW_WANGP_MEDIA", "1")
    captured = {}
    from tools.base_tool import ToolStatus

    class FakeWanGP:
        def get_status(self):
            return ToolStatus.AVAILABLE

        def execute(self, payload):
            captured.update(payload)
            out = Path(payload["output_path"]) / "bed.mp3"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"mp3")
            return _fake_wangp_result(True, {"outputs": [str(out)]})

    _install_fake_wangp(monkeypatch, FakeWanGP)
    result = module._try_generated_music(
        tmp_path / "proj",
        [{"start_seconds": 0, "end_seconds": 20}],
    )
    assert result is not None and result.is_file()
    assert captured["operation"] == "text_to_audio"
    assert captured["model_type"] == "ace_step_v1"
    assert captured["_queue_submit"] is True
    assert captured["settings"]["duration_seconds"] == 20


def test_diagram_scene_wiring_uses_local_diagram_gen(agent_module, monkeypatch, tmp_path):
    module = agent_module(pipeline="animated-explainer")
    captured = {}

    class FakeDiagramTool:
        def execute(self, inputs):
            captured.update(inputs)
            out = Path(inputs["output_path"])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"png")
            return _fake_wangp_result(True, {"output_path": str(out)})

    monkeypatch.setattr(module, "_registry_tool", lambda name: FakeDiagramTool())
    monkeypatch.setattr(module, "_tool_available", lambda name: isinstance(name, str))
    scene = {"id": "scene-1", "description": "Quy trình: chọn bột, nhào bột, nướng bánh"}
    result = module._try_diagram_scene(scene, "quy trình làm bánh", tmp_path / "proj", 1)
    assert result is not None and result.is_file()
    assert captured["diagram_type"] == "flowchart"
    assert [b["label"] for b in captured["boxes"]] == ["Quy trình: chọn bột", "nhào bột", "nướng bánh"]
    assert captured["connections"][0] == {"from": "box-1", "to": "box-2"}


def test_character_rig_chain_order_and_video_output(agent_module, monkeypatch, tmp_path):
    module = agent_module(pipeline="character-animation")
    calls: list[str] = []

    class FakeChainTool:
        def __init__(self, name, fn):
            self.name = name
            self.fn = fn

        def execute(self, inputs):
            calls.append(self.name)
            return self.fn(inputs)

    def renderer(inputs):
        out = Path(inputs["video_output_path"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"mp4")
        return _fake_wangp_result(True, {"video_path": str(out)})

    def timeline(inputs):
        assert inputs["scene_plan"]["scenes"][0]["id"] == "scene-1"
        assert inputs["character_ids"] == ["main_character"]
        return _fake_wangp_result(True, {"action_timeline": {"actions": []}})

    tools = {
        "character_spec_generator": FakeChainTool("character_spec_generator", lambda i: _fake_wangp_result(True, {"character_design": {"name": "Hero"}})),
        "svg_rig_builder": FakeChainTool("svg_rig_builder", lambda i: _fake_wangp_result(True, {"rig_plan": {"bones": []}})),
        "pose_library_builder": FakeChainTool("pose_library_builder", lambda i: _fake_wangp_result(True, {"pose_library": {"poses": [{"name": "idle"}]}})),
        "action_timeline_compiler": FakeChainTool("action_timeline_compiler", timeline),
        "character_rig_renderer": FakeChainTool("character_rig_renderer", renderer),
    }
    monkeypatch.setattr(module, "_registry_tool", lambda name: tools[name])
    monkeypatch.setattr(module, "_tool_available", lambda name: isinstance(name, str))
    scene = {"id": "scene-1", "description": "hero waves at the station", "characters": ["hero"]}
    result = module._try_character_rig_scene(scene, "hero waves", tmp_path / "proj", 1, 4.0)
    assert result is not None and result.is_file()
    assert calls == [
        "character_spec_generator", "svg_rig_builder", "pose_library_builder",
        "action_timeline_compiler", "character_rig_renderer",
    ]
