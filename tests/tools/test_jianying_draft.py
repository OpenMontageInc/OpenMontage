"""Unit tests for the jianying_draft tool (issue #621)."""

import json
import os
from pathlib import Path
import pytest

from tools.video.jianying_draft import (
    JianYingDraftExport,
    get_default_jianying_drafts_path,
    get_default_jianying_exe,
    register_draft_in_root_meta,
    build_jianying_draft,
    clip_source_range_us,
    normalize_clip_item,
)
from tools.base_tool import ToolTier, ToolStability, ToolResult


def test_tool_metadata():
    tool = JianYingDraftExport()
    assert tool.name == "jianying_draft"
    assert tool.capability == "video_post"
    assert tool.tier == ToolTier.CORE
    assert tool.stability == ToolStability.PRODUCTION
    assert "draft_name" in tool.input_schema["properties"]
    assert "clips" in tool.input_schema["properties"]
    assert "voiceover" in tool.input_schema["properties"]
    assert "bgm" in tool.input_schema["properties"]
    assert "srt_path" in tool.input_schema["properties"]
    clip_schema = tool.input_schema["properties"]["clips"]["items"]["oneOf"][1]
    assert clip_schema["additionalProperties"] is False
    assert "source_in" in clip_schema["properties"]
    assert "source_in" in tool.input_schema["properties"]["clips"]["description"]
    source_in_help = clip_schema["properties"]["source_in"]["description"]
    manifest_help = tool.input_schema["properties"]["manifest_path"]["description"]
    clips_help = tool.input_schema["properties"]["clips"]["description"]
    for text in (source_in_help, manifest_help, clips_help):
        assert "source_in_seconds" in text
        assert "Cinematic/FFmpeg" in text
    assert "source_in=in_seconds" not in manifest_help
    assert "otherwise use in_seconds" in manifest_help
    assert "Omitting speed is only safe when speed is 1.0" in manifest_help
    assert "any speed other than 1.0 must be pre-rendered" in manifest_help


def test_missing_optional_sdk_is_unavailable(monkeypatch):
    import builtins
    from tools.base_tool import DependencyError, ToolStatus

    original_import = builtins.__import__

    def without_sdk(name, *args, **kwargs):
        if name == "pyJianYingDraft":
            raise ImportError("synthetic missing SDK")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_sdk)
    tool = JianYingDraftExport()
    assert tool.get_status() == ToolStatus.UNAVAILABLE
    with pytest.raises(DependencyError, match="python -m pip install pyjianyingdraft"):
        tool.check_dependencies()


@pytest.mark.parametrize("flag", ["backup_existing", "launch_app"])
def test_string_bool_does_not_act_on_existing_draft(tmp_path, monkeypatch, flag):
    import tools.video.jianying_draft as jd

    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    existing = draft_root / "existing"
    existing.mkdir()
    (existing / "marker").write_bytes(b"keep")
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(draft_root))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"draft_name": "existing", flag: "false"}))
    result = jd.JianYingDraftExport().execute({"manifest_path": str(manifest)})
    assert not result.success
    assert f"{flag} must be a JSON boolean" in result.error
    assert (existing / "marker").read_bytes() == b"keep"
    assert sorted(draft_root.iterdir()) == [existing]


def test_get_default_jianying_drafts_path_from_env(tmp_path, monkeypatch):
    custom_dir = tmp_path / "custom_drafts"
    custom_dir.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(custom_dir))
    assert get_default_jianying_drafts_path() == custom_dir.resolve()


def test_get_default_jianying_exe_from_env(tmp_path, monkeypatch):
    custom_exe = tmp_path / "JianyingPro.exe"
    custom_exe.write_text("dummy exe")
    monkeypatch.setenv("JIANYING_EXE", str(custom_exe))
    assert get_default_jianying_exe() == custom_exe.resolve()


