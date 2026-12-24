"""Opt-in CogVideoX-2B inference on Apple Silicon. No GPU imports on discovery.

Each stage exits before its successor starts. Only CPU safetensors cross the
process boundary. Keep this path local to CogVideoX, not the shared loader.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from tools.base_tool import ToolResult
from tools.video._shared import COGVIDEO_VARIANTS, get_torch_device, probe_output

_VARIANT = "cogvideo-2b"
_META = COGVIDEO_VARIANTS[_VARIANT]
# Block names, sharding, temporal compression and scheduler are checkpoint-specific.
_REVISION = "1137dacfc2c9c012bed6a0793f4ecf2ca8e7ba01"
_NEGATIVE = "worst quality, low quality, blurry, distorted, watermark"


def _snapshot():
    from huggingface_hub import constants, snapshot_download

    return Path(
        snapshot_download(
            str(_META["hf_id"]),
            revision=_REVISION,
            local_files_only=constants.HF_HUB_OFFLINE,
            allow_patterns=[
                "model_index.json",
                "scheduler/*.json",
                "tokenizer/*",
                "text_encoder/*.json",
                "text_encoder/*.safetensors",
                "transformer/config.json",
                "transformer/*.safetensors",
                "vae/config.json",
                "vae/*.safetensors",
            ],
            max_workers=2,
        )
    )


def _job(inputs):
    if (
        inputs.get("model_variant") != _VARIANT
        or inputs.get("operation", "text_to_video") != "text_to_video"
    ):
        raise ValueError("mps_staged requires cogvideo-2b and text_to_video")
    if not isinstance(inputs.get("prompt"), str) or not inputs["prompt"].strip():
        raise ValueError("mps_staged requires a text prompt")
    for key in ("width", "height"):
        limit = _META["default_" + key]
        value = inputs.get(key, limit)
        if type(value) is not int or not 16 <= value <= limit or value % 16:
            raise ValueError(f"{key} must be a multiple of 16 between 16 and {limit}")
    frames = inputs.get("num_frames", _META["default_num_frames"])
    if type(frames) is not int or not 9 <= frames <= 49 or frames % 8 != 1:
        raise ValueError("num_frames must be 9, 17, 25, 33, 41 or 49 for exact VAE output")
    steps = inputs.get("num_inference_steps", 30)
    if type(steps) is not int or not 1 <= steps <= 1000:
        raise ValueError("num_inference_steps must be an integer in [1, 1000]")
    if inputs.get("seed") is not None and type(inputs["seed"]) is not int:
        raise ValueError("seed must be an integer")
    return dict(
        prompt=inputs["prompt"],
        seed=inputs.get("seed"),
        frames=frames,
        steps=steps,
        width=inputs.get("width", _META["default_width"]),
        height=inputs.get("height", _META["default_height"]),
    )


def _run_stage(name, folder):
    # Running from the repository root also works when invoked outside the checkout.
    proc = subprocess.run(
        [sys.executable, "-m", "tools.video._cogvideo_mps", name, str(folder)],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=7200,
        env={
            **os.environ,
            "HF_HUB_OFFLINE": "1",
            "PYTORCH_ENABLE_MPS_FALLBACK": "0",
            "TOKENIZERS_PARALLELISM": "false",
        },
    )
    if proc.returncode:
        detail = (proc.stderr.strip().splitlines() or ["worker exited"])[-1]
        raise RuntimeError(f"MPS {name} failed ({proc.returncode}): {detail[:400]}")


def generate_staged(inputs):
    job = _job(inputs)
    path = Path(inputs.get("output_path", "cogvideo_video_cogvideo-2b.mp4"))
    if path.suffix.lower() != ".mp4":
        raise ValueError("mps_staged requires an .mp4 output_path")
    if get_torch_device() != "mps":
        raise ValueError("mps_staged requires an available Apple MPS device")
    job["weights"] = str(_snapshot().resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".cogvideo-", dir=path.parent.resolve()) as tmp:
        folder = Path(tmp)
        (folder / "job.json").write_text(json.dumps(job), encoding="utf-8")
        for stage in ("encode", "denoise", "decode"):
            _run_stage(stage, folder)
        video = folder / "video.mp4"
        if not video.is_file() or not video.stat().st_size:
            raise RuntimeError("MPS decoder produced no video")
        info = probe_output(video)
        video.replace(path)
    return ToolResult(
        success=True,
        data={
            "provider": "cogvideo_video",
            "model_variant": _VARIANT,
            "provider_name": _META["name"],
            "mode": "local",
            "mps_staged": True,
            "prompt": job["prompt"],
            "model_id": _META["hf_id"],
            "width": job["width"],
            "height": job["height"],
            "num_frames": job["frames"],
            "fps": _META["fps"],
            "duration_seconds": job["frames"] / _META["fps"],
            "operation": "text_to_video",
            "output": str(path),
            "format": "mp4",
            "license": _META["license"],
            **info,
        },
        artifacts=[str(path)],
        seed=job["seed"],
        model=str(_META["hf_id"]),
    )


def _stream(module, prefix, files):
    """Materialise a block on demand. One fence after its last consumer, not per tensor."""
    import torch
    from safetensors import safe_open
    from contextlib import ExitStack

    keys = {k[len(prefix) :]: k for k in files if k.startswith(prefix)}
    if set(module.state_dict()) != set(keys):
        raise ValueError(f"Unexpected CogVideoX state keys for {prefix}")

    def before(block, args):
        with ExitStack() as stack:
            handles = {
                p: stack.enter_context(safe_open(str(p), framework="pt", device="cpu"))
                for p in {files[k] for k in keys.values()}
            }
            state = {
                name: handles[files[k]]
                .get_tensor(k)
                .to("mps", dtype=torch.float16, non_blocking=True)
                for name, k in keys.items()
            }
            block.load_state_dict(state, strict=True, assign=True)

    def after(block, args, out):
        torch.mps.synchronize()
        block.to_empty(device="meta")

    module.register_forward_pre_hook(before)
    module.register_forward_hook(after)


def _finite(tensor):
    import torch

    if not torch.isfinite(tensor).all().item():
        raise ArithmeticError("Non-finite CogVideoX output")
    return tensor


def _encode(job, folder, weights):
    import torch
    from transformers import T5Config, T5Tokenizer, T5EncoderModel
    from safetensors.torch import save_file

    root = weights / "text_encoder"
    index = json.loads((root / "model.safetensors.index.json").read_text(encoding="utf-8"))[
        "weight_map"
    ]
    files = {k: root / name for k, name in index.items()}
    tokenizer = T5Tokenizer.from_pretrained(str(weights / "tokenizer"), local_files_only=True)
    ids = tokenizer(
        [job["prompt"], _NEGATIVE],
        padding="max_length",
        max_length=226,
        truncation=True,
        add_special_tokens=True,
        return_tensors="pt",
    ).input_ids
    config = T5Config.from_pretrained(str(root), local_files_only=True)
    with torch.device("meta"):
        encoder = T5EncoderModel(config).eval().half()
    _stream(encoder.encoder.embed_tokens, "shared.", files)
    for i, block in enumerate(encoder.encoder.block):
        _stream(block, f"encoder.block.{i}.", files)
    _stream(encoder.encoder.final_layer_norm, "encoder.final_layer_norm.", files)
    embeddings = encoder(ids.to("mps"), return_dict=True).last_hidden_state.cpu()
    save_file(
        {"embeddings": _finite(embeddings).contiguous()}, str(folder / "embeddings.safetensors")
    )


def _pipeline(weights, **parts):
    from diffusers import CogVideoXPipeline, CogVideoXDDIMScheduler

    return CogVideoXPipeline(
        tokenizer=None,
        text_encoder=None,
        transformer=parts.get("transformer"),
        vae=parts.get("vae"),
        scheduler=CogVideoXDDIMScheduler.from_pretrained(
            str(weights / "scheduler"), local_files_only=True
        ),
    )


def _chunk_ff(forward, tokens):
    """FFNs operate independently per token. Never slice the attention context."""
    import torch

    return torch.cat([forward(part) for part in tokens.split(4096, dim=1)], dim=1)


def _denoise(job, folder, weights):
    from functools import partial

    import torch
    from diffusers import CogVideoXTransformer3DModel
    from safetensors import safe_open
    from safetensors.torch import load_file, save_file

    root = weights / "transformer"
    model = CogVideoXTransformer3DModel.from_pretrained(
        str(root),
        torch_dtype=torch.float16,
        local_files_only=True,
        use_safetensors=True,
        low_cpu_mem_usage=True,
    ).eval()
    blocks = model.transformer_blocks
    model.transformer_blocks = torch.nn.ModuleList()
    blocks.to_empty(device="meta")
    # Convert the small shell (including the sinusoidal buffer) on CPU before placement.
    model.half().to("mps")
    checkpoint = root / "diffusion_pytorch_model.safetensors"
    with safe_open(str(checkpoint), framework="pt", device="cpu") as handle:
        files = {k: checkpoint for k in handle.keys()}
    for i, block in enumerate(blocks):
        _stream(block, f"transformer_blocks.{i}.", files)
        # Only the longer profile needs the additional bound on expanded activations.
        if job["frames"] > 17:
            block.ff.forward = partial(_chunk_ff, block.ff.forward)
    model.transformer_blocks = blocks
    pipe = _pipeline(weights, transformer=model)
    pipe.set_progress_bar_config(disable=True)
    embeds = load_file(str(folder / "embeddings.safetensors"))["embeddings"].to("mps")
    generator = (
        None if job["seed"] is None else torch.Generator(device="cpu").manual_seed(job["seed"])
    )
    latent = pipe(
        prompt_embeds=embeds[:1],
        negative_prompt_embeds=embeds[1:],
        height=job["height"],
        width=job["width"],
        num_frames=job["frames"],
        num_inference_steps=job["steps"],
        generator=generator,
        output_type="latent",
    ).frames
    save_file({"latents": _finite(latent.cpu()).contiguous()}, str(folder / "latents.safetensors"))


def _tile_fence(allocator):
    # Bound queued work, but reuse same-sized allocations across adjacent tiles.
    completed = 0

    def finish_tile(module, args, out):
        nonlocal completed
        allocator.synchronize()
        completed += 1
        if completed % 4 == 0:
            allocator.empty_cache()

    return finish_tile


def _decode(job, folder, weights):
    import torch
    from diffusers import AutoencoderKLCogVideoX
    from diffusers.utils import export_to_video
    from safetensors.torch import load_file

    vae = (
        AutoencoderKLCogVideoX.from_pretrained(
            str(weights / "vae"),
            local_files_only=True,
            use_safetensors=True,
            torch_dtype=torch.float16,
        )
        .eval()
        .to("mps")
    )
    vae.enable_slicing()
    vae.enable_tiling(
        tile_sample_min_width=120,
        tile_sample_min_height=96,
        tile_overlap_factor_height=1 / 6,
        tile_overlap_factor_width=0.2,
    )

    vae.decoder.register_forward_hook(_tile_fence(torch.mps))
    pipe = _pipeline(weights, vae=vae)
    latent = load_file(str(folder / "latents.safetensors"))["latents"]
    video = _finite(pipe.decode_latents(latent.to("mps")))
    if tuple(video.shape) != (1, 3, job["frames"], job["height"], job["width"]):
        raise ValueError(f"Unexpected decoded video shape: {tuple(video.shape)}")
    frames = pipe.video_processor.postprocess_video(video=video, output_type="pil")[0]
    export_to_video(frames, str(folder / "video.mp4"), fps=_META["fps"])


if __name__ == "__main__":
    import torch

    stage, directory = sys.argv[1:]
    work = Path(directory)
    job = json.loads((work / "job.json").read_text(encoding="utf-8"))
    torch.mps.set_per_process_memory_fraction(0.5)
    with torch.inference_mode():
        {"encode": _encode, "denoise": _denoise, "decode": _decode}[stage](
            job, work, Path(job["weights"])
        )
