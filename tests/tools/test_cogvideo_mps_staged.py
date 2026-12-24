"""The MPS path is opt-in and never falls back to a full pipeline."""

from pathlib import Path

import pytest

from tools.base_tool import ToolStatus
from tools.video import cogvideo_video as provider


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.setattr(provider.CogVideoVideo, "get_status", lambda self: ToolStatus.AVAILABLE)
    monkeypatch.setattr(
        provider, "generate_local_video", lambda **kw: pytest.fail("full pipeline invoked")
    )
    return provider.CogVideoVideo()


@pytest.fixture
def options(tmp_path):
    return dict(
        prompt="lake",
        model_variant="cogvideo-2b",
        mps_staged=True,
        seed=0,
        output_path=str(tmp_path / "new" / "lake.mp4"),
    )


def test_opt_in_is_advertised_and_part_of_cache_key(tool, options):
    assert tool.input_schema["properties"]["mps_staged"]["default"] is False
    for field, value in [
        ("mps_staged", False),
        ("width", 320),
        ("height", 192),
        ("num_frames", 17),
        ("num_inference_steps", 2),
    ]:
        assert tool.cache_key(options) != tool.cache_key({**options, field: value})


def test_default_route_does_not_import_staging(tool, options, monkeypatch):
    from tools.base_tool import ToolResult

    calls = []

    def generate(**kwargs):
        calls.append(kwargs["inputs"])
        return ToolResult(success=True)

    monkeypatch.setattr(provider, "generate_local_video", generate)
    options.pop("mps_staged")
    assert tool.execute(options).success and calls == [options]


@pytest.mark.parametrize(
    "override,reason",
    [
        ({"model_variant": "cogvideo-5b"}, "cogvideo-2b"),
        ({"num_frames": 5}, "num_frames"),
        ({"num_frames": 57}, "num_frames"),
        ({"width": 719}, "width"),
        ({"height": 0}, "height"),
        ({"num_inference_steps": 0}, "num_inference_steps"),
        ({"operation": "image_to_video"}, "image_to_video"),
        ({"operation": "other"}, "text_to_video"),
        ({"mps_staged": "true"}, "boolean"),
    ],
)
def test_bad_mode_or_dimensions_do_not_load_a_model(tool, options, override, reason):
    result = tool.execute({**options, **override})
    assert not result.success and reason in result.error


def test_non_mps_does_not_silently_fall_back(tool, options, monkeypatch):
    from tools.video import _cogvideo_mps as staged

    monkeypatch.setattr(staged, "get_torch_device", lambda: "cpu")
    result = tool.execute(options)
    assert not result.success and "MPS" in result.error


def test_stages_and_provenance(tool, options, monkeypatch):
    from tools.video import _cogvideo_mps as staged

    monkeypatch.setattr(staged, "get_torch_device", lambda: "mps")
    monkeypatch.setattr(staged, "_snapshot", lambda: Path("/unused"))
    monkeypatch.setattr(
        staged, "probe_output", lambda path: {"file_size_bytes": path.stat().st_size}
    )
    calls = []

    def stage(name, folder):
        import json

        calls.append((name, folder))
        params = json.loads((folder / "job.json").read_text())
        assert params["seed"] == 0 and params["frames"] == 49 and params["steps"] == 30
        if name == "decode":
            (folder / "video.mp4").write_bytes(b"test-artifact")

    monkeypatch.setattr(staged, "_run_stage", stage)
    result = tool.execute(options)
    assert result.success, result.error
    assert [n for n, d in calls] == ["encode", "denoise", "decode"]
    assert not calls[0][1].exists()
    assert result.data["num_frames"] == 49 and result.seed == 0
    assert result.data["mps_staged"] is True and result.artifacts == [options["output_path"]]
    assert Path(result.artifacts[0]).read_bytes() == b"test-artifact"


def test_failed_worker_preserves_previous_output(tool, options, monkeypatch):
    from tools.video import _cogvideo_mps as staged

    monkeypatch.setattr(staged, "get_torch_device", lambda: "mps")
    monkeypatch.setattr(staged, "_snapshot", lambda: Path("/unused"))
    dst = Path(options["output_path"])
    dst.parent.mkdir()
    dst.write_bytes(b"old")
    calls = []

    def stage(name, folder):
        calls.append(name)
        if name == "denoise":
            raise RuntimeError("denoise failed")

    monkeypatch.setattr(staged, "_run_stage", stage)
    result = tool.execute(options)
    assert not result.success and "denoise failed" in result.error
    assert dst.read_bytes() == b"old" and calls == ["encode", "denoise"]