def test_register_draft_in_root_meta(tmp_path):
    draft_dir = tmp_path / "drafts" / "Project_A"
    draft_dir.mkdir(parents=True)
    root_meta = tmp_path / "drafts" / "root_meta_info.json"

    ok = register_draft_in_root_meta(
        draft_dir=draft_dir,
        draft_id="TEST-ID-1234",
        draft_name="Project_A",
        duration_us=5000000,
        root_meta_file=root_meta,
    )

    assert ok is True
    assert root_meta.exists()

    with open(root_meta, "r", encoding="utf-8") as f:
        meta = json.load(f)

    assert meta["draft_ids"] == 1
    assert len(meta["all_draft_store"]) == 1
    entry = meta["all_draft_store"][0]
    assert entry["draft_id"] == "TEST-ID-1234"
    assert entry["draft_name"] == "Project_A"
    assert entry["tm_duration"] == 5000000

    # Register a second draft
    draft_dir_b = tmp_path / "drafts" / "Project_B"
    draft_dir_b.mkdir(parents=True)
    ok_b = register_draft_in_root_meta(
        draft_dir=draft_dir_b,
        draft_id="TEST-ID-5678",
        draft_name="Project_B",
        duration_us=8000000,
        root_meta_file=root_meta,
    )
    assert ok_b is True

    with open(root_meta, "r", encoding="utf-8") as f:
        meta2 = json.load(f)

    assert meta2["draft_ids"] == 2
    assert meta2["all_draft_store"][0]["draft_id"] == "TEST-ID-5678"


def test_build_jianying_draft_and_execute(tmp_path, monkeypatch):
    pytest.importorskip("pyJianYingDraft")
    draft_root = tmp_path / "jianying_projects"
    draft_root.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(draft_root))

    # Create dummy image clip
    img_path = tmp_path / "scene1.png"
    img_path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")

    tool = JianYingDraftExport()
    result = tool.execute(
        {
            "draft_name": "Test_Draft_Unit",
            "clips": [{"path": str(img_path), "duration_sec": 2.5}],
            "width": 1920,
            "height": 1080,
            "fps": 30,
        }
    )

    assert result.success is True
    assert result.data["draft_name"] == "Test_Draft_Unit"
    assert result.data["clips_count"] == 1
    assert result.data["total_duration_sec"] == 2.5
    assert (draft_root / "Test_Draft_Unit").exists()
    assert (draft_root / "root_meta_info.json").exists()


@pytest.fixture
def clip_image(tmp_path):
    # Valid, synthetic 1x1 PNG: no external media.
    import base64

    path = tmp_path / "clip.png"
    path.write_bytes(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR1sAAAAASUVORK5CYII="
    ))
    return str(path)


@pytest.mark.parametrize("manifest_data", [
    {},
    {"clips": []},
    {"scenes": [{"media": "scene.png"}]},
    {"cuts": [{"media": "scene.png"}]},
])
def test_manifest_without_primary_media_fails(tmp_path, monkeypatch, manifest_data):
    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(draft_root))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"draft_name": "Empty", **manifest_data}))
    result = JianYingDraftExport().execute({"manifest_path": str(manifest)})
    assert not result.success
    assert "at least one clip, voiceover, or BGM" in result.error
    assert not list(draft_root.iterdir())


def test_execute_with_manifest_file(tmp_path, monkeypatch, clip_image):
    pytest.importorskip("pyJianYingDraft")
    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(draft_root))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "draft_name": "Manifest_Project", "clips": [clip_image],
        "width": 1080, "height": 1920,
    }))
    result = JianYingDraftExport().execute({"manifest_path": str(manifest)})
    assert result.success
    assert result.data["draft_name"] == "Manifest_Project"
    assert result.data["clips_count"] == 1
    assert (draft_root / "Manifest_Project").exists()


def test_empty_direct_export_preserves_existing_draft(tmp_path):
    draft = tmp_path / "Existing"
    draft.mkdir()
    (draft / "marker").write_bytes(b"old draft")
    with pytest.raises(ValueError, match="at least one clip"):
        build_jianying_draft("Existing", [], draft_root=tmp_path, backup_existing=True)
    assert (draft / "marker").read_bytes() == b"old draft"
    assert list(tmp_path.iterdir()) == [draft]


