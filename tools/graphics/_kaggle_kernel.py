"""Render Kaggle kernel scripts from the shared template (kaggle/kernel_template.py).

The kernel runs one GPU process at a time on Kaggle T4s (fp16, CPU offload as
needed), accepts prompts through environment variables, writes generated files to
``/kaggle/working/outputs/`` and a ``manifest.json`` describing provenance.
"""

from __future__ import annotations

from pathlib import Path

TEMPLATE_PATH = Path(__file__).resolve().parent.parent.parent / "kaggle" / "kernel_template.py"


def _load_template() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def render_kernel(
    *,
    kind: str,
    prompt: str,
    negative_prompt: str = "",
    width: int = 1024,
    height: int = 768,
    seed: int | None = None,
    num_inference_steps: int = 28,
    guidance_scale: float = 3.5,
    model: str = "flux-dev",
    duration_seconds: int = 5,
    fps: int = 24,
) -> str:
    """Render the kernel script with the job parameters substituted in."""
    template = _load_template()
    rendered = (
        template.replace("{{KIND}}", kind)
        .replace("{{PROMPT}}", prompt)
        .replace("{{NEGATIVE_PROMPT}}", negative_prompt)
        .replace("{{WIDTH}}", str(width))
        .replace("{{HEIGHT}}", str(height))
        .replace("{{SEED}}", "None" if seed is None else str(seed))
        .replace("{{NUM_INFERENCE_STEPS}}", str(num_inference_steps))
        .replace("{{GUIDANCE_SCALE}}", str(guidance_scale))
        .replace("{{MODEL}}", model)
        .replace("{{DURATION_SECONDS}}", str(duration_seconds))
        .replace("{{FPS}}", str(fps))
    )
    return rendered