def test_offline_does_not_request_the_remote_tree(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from tools.video import _cogvideo_mps as staged

    def snapshot(model, **kwargs):
        assert model == "THUDM/CogVideoX-2b" and kwargs["local_files_only"] is True
        return str(tmp_path)

    monkeypatch.setitem(
        sys.modules,
        "huggingface_hub",
        SimpleNamespace(constants=SimpleNamespace(HF_HUB_OFFLINE=True), snapshot_download=snapshot),
    )
    assert staged._snapshot() == tmp_path


@pytest.mark.parametrize(
    "extra",
    [
        {"seed": True},
        {"prompt": " "},
        {"output_path": "invalid.mov"},
        {"num_frames": 0},
        {"height": 512},
        {"width": 736},
    ],
)
def test_invalid_inputs_fail_before_snapshot(tool, options, extra, monkeypatch):
    from tools.video import _cogvideo_mps as staged

    monkeypatch.setattr(staged, "get_torch_device", lambda: "mps")
    monkeypatch.setattr(
        staged, "_snapshot", lambda: pytest.fail("download attempted for invalid job")
    )
    result = tool.execute({**options, **extra})
    assert not result.success and any(k in result.error for k in extra)


def test_worker_error_is_reported_without_exposing_job(tmp_path, monkeypatch):
    from tools.video import _cogvideo_mps as staged
    from types import SimpleNamespace

    def fail(cmd, **kwargs):
        assert cmd[-2:] == ["denoise", str(tmp_path)]
        assert (
            kwargs["env"]["HF_HUB_OFFLINE"] == "1"
            and kwargs["env"]["PYTORCH_ENABLE_MPS_FALLBACK"] == "0"
        )
        assert kwargs["timeout"] > 0
        return SimpleNamespace(returncode=1, stderr="traceback text\nValueError: shape mismatch")

    monkeypatch.setattr(staged.subprocess, "run", fail)
    with pytest.raises(RuntimeError, match="denoise failed.*shape mismatch"):
        staged._run_stage("denoise", tmp_path)


def test_missing_video_cannot_replace_output(tool, options, monkeypatch):
    from tools.video import _cogvideo_mps as staged

    monkeypatch.setattr(staged, "get_torch_device", lambda: "mps")
    monkeypatch.setattr(staged, "_snapshot", lambda: Path("/unused"))
    dst = Path(options["output_path"])
    dst.parent.mkdir()
    dst.write_bytes(b"prior")
    monkeypatch.setattr(staged, "_run_stage", lambda name, folder: None)
    result = tool.execute(options)
    assert not result.success and "no video" in result.error
    assert dst.read_bytes() == b"prior" and not list(dst.parent.glob(".cogvideo-*"))


def test_repeated_block_streaming_preserves_weights_and_releases_storage(tmp_path):
    torch = pytest.importorskip("torch")
    st = pytest.importorskip("safetensors.torch")
    from tools.video import _cogvideo_mps as staged

    if not torch.backends.mps.is_available():
        pytest.skip("requires a real Apple MPS device")
    weights = tmp_path / "a.safetensors"
    matrix = torch.tensor([[1.0, 2.0], [3.0, 4.0]], dtype=torch.float16)
    st.save_file({"layer.weight": matrix}, str(weights))
    module = torch.nn.Linear(2, 2, bias=False, device="meta", dtype=torch.float16)
    staged._stream(module, "layer.", {"layer.weight": weights})
    with torch.inference_mode():
        for _ in range(2):
            x = module(torch.tensor([[2.0, 3.0]], device="mps", dtype=torch.float16))
            assert torch.equal(x.cpu(), torch.tensor([[8.0, 18.0]], dtype=torch.float16))
            assert module.weight.is_meta


def test_feed_forward_chunking_is_token_local_and_does_not_drop_tail():
    torch = pytest.importorskip("torch")
    from tools.video import _cogvideo_mps as staged

    sizes = []

    def tokenwise(x):
        sizes.append(x.shape[1])
        return x * 2 + 1

    x = torch.arange(2 * 4099 * 3).view(2, 4099, 3)
    assert torch.equal(staged._chunk_ff(tokenwise, x), x * 2 + 1)
    assert sizes == [4096, 3]


def test_tile_fence_bounds_allocator_reuse():
    from tools.video import _cogvideo_mps as staged

    events = []

    class Allocator:
        def synchronize(self):
            events.append("sync")

        def empty_cache(self):
            events.append("clear")

    finish = staged._tile_fence(Allocator())
    for _ in range(8):
        finish(None, (), None)
    assert events == (["sync"] * 4 + ["clear"]) * 2