@pytest.mark.parametrize("role", ["voiceover", "bgm"])
def test_audio_only_export(tmp_path, role):
    import wave

    pytest.importorskip("pyJianYingDraft")
    audio = tmp_path / "silent.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setparams((1, 2, 8000, 8000, "NONE", "not compressed"))
        wav.writeframes(b"\0\0" * 8000)
    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    result = build_jianying_draft("AudioOnly", [], draft_root=draft_root,
                                  **{role: str(audio)})
    assert result["total_duration_sec"] == 1.0
    assert result["clips_count"] == 0
    assert result[f"has_{role}"]
    proj = json.loads((draft_root / "AudioOnly" / "draft_content.json").read_text())
    audio_tracks = [t for t in proj["tracks"] if t["type"] == "audio"]
    assert len(audio_tracks) == 1
    assert len(audio_tracks[0]["segments"]) == 1


def test_transitions_report_actual_skips(tmp_path, monkeypatch, clip_image):
    sdk = pytest.importorskip("pyJianYingDraft")
    original = sdk.VideoSegment.add_transition

    def add_transition(self, transition_type, **kwargs):
        if transition_type is sdk.TransitionType.闪白:
            raise ValueError("injected transition error")
        return original(self, transition_type, **kwargs)

    monkeypatch.setattr(sdk.VideoSegment, "add_transition", add_transition)
    result = build_jianying_draft("Transitions", [
        {"path": clip_image, "transition": "dissolve"},
        {"path": clip_image, "transition": "fade"},
        {"path": clip_image, "transition": "fade_white"},
        {"path": clip_image, "transition": "crossfade"},
    ], draft_root=tmp_path)
    assert result["skipped_transitions"] == [
        {"clip_index": 1, "transition": "fade", "reason": "unsupported transition"},
        {"clip_index": 2, "transition": "fade_white", "reason": "SDK rejected transition: injected transition error"},
        {"clip_index": 3, "transition": "crossfade", "reason": "no following clip"},
    ]
    proj = json.loads((tmp_path / "Transitions" / "draft_content.json").read_text())
    assert len(proj["materials"]["transitions"]) == 1
    segments = next(t["segments"] for t in proj["tracks"] if t["type"] == "video")
    transition_id = proj["materials"]["transitions"][0]["id"]
    assert transition_id in segments[0]["extra_material_refs"]
    assert all(transition_id not in s["extra_material_refs"] for s in segments[1:])



def test_existing_draft_is_not_overwritten(tmp_path, clip_image):
    draft = tmp_path / "Existing"
    draft.mkdir()
    (draft / "manual.txt").write_text("keep me")
    with pytest.raises(FileExistsError):
        build_jianying_draft("Existing", [clip_image], draft_root=tmp_path)
    assert (draft / "manual.txt").read_text() == "keep me"


@pytest.mark.parametrize("kind", ["clip", "voiceover", "bgm", "srt", "sfx"])
def test_missing_media_does_not_move_existing_draft(tmp_path, kind):
    draft = tmp_path / "Existing"
    draft.mkdir()
    (draft / "manual.txt").write_text("keep me")
    missing = str(tmp_path / "missing")
    kwargs = {"clips": [], "voiceover": None, "bgm": None, "srt_path": None, "sfx_list": None}
    if kind == "clip":
        kwargs["clips"] = [missing]
    elif kind == "sfx":
        kwargs["sfx_list"] = [{"path": missing}]
    else:
        kwargs["srt_path" if kind == "srt" else kind] = missing
    with pytest.raises(FileNotFoundError):
        build_jianying_draft("Existing", draft_root=tmp_path, backup_existing=True, **kwargs)
    assert (draft / "manual.txt").read_text() == "keep me"
    assert not list(tmp_path.glob("Existing.backup-*"))


@pytest.mark.parametrize("name", ["..", "../outside", "..\\outside", "C:\\outside"])
def test_draft_name_cannot_escape_root(tmp_path, name):
    with pytest.raises(ValueError):
        build_jianying_draft(name, [], draft_root=tmp_path)


def test_backup_existing_preserves_old_project(tmp_path, clip_image):
    pytest.importorskip("pyJianYingDraft")
    draft = tmp_path / "Existing"
    draft.mkdir()
    (draft / "manual.txt").write_text("keep me")
    result = build_jianying_draft("Existing", [clip_image], draft_root=tmp_path, backup_existing=True, auto_register=False)
    assert (Path(result["backup_path"]) / "manual.txt").read_text() == "keep me"
    assert draft.is_dir()


