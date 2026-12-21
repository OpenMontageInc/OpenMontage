"""ModelScope text-to-video generation via a ModelScope Notebook (A10 GPU) instance.

ModelScope Notebooks is an interactive Jupyter/WebIDE environment created
manually via the web UI (Personal Center > My Notebook). There is no programmatic
batch "push job -> poll -> download" API comparable to Kaggle kernels (verified
against the ModelScope OpenAPI: no Notebook/DSW management tag; no ``ms`` CLI).

Real path: render a deterministic ModelScope SDK inference script, write a
resume checkpoint, and fail loudly with actionable instructions to run it
manually in an A10 GPU Notebook instance. Never a silent mock/stock substitution.
Mock path (offline tests): writes a placeholder MP4 via ffmpeg and marks metadata
``mock: true``. Without credentials and without mock the tool fails with a clear
error.

CPU mode is an explicit fallback (``cpu_fallback=True`` or
``OPENMONTAGE_MODELSCOPE_CPU_FALLBACK=1``) using the local ``modelscope`` SDK;
it is marked ``cpu_fallback: true`` and labelled DRAFT / TEST ONLY — never a
silent replacement for final GPU quality.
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
    ResumeSupport,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.graphics._modelscope_bridge import (
    DEFAULT_POLL_INTERVAL_SECONDS,
    DEFAULT_POLL_TIMEOUT_SECONDS,
    ModelScopeBridgeError,
    assert_within_gpu_quota,
    cpu_fallback_enabled,
    log_modelscope_usage,
    make_mock_video,
    mock_enabled,
    read_checkpoint,
    require_credentials,
    render_inference_script,
    status_for_inputs,
    warn_approaching_gpu_quota,
    write_checkpoint,
    write_json_file,
    write_text_file,
)

# Учёт GPU-квоты ModelScope: путь журнала можно переопределить inputs-ом.
MODELSCOPE_VIDEO_SCRIPT_NAME = "om-modelscope-video"

# ModelScope video models available on the hub (documented, not measured).
MODELSCOPE_VIDEO_MODELS = ["damo/text-to-video-synthesis"]


def _quota_log(inputs: dict[str, Any]):
    from pathlib import Path as _Path

    value = inputs.get("quota_log_path")
    return _Path(value) if value else None


def _idempotency_key(tool_name: str, inputs: dict[str, Any]) -> str:
    key_data = {
        k: inputs.get(k)
        for k in (
            "prompt",
            "width",
            "height",
            "duration_seconds",
            "fps",
            "seed",
            "model",
            "negative_prompt",
        )
    }
    import hashlib

    raw = json.dumps(key_data, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


class ModelScopeVideo(BaseTool):
    name = "modelscope_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "video_generation"
    provider = "modelscope"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["env:MODELSCOPE_ACCESS_TOKEN"]
    install_instructions = (
        "ModelScope GPU video generation is not configured. Set MODELSCOPE_ACCESS_TOKEN "
        "(ModelScope access token from https://modelscope.cn/home -> Access Token) and create "
        "an A10 GPU Notebook instance manually via Personal Center > My Notebook (bind an "
        "Alibaba Cloud account first). For offline tests pass mock=True or set "
        "OPENMONTAGE_MODELSCOPE_MOCK=1. For local CPU drafts pass cpu_fallback=True or set "
        "OPENMONTAGE_MODELSCOPE_CPU_FALLBACK=1 (draft/test only, not final quality)."
    )
    agent_skills = ["ai-video-gen"]

    capabilities = ["text_to_video", "image_to_video"]
    supports = {
        "reference_image": True,
        "offline": False,
        "native_audio": False,
        "self_hosted_cloud": True,
    }
    best_for = ["video generation on ModelScope Notebook GPU (A10 24 ГБ, 36 GPU-ч квота)"]
    not_good_for = [
        "zero-key local workflows, real-time generation",
        "programmatic batch jobs (ModelScope Notebooks has no batch API; run manually)",
    ]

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
            "guidance_scale": {"type": "number", "default": 7.5},
            "model": {
                "type": "string",
                "enum": MODELSCOPE_VIDEO_MODELS,
                "default": MODELSCOPE_VIDEO_MODELS[0],
            },
            "operation": {
                "type": "string",
                "enum": ["text_to_video", "image_to_video"],
                "default": "text_to_video",
            },
            "reference_image_path": {"type": "string"},
            "output_path": {"type": "string"},
            "mock": {"type": "boolean", "default": False},
            "cpu_fallback": {
                "type": "boolean",
                "default": False,
                "description": "Explicit CPU/draft fallback via local modelscope SDK (draft only).",
            },
            "quota_log_path": {"type": "string"},
            "checkpoint_path": {"type": "string"},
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
        "operation", "reference_image_path", "model", "negative_prompt",
    ]
    resume_support = ResumeSupport.FROM_CHECKPOINT
    side_effects = [
        "writes video file to output_path",
        "renders a ModelScope inference script for a manual Notebook run",
        "logs GPU hours to logs/modelscope_usage.jsonl",
    ]
    user_visible_verification = ["Watch generated clip for motion quality and prompt adherence"]

    def get_status(self) -> ToolStatus:
        return status_for_inputs({})

    def _configured(self) -> bool:
        from tools.graphics._modelscope_bridge import modelscope_configured

        return modelscope_configured()

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        # ModelScope GPU time is metered by ModelScope (free 36 GPU-ч allowance),
        # not by OpenMontage; report 0 direct cost.
        return 0.0

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return float(inputs.get("poll_timeout_seconds", DEFAULT_POLL_TIMEOUT_SECONDS))

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        mock = mock_enabled(inputs)
        cpu_fallback = cpu_fallback_enabled(inputs)

        if not mock and not cpu_fallback:
            try:
                require_credentials()
            except ModelScopeBridgeError as exc:
                return ToolResult(success=False, error=str(exc))

        prompt = inputs["prompt"]
        output_path = Path(inputs.get("output_path", "modelscope_video.mp4"))
        output_path.parent.mkdir(parents=True, exist_ok=True)

        quota_log_path = _quota_log(inputs)
        try:
            assert_within_gpu_quota(quota_log_path)
        except ModelScopeBridgeError as exc:
            return ToolResult(success=False, error=str(exc))

        warning = warn_approaching_gpu_quota(quota_log_path)

        idempotency_key = _idempotency_key(self.name, inputs)

        # --- Resume: return completed work without re-running ---------------
        checkpoint = read_checkpoint(self.name, idempotency_key)
        if (
            checkpoint
            and checkpoint.get("status") == "completed"
            and checkpoint.get("output_path")
            and Path(checkpoint["output_path"]).is_file()
        ):
            data = {
                "provider": "modelscope",
                "tool": self.name,
                "mode": "resume",
                "mock": False,
                "cpu_fallback": False,
                "prompt": prompt,
                "resumed": True,
                "width": inputs.get("width", 768),
                "height": inputs.get("height", 512),
                "fps": inputs.get("fps", 24),
                "duration_seconds": float(inputs.get("duration_seconds", 5)),
                "seed": inputs.get("seed"),
                "model": inputs.get("model", MODELSCOPE_VIDEO_MODELS[0]),
                "operation": inputs.get("operation", "text_to_video"),
                "output": str(output_path),
                "format": "mp4",
                "script_path": checkpoint.get("script_path"),
                "gpu_hours_logged": checkpoint.get("gpu_hours_logged", 0.0),
            }
            if warning:
                data["quota_warning"] = warning
            return ToolResult(
                success=True,
                data=data,
                artifacts=[str(output_path)],
                cost_usd=0.0,
                duration_seconds=round(time.time() - start, 2),
                seed=inputs.get("seed"),
                model=inputs.get("model", MODELSCOPE_VIDEO_MODELS[0]),
                from_cache=True,
            )

        # --- Mock path -------------------------------------------------------
        if mock:
            meta = make_mock_video(
                output_path,
                duration_seconds=int(inputs.get("duration_seconds", 5)),
                seed=inputs.get("seed"),
            )
            data = {
                "provider": "modelscope-mock",
                "tool": self.name,
                "mode": "mock",
                "prompt": prompt,
                "mock": True,
                "cpu_fallback": False,
                "width": inputs.get("width", 768),
                "height": inputs.get("height", 512),
                "fps": inputs.get("fps", 24),
                "duration_seconds": float(inputs.get("duration_seconds", 5)),
                "seed": inputs.get("seed"),
                "model": "modelscope-video (mock)",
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
                model="modelscope-video (mock)",
            )

        # --- CPU fallback path (draft / test only) --------------------------
        if cpu_fallback:
            return self._run_cpu_fallback(
                inputs, prompt, output_path, start, idempotency_key, warning
            )

        # --- Real cloud-GPU path: manual Notebook run ------------------------
        kernel_dir = Path(
            os.environ.get("OPENMONTAGE_MODELSCOPE_WORK_DIR", str(Path.cwd() / ".modelscope-work"))
        ) / MODELSCOPE_VIDEO_SCRIPT_NAME
        kernel_dir.mkdir(parents=True, exist_ok=True)

        script = render_inference_script("video", prompt, inputs)
        script_path = kernel_dir / "inference.py"
        write_text_file(script_path, script)

        metadata = {
            "id": f"openmontage/{MODELSCOPE_VIDEO_SCRIPT_NAME}",
            "title": MODELSCOPE_VIDEO_SCRIPT_NAME,
            "script_file": "inference.py",
            "runtime": "modelscope-notebook",
            "gpu": "A10",
            "is_private": True,
        }
        write_json_file(kernel_dir / "script-metadata.json", metadata)

        started = time.time()
        try:
            log_modelscope_usage(
                job=str(kernel_dir),
                slug="",
                status="planned",
                gpu_hours=0.0,
                log_path=quota_log_path,
            )
        except Exception:  # noqa: BLE001 — logging must never break the tool
            pass

        write_checkpoint(
            self.name,
            idempotency_key,
            status="script_written",
            inputs=inputs,
            output_path=str(output_path),
            script_path=str(script_path),
            gpu_hours_logged=0.0,
        )

        error_msg = (
            "ModelScope Notebooks has no programmatic batch job API (no Notebook/DSW "
            "management endpoint in the ModelScope OpenAPI, no ``ms`` CLI). "
            "A deterministic inference script has been rendered to "
            f"{script_path}. To run it: "
            "(1) bind an Alibaba Cloud account on ModelScope, "
            "(2) create an A10 GPU Notebook instance via Personal Center > My Notebook, "
            "(3) upload and run the script inside the Notebook (set MODELSCOPE_ACCESS_TOKEN), "
            "(4) copy the produced video from /mnt/workspace/outputs/ to "
            f"{output_path}. "
            "GPU A10 allowance: 36 GPU-ч total; CPU is unlimited but draft-only. "
            f"Script metadata: {kernel_dir / 'script-metadata.json'}."
        )
        if warning:
            error_msg += f" {warning}"
        return ToolResult(
            success=False,
            error=error_msg,
            data={
                "provider": "modelscope",
                "tool": self.name,
                "mode": "manual_notebook",
                "mock": False,
                "cpu_fallback": False,
                "prompt": prompt,
                "script_path": str(script_path),
                "metadata_path": str(kernel_dir / "script-metadata.json"),
                "quota_warning": warning,
            },
        )

    def _run_cpu_fallback(
        self,
        inputs: dict[str, Any],
        prompt: str,
        output_path: Path,
        start: float,
        idempotency_key: str,
        warning: str | None,
    ) -> ToolResult:
        """Local CPU inference via the modelscope SDK — DRAFT / TEST ONLY."""
        model = inputs.get("model", MODELSCOPE_VIDEO_MODELS[0])
        try:
            from modelscope.hub.snapshot_download import snapshot_download
            from modelscope.pipelines import pipeline
            from modelscope.utils.constant import Tasks
        except Exception as exc:  # noqa: BLE001
            return ToolResult(
                success=False,
                error=(
                    "ModelScope CPU fallback requested but the local modelscope SDK is not "
                    f"installable/importable: {exc}. Install `modelscope` (and torch) or use "
                    "mock=True for offline tests. CPU mode is draft/test only, not final quality."
                ),
                data={
                    "provider": "modelscope-cpu",
                    "tool": self.name,
                    "mode": "cpu_fallback",
                    "mock": False,
                    "cpu_fallback": True,
                    "draft_only": True,
                    "prompt": prompt,
                    "output": str(output_path),
                },
            )

        try:
            snapshot_download(model)
            pipe = pipeline(task=Tasks.text_to_video_synthesis, model=model)
            result = pipe(
                prompt=prompt,
                negative_prompt=inputs.get("negative_prompt", "") or None,
                width=int(inputs.get("width", 768)),
                height=int(inputs.get("height", 512)),
                num_frames=int(inputs.get("duration_seconds", 5)) * int(inputs.get("fps", 24)),
                num_inference_steps=int(inputs.get("num_inference_steps", 30)),
                guidance_scale=float(inputs.get("guidance_scale", 7.5)),
            )
            video_path = result.output_video if hasattr(result, "output_video") else result[0]
            shutil.copy(video_path, output_path)
        except Exception as exc:  # noqa: BLE001 — surface CPU failure verbatim
            return ToolResult(
                success=False,
                error=f"ModelScope CPU fallback video generation failed: {exc}",
                data={
                    "provider": "modelscope-cpu",
                    "tool": self.name,
                    "mode": "cpu_fallback",
                    "mock": False,
                    "cpu_fallback": True,
                    "draft_only": True,
                    "prompt": prompt,
                    "output": str(output_path),
                },
            )

        gpu_hours = 0.0  # CPU: no GPU consumed
        try:
            log_modelscope_usage(
                job=str(output_path),
                slug="",
                status="complete",
                gpu_hours=gpu_hours,
                log_path=_quota_log(inputs),
            )
        except Exception:  # noqa: BLE001
            pass

        write_checkpoint(
            self.name,
            idempotency_key,
            status="completed",
            inputs=inputs,
            output_path=str(output_path),
            script_path=None,
            gpu_hours_logged=gpu_hours,
        )

        data = {
            "provider": "modelscope-cpu",
            "tool": self.name,
            "mode": "cpu_fallback",
            "mock": False,
            "cpu_fallback": True,
            "draft_only": True,
            "note": "DRAFT / TEST ONLY — CPU inference via local modelscope SDK. "
            "Not a substitute for final ModelScope A10 GPU quality.",
            "prompt": prompt,
            "width": inputs.get("width", 768),
            "height": inputs.get("height", 512),
            "fps": inputs.get("fps", 24),
            "duration_seconds": float(inputs.get("duration_seconds", 5)),
            "seed": inputs.get("seed"),
            "model": model,
            "operation": inputs.get("operation", "text_to_video"),
            "output": str(output_path),
            "format": "mp4",
        }
        if warning:
            data["quota_warning"] = warning
        return ToolResult(
            success=True,
            data=data,
            artifacts=[str(output_path)],
            cost_usd=0.0,
            duration_seconds=round(time.time() - start, 2),
            seed=inputs.get("seed"),
            model=model,
        )
