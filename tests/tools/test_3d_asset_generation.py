"""Contracts for cloud mesh generation and Blender world rendering."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import jsonschema
from PIL import Image

from tools.base_tool import ToolStatus
from tools.graphics import atlas_3d, fal_3d
from tools.graphics.atlas_3d import Atlas3D
from tools.graphics import blender_world
from tools.graphics.blender_world import BlenderWorld, first_missing_frame
from tools.graphics.fal_3d import Fal3D
from tools.tool_registry import ToolRegistry


class _Response:
    def __init__(self, payload=None, content=b""):
        self._payload = payload
        self.content = content

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None


def test_registry_discovers_separate_3d_capabilities():
    registry = ToolRegistry()
    registry.discover("tools")
    assert {tool.name for tool in registry.get_by_capability("3d_asset_generation")} >= {
        "atlas_3d", "fal_3d"
    }
    assert {tool.name for tool in registry.get_by_capability("3d_world_rendering")} >= {
        "blender_world"
    }


def test_atlas_cost_matrix_and_missing_key(monkeypatch, tmp_path):
    for key in ("ATLASCLOUD_API_KEY", "ATLAS_CLOUD_API_KEY", "ATLAS_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    tool = Atlas3D()
    assert tool.get_status() == ToolStatus.UNAVAILABLE
    assert tool.estimate_cost({"texture": False}) == 0.22
    assert tool.estimate_cost({"texture": True, "texture_quality": "standard"}) == 0.33
    assert tool.estimate_cost({"texture": True, "texture_quality": "detailed", "geometry_quality": "detailed"}) == 0.66
    result = tool.execute({"prompt": "a cottage", "output_path": str(tmp_path / "cottage.glb")})
    assert not result.success
    assert "key" in (result.error or "").lower()


def test_fal_cost_matrix_and_input_validation(monkeypatch, tmp_path):
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.delenv("FAL_AI_API_KEY", raising=False)
    tool = Fal3D()
    assert tool.estimate_cost({"operation": "reconstruct_objects"}) == 0.02
    assert tool.estimate_cost({"operation": "image_to_3d", "enable_pbr": False}) == 0.225
    assert tool.estimate_cost({"operation": "image_to_3d", "enable_pbr": True}) == 0.375
    result = tool.execute({"operation": "text_to_3d", "output_path": str(tmp_path / "asset.glb")})
    assert not result.success


def test_blender_doctor_reports_detected_runtime(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(
        args=args[0], returncode=0, stdout="OPENMONTAGE_BLENDER=4.5.10 LTS\n", stderr="",
    ))
    result = BlenderWorld().execute({"operation": "doctor"})
    assert result.success, result.error
    assert result.data["version_line"].startswith("OPENMONTAGE_BLENDER=4.5.10")


def test_blender_doctor_explains_missing_optional_runtime(monkeypatch):
    monkeypatch.setattr(blender_world, "find_blender", lambda: None)
    result = BlenderWorld().execute({"operation": "doctor"})
    assert not result.success
    assert "Blender not found" in (result.error or "")


def _png(path):
    Image.new("RGB", (8, 8)).save(path, format="PNG")


def test_blender_resume_finds_first_missing_contiguous_frame(tmp_path):
    prefix = tmp_path / "frame-"
    for frame in (1, 2, 4):
        _png(tmp_path / f"frame-{frame:04d}.png")
    assert first_missing_frame(prefix, 1, 5) == 3
    _png(tmp_path / "frame-0003.png")
    assert first_missing_frame(prefix, 1, 4) is None


def test_blender_completed_resume_requires_a_blend_file(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    _png(tmp_path / "frame-0001.png")
    blend = tmp_path / "w.blend"
    inputs = {"operation": "render_animation", "world_spec": {}, "resume": True, "end_frame": 1,
              "output_path": str(tmp_path / "frame-"), "blend_path": str(blend)}
    result = BlenderWorld().execute(inputs)
    assert not result.success and "missing or empty" in result.error
    blend.write_bytes(b"")
    assert not BlenderWorld().execute(inputs).success
    blend.write_bytes(b"blend")
    assert BlenderWorld().execute(inputs).success


def test_blender_script_errors_are_not_a_success(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    calls = []
    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", lambda command, **kwargs: calls.append(command)
                        or subprocess.CompletedProcess(command, 0, "", ""))
    result = BlenderWorld().execute({
        "operation": "render_still", "world_spec": {}, "output_path": str(tmp_path / "still.png"),
    })
    assert calls[0][calls[0].index("--python-exit-code") + 1] == "1"
    assert not result.success


def test_blender_video_path_encodes_only_a_complete_sequence(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    real_run = subprocess.run
    renders = []

    def run(command, *args, **kwargs):
        if command[0] != str(executable):
            return real_run(command, *args, **kwargs)
        renders.append(command)
        option = lambda name: command[command.index(name) + 1]
        Path(option("--blend")).write_bytes(b"blend")
        for frame in range(int(option("--start-frame")), int(option("--end-frame")) + 1):
            Image.new("RGB", (320, 240), (frame * 40, 0, 0)).save(f"{option('--output')}{frame:04d}.png")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    video = tmp_path / "clip.mp4"
    inputs = {"operation": "render_animation", "world_spec": {}, "end_frame": 3, "fps": 10,
              "width": 320, "height": 240, "output_path": str(tmp_path / "frame-"), "video_path": str(video)}
    result = BlenderWorld().execute(inputs)
    assert result.success, result.error
    assert result.data["video"] == str(video.resolve()) and video.stat().st_size > 0
    assert str(video.resolve()) in result.artifacts
    assert not BlenderWorld().execute(inputs).success and len(renders) == 1  # never overwrites
    again = BlenderWorld().execute({**inputs, "resume": True, "video_path": str(tmp_path / "again.mp4")})
    assert again.success and (tmp_path / "again.mp4").stat().st_size > 0 and len(renders) == 1
    (tmp_path / "frame-0002.png").write_bytes(b"")
    repaired = BlenderWorld().execute({**inputs, "resume": True, "video_path": str(tmp_path / "fixed.mp4")})
    assert repaired.success and len(renders) == 2 and renders[-1][renders[-1].index("--start-frame") + 1] == "2"
    (tmp_path / "frame-0002.png").write_bytes(b"")
    monkeypatch.setattr(blender_world.subprocess, "run", lambda command, *a, **k: run(command, *a, **k)
                        if command[0] != str(executable) else subprocess.CompletedProcess(command, 0, "", ""))
    broken = BlenderWorld().execute({**inputs, "resume": True, "video_path": str(tmp_path / "bad.mp4")})
    assert not broken.success and not list(tmp_path.glob("bad*.mp4"))


def test_blender_failed_or_empty_output_is_not_a_success(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    _png(tmp_path / "valid.png")
    for name, returncode, content in (("crash", 1, (tmp_path / "valid.png").read_bytes()), ("empty", 0, b"")):
        still = tmp_path / f"{name}.png"

        def run(command, **kwargs):
            Path(command[command.index("--blend") + 1]).write_bytes(b"blend")
            still.write_bytes(content)
            return subprocess.CompletedProcess(command, returncode, "", "boom")

        monkeypatch.setattr(blender_world.subprocess, "run", run)
        result = BlenderWorld().execute({"operation": "render_still", "world_spec": {}, "output_path": str(still)})
        assert not result.success, name


def test_blender_still_with_garbage_bytes_is_not_a_success(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    still = tmp_path / "still.png"

    def run(command, **kwargs):
        Path(command[command.index("--blend") + 1]).write_bytes(b"blend")
        still.write_bytes(b"not a png")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    result = BlenderWorld().execute({"operation": "render_still", "world_spec": {}, "output_path": str(still)})
    assert not result.success


def test_blender_result_names_the_assets_it_skipped(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")

    def run(command, **kwargs):
        blend = Path(command[command.index("--blend") + 1])
        blend.write_bytes(b"blend")
        blend.with_suffix(".report.json").write_text('{"missing_assets": ["gone.glb"]}', encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    result = BlenderWorld().execute({"operation": "build", "world_spec": {}, "blend_path": str(tmp_path / "w.blend")})
    assert result.success, result.error
    assert result.data["missing_assets"] == ["gone.glb"]


def test_blender_unreadable_report_does_not_undo_a_render(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")

    def run(command, **kwargs):
        blend = Path(command[command.index("--blend") + 1])
        blend.write_bytes(b"blend")
        blend.with_suffix(".report.json").write_text("not json", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    result = BlenderWorld().execute({"operation": "build", "world_spec": {}, "blend_path": str(tmp_path / "w.blend")})
    assert result.success, result.error


def test_blender_is_png_rejects_non_png_bytes(tmp_path):
    frame = tmp_path / "frame.png"
    frame.write_bytes(b"not a png")
    assert blender_world._is_png(frame) is False


def test_blender_is_png_accepts_a_real_png(tmp_path):
    frame = tmp_path / "frame.png"
    Image.new("RGB", (8, 8)).save(frame)
    assert blender_world._is_png(frame) is True


def test_blender_is_png_rejects_a_truncated_png(tmp_path):
    frame = tmp_path / "frame.png"
    Image.effect_noise((64, 64), 50).save(frame)
    data = frame.read_bytes()
    for keep in (len(data) // 2, len(data) - 12):  # cut pixel data; drop only the closing chunk
        frame.write_bytes(data[:keep])
        assert blender_world._is_png(frame) is False, keep


def test_blender_is_png_rejects_empty_and_absent_files(tmp_path):
    empty = tmp_path / "empty.png"
    empty.write_bytes(b"")
    assert blender_world._is_png(empty) is False
    assert blender_world._is_png(tmp_path / "absent.png") is False


def test_blender_animation_without_video_path_stays_png_only(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        option = lambda name: command[command.index(name) + 1]
        Path(option("--blend")).write_bytes(b"blend")
        for frame in (1, 2):
            _png(f"{option('--output')}{frame:04d}.png")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    result = BlenderWorld().execute({"operation": "render_animation", "world_spec": {}, "end_frame": 2,
                                     "output_path": str(tmp_path / "frame-")})
    assert result.success, result.error
    assert "video" not in result.data and len(calls) == 1 and not list(tmp_path.glob("*.mp4"))


def test_blender_resume_restarts_at_the_first_bad_frame(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    (tmp_path / "w.blend").write_bytes(b"blend")
    starts = []

    def run(command, **kwargs):
        option = lambda name: command[command.index(name) + 1]
        starts.append(int(option("--start-frame")))
        Path(option("--blend")).write_bytes(b"new blend")
        for frame in range(starts[-1], 4):
            _png(f"{option('--output')}{frame:04d}.png")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    inputs = {"operation": "render_animation", "world_spec": {}, "resume": True, "end_frame": 3,
              "output_path": str(tmp_path / "frame-"), "blend_path": str(tmp_path / "w.blend")}
    for frame in (1, 2, 3):
        _png(tmp_path / f"frame-{frame:04d}.png")
    whole = (tmp_path / "frame-0002.png").read_bytes()
    bad = tmp_path / "frame-0002.png"
    for content in (None, b"", b"not a png", whole[: len(whole) // 2]):
        bad.unlink() if content is None else bad.write_bytes(content)
        result = BlenderWorld().execute(inputs)
        assert result.success, result.error
        assert starts == [2], f"Blender start frames {starts} for frame 2 content {content!r}"
        assert result.data["resumed"], content
        starts.clear()
    assert BlenderWorld().execute(inputs).data["already_complete"] and not starts


def test_blender_animation_writing_an_invalid_frame_is_not_a_success(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")

    def run(command, **kwargs):
        option = lambda name: command[command.index(name) + 1]
        Path(option("--blend")).write_bytes(b"blend")
        _png(f"{option('--output')}0001.png")
        Path(f"{option('--output')}0002.png").write_bytes(b"not a png")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    result = BlenderWorld().execute({"operation": "render_animation", "world_spec": {}, "end_frame": 2,
                                     "output_path": str(tmp_path / "frame-")})
    assert not result.success and "frame-0002.png" in result.error


def test_blender_schema_file_matches_tool_inputs():
    schema = json.loads(Path("schemas/tools/blender_world.schema.json").read_text(encoding="utf-8"))
    assert set(schema["properties"]) == set(BlenderWorld.input_schema["properties"])
    jsonschema.validate({"operation": "render_animation", "video_path": "a.mp4"}, schema)
    jsonschema.validate({"operation": "render_still", "output_path": "a.png"}, schema)


def test_blender_frame_name_fills_hash_placeholder(tmp_path):
    assert blender_world._frame_paths(tmp_path / "f_##.png", 7, 7)[0].name == "f_07.png"


def test_blender_resume_recognizes_hash_placeholder_frames(tmp_path):
    _png(tmp_path / "f_01.png")
    assert first_missing_frame(tmp_path / "f_##.png", 1, 2) == 2


def test_blender_frame_name_swaps_image_extension_for_png(tmp_path):
    assert blender_world._frame_paths(tmp_path / "img_##.jpg", 7, 7)[0].name == "img_07.png"


def test_blender_frame_checks_follow_a_hash_name_with_another_extension(tmp_path):
    prefix = tmp_path / "img_##.jpg"
    _png(tmp_path / "img_01.png")
    (tmp_path / "img_02.png").write_bytes(b"not a png")
    assert first_missing_frame(prefix, 1, 2) == 2
    _png(tmp_path / "img_02.png")
    assert first_missing_frame(prefix, 1, 2) is None


def test_blender_frame_name_appends_png_to_other_suffixes(tmp_path):
    assert blender_world._frame_paths(tmp_path / "f_##.txt", 7, 7)[0].name == "f_07.txt.png"


def test_blender_animation_accepts_hash_placeholders(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    real_run = subprocess.run

    def run(command, *args, **kwargs):
        if command[0] != str(executable):
            return real_run(command, *args, **kwargs)
        Path(command[command.index("--blend") + 1]).write_bytes(b"blend")
        for frame in (1, 2):
            Image.new("RGB", (320, 240)).save(tmp_path / f"f %d_{frame:02d}.png")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    video = tmp_path / "v.mp4"
    result = BlenderWorld().execute({"operation": "render_animation", "world_spec": {}, "end_frame": 2,
                                     "output_path": str(tmp_path / "f %d_##.png"), "video_path": str(video)})
    assert result.success, result.error
    assert video.stat().st_size > 0
    assert first_missing_frame(tmp_path / "f %d_##.png", 1, 3) == 3


def test_blender_encoder_timeout_is_a_failed_result(monkeypatch, tmp_path):
    executable = tmp_path / "blender"
    executable.write_bytes(b"")
    _png(tmp_path / "frame-0001.png")
    (tmp_path / "w.blend").write_bytes(b"blend")

    def run(command, **kwargs):
        raise subprocess.TimeoutExpired(command, 900)

    monkeypatch.setattr(blender_world, "find_blender", lambda: executable)
    monkeypatch.setattr(blender_world.shutil, "which", lambda name: "ffmpeg")
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    result = BlenderWorld().execute({"operation": "render_animation", "world_spec": {}, "resume": True,
                                     "end_frame": 1, "output_path": str(tmp_path / "frame-"),
                                     "blend_path": str(tmp_path / "w.blend"),
                                     "video_path": str(tmp_path / "v.mp4")})
    assert not result.success and "MP4" in result.error


def test_blender_encoder_os_error_is_a_failed_result(monkeypatch, tmp_path):
    _png(tmp_path / "frame-0001.png")

    def run(command, **kwargs):
        raise OSError("cannot start ffmpeg")

    monkeypatch.setattr(blender_world.shutil, "which", lambda name: "ffmpeg")
    monkeypatch.setattr(blender_world.subprocess, "run", run)
    result = BlenderWorld()._finish(None, tmp_path / "v.mp4", tmp_path / "frame-", 1, 1, {})
    assert not result.success and "cannot start ffmpeg" in result.error


def test_blender_encoder_is_never_given_an_invalid_frame(monkeypatch, tmp_path):
    (tmp_path / "frame-0001.png").write_bytes(b"not a png")
    calls = []
    monkeypatch.setattr(blender_world.shutil, "which", lambda name: "ffmpeg")
    monkeypatch.setattr(blender_world.subprocess, "run", lambda command, **kwargs: calls.append(command)
                        or subprocess.CompletedProcess(command, 1, "", "boom"))
    result = BlenderWorld()._finish(None, tmp_path / "v.mp4", tmp_path / "frame-", 1, 1, {})
    assert not result.success and "Unusable frame" in result.error and not calls


def test_asset_manifest_accepts_generated_mesh_type():
    schema = json.loads(Path("schemas/artifacts/asset_manifest.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate({
        "version": "1.0",
        "assets": [{
            "id": "hero-cottage",
            "type": "3d_asset",
            "path": "assets/3d/hero-cottage.glb",
            "source_tool": "atlas_3d",
            "scene_id": "village",
        }],
    }, schema)


def test_atlas_success_downloads_glb_and_provenance(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLASCLOUD_API_KEY", "test-key")
    monkeypatch.setattr(atlas_3d.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(atlas_3d.requests, "post", lambda *args, **kwargs: _Response({"data": {"id": "pred-1"}}))

    def fake_get(url, **_kwargs):
        if "prediction/pred-1" in url:
            return _Response({"data": {"status": "completed", "files": [{
                "type": "glb", "url": "https://cdn.example/asset.glb",
            }]}})
        return _Response(content=b"glb-bytes")

    monkeypatch.setattr(atlas_3d.requests, "get", fake_get)
    output = tmp_path / "asset.glb"
    result = Atlas3D().execute({"prompt": "a weathered cottage", "output_path": str(output)})
    assert result.success, result.error
    assert output.read_bytes() == b"glb-bytes"
    provenance = json.loads(output.with_suffix(".provenance.json").read_text(encoding="utf-8"))
    assert provenance["prediction_id"] == "pred-1"
    assert provenance["model"] == "tripo-h3.1/text-to-3d"


def test_fal_success_downloads_glb_and_provenance(monkeypatch, tmp_path):
    monkeypatch.setenv("FAL_KEY", "test-key")
    monkeypatch.setattr(fal_3d.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(fal_3d.requests, "post", lambda *args, **kwargs: _Response({
        "request_id": "req-1",
        "status_url": "https://queue.example/status",
        "response_url": "https://queue.example/result",
    }))

    def fake_get(url, **_kwargs):
        if url.endswith("/status"):
            return _Response({"status": "COMPLETED"})
        if url.endswith("/result"):
            return _Response({"model_urls": {"glb": {
                "url": "https://cdn.example/asset.glb", "content_type": "model/gltf-binary",
            }}})
        return _Response(content=b"fal-glb")

    monkeypatch.setattr(fal_3d.requests, "get", fake_get)
    output = tmp_path / "fal-asset.glb"
    result = Fal3D().execute({
        "operation": "text_to_3d", "prompt": "a stone bridge", "output_path": str(output),
    })
    assert result.success, result.error
    assert output.read_bytes() == b"fal-glb"
    provenance = json.loads(output.with_suffix(".provenance.json").read_text(encoding="utf-8"))
    assert provenance["request_id"] == "req-1"
    assert provenance["provider"] == "fal"