@pytest.mark.parametrize("explicit", [False, True])
def test_missing_drafts_directory_is_not_created(tmp_path, monkeypatch, explicit, clip_image):
    import tools.video.jianying_draft as jd

    missing = tmp_path / "missing-root"
    monkeypatch.delenv("JIANYING_DRAFT_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(missing))
    if explicit:
        monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(missing))
        with pytest.raises(FileNotFoundError, match="Configured JianYing"):
            jd.build_jianying_draft("Missing", [clip_image])
    else:
        monkeypatch.delenv("JIANYING_DRAFTS_PATH", raising=False)
        with pytest.raises(FileNotFoundError, match="JIANYING_DRAFTS_PATH"):
            jd.build_jianying_draft("Missing", [clip_image])
    assert not missing.exists()


@pytest.mark.parametrize("failure", ["partial-write", "replace", "invalid-shape", "invalid-json", "symlink"])
def test_index_failure_preserves_old_bytes(tmp_path, monkeypatch, failure):
    import tools.video.jianying_draft as jd

    index = tmp_path / "root_meta_info.json"
    prior = b'{"unknown": 4, "all_draft_store":[{"draft_id":"old"}]}\n'
    if failure == "invalid-shape":
        prior = b'{"all_draft_store":[null]}\n'
    if failure == "invalid-json":
        prior = b'{'
    (tmp_path / "project").mkdir()
    prior_file = tmp_path / "external.json" if failure == "symlink" else index
    prior_file.write_bytes(prior)
    if failure == "symlink":
        index.symlink_to(prior_file)
    original_entries = sorted(tmp_path.iterdir())

    def fail(*args, **kwargs):
        if failure == "partial-write":
            args[1].write("{partial")
        raise OSError("injected index failure")

    if failure == "partial-write":
        monkeypatch.setattr(jd.json, "dump", fail)
    if failure == "replace":
        monkeypatch.setattr(jd.os, "replace", fail)
    assert not jd.register_draft_in_root_meta(tmp_path / "project", "new", "project")
    assert prior_file.read_bytes() == prior
    assert sorted(tmp_path.iterdir()) == original_entries
    if failure == "symlink":
        assert index.is_symlink()


@pytest.mark.parametrize("failure", ["sdk", "install", "concurrent"])
def test_failed_replacement_preserves_prior_project(tmp_path, monkeypatch, failure, clip_image):
    import tools.video.jianying_draft as jd

    sdk = pytest.importorskip("pyJianYingDraft")
    original = tmp_path / "Original"
    original.mkdir()
    (original / "marker").write_bytes(b"old project")
    index = tmp_path / "root_meta_info.json"
    index.write_bytes(b'{"all_draft_store":[]}')

    def fail_build(*args, **kwargs):
        raise RuntimeError("injected SDK failure")

    original_rename = Path.rename

    def fail_install(self, target):
        if self.parent.name.startswith(".openmontage-draft-"):
            if failure == "concurrent":
                target.mkdir()
                (target / "new-marker").write_bytes(b"other writer")
            raise OSError("injected install failure")
        return original_rename(self, target)

    if failure == "sdk":
        monkeypatch.setattr(sdk.DraftFolder, "create_draft", fail_build)
    else:
        monkeypatch.setattr(Path, "rename", fail_install)
    with pytest.raises((RuntimeError, OSError), match="injected") as raised:
        jd.build_jianying_draft("Original", [clip_image], draft_root=tmp_path, backup_existing=True)

    backups = list(tmp_path.glob("Original.backup-*"))
    if failure == "concurrent":
        assert len(backups) == 1
        assert str(backups[0]) in str(raised.value)
        assert (backups[0] / "marker").read_bytes() == b"old project"
        assert (original / "new-marker").read_bytes() == b"other writer"
    else:
        assert not backups
        assert (original / "marker").read_bytes() == b"old project"
    assert index.read_bytes() == b'{"all_draft_store":[]}'
    assert not list(tmp_path.glob(".openmontage-draft-*"))


