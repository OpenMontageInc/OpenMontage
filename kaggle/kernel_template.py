"""Kaggle kernel template (rendered by tools.graphics._kaggle_kernel).

Runs one GPU process at a time on a Kaggle T4 kernel (fp16; text encoder / VAE
offloaded to CPU so a single process fits T4 VRAM). Job parameters are baked
into the script at render time. Generated assets are written to
/kaggle/working/outputs/ and a manifest.json with provenance is written to
/kaggle/working/manifest.json.
"""

import json
import os
import sys
from pathlib import Path

KIND = "{{KIND}}"
PROMPT = """{{PROMPT}}"""
NEGATIVE_PROMPT = """{{NEGATIVE_PROMPT}}"""
WIDTH = {{WIDTH}}
HEIGHT = {{HEIGHT}}
SEED = {{SEED}}
NUM_INFERENCE_STEPS = {{NUM_INFERENCE_STEPS}}
GUIDANCE_SCALE = {{GUIDANCE_SCALE}}
MODEL = "{{MODEL}}"
DURATION_SECONDS = {{DURATION_SECONDS}}
FPS = {{FPS}}

WORK = Path("/kaggle/working")
OUTPUTS = WORK / "outputs"
OUTPUTS.mkdir(parents=True, exist_ok=True)

manifest = {
    "kind": KIND,
    "model": MODEL,
    "provider": "kaggle",
    "runtime": "kaggle-kernel",
    "gpu": "T4",
    "precision": "fp16",
    "offload": True,
    "seed": SEED,
    "items": [],
    "error": None,
}

try:
    import torch
    from diffusers import FluxPipeline, LTXPipeline
    from diffusers.utils import export_to_video

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16  # T4 has no bf16; fp16 only.

    if KIND == "image":
        if MODEL == "flux-schnell":
            pipe = FluxPipeline.from_pretrained(
                "black-forest-labs/FLUX.1-schnell", torch_dtype=dtype
            )
        else:
            pipe = FluxPipeline.from_pretrained(
                "black-forest-labs/FLUX.1-dev", torch_dtype=dtype
            )
        # One process on T4: offload heavy parts to CPU.
        pipe.enable_model_cpu_offload()
        if hasattr(pipe, "enable_attention_slicing"):
            pipe.enable_attention_slicing()
        generator = None
        if SEED is not None:
            generator = torch.Generator(device="cpu").manual_seed(SEED)
        image = pipe(
            prompt=PROMPT,
            negative_prompt=NEGATIVE_PROMPT or None,
            width=WIDTH,
            height=HEIGHT,
            num_inference_steps=NUM_INFERENCE_STEPS,
            guidance_scale=GUIDANCE_SCALE,
            generator=generator,
        ).images[0]
        out_path = OUTPUTS / f"image_{SEED if SEED is not None else 'rand'}.png"
        image.save(out_path)
        manifest["items"].append(
            {
                "kind": "image",
                "path": str(out_path),
                "width": WIDTH,
                "height": HEIGHT,
                "seed": SEED,
                "model": MODEL,
            }
        )
    elif KIND == "video":
        pipe = LTXPipeline.from_pretrained("Lightricks/LTX-2", torch_dtype=dtype)
        pipe.enable_model_cpu_offload()
        if hasattr(pipe, "enable_attention_slicing"):
            pipe.enable_attention_slicing()
        generator = None
        if SEED is not None:
            generator = torch.Generator(device="cpu").manual_seed(SEED)
        result = pipe(
            prompt=PROMPT,
            negative_prompt=NEGATIVE_PROMPT or None,
            width=WIDTH,
            height=HEIGHT,
            num_frames=int(DURATION_SECONDS * FPS),
            num_inference_steps=NUM_INFERENCE_STEPS,
            guidance_scale=GUIDANCE_SCALE,
            generator=generator,
        )
        frames = result.frames[0] if hasattr(result, "frames") else result.images
        out_path = OUTPUTS / f"video_{SEED if SEED is not None else 'rand'}.mp4"
        export_to_video(frames, str(out_path), fps=FPS)
        manifest["items"].append(
            {
                "kind": "video",
                "path": str(out_path),
                "width": WIDTH,
                "height": HEIGHT,
                "fps": FPS,
                "duration_seconds": DURATION_SECONDS,
                "seed": SEED,
                "model": MODEL,
            }
        )
    else:
        manifest["error"] = f"unknown KIND: {KIND}"

except Exception as exc:  # noqa: BLE001 — surface kernel failure verbatim
    manifest["error"] = f"{type(exc).__name__}: {exc}"
    raise
finally:
    (WORK / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

print("KAGGLE_KERNEL_DONE")
