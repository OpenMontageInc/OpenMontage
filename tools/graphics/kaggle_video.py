"""Kaggle-batch LTX-Video generation via Kaggle kernels (2xT4, fp16).

Real path: write a kernel from ``kaggle/kernel_template.py``, push it to Kaggle,
poll status, download the produced clip(s).  Mock path (offline tests) writes a
placeholder MP4 via ffmpeg and marks metadata ``mock: true`` — never a silent
stock substitution.  Without credentials and without ``mock=True`` the tool fails
with a clear error.
"""

from __future__ import annotations

import json
import os
import shutil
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
    make_mock_video,
    mock_enabled,
    require_credentials,
    run_kaggle_job,
    status_for_inputs,
    write_json_file,
    write_text_file,
)

# Учёт квоты: путь журнала можно переопределить inputs-ом (P0.7).
KAGGLE_VIDEO_KERNEL_NAME = "om-kaggle-ltx-video"


def _quota_log(inputs: dict[str, Any]):
    """Путь журнала квоты из inputs (None = путь по умолчанию logs/kaggle_usage.jsonl)."""
    from pathlib import Path as _Path

    value = inputs.get("quota_log_path")
    return _Path(value) if value else None


class KaggleVideo(BaseTool):
    name = "kaggle_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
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
    agent_skills = ["ltx2"]

    capabilities = ["text_to_video", "image_to_video"]
    supports = {
        "reference_image": True,
        "offline": False,
        "native_audio": False,
        "self_hosted_cloud": True,
    }
    best_for = ["batch LTX-Video clip generation on Kaggle GPU (2xT4, fp16)"]
    not_good_for = ["zero-key local workflows, real-time generation"]

    input_schema = {
        "type": "object",
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string"},
            "negative_prompt": {"type": "string", "default": ""},
            "width": {"type": "integer", "default": 768},
            "height": {"type": "integer", "default": 512},
            "duration_seconds": {"type": "integer", "default": 5},
            "fps": {"type": "integer", "default": 24},
            "seed": {"type": "integer"},
            "num_inference_steps": {"type": "integer", "default": 30},
            "guidance_scale": {"type": "number", "default": 3.5},
            "model": {
                "type": "string",
                "enum": ["ltx-2"],
                "default": "ltx-2",
            },
            "operation": {
                "type": "string",
                "enum": ["text_to_video", "image_to_video"],
                "default": "text_to_video",
            },
            "reference_image_path": {"type": "string"},
            "output_path": {"type": "string"},
            "mock": {"type": "boolean", "default": False},
            "poll_timeout_seconds": {"type": "integer", "default": DEFAULT_POLL_TIMEOUT_SECONDS},
            "poll_interval_seconds": {"type": "integer", "default": DEFAULT_POLL_INTERVAL_SECONDS},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=1000, network_required=True
    )
    retry_policy = RetryPolicy(max_retries=0, backoff_seconds=10.0, retryable_errors=[])
    idempotency_key_fields = [
        "prompt", "width", "height", "duration_seconds", "fps", "seed",
        "operation", "reference_image_path",
    ]
    side_effects = [
        "writes video file to output_path",
        "pushes a Kaggle kernel and polls its status",
        "downloads kernel output files",
    ]
    user_visible_verification = ["Watch generated clip for motion quality and prompt adherence"]

    def get_status(self) -> ToolStatus:
        return (
            ToolStatus.AVAILABLE
            if (self._configured() or os.environ.get("OPENMONTAGE_KAGGLE_MOCK") == "1")
            else ToolStatus.UNAVAILABLE
        )

    def _configured(self) -> bool:
        from tools.graphics._kaggle_bridge import kaggle_configured, kaggle_cli_available

        return kaggle_configured() and kaggle_cli_available()

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        # Kaggle GPU time is metered by Kaggle, not by OpenMontage.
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
        output_path = Path(inputs.get("output_path", "kaggle_video.mp4"))
        output_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            if mock:
                meta = make_mock_video(
                    output_path,
                    duration_seconds=int(inputs.get("duration_seconds", 5)),
                    seed=inputs.get("seed"),
                )
                data = {
                    "provider": "kaggle-mock",
                    "tool": self.name,
                    "mode": "mock",
                    "prompt": prompt,
                    "mock": True,
                    "width": inputs.get("width", 768),
                    "height": inputs.get("height", 512),
                    "fps": inputs.get("fps", 24),
                    "duration_seconds": float(inputs.get("duration_seconds", 5)),
                    "seed": inputs.get("seed"),
                    "model": "ltx-video (mock)",
                    "output": str(output_path),
                    "format": "mp4",
                    "operation": inputs.get("operation", "text_to_video"),
                }
                data.update(meta)
                return ToolResult(
                    success=True,
                    data=data,
                    artifacts=[str(output_path)],
                    cost_usd=0.0,
                    duration_seconds=round(time.time() - start, 2),
                    seed=inputs.get("seed"),
                    model="ltx-video (mock)",
                )

            # ---- Real Kaggle path ---------------------------------------
            kernel_dir = Path(
                os.environ.get("OPENMONTAGE_KAGGLE_WORK_DIR", str(Path.cwd() / ".kaggle-work"))
            ) / KAGGLE_VIDEO_KERNEL_NAME
            kernel_dir.mkdir(parents=True, exist_ok=True)

            metadata = {
                "id": f"{os.environ.get('KAGGLE_USERNAME', 'openmontage')}/{KAGGLE_VIDEO_KERNEL_NAME}",
                "title": KAGGLE_VIDEO_KERNEL_NAME,
                "code_file": "kernel.py",
                "language": "python",
                "kernel_type": "script",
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

            chosen = None
            for f in files:
                if f.suffix.lower() in {".mp4", ".mov", ".webm"}:
                    chosen = f
                    break
            if chosen is None:
                return ToolResult(
                    success=False,
                    error=(
                        f"Kaggle job finished but produced no video files in "
                        f"{output_dir}. Files: {[str(f) for f in files]}"
                    ),
                )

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
                "width": inputs.get("width", 768),
                "height": inputs.get("height", 512),
                "fps": inputs.get("fps", 24),
                "duration_seconds": float(inputs.get("duration_seconds", 5)),
                "seed": inputs.get("seed"),
                "model": "ltx-video",
                "operation": inputs.get("operation", "text_to_video"),
                "output": str(output_path),
                "format": "mp4",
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
                model="ltx-video",
            )
        except Exception as exc:  # noqa: BLE001 — surface any transport failure verbatim
            return ToolResult(
                success=False,
                error=f"Kaggle LTX-Video generation failed: {exc}",
            )

    @staticmethod
    def _kernel_script(prompt: str, inputs: dict[str, Any]) -> str:
        from tools.graphics._kaggle_kernel import render_kernel

        return render_kernel(
            kind="video",
            prompt=prompt,
            negative_prompt=inputs.get("negative_prompt", ""),
            width=int(inputs.get("width", 768)),
            height=int(inputs.get("height", 512)),
            seed=inputs.get("seed"),
            num_inference_steps=int(inputs.get("num_inference_steps", 30)),
            guidance_scale=float(inputs.get("guidance_scale", 3.5)),
            model=inputs.get("model", "ltx-2"),
            duration_seconds=int(inputs.get("duration_seconds", 5)),
            fps=int(inputs.get("fps", 24)),
        )