@pytest.mark.parametrize("broken", [True, False])
def test_existing_symlink_is_not_replaced(tmp_path, broken, clip_image):
    outside = tmp_path / "outside"
    root = tmp_path / "drafts"
    root.mkdir()
    if not broken:
        outside.mkdir()
    alias = root / "Alias"
    alias.symlink_to(outside, target_is_directory=True)
    with pytest.raises(FileExistsError, match="regular directory"):
        build_jianying_draft("Alias", [clip_image], draft_root=root, backup_existing=True)
    assert alias.is_symlink()
    assert outside.exists() is not broken
    assert sorted(root.iterdir()) == [alias]


@pytest.mark.parametrize("manifest", [None, "{", "[]"])
def test_invalid_named_manifest_fails_json_cli(tmp_path, monkeypatch, manifest):
    import subprocess
    import sys

    filename = tmp_path / "manifest.json"
    if manifest is not None:
        filename.write_text(manifest, encoding="utf-8")
    root = tmp_path / "drafts"
    root.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(root))
    result = subprocess.run(
        [sys.executable, "-m", "tools.video.jianying_draft", "--manifest", str(filename), "--json"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["success"] is False
    assert not list(root.iterdir())


def test_manifest_flags_forward_only_explicit_overrides(tmp_path, monkeypatch):
    import sys
    import tools.video.jianying_draft as jd

    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "draft_name": "manifest-name", "clips": ["manifest-clip.png"], "bgm_volume": 0.12,
        "sfx_list": [{"path": "click.wav", "start_sec": 0.5}],
        "backup_existing": True, "launch_app": True,
    }))
    calls = []
    launches = []

    def no_editor():
        launches.append("requested")
        return None

    monkeypatch.setattr(jd, "get_default_jianying_exe", no_editor)

    def record(**args):
        calls.append(args)
        return {}

    monkeypatch.setattr(jd, "build_jianying_draft", record)
    monkeypatch.setattr(sys, "argv", ["draft", "--manifest", str(manifest), "--json"])
    jd.main()
    assert calls[-1]["draft_name"] == "manifest-name"
    assert calls[-1]["clips"] == ["manifest-clip.png"]
    assert calls[-1]["bgm_volume"] == 0.12
    assert calls[-1]["sfx_list"] == [{"path": "click.wav", "start_sec": 0.5}]
    assert calls[-1]["backup_existing"] is True
    monkeypatch.setattr(sys, "argv", [
        "draft", "--manifest", str(manifest), "--json", "--bgm-volume", "0", "--clips", "--name", "explicit",
        "--no-backup-existing", "--no-launch",
    ])
    jd.main()
    assert calls[-1]["draft_name"] == "explicit"
    assert calls[-1]["clips"] == []
    assert calls[-1]["bgm_volume"] == 0.0
    assert calls[-1]["backup_existing"] is False
    assert launches == ["requested"]
    assert jd.JianYingDraftExport().execute({
        "manifest_path": str(manifest), "backup_existing": False,
    }).success
    assert calls[-1]["backup_existing"] is False


