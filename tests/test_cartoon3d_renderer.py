"""Tests for tools/video/cartoon3d_renderer.py (2-Tier QA, rig tuples, REMOTION_TMP, fallback, concat)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw

from tools.tool_registry import registry


def _valid_scene_spec() -> dict[str, Any]:
    return {
        "comp": "DioramaShort",
        "durationInFrames": 150,
        "fps": 30,
        "camera": {"position": [0, 2.0, 5.8], "fov": 42, "center": [0.44, 0.44]},
        "layers": {
            "background": {"primitive": "backdrop"},
            "midground": {"primitive": "arch"},
            "foreground": {"primitive": "none"},
        },
        "hero_prop": {"type": "box", "color": "#f97316", "position": [-1.25, -0.35, 0.5], "scale": 0.85},
        "beats": [{"start_sec": 0.0, "end_sec": 2.5, "action": "talk"}],
    }


def _make_png(path: Path, mode: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode == "black":
        img = Image.new("RGB", (64, 64), (0, 0, 0))
    elif mode == "flat_grey":
        img = Image.new("RGB", (64, 64), (128, 128, 128))
    elif mode == "textured":
        img = Image.new("RGB", (64, 64), (20, 20, 20))
        draw = ImageDraw.Draw(img)
        for y in range(64):
            for x in range(64):
                val = ((x * 7 + y * 13) % 240) + 10
                img.putpixel((x, y), (val, (val + 60) % 255, (val + 120) % 255))
        draw.rectangle([8, 8, 32, 32], fill=(250, 220, 40))
    else:
        raise ValueError(mode)
    img.save(path)
    return path


class TestTier1StaticQA:
    def test_valid_spec_passes(self) -> None:
        from tools.video.cartoon3d_renderer import validate_scene_spec_static

        assert validate_scene_spec_static(_valid_scene_spec()) == []

    def test_catches_missing_layer(self) -> None:
        from tools.video.cartoon3d_renderer import validate_scene_spec_static

        spec = _valid_scene_spec()
        del spec["layers"]["foreground"]
        issues = validate_scene_spec_static(spec)
        assert any("foreground" in issue.lower() or "layer" in issue.lower() for issue in issues)

    def test_catches_missing_hero_prop(self) -> None:
        from tools.video.cartoon3d_renderer import validate_scene_spec_static

        spec = _valid_scene_spec()
        del spec["hero_prop"]
        issues = validate_scene_spec_static(spec)
        assert any("hero_prop" in issue.lower() for issue in issues)

    def test_catches_empty_beats(self) -> None:
        from tools.video.cartoon3d_renderer import validate_scene_spec_static

        spec = _valid_scene_spec()
        spec["beats"] = []
        issues = validate_scene_spec_static(spec)
        assert any("beats" in issue.lower() for issue in issues)

    @pytest.mark.parametrize("center", [[0.92, 0.44], [0.44, 0.85], [0.01, 0.44], [0.44, 0.02]])
    def test_catches_out_of_safe_zone_camera_center(self, center: list[float]) -> None:
        from tools.video.cartoon3d_renderer import validate_scene_spec_static

        spec = _valid_scene_spec()
        spec["camera"]["center"] = center
        issues = validate_scene_spec_static(spec)
        assert any("camera.center" in issue.lower() or "safe" in issue.lower() for issue in issues)


class TestTier2PixelQA:
    def test_black_image_triggers_swangle_fallback(self, tmp_path: Path) -> None:
        from tools.video.cartoon3d_renderer import evaluate_still_image_qa

        png = _make_png(tmp_path / "black.png", "black")
        qa = evaluate_still_image_qa(png)
        assert qa["mean_luma"] < 5.0
        assert qa["needs_swangle_fallback"] is True
        assert qa["passed"] is False

    def test_flat_grey_image_fails_contrast_and_flat_ratio(self, tmp_path: Path) -> None:
        from tools.video.cartoon3d_renderer import evaluate_still_image_qa

        png = _make_png(tmp_path / "flat.png", "flat_grey")
        qa = evaluate_still_image_qa(png)
        assert qa["needs_swangle_fallback"] is False
        assert qa["luma_contrast"] < 20.0
        assert qa["flat_area_ratio"] > 0.65
        assert qa["passed"] is False

    def test_textured_high_contrast_image_passes(self, tmp_path: Path) -> None:
        from tools.video.cartoon3d_renderer import evaluate_still_image_qa

        png = _make_png(tmp_path / "good.png", "textured")
        qa = evaluate_still_image_qa(png)
        assert qa["mean_luma"] >= 5.0
        assert qa["luma_contrast"] >= 20.0
        assert qa["flat_area_ratio"] <= 0.65
        assert qa["needs_swangle_fallback"] is False
        assert qa["passed"] is True


class TestWordsToRigTuples:
    def test_converts_scene_relative_and_emphasizes_punctuation(self) -> None:
        from tools.video.cartoon3d_renderer import words_to_rig_tuples

        words = [
            {"word": "Xin", "start_sec": 2.0, "end_sec": 2.2},
            {"word": "chào!", "start_sec": 2.3, "end_sec": 2.7},
            {"word": "Quá", "start_sec": 1.0, "end_sec": 1.3},  # before scene_start_sec
        ]
        tuples = words_to_rig_tuples(words, fps=30, scene_start_sec=2.0)
        assert len(tuples) == 2
        f0, l0, s0 = tuples[0]
        f1, l1, s1 = tuples[1]
        assert f0 == 0
        assert l0 == 6
        assert f1 == 9
        assert l1 == 12
        assert s1 > s0


class TestRemotionTmpIsolationAndFallback:
    def test_remotion_tmp_isolated_and_cleaned_up_on_exception(self, tmp_path: Path) -> None:
        from tools.video.cartoon3d_renderer import Cartoon3DRenderer

        work_dir = tmp_path / "work"
        out_png = tmp_path / "out" / "still.png"
        seen_envs: list[dict[str, str]] = []

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            env = kwargs.get("env") or {}
            seen_envs.append(dict(env))
            raise RuntimeError("boom during render")

        tool = Cartoon3DRenderer()
        with patch("tools.video.cartoon3d_renderer.subprocess.run", side_effect=fake_run):
            result = tool.execute(
                {
                    "mode": "still_preview",
                    "scene_spec": _valid_scene_spec(),
                    "output_path": str(out_png),
                    "work_dir": str(work_dir),
                }
            )

        assert result.success is False
        assert len(seen_envs) == 1
        expected_tmp = str((work_dir / "_remotion_tmp").resolve())
        assert seen_envs[0]["REMOTION_TMP"] == expected_tmp
        assert seen_envs[0]["TMP"] == expected_tmp
        assert seen_envs[0]["TEMP"] == expected_tmp
        assert not (work_dir / "_remotion_tmp").exists()

    def test_angle_to_swangle_fallback_on_black_render(self, tmp_path: Path) -> None:
        from tools.video.cartoon3d_renderer import Cartoon3DRenderer

        work_dir = tmp_path / "work"
        out_mp4 = tmp_path / "out" / "scene1.mp4"
        gl_calls: list[str] = []

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            cmd_str = [str(c) for c in cmd]
            if "--gl" in cmd_str:
                gl_val = cmd_str[cmd_str.index("--gl") + 1]
                gl_calls.append(gl_val)
                out_path = Path(cmd_str[cmd_str.index("--out") + 1])
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(b"fake-mp4")
            elif Path(cmd_str[0]).name.startswith("ffmpeg"):
                # Mid-frame extract: write black on first pass (angle), textured on second (swangle)
                probe_png = Path(cmd_str[-1])
                mode = "black" if len(gl_calls) == 1 else "textured"
                _make_png(probe_png, mode)
            return subprocess.CompletedProcess(cmd, 0, stdout='{"status":"ok"}', stderr="")

        tool = Cartoon3DRenderer()
        with patch("tools.video.cartoon3d_renderer.subprocess.run", side_effect=fake_run):
            result = tool.execute(
                {
                    "mode": "render_scene",
                    "scene_spec": _valid_scene_spec(),
                    "output_path": str(out_mp4),
                    "work_dir": str(work_dir),
                    "gl": "angle",
                }
            )

        assert result.success is True
        assert gl_calls == ["angle", "swangle"]
        assert result.data["gl_backend_used"] == "swangle"
        assert result.data["gl_fallback_used"] is True
        assert result.cost_usd == 0.0
        assert "compute_duration_sec" in result.data


class TestConcatScenesSafe:
    def test_identical_streams_use_copy(self, tmp_path: Path) -> None:
        from tools.video.cartoon3d_renderer import concat_scenes_safe

        c1 = tmp_path / "c1.mp4"
        c2 = tmp_path / "c2.mp4"
        c1.write_bytes(b"1")
        c2.write_bytes(b"2")
        out = tmp_path / "final.mp4"

        probe_payload = json.dumps(
            {
                "streams": [
                    {
                        "codec_name": "h264",
                        "pix_fmt": "yuv420p",
                        "width": 1080,
                        "height": 1920,
                        "r_frame_rate": "30/1",
                        "profile": "High",
                    }
                ]
            }
        )
        ffmpeg_cmds: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            cmd_str = [str(c) for c in cmd]
            if Path(cmd_str[0]).name.startswith("ffprobe"):
                return subprocess.CompletedProcess(cmd, 0, stdout=probe_payload, stderr="")
            ffmpeg_cmds.append(cmd_str)
            out.write_bytes(b"merged")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("tools.video.cartoon3d_renderer.subprocess.run", side_effect=fake_run):
            res = concat_scenes_safe([c1, c2], out)

        assert res["method"] == "copy"
        assert res["stream_parity"] is True
        assert len(ffmpeg_cmds) == 1
        assert "-c:v" in ffmpeg_cmds[0]
        assert ffmpeg_cmds[0][ffmpeg_cmds[0].index("-c:v") + 1] == "copy"

    def test_mismatched_streams_reencode_x264_yuv420p(self, tmp_path: Path) -> None:
        from tools.video.cartoon3d_renderer import concat_scenes_safe

        c1 = tmp_path / "c1.mp4"
        c2 = tmp_path / "c2.mp4"
        c1.write_bytes(b"1")
        c2.write_bytes(b"2")
        out = tmp_path / "final.mp4"

        probes = [
            json.dumps(
                {
                    "streams": [
                        {
                            "codec_name": "h264",
                            "pix_fmt": "yuv420p",
                            "width": 1080,
                            "height": 1920,
                            "r_frame_rate": "30/1",
                            "profile": "High",
                        }
                    ]
                }
            ),
            json.dumps(
                {
                    "streams": [
                        {
                            "codec_name": "h264",
                            "pix_fmt": "yuv444p",
                            "width": 1080,
                            "height": 1920,
                            "r_frame_rate": "30/1",
                            "profile": "Main",
                        }
                    ]
                }
            ),
        ]
        ffmpeg_cmds: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            cmd_str = [str(c) for c in cmd]
            if Path(cmd_str[0]).name.startswith("ffprobe"):
                return subprocess.CompletedProcess(cmd, 0, stdout=probes.pop(0), stderr="")
            ffmpeg_cmds.append(cmd_str)
            out.write_bytes(b"reencoded")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("tools.video.cartoon3d_renderer.subprocess.run", side_effect=fake_run):
            res = concat_scenes_safe([c1, c2], out)

        assert res["method"] == "reencode_x264"
        assert res["stream_parity"] is False
        assert len(ffmpeg_cmds) == 1
        assert ffmpeg_cmds[0][ffmpeg_cmds[0].index("-c:v") + 1] == "libx264"
        assert ffmpeg_cmds[0][ffmpeg_cmds[0].index("-pix_fmt") + 1] == "yuv420p"


def _make_valid_story_spec() -> dict[str, Any]:
    return {
        "comp": "StoryShort3D",
        "fps": 30,
        "durationInFrames": 300,
        "styleMode": "painted",
        "cast": {
            "minh": {"id": "minh", "name": "Ông Minh", "hat": "rail_cap"},
        },
        "shots": [
            {
                "id": "sh01",
                "start_sec": 0.0,
                "end_sec": 5.0,
                "worldPreset": "railway_station",
                "lightingPreset": "storm_night",
                "camera": {
                    "from": [0, 1.8, 6.0],
                    "to": [0, 1.7, 4.8],
                    "lookFrom": [0, 1.2, 0],
                    "lookTo": [0, 1.2, 0],
                    "safeCenter": [0.44, 0.44],
                },
                "actors": [
                    {
                        "castId": "minh",
                        "position": [0, 0, 0],
                        "rotationY": 0,
                        "action": "talk",
                        "expression": "serious",
                    }
                ],
            },
            {
                "id": "sh02",
                "start_sec": 5.0,
                "end_sec": 10.0,
                "worldPreset": "train_cabin",
                "lightingPreset": "cabin_warm",
                "camera": {
                    "from": [0, 1.4, 4.0],
                    "to": [0, 1.4, 1.0],
                    "lookFrom": [0, 1.1, -2.0],
                    "lookTo": [0, 1.1, -3.5],
                    "safeCenter": [0.44, 0.44],
                },
                "actors": [],
            },
        ],
        "vfxEvents": [],
        "captions": {"enabled": True, "words": []},
    }


def _write_textured_png(path: Path) -> None:
    img = Image.new("RGB", (120, 120), (30, 40, 60))
    for y in range(120):
        for x in range(120):
            img.putpixel((x, y), ((x * 7) % 255, (y * 5) % 255, ((x + y) * 3) % 255))
    img.save(path)


class TestStoryStaticQA:
    def test_validate_story_spec_passes_valid_multi_shot(self) -> None:
        from tools.video.cartoon3d_renderer import validate_story_spec_static

        assert validate_story_spec_static(_make_valid_story_spec()) == []

    def test_validate_story_spec_catches_overlap_gap_and_missing_cast_id(self) -> None:
        from tools.video.cartoon3d_renderer import validate_story_spec_static

        bad = _make_valid_story_spec()
        bad["shots"][1]["start_sec"] = 4.5  # overlaps sh01
        bad["shots"][0]["actors"][0]["castId"] = "ghost"
        issues = validate_story_spec_static(bad)
        assert any("sh02" in i or "overlap" in i.lower() for i in issues)
        assert any("ghost" in i for i in issues)

        gapped = _make_valid_story_spec()
        gapped["shots"][1]["start_sec"] = 5.4  # 0.4s gap > 0.05s
        gap_issues = validate_story_spec_static(gapped)
        assert any("gap" in i.lower() or "sh02" in i for i in gap_issues)

    def test_words_to_rig_tuples_handles_punctuation_and_zero_duration_tokens(self) -> None:
        from tools.video.cartoon3d_renderer import words_to_rig_tuples

        tuples = words_to_rig_tuples(
            [
                {"word": "...", "start_sec": 1.0, "end_sec": 1.0},
                {"word": "11:00", "start_sec": 1.2, "end_sec": 1.2},
            ],
            fps=30,
            scene_start_sec=0.0,
        )
        assert len(tuples) == 2
        for start_f, len_f, stress in tuples:
            assert start_f >= 0
            assert len_f >= 1
            assert 0.0 <= stress <= 2.0


class TestRenderStoryPreflightNoSwangle:
    def test_render_story_fails_fast_on_angle_black_preflight_without_swangle_and_cleans_tmp(
        self, tmp_path: Path
    ) -> None:
        from tools.video.cartoon3d_renderer import Cartoon3DRenderer

        out = tmp_path / "story.mp4"
        work_dir = tmp_path / "work"
        gl_calls: list[str] = []

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            cmd_str = [str(c) for c in cmd]
            gl_val = cmd_str[cmd_str.index("--gl") + 1]
            gl_calls.append(gl_val)
            out_file = Path(cmd_str[cmd_str.index("--out") + 1])
            out_file.parent.mkdir(parents=True, exist_ok=True)
            # Black preflight frame on angle
            Image.new("RGB", (64, 64), (0, 0, 0)).save(out_file)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("tools.video.cartoon3d_renderer.subprocess.run", side_effect=fake_run):
            res = Cartoon3DRenderer().execute(
                {
                    "mode": "render_story",
                    "story_spec": _make_valid_story_spec(),
                    "output_path": str(out),
                    "work_dir": str(work_dir),
                    "gl": "angle",
                }
            )

        assert res.success is False
        assert "swangle" not in gl_calls
        assert gl_calls == ["angle"]
        assert "preflight" in (res.error or "").lower() or "gpu" in (res.error or "").lower()
        assert not (work_dir / "_remotion_tmp").exists()

    def test_render_story_succeeds_with_3point_qa_and_audio_mux(self, tmp_path: Path) -> None:
        from tools.video.cartoon3d_renderer import Cartoon3DRenderer

        out = tmp_path / "final.mp4"
        work_dir = tmp_path / "work"
        audio = tmp_path / "mix.m4a"
        audio.write_bytes(b"fake-aac")
        ffmpeg_calls: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            cmd_str = [str(c) for c in cmd]
            exe = Path(cmd_str[0]).name.lower()
            if exe.startswith("node"):
                out_file = Path(cmd_str[cmd_str.index("--out") + 1])
                out_file.parent.mkdir(parents=True, exist_ok=True)
                if "--still-frame" in cmd_str:
                    _write_textured_png(out_file)
                else:
                    out_file.write_bytes(b"video-only-mp4")
            elif exe.startswith("ffmpeg"):
                ffmpeg_calls.append(cmd_str)
                target = Path(cmd_str[-1])
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.suffix == ".png":
                    _write_textured_png(target)
                else:
                    target.write_bytes(b"muxed-final-mp4")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("tools.video.cartoon3d_renderer.subprocess.run", side_effect=fake_run):
            res = Cartoon3DRenderer().execute(
                {
                    "mode": "render_story",
                    "story_spec": _make_valid_story_spec(),
                    "audio_path": str(audio),
                    "output_path": str(out),
                    "work_dir": str(work_dir),
                    "gl": "angle",
                }
            )

        assert res.success is True, res.error
        assert out.is_file()
        assert res.data["gl_backend_used"] == "angle"
        assert len(res.data["qa_probes"]) == 3
        assert any("-c:v" in c and "copy" in c for c in ffmpeg_calls)
        assert not (work_dir / "_remotion_tmp").exists()


class TestStoryStillSheet:
    def test_story_still_sheet_renders_per_shot_stills_and_builds_contact_sheet(
        self, tmp_path: Path
    ) -> None:
        from tools.video.cartoon3d_renderer import Cartoon3DRenderer

        sheet_out = tmp_path / "stills" / "contact_sheet.png"
        work_dir = tmp_path / "work"

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            cmd_str = [str(c) for c in cmd]
            out_file = Path(cmd_str[cmd_str.index("--out") + 1])
            out_file.parent.mkdir(parents=True, exist_ok=True)
            _write_textured_png(out_file)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("tools.video.cartoon3d_renderer.subprocess.run", side_effect=fake_run):
            res = Cartoon3DRenderer().execute(
                {
                    "mode": "story_still_sheet",
                    "story_spec": _make_valid_story_spec(),
                    "output_path": str(sheet_out),
                    "work_dir": str(work_dir),
                    "gl": "angle",
                }
            )

        assert res.success is True, res.error
        assert sheet_out.is_file()
        assert len(res.data["shots"]) == 2
        assert not (work_dir / "_remotion_tmp").exists()


def test_registered_in_tool_registry_under_video_post() -> None:
    registry.clear()
    registry.discover()
    tool = registry._tools.get("cartoon3d_renderer")
    assert tool is not None
    assert tool.capability == "video_post"
    assert tool.provider == "remotion_threejs"


def _build_minimal_glb_bytes(gltf_json: dict[str, Any], bin_size: int = 128) -> bytes:
    import struct

    json_raw = json.dumps(gltf_json, separators=(",", ":")).encode("utf-8")
    pad = (4 - (len(json_raw) % 4)) % 4
    json_chunk = json_raw + b" " * pad
    bin_pad = (4 - (bin_size % 4)) % 4
    bin_chunk = b"\x00" * (bin_size + bin_pad)
    total_len = 12 + 8 + len(json_chunk) + 8 + len(bin_chunk)
    return (
        struct.pack("<III", 0x46546C67, 2, total_len)
        + struct.pack("<II", len(json_chunk), 0x4E4F534A)
        + json_chunk
        + struct.pack("<II", len(bin_chunk), 0x004E4942)
        + bin_chunk
    )


class TestV3CatalogAndGlbGuardrails:
    def test_valid_shot_props_pass_static_qa(self) -> None:
        from tools.video.cartoon3d_renderer import validate_story_spec_static

        spec = _make_valid_story_spec()
        spec["shots"][0]["props"] = [
            {"assetId": "tree_pine", "position": [2.0, 0.0, -4.0]}
        ]
        assert validate_story_spec_static(spec) == []

    def test_unknown_asset_id_and_glb_path_traversal_fail_fast(self) -> None:
        from tools.video.cartoon3d_renderer import validate_story_spec_static

        spec = _make_valid_story_spec()
        spec["shots"][0]["props"] = [
            {"assetId": "spaceship_99", "position": [0, 0, 0]},
            {"assetId": "tree_pine", "position": [1, 0, 0], "glbOverride": "../../secret.glb"},
        ]
        issues = validate_story_spec_static(spec)
        assert any("spaceship_99" in i for i in issues)
        assert any("glbOverride" in i or "traversal" in i.lower() or "secret.glb" in i for i in issues)

    def test_inspect_glb_budget_counts_indexed_and_non_indexed_primitives(
        self, tmp_path: Path
    ) -> None:
        from tools.video.cartoon3d_renderer import inspect_glb_budget

        indexed_glb = tmp_path / "indexed.glb"
        indexed_glb.write_bytes(
            _build_minimal_glb_bytes(
                {
                    "asset": {"version": "2.0"},
                    "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
                    "accessors": [{"count": 8}, {"count": 36}],
                }
            )
        )
        res1 = inspect_glb_budget(indexed_glb)
        assert res1["ok"] is True
        assert res1["triangles"] == 12

        non_indexed_glb = tmp_path / "non_indexed.glb"
        non_indexed_glb.write_bytes(
            _build_minimal_glb_bytes(
                {
                    "asset": {"version": "2.0"},
                    "meshes": [
                        {
                            "primitives": [
                                {"attributes": {"POSITION": 0}},
                                {"attributes": {"POSITION": 1}},
                            ]
                        }
                    ],
                    "accessors": [{"count": 9}, {"count": 9}],
                }
            )
        )
        res2 = inspect_glb_budget(non_indexed_glb)
        assert res2["ok"] is True
        assert res2["triangles"] == 6

        bad_glb = tmp_path / "bad.glb"
        bad_glb.write_bytes(b"not-a-glb")
        res3 = inspect_glb_budget(bad_glb)
        assert res3["ok"] is False

    def test_oversized_glb_falls_back_when_procedural_builder_exists_and_fails_fast_when_glb_only(
        self, tmp_path: Path
    ) -> None:
        from tools.video.cartoon3d_renderer import validate_story_spec_static

        composer = tmp_path / "composer"
        lib_dir = composer / "src" / "engine" / "library"
        glb_dir = composer / "public" / "assets" / "glb"
        lib_dir.mkdir(parents=True)
        glb_dir.mkdir(parents=True)

        big_glb = _build_minimal_glb_bytes(
            {
                "asset": {"version": "2.0"},
                "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
                "accessors": [{"count": 9}],
            },
            bin_size=3_200_000,
        )
        (glb_dir / "big_hybrid.glb").write_bytes(big_glb)
        (glb_dir / "big_only.glb").write_bytes(big_glb)

        (lib_dir / "catalog.json").write_text(
            json.dumps(
                [
                    {
                        "id": "tree_pine",
                        "category": "foliage",
                        "tags": [],
                        "defaultHeightM": 7.0,
                        "source": "glb",
                        "builderId": "tree_pine",
                        "glbFile": "big_hybrid.glb",
                        "animated": True,
                        "maxTriangles": 30000,
                    },
                    {
                        "id": "hero_statue",
                        "category": "prop",
                        "tags": [],
                        "defaultHeightM": 2.0,
                        "source": "glb",
                        "builderId": None,
                        "glbFile": "big_only.glb",
                        "animated": False,
                        "maxTriangles": 30000,
                    },
                ]
            ),
            encoding="utf-8",
        )

        spec_hybrid = _make_valid_story_spec()
        spec_hybrid["shots"][0]["props"] = [{"assetId": "tree_pine", "position": [0, 0, 0]}]
        warnings: list[str] = []
        disabled: set[str] = set()
        issues_hybrid = validate_story_spec_static(
            spec_hybrid,
            composer_dir=composer,
            warnings_out=warnings,
            disabled_glb_ids_out=disabled,
        )
        assert issues_hybrid == []
        assert "tree_pine" in disabled
        assert len(warnings) == 1

        spec_only = _make_valid_story_spec()
        spec_only["shots"][0]["props"] = [{"assetId": "hero_statue", "position": [0, 0, 0]}]
        issues_only = validate_story_spec_static(spec_only, composer_dir=composer)
        assert len(issues_only) == 1
        assert "hero_statue" in issues_only[0]

    def test_glb_override_up_to_30000_tris_passes_and_warnings_surface_on_success(
        self, tmp_path: Path
    ) -> None:
        from tools.video.cartoon3d_renderer import Cartoon3DRenderer, validate_story_spec_static

        composer = tmp_path / "composer"
        lib_dir = composer / "src" / "engine" / "library"
        glb_dir = composer / "public" / "assets" / "glb"
        lib_dir.mkdir(parents=True)
        glb_dir.mkdir(parents=True)

        # 5,000-tri GLB override on tree_pine (whose procedural maxTriangles is 1200)
        ok_glb = _build_minimal_glb_bytes(
            {
                "asset": {"version": "2.0"},
                "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
                "accessors": [{"count": 15000}],
            }
        )
        (glb_dir / "pine_5k.glb").write_bytes(ok_glb)
        big_glb = _build_minimal_glb_bytes(
            {
                "asset": {"version": "2.0"},
                "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
                "accessors": [{"count": 9}],
            },
            bin_size=3_200_000,
        )
        (glb_dir / "big_pine.glb").write_bytes(big_glb)
        (lib_dir / "catalog.json").write_text(
            json.dumps(
                [
                    {
                        "id": "tree_pine",
                        "category": "foliage",
                        "tags": [],
                        "defaultHeightM": 7.0,
                        "source": "procedural",
                        "builderId": "tree_pine",
                        "glbFile": None,
                        "animated": True,
                        "maxTriangles": 1200,
                    }
                ]
            ),
            encoding="utf-8",
        )

        spec_ok = _make_valid_story_spec()
        spec_ok["shots"][0]["props"] = [
            {"assetId": "tree_pine", "position": [0, 0, 0], "glbOverride": "pine_5k.glb"}
        ]
        warnings_ok: list[str] = []
        assert validate_story_spec_static(spec_ok, composer_dir=composer, warnings_out=warnings_ok) == []
        assert warnings_ok == []

        spec_warn = _make_valid_story_spec()
        spec_warn["shots"][0]["props"] = [
            {"assetId": "tree_pine", "position": [0, 0, 0], "glbOverride": "big_pine.glb"}
        ]
        sheet_out = tmp_path / "stills" / "contact_sheet.png"

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            cmd_str = [str(c) for c in cmd]
            out_file = Path(cmd_str[cmd_str.index("--out") + 1])
            out_file.parent.mkdir(parents=True, exist_ok=True)
            _write_textured_png(out_file)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with patch("tools.video.cartoon3d_renderer.subprocess.run", side_effect=fake_run):
            res = Cartoon3DRenderer().execute(
                {
                    "mode": "story_still_sheet",
                    "story_spec": spec_warn,
                    "output_path": str(sheet_out),
                    "work_dir": str(tmp_path / "work"),
                    "composer_dir": str(composer),
                    "gl": "angle",
                }
            )
        assert res.success is True
        assert len(res.data.get("tier1_warnings") or []) == 1
