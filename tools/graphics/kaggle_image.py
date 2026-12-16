"""Kaggle-batch FLUX image generation via Kaggle kernels (2xT4, fp16).

Real path: write a kernel from ``kaggle/kernel_template.py``, push it to Kaggle,
poll status, download the produced image(s).  Mock path (offline tests) writes a
placeholder PNG and marks metadata ``mock: true`` — never a silent stock
substitution.  Without credentials and without ``mock=True`` the tool fails with
a clear error.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.graphics._kaggle_bridge import (
    DEFAULT_POLL_INTERVAL_SECONDS,
    DEFAULT_POLL_TIMEOUT_SECONDS,
    KaggleBridgeError,
    make_mock_image,
    mock_enabled,
    require_credentials,
    run_kaggle_job,
    status_for_inputs,
    write_json_file,
    write_text_file,
)

# Учёт квоты: путь журнала можно переопределить inputs-ом (P0.7).
KAGGLE_IMAGE_KERNEL_NAME = "om-kaggle-flux-image"


def _quota_log(inputs: dict[str, Any]):
    """Путь журнала квоты из inputs (None = путь по умолчанию logs/kaggle_usage.jsonl)."""
    from pathlib import Path as _Path

    value = inputs.get("quota_log_path")
    return _Path(value) if value else None


class KaggleImage(BaseTool):
    name = "kaggle_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "image_generation"
    provider = "kaggle"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["env:KAGGLE_USERNAME", "env:KAGGLE_KEY"]
    install_instructions = (
        "Kaggle GPU batch is not configured. Set KAGGLE_USERNAME and KAGGLE_KEY "
        "(API token from https://www.kaggle.com/account) and install the kaggle "
        "CLI (pip install kaggle). For offline tests pass mock=True or set "
        "OPENMONTAGE_KAGGLE_MOCK=1."
    )
    agent_skills = ["flux-best-practices", "bfl-api"]

    capabilities = ["generate_image", "text_to_image"]
    supports = {
        "negative_prompt": True,
        "seed": True,
        "custom_size": True,
        "offline": False,
        "native_audio": False,
        "self_hosted_cloud": True,
    }
    best_for = ["batch FLUX image generation on Kaggle GPU (2xT4, fp16)"]
    not_good_for = ["zero-key local workflows, real-time generation"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string"},
            "negative_prompt": {"type": "string", "default": ""},
            "width": {"type": "integer", "default": 1024},
            "height": {"type": "integer", "default": 1024},
            "seed": {"type": "integer"},
            "num_inference_steps": {"type": "integer", "default": 28},
            "guidance_scale": {"type": "number", "default": 3.5},
            "model": {
                "type": "string",
                "enum": ["flux-dev", "flux-schnell"],
                "default": "flux-dev",
            },
            "output_path": {"type": "string"},
            "mock": {"type": "boolean", "default": False},
            "poll_timeout_seconds": {"type": "integer", "default": DEFAULT_POLL_TIMEOUT_SECONDS},
            "poll_interval_seconds": {"type": "integer", "default": DEFAULT_POLL_INTERVAL_SECONDS},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=500, network_required=True
    )
    retry_policy = RetryPolicy(max_retries=0, backoff_seconds=10.0, retryable_errors=[])
    idempotency_key_fields = ["prompt", "width", "height", "seed", "model", "negative_prompt"]
    side_effects = [
        "writes image file to output_path",
        "pushes a Kaggle kernel and polls its status",
        "downloads kernel output files",
    ]
    user_visible_verification = ["Inspect generated image for prompt adherence and quality"]

    def get_status(self) -> ToolStatus:
        # Without inputs we cannot know mock intent; report configured-only.
        return (
            ToolStatus.AVAILABLE
            if (self._configured() or os.environ.get("OPENMONTAGE_KAGGLE_MOCK") == "1")
            else ToolStatus.UNAVAILABLE
        )

    def _configured(self) -> bool:
        from tools.graphics._kaggle_bridge import kaggle_configured, kaggle_cli_available

        return kaggle_configured() and kaggle_cli_available()

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        # Kaggle GPU time is metered by Kaggle, not by OpenMontage; report 0 direct
        # cost and let the user's Kaggle quota govern.
        return 0.0

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return float(inputs.get("poll_timeout_seconds", DEFAULT_POLL_TIMEOUT_SECONDS))

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        mock = mock_enabled(inputs)
        if not mock:
            try:
                require_credentials()
            except KaggleBridgeError as exc:
                return ToolResult(success=False, error=str(exc))

        prompt = inputs["prompt"]
        output_path = Path(inputs.get("output_path", "kaggle_image.png"))
        output_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            if mock:
                meta = make_mock_image(output_path, seed=inputs.get("seed"))
                data = {
                    "provider": "kaggle-mock",
                    "tool": self.name,
                    "mode": "mock",
                    "prompt": prompt,
                    "mock": True,
                    "width": inputs.get("width", 1024),
                    "height": inputs.get("height", 1024),
                    "seed": inputs.get("seed"),
                    "model": "flux-dev (mock)",
                    "output": str(output_path),
                    "format": "png",
                }
                data.update(meta)
                return ToolResult(
                    success=True,
                    data=data,
                    artifacts=[str(output_path)],
                    cost_usd=0.0,
                    duration_seconds=round(time.time() - start, 2),
                    seed=inputs.get("seed"),
                    model="flux-dev (mock)",
                )

            # ---- Real Kaggle path ---------------------------------------
            kernel_dir = Path(
                os.environ.get("OPENMONTAGE_KAGGLE_WORK_DIR", str(Path.cwd() / ".kaggle-work"))
            ) / KAGGLE_IMAGE_KERNEL_NAME
            kernel_dir.mkdir(parents=True, exist_ok=True)

            # Kernel metadata.
            metadata = {
                "id": f"{os.environ.get('KAGGLE_USERNAME', 'openmontage')}/{KAGGLE_IMAGE_KERNEL_NAME}",
                "title": KAGGLE_IMAGE_KERNEL_NAME,
                "code_file": "kernel.py",
                "language": "python",
                "kernel_type": "notebook" if False else "script",
                "is_private": True,
                "enable_gpu": True,
                "enable_tpu": False,
                "enable_internet": True,
                "category_ids": [],
                "dataset_ids": [],
                "competition_ids": [],
                "machine_shape": "GpuT4",
            }
            write_json_file(kernel_dir / "kernel-metadata.json", metadata)

            # Kernel script: accepts prompts via env var, writes outputs + manifest.
            script = self._kernel_script(prompt, inputs)
            write_text_file(kernel_dir / "kernel.py", script)

            output_dir = kernel_dir / "outputs"
            try:
                files = run_kaggle_job(
                    kernel_dir=kernel_dir,
                    output_dir=output_dir,
                    poll_timeout=int(inputs.get("poll_timeout_seconds", DEFAULT_POLL_TIMEOUT_SECONDS)),
                    poll_interval=int(inputs.get("poll_interval_seconds", DEFAULT_POLL_INTERVAL_SECONDS)),
                    quota_log_path=_quota_log(inputs),
                )
            except KaggleBridgeError as exc:
                return ToolResult(success=False, error=str(exc))

            # Pick the first produced image.
            chosen = None
            for f in files:
                if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                    chosen = f
                    break
            if chosen is None:
                return ToolResult(
                    success=False,
                    error=(
                        f"Kaggle job finished but produced no image files in "
                        f"{output_dir}. Files: {[str(f) for f in files]}"
                    ),
                )

            # Stage the chosen output into the requested output_path.
            import shutil as _shutil

            _shutil.copy2(chosen, output_path)

            manifest_path = output_dir / "manifest.json"
            manifest = {}
            if manifest_path.exists():
                try:
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                except Exception:
                    manifest = {}

            data = {
                "provider": "kaggle",
                "tool": self.name,
                "mode": "kaggle",
                "prompt": prompt,
                "mock": False,
                "width": inputs.get("width", 1024),
                "height": inputs.get("height", 1024),
                "seed": inputs.get("seed"),
                "model": f"flux-{inputs.get('model', 'dev')}",
                "output": str(output_path),
                "format": output_path.suffix.lstrip("."),
                "kernel_slug": metadata["id"],
                "produced_files": [str(f) for f in files],
                "manifest": manifest,
            }
            return ToolResult(
                success=True,
                data=data,
                artifacts=[str(output_path)],
                cost_usd=0.0,
                duration_seconds=round(time.time() - start, 2),
                seed=inputs.get("seed"),
                model=f"flux-{inputs.get('model', 'dev')}",
            )
        except Exception as exc:  # noqa: BLE001 — surface any transport failure verbatim
            return ToolResult(
                success=False,
                error=f"Kaggle FLUX image generation failed: {exc}",
            )

    @staticmethod
    def _kernel_script(prompt: str, inputs: dict[str, Any]) -> str:
        """Render the Kaggle kernel script from the shared template."""
        from tools.graphics._kaggle_kernel import render_kernel

        return render_kernel(
            kind="image",
            prompt=prompt,
            negative_prompt=inputs.get("negative_prompt", ""),
            width=int(inputs.get("width", 1024)),
            height=int(inputs.get("height", 1024)),
            seed=inputs.get("seed"),
            num_inference_steps=int(inputs.get("num_inference_steps", 28)),
            guidance_scale=float(inputs.get("guidance_scale", 3.5)),
            model=inputs.get("model", "flux-dev"),
        )