def test_cli_exports_five_distinct_sdk_tracks(tmp_path, monkeypatch):
    import subprocess
    import sys
    import wave

    pytest.importorskip("pyJianYingDraft")
    image = pytest.importorskip("PIL.Image")
    drafts = tmp_path / "drafts"
    drafts.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(drafts))
    clip = tmp_path / "picture.png"
    image.new("RGB", (32, 32), "blue").save(clip)
    audio = [tmp_path / f"{label}.wav" for label in ("narration", "music", "effect")]
    for path in audio:
        with wave.open(str(path), "wb") as wav:
            wav.setparams((1, 2, 8000, 8000, "NONE", "not compressed"))
            wav.writeframes(b"\0\0" * 8000)
    srt = tmp_path / "subtitle.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nCaption\n\n", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "draft_name": "smoke", "clips": [{"path": str(clip), "duration": 2.5}],
        "voiceover": str(audio[0]), "bgm": str(audio[1]), "bgm_volume": 0.12,
        "sfx_list": [{"path": str(audio[2]), "start_sec": 0.5}], "srt_path": str(srt),
    }), encoding="utf-8")
    output = subprocess.run(
        [sys.executable, "-m", "tools.video.jianying_draft", "--manifest", str(manifest), "--json"],
        capture_output=True, text=True, check=True,
    )
    result = json.loads(output.stdout)["data"]
    assert result["draft_name"] == "smoke"
    assert result["total_duration_sec"] == 2.5
    assert result["registered_in_root_meta"] is True
    contents = (drafts / "smoke" / "draft_content.json").read_text(encoding="utf-8")
    for entry in (drafts / "smoke").rglob("*.json"):
        assert ".openmontage-draft-" not in entry.read_text(encoding="utf-8")
    project = json.loads(contents)
    tracks = {track["name"]: track for track in project["tracks"]}
    assert {name: track["type"] for name, track in tracks.items()} == {
        "主视频轨": "video", "主配音轨": "audio", "BGM音乐轨": "audio", "音效轨": "audio", "字幕轨": "text",
    }
    assert all(len(track["segments"]) == 1 for track in tracks.values())
    for name, material_type, path in zip(("主视频轨", "主配音轨", "BGM音乐轨", "音效轨"),
                                          ("videos", "audios", "audios", "audios"), [clip, *audio]):
        segment = tracks[name]["segments"][0]
        material = next(item for item in project["materials"][material_type] if item["id"] == segment["material_id"])
        assert Path(material["path"]) == path.resolve()
    assert tracks["BGM音乐轨"]["segments"][0]["volume"] == 0.12
    assert tracks["音效轨"]["segments"][0]["target_timerange"]["start"] == 500_000


def test_normalize_clip_item_maps_source_in_and_aliases():
    clip = normalize_clip_item({
        "media": "interview.mp4",
        "duration_sec": 5,
        "source_in": 42,
        "transition": "dissolve",
    })
    assert clip == {
        "path": "interview.mp4",
        "duration": 5.0,
        "transition": "dissolve",
        "source_in": 42.0,
    }
    assert clip_source_range_us(42, 5, 60_000_000) == (42_000_000, 5_000_000)
    assert clip_source_range_us(42, None, 47_000_000) == (42_000_000, 5_000_000)


@pytest.mark.parametrize("payload, match", [
    ({"path": "interview.mp4", "duration": 5, "in_seconds": 42}, "Unrecognised clip keys: in_seconds"),
    ({"path": "interview.mp4", "source": "interview.mp4", "out_seconds": 47}, "Use source_in_seconds for source_in when the cut has it"),
    ({"path": "interview.mp4", "duration": 5, "source_in_seconds": 4}, "Unrecognised clip keys: source_in_seconds"),
    ({"path": "interview.mp4", "duration": 5, "speed": 1.5}, "any speed other than 1.0 must be pre-rendered"),
    ({"path": "interview.mp4", "source_in": -0.1, "duration": 5}, "source_in must be non-negative"),
    ({"path": "interview.mp4", "duration": 0}, "duration must be greater than 0"),
    ({"duration": 5, "source_in": 42}, "Clip path is required"),
])
def test_invalid_clip_fields_fail_before_export(tmp_path, payload, match):
    media = tmp_path / "interview.mp4"
    media.write_bytes(b"not-a-real-video")
    clip = dict(payload)
    if "path" in clip:
        clip["path"] = str(media)
    if "source" in clip:
        clip["source"] = str(media)
    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    with pytest.raises(ValueError, match=match):
        build_jianying_draft("Rejected", [clip], draft_root=draft_root)
    assert not list(draft_root.iterdir())


def test_execute_rejects_edit_decisions_clip_keys(tmp_path, monkeypatch):
    media = tmp_path / "interview.mp4"
    media.write_bytes(b"not-a-real-video")
    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(draft_root))
    result = JianYingDraftExport().execute({
        "draft_name": "FromCuts",
        "clips": [{"path": str(media), "in_seconds": 42, "out_seconds": 47}],
    })
    assert not result.success
    assert "Unrecognised clip keys" in result.error
    assert "in_seconds" in result.error
    assert "out_seconds" in result.error
    assert "Use source_in_seconds for source_in when the cut has it" in result.error
    assert "otherwise use in_seconds for Cinematic/FFmpeg edits" in result.error
    assert "source_in=in_seconds" not in result.error
    assert not list(draft_root.iterdir())


def test_execute_rejects_explainer_source_in_seconds_key(tmp_path, monkeypatch):
    media = tmp_path / "interview.mp4"
    media.write_bytes(b"not-a-real-video")
    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(draft_root))
    result = JianYingDraftExport().execute({
        "draft_name": "FromExplainer",
        "clips": [{
            "path": str(media),
            "in_seconds": 30,
            "out_seconds": 35,
            "source_in_seconds": 4,
        }],
    })
    assert not result.success
    assert "Unrecognised clip keys" in result.error
    assert "source_in_seconds" in result.error
    assert "Use source_in_seconds for source_in when the cut has it" in result.error
    assert "Explainer/HyperFrames" in result.error
    assert not list(draft_root.iterdir())


def test_speed_other_than_one_must_be_pre_rendered(tmp_path, monkeypatch):
    media = tmp_path / "interview.mp4"
    media.write_bytes(b"not-a-real-video")
    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    monkeypatch.setenv("JIANYING_DRAFTS_PATH", str(draft_root))
    result = JianYingDraftExport().execute({
        "draft_name": "FastCut",
        "clips": [{"path": str(media), "duration": 8, "speed": 2.0}],
    })
    assert not result.success
    assert "Omitting speed is only safe when speed is 1.0" in result.error
    assert "any speed other than 1.0 must be pre-rendered" in result.error
    assert not list(draft_root.iterdir())


def test_source_in_on_image_is_rejected(tmp_path, clip_image):
    draft_root = tmp_path / "drafts"
    draft_root.mkdir()
    with pytest.raises(ValueError, match="source_in is only valid for video sources"):
        build_jianying_draft(
            "Still",
            [{"path": clip_image, "duration": 2.5, "source_in": 1}],
            draft_root=draft_root,
        )
    assert not list(draft_root.iterdir())


def _write_color_video(path, duration_sec=3):
    import subprocess

    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"color=c=red:s=64x64:d={duration_sec}",
            "-pix_fmt", "yuv420p", str(path),
        ],
        check=True, capture_output=True,
    )
    return str(path)


def test_nonzero_source_in_sets_source_timerange(tmp_path):
    pytest.importorskip("pyJianYingDraft")
    video = _write_color_video(tmp_path / "interview.mp4", duration_sec=50)
    result = build_jianying_draft(
        "Offset",
        [{"path": video, "source_in": 42, "duration": 5}],
        draft_root=tmp_path,
        auto_register=False,
    )
    assert result["clips_count"] == 1
    assert result["total_duration_sec"] == 5
    proj = json.loads((tmp_path / "Offset" / "draft_content.json").read_text())
    segment = next(t["segments"][0] for t in proj["tracks"] if t["type"] == "video")
    assert segment["source_timerange"] == {"start": 42_000_000, "duration": 5_000_000}
    assert segment["target_timerange"] == {"start": 0, "duration": 5_000_000}


def test_source_in_without_duration_uses_remainder(tmp_path):
    pytest.importorskip("pyJianYingDraft")
    video = _write_color_video(tmp_path / "interview.mp4", duration_sec=3)
    result = build_jianying_draft(
        "Remainder",
        [{"path": video, "source_in": 1}],
        draft_root=tmp_path,
        auto_register=False,
    )
    assert result["total_duration_sec"] == 2
    proj = json.loads((tmp_path / "Remainder" / "draft_content.json").read_text())
    segment = next(t["segments"][0] for t in proj["tracks"] if t["type"] == "video")
    assert segment["source_timerange"]["start"] == 1_000_000
    assert segment["source_timerange"]["duration"] == 2_000_000


def test_source_range_past_video_end_fails(tmp_path):
    pytest.importorskip("pyJianYingDraft")
    video = _write_color_video(tmp_path / "interview.mp4", duration_sec=3)
    with pytest.raises(ValueError, match="exceeds video duration"):
        build_jianying_draft(
            "TooLong",
            [{"path": video, "source_in": 2, "duration": 2}],
            draft_root=tmp_path,
            auto_register=False,
        )
    assert not (tmp_path / "TooLong").exists()
