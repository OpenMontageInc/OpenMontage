"""Wan2GP API video generation for Montage projects.

The RunPod Pod lifecycle is managed separately. This tool only talks to the
private/server-side Wan2GP API and atomically saves the returned MP4 inside a
Backlot project so the existing project board can serve it.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

_RUNPOD_PROXY_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/131.0.0.0"
)

_WANGP_QUEUE_BASE = "http://127.0.0.1:4750"
_WANGP_QUEUE_ENDPOINT = f"{_WANGP_QUEUE_BASE}/api/wan2gp/jobs"
_WANGP_JOB_STATUS_ENDPOINT = f"{_WANGP_QUEUE_BASE}/api/wan2gp/jobs/{{job_id}}"
_WANGP_JOB_OUTPUT_ENDPOINT = f"{_WANGP_QUEUE_BASE}/api/wan2gp/jobs/{{job_id}}/output"

# Pipeline agents use capability-style operation names (image_to_video,
# audio_to_video, ...); the transport operation is always ``generate``.
_OPERATION_ALIASES = {
    "text_to_image",
    "text_to_video",
    "image_to_video",
    "audio_to_video",
    "reference_to_video",
    "video_to_video",
    "text_to_audio",
    "text_to_3d",
    "image_to_3d",
}
_MAX_MEDIA_INPUT_BYTES = 25 * 1024 * 1024


def _normalize_operation(operation: str) -> str:
    op = str(operation or "").strip().lower()
    return "generate" if op in _OPERATION_ALIASES else op

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)
from tools.provider_pricing import PriceQuoteRequired


class Wan2GPTransientPollError(RuntimeError):
    """A temporary status-read failure that must not fail an accepted render."""


class Wan2GPApiVideo(BaseTool):
    name = "wan2gp_api_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "media_generation"
    provider = "wan2gp"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API

    dependencies = ["active RunPod GPU lease", "env:WANGP_API_TOKEN", "env:MONTAGE_WANGP_DIRECT_RENDER_ENABLED"]
    install_instructions = (
        "Configure WANGP_API_TOKEN on Backlot and enable direct rendering. "
        "The API base URL is derived from the currently managed GPU Pod; do not use a static Pod URL."
    )
    agent_skills = ["wan2gp-api"]
    capabilities = ["image_generation", "audio_generation", "video_generation", "3d_generation",
                    "text_to_media", "image_to_video", "video_to_video", "model_catalog", "model_schema"]
    supports = {
        "remote_gpu": True,
        "returns_project_artifact": True,
        "dynamic_model_catalog": True,
        "dynamic_model_schema": True,
        "automatic_pod_provisioning": False,
    }
    best_for = ["Wan2GP video generation through the currently managed OpenMontage GPU session"]
    not_good_for = ["GPU Pod provisioning or billing; those are not handled by this tool"]
    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=512, network_required=True)
    idempotency_key_fields = ["operation", "model_type", "prompt", "output_path", "seed"]
    side_effects = ["may incur RunPod GPU lease charges", "writes MP4 under a Backlot project"]
    user_visible_verification = [
        "Check that the returned MP4 is playable and appears in the Montage project board.",
        "Confirm the GPU lease was stopped after the approved render window.",
    ]

    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "catalog", "schema", "generate",
                    "text_to_image", "text_to_video", "image_to_video",
                    "audio_to_video", "reference_to_video", "video_to_video",
                    "text_to_audio", "text_to_3d", "image_to_3d",
                ],
                "description": "Discover Wan2GP models, inspect a selected model schema, or generate supported media. Capability aliases are normalized to generate.",
            },
            "model_type": {"type": "string", "description": "Exact model ID returned by the live Wan2GP catalog."},
            "prompt": {"type": "string", "maxLength": 12000},
            "output_path": {
                "type": "string",
                "description": "Required output directory inside a project renders/ or assets/ folder; preserves all returned media files and extensions.",
            },
            "width": {"type": "integer", "minimum": 256, "maximum": 1920},
            "height": {"type": "integer", "minimum": 256, "maximum": 1920},
            "num_frames": {"type": "integer", "minimum": 1, "maximum": 1200},
            "num_inference_steps": {"type": "integer", "minimum": 1, "maximum": 100},
            "seed": {"type": "integer", "minimum": -1, "maximum": 2147483647},
            "settings": {"type": "object", "description": "Additional model settings, validated by Wan2GP."},
            "image_path": {"type": "string", "description": "Local first-frame/reference image; encoded as settings.image_start data URL."},
            "image_paths": {"type": "array", "items": {"type": "string"}, "description": "Local reference images; encoded as settings.image_refs data URLs."},
            "reference_image_path": {"type": "string", "description": "Single local reference image for identity/style reference models."},
            "reference_image_paths": {"type": "array", "items": {"type": "string"}, "description": "Local reference images for identity/style reference models."},
            "audio_path": {"type": "string", "description": "Local driving audio for audio-to-video/avatar models; encoded as settings.audio_source data URL."},
            "_queue_submit": {"type": "boolean", "description": "Internal: submit through the shared Backlot Wan2GP queue."},
            "dispatch_now": {"type": "boolean", "description": "Internal: request immediate queue dispatch instead of batch threshold."},
            "client_request_id": {"type": "string", "description": "Internal idempotency key for queue submissions."},
            "max_wait_seconds": {"type": "integer", "minimum": 60, "maximum": 3600, "default": 1800},
        },
    }

    def get_status(self) -> ToolStatus:
        token = os.environ.get("WANGP_API_TOKEN", "").strip()
        enabled = os.environ.get("MONTAGE_WANGP_DIRECT_RENDER_ENABLED", "").strip() == "1"
        if not (enabled and token):
            return ToolStatus.UNAVAILABLE
        try:
            payload = self._request("GET", "/health", timeout=8)
            return ToolStatus.AVAILABLE if isinstance(payload, dict) else ToolStatus.UNAVAILABLE
        except Exception:
            return ToolStatus.UNAVAILABLE

    @staticmethod
    def _media_data_url(path_value: Any) -> str:
        path = Path(str(path_value or "")).expanduser()
        if not path.is_file():
            raise ValueError(f"Không tìm thấy file media đầu vào: {path}")
        size = path.stat().st_size
        if size <= 0 or size > _MAX_MEDIA_INPUT_BYTES:
            raise ValueError(
                f"File media đầu vào không hợp lệ hoặc quá lớn ({size} bytes, tối đa {_MAX_MEDIA_INPUT_BYTES}): {path.name}"
            )
        mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{encoded}"

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if _normalize_operation(str(inputs.get("operation", "text_to_video"))) in {"catalog", "schema"}:
            return 0.0
        try:
            lease = self._active_lease()
            rate = float(lease.get("rate_usd_per_hour") or 0)
            if lease.get("state") != "running" or rate <= 0:
                raise ValueError
            seconds = min(max(int(inputs.get("max_wait_seconds", 1800)), 60), 3600)
            return round(rate * seconds / 3600, 4)
        except (AttributeError, TypeError, ValueError, RuntimeError):
            raise PriceQuoteRequired(
                "Cần phiên GPU OpenMontage đang chạy có đơn giá xác nhận để ước tính phí GPU."
            ) from None

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.monotonic()
        operation = _normalize_operation(str(inputs.get("operation", "")))
        event_callback = inputs.get("_event_callback")

        def emit(event: str, **fields) -> None:
            if callable(event_callback):
                try:
                    event_callback(event, **fields)
                except Exception:
                    pass

        cancel_requested = inputs.get("_cancel_requested")
        # Timing state is kept locally and emitted as structured job-log events.
        # Wan2GP versions differ in the exact progress text, so step timings are
        # recorded only when the upstream status contains an explicit n/total.
        model_load_started = time.monotonic()
        model_load_finished = False
        model_load_finish_reason = None
        step_started: dict[int, float] = {}
        step_finished: set[int] = set()
        step_total: int | None = None
        step_detail_seen = False

        def observe_remote_timing(remote_message: str, remote_status: str,
                                  progress_value: int | None) -> None:
            nonlocal model_load_finished, model_load_finish_reason
            nonlocal step_total, step_detail_seen
            now = time.monotonic()
            text = str(remote_message or "")
            # The first explicit render phase or non-zero progress means the
            # checkpoint/model-loading gate has completed from the API's view.
            queue_phase = text.lower().startswith(("đã gửi vào hàng đợi", "queued", "queue"))
            if not model_load_finished and ((progress_value is not None and progress_value > 0)
                                            or (text and not queue_phase)):
                model_load_finished = True
                model_load_finish_reason = "remote_progress_started"
                emit("wan2gp_model_load_finished",
                     elapsed_seconds=round(now - model_load_started, 3),
                     finish_reason=model_load_finish_reason,
                     remote_status=remote_status, remote_progress=progress_value)
            match = re.search(r"(?:^|\D)(\d+)\s*/\s*(\d+)(?:\D|$)", text)
            if not match:
                return
            current = max(0, int(match.group(1)))
            total = max(1, int(match.group(2)))
            step_total = total
            step_detail_seen = True
            # tqdm-style n/total means n steps have completed. Start step 0
            # on 0/total, close it on 1/total, and so on through total/total.
            active_step = min(current, total - 1)
            for index, began in list(step_started.items()):
                if index < current and index not in step_finished:
                    step_finished.add(index)
                    emit("wan2gp_step_finished", step=index, total_steps=total,
                         duration_seconds=round(now - began, 3),
                         elapsed_seconds=round(now - started, 3), remote_message=text[:500])
            if active_step not in step_started and active_step not in step_finished:
                step_started[active_step] = now
                emit("wan2gp_step_started", step=active_step, total_steps=total,
                     elapsed_seconds=round(now - started, 3), remote_message=text[:500])

        try:
            if operation == "catalog":
                result = self._request("GET", "/model-choices", timeout=30)
                return ToolResult(success=True, data={"operation": operation, "catalog": result}, model="Wan2GP catalog")

            model_type = str(inputs.get("model_type", "")).strip()
            if not model_type or len(model_type) > 200:
                return ToolResult(success=False, error="Cần chọn model_type chính xác từ catalog Wan2GP trước.")
            if operation == "schema":
                result = self._request("GET", f"/model-schema/{quote(model_type, safe='')}", timeout=30)
                return ToolResult(success=True, data={"operation": operation, "model_type": model_type, "schema": result}, model=model_type)
            if operation != "generate":
                return ToolResult(success=False, error="operation phải là catalog, schema hoặc generate.")

            prompt = str(inputs.get("prompt", "")).strip()
            output_dir = self._project_output_dir(inputs.get("output_path"))
            max_wait_seconds = min(max(int(inputs.get("max_wait_seconds", 1800)), 60), 3600)
            payload: dict[str, Any] = {"model_type": model_type, "prompt": prompt}
            for key in ("width", "height", "num_frames", "num_inference_steps", "seed"):
                if inputs.get(key) is not None:
                    payload[key] = int(inputs[key])
            settings_obj = inputs.get("settings")
            settings: dict[str, Any] = {}
            if settings_obj is not None:
                if not isinstance(settings_obj, dict) or len(settings_obj) > 500:
                    return ToolResult(success=False, error="settings phải là object hợp lệ theo schema của model (tối đa 500 trường).")
                settings = dict(settings_obj)
            try:
                if inputs.get("image_path") and "image_start" not in settings:
                    settings["image_start"] = self._media_data_url(inputs.get("image_path"))
                ref_paths: list[Any] = []
                for key in ("image_paths", "reference_image_paths"):
                    value = inputs.get(key)
                    if isinstance(value, (list, tuple)):
                        ref_paths.extend(value)
                    elif value:
                        ref_paths.append(value)
                if inputs.get("reference_image_path"):
                    ref_paths.append(inputs.get("reference_image_path"))
                if ref_paths:
                    encoded_refs = [self._media_data_url(p) for p in ref_paths]
                    existing_refs = settings.get("image_refs")
                    if isinstance(existing_refs, list):
                        settings["image_refs"] = [*existing_refs, *encoded_refs]
                    elif existing_refs:
                        settings["image_refs"] = [existing_refs, *encoded_refs]
                    else:
                        settings["image_refs"] = encoded_refs
                if inputs.get("audio_path") and "audio_source" not in settings:
                    settings["audio_source"] = self._media_data_url(inputs.get("audio_path"))
            except (OSError, ValueError) as exc:
                return ToolResult(success=False, error=str(exc), model=model_type)
            if settings:
                # Wan2GP accepts native setting names at the request top level.
                # The API validates them against the selected model's schema.
                for key, value in settings.items():
                    if key in payload:
                        return ToolResult(success=False, error=f"settings không được ghi đè trường chuẩn: {key}")
                    payload[key] = value

            if callable(cancel_requested) and cancel_requested():
                emit("wan2gp_cancelled_before_submit", model_type=model_type)
                return ToolResult(success=False, error="Yêu cầu đã được hủy trước khi gửi tới Wan2GP.",
                                  data={"status": "cancelled"}, model=model_type)

            if inputs.get("_queue_submit"):
                # Pipeline agents submit into the shared Wan2GP queue
                # (wan2gp_direct jobs visible in the WanGP Jobs tab) instead
                # of calling the Pod directly. The dedicated queue runner
                # executes the job with this same tool in direct mode.
                return self._execute_via_queue(
                    inputs=inputs, model_type=model_type, prompt=prompt,
                    output_dir=output_dir, max_wait_seconds=max_wait_seconds,
                    settings=settings,
                    emit=emit, cancel_requested=cancel_requested, started=started,
                )

            # A generation request is intentionally submitted once. Never retry it
            # automatically: a lost response could otherwise create a second paid job.
            emit("wan2gp_model_load_started", model_type=model_type,
                 started_elapsed_seconds=round(time.monotonic() - started, 3),
                 expected_steps=payload.get("num_inference_steps") or settings.get("num_inference_steps"))
            emit("wan2gp_generate_submitting", model_type=model_type,
                 parameters={key: payload.get(key) for key in
                             ("width", "height", "num_frames", "num_inference_steps", "seed") if key in payload},
                 settings={key: value for key, value in (settings or {}).items() if isinstance(settings, dict)})
            # The adapter may take time to accept a task while Wan2GP is busy
            # loading or reserving the model. A short POST timeout falsely
            # marked accepted GPU work as failed and refunded the customer.
            # Bound this wait by the same maximum render window; never retry a
            # generation POST because its response could have been lost.
            created = self._request("POST", "/generate", payload=payload,
                                    timeout=max_wait_seconds + 60)
            job_id = str(created.get("job_id", "")) if isinstance(created, dict) else ""
            if not job_id or len(job_id) > 200:
                return ToolResult(success=False, error="Wan2GP không trả job_id hợp lệ; không tự gửi lại để tránh render tính phí trùng.")
            emit("wan2gp_generate_accepted", wan2gp_job_id=job_id,
                 remote_status=created.get("status") if isinstance(created, dict) else None,
                 note="Wan2GP xử lý model; bước này có thể tải/nạp checkpoint rồi mới render.")

            deadline = time.monotonic() + max_wait_seconds
            last_state = None
            last_phase = None
            last_progress_value = None
            last_emit_at = 0.0
            poll_failures = 0
            cancel_sent = False
            while time.monotonic() < deadline:
                if not cancel_sent and callable(cancel_requested) and cancel_requested():
                    cancel_sent = True
                    try:
                        cancel_result = self._request(
                            "POST", f"/jobs/{quote(job_id, safe='')}/cancel", payload={}, timeout=30,
                        )
                        emit("wan2gp_cancel_sent", wan2gp_job_id=job_id,
                             remote_status=cancel_result.get("status") if isinstance(cancel_result, dict) else None)
                    except Exception as exc:
                        # The request may have been accepted despite a lost response.
                        # Do not retry blindly; continue polling for the real outcome.
                        emit("wan2gp_cancel_request_failed", wan2gp_job_id=job_id,
                             error_type=type(exc).__name__)
                try:
                    status = self._request("GET", f"/jobs/{quote(job_id, safe='')}", timeout=30)
                    if poll_failures:
                        emit("wan2gp_status_poll_recovered", wan2gp_job_id=job_id,
                             failed_polls=poll_failures,
                             elapsed_seconds=round(time.monotonic() - started, 2))
                        poll_failures = 0
                except Wan2GPTransientPollError as exc:
                    poll_failures += 1
                    emit("wan2gp_status_poll_retry", wan2gp_job_id=job_id,
                         attempt=poll_failures, error=str(exc)[:300],
                         elapsed_seconds=round(time.monotonic() - started, 2))
                    time.sleep(min(5, max(0, deadline - time.monotonic())))
                    continue
                state = str(status.get("status", "")).lower() if isinstance(status, dict) else ""
                if state in {"error", "failed", "cancelled", "canceled"}:
                    message = str(status.get("message") or status.get("error") or state)[:1000]
                    emit("wan2gp_remote_job_failed", wan2gp_job_id=job_id, remote_status=state,
                         remote_message=message, elapsed_seconds=round(time.monotonic() - started, 2))
                    return ToolResult(success=False, error=f"Wan2GP job {job_id} {state}: {message}", data={"job_id": job_id, "status": state}, model=model_type)
                progress = status.get("progress") if isinstance(status, dict) else None
                try:
                    progress_value = max(0, min(100, int(float(progress))))
                except (TypeError, ValueError):
                    progress_value = None
                # Wan2GP's message contains its current internal phase (for
                # example "Denoising First Phase" or "VAE Decoding"). Persist
                # each phase transition and periodic snapshots while the phase
                # is unchanged. The upstream poll interval is 5 seconds, so a
                # 15-second heartbeat gives a useful timeline without logging
                # every identical poll response.
                remote_message = str(status.get("message", ""))[:500] if isinstance(status, dict) else ""
                phase = remote_message.split("|", 1)[0].strip() or None
                observe_remote_timing(remote_message, state, progress_value)
                now = time.monotonic()
                phase_changed = phase != last_phase
                state_changed = state != last_state
                progress_changed = progress_value is not None and progress_value != last_progress_value
                heartbeat_due = now - last_emit_at >= 15
                if state_changed or phase_changed or progress_changed or heartbeat_due:
                    emit("wan2gp_remote_job_progress", wan2gp_job_id=job_id, remote_status=state,
                         progress=progress_value,
                         remote_message=remote_message, remote_phase=phase,
                         elapsed_seconds=round(now - started, 2))
                    last_state = state
                    last_phase = phase
                    last_progress_value = progress_value
                    last_emit_at = now
                if state == "completed":
                    now = time.monotonic()
                    if not model_load_finished:
                        model_load_finished = True
                        model_load_finish_reason = "completed_without_progress_detail"
                        emit("wan2gp_model_load_finished",
                             elapsed_seconds=round(now - model_load_started, 3),
                             finish_reason=model_load_finish_reason,
                             remote_status=state, remote_progress=progress_value)
                    emit("wan2gp_step_timing_summary", total_steps=step_total,
                         observed_step_detail=step_detail_seen,
                         completed_steps=len(step_finished),
                         model_load_seconds=round(now - model_load_started, 3))
                    count = int(status.get("output_count", 0) or 0)
                    if count < 1:
                        emit("wan2gp_completed_without_output", wan2gp_job_id=job_id)
                        return ToolResult(success=False, error="Wan2GP báo hoàn tất nhưng không có output.", data={"job_id": job_id}, model=model_type)
                    output_paths = []
                    for index in range(min(count, 20)):
                        media_type = None
                        emit("wan2gp_output_download_started", wan2gp_job_id=job_id, output_index=index,
                             output_count=count)
                        target, media_type = self._download_output(job_id, index, output_dir, index)
                        output_paths.append(target)
                        emit("wan2gp_output_downloaded", wan2gp_job_id=job_id, output_index=index,
                             output_bytes=target.stat().st_size, media_type=media_type,
                             elapsed_seconds=round(time.monotonic() - started, 2))
                    first = output_paths[0]
                    return ToolResult(
                        success=True,
                        data={"job_id": job_id, "status": state, "output": str(first),
                              "outputs": [str(path) for path in output_paths], "output_count": len(output_paths),
                              "model_type": model_type},
                        artifacts=[str(path) for path in output_paths],
                        duration_seconds=round(time.monotonic() - started, 2),
                        model=model_type,
                    )
                time.sleep(5)
            if not step_detail_seen:
                emit("wan2gp_step_timing_unavailable", reason="upstream_status_had_no_n_of_total_detail",
                     expected_steps=step_total or payload.get("num_inference_steps") or settings.get("num_inference_steps"),
                     elapsed_seconds=round(time.monotonic() - started, 3))
            emit("wan2gp_remote_job_timeout", wan2gp_job_id=job_id,
                 max_wait_seconds=min(max(int(inputs.get("max_wait_seconds", 1800)), 60), 3600),
                 elapsed_seconds=round(time.monotonic() - started, 2))
            return ToolResult(success=False, error=f"Wan2GP job {job_id} chưa xong sau thời hạn chờ; không tạo job thứ hai.", data={"job_id": job_id, "status": "timeout"}, model=model_type)
        except Exception as exc:
            # Keep credentials and response bodies out of project logs/tool errors.
            detail = str(exc)
            for secret in (os.environ.get("WANGP_API_TOKEN", ""), os.environ.get("BACKLOT_INTERNAL_TOKEN", "")):
                if secret:
                    detail = detail.replace(secret, "[redacted]")
            emit("wan2gp_api_error", model_type=inputs.get("model_type"),
                 error_type=type(exc).__name__, error=detail[:1000],
                 elapsed_seconds=round(time.monotonic() - started, 2))
            return ToolResult(success=False, error=f"Wan2GP API lỗi: {detail[:1200]}", duration_seconds=round(time.monotonic() - started, 2))

    # --- Shared-queue mode (pipeline agents) ---------------------------------
    # Submits a wan2gp_direct job to the Backlot queue API on loopback,
    # polls it, and downloads the rendered media into the project. The
    # Backlot dedicated runner executes the job by calling this tool again
    # WITHOUT _queue_submit (direct Pod mode), so there is no recursion.

    @staticmethod
    def _queue_base_url() -> str:
        return (os.environ.get("OPENMONTAGE_BACKLOT_BASE_URL") or _WANGP_QUEUE_BASE).rstrip("/")

    def _queue_request(self, method: str, path: str, payload: dict | None = None, timeout: int = 30) -> Any:
        token = os.environ.get("BACKLOT_INTERNAL_TOKEN", "").strip()
        if not token:
            raise RuntimeError("BACKLOT_INTERNAL_TOKEN chưa được cấp cho agent (chế độ queue).")
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": _RUNPOD_PROXY_USER_AGENT,
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self._queue_base_url() + path, data=body, method=method, headers=headers)
        try:
            with urlopen(request, timeout=timeout) as response:
                raw = response.read(8 * 1024 * 1024 + 1)
                if len(raw) > 8 * 1024 * 1024:
                    raise RuntimeError("Queue response vượt giới hạn 8 MiB.")
                if not raw:
                    return {}
                return json.loads(raw.decode("utf-8"))
        except HTTPError as exc:
            detail = ""
            try:
                detail = " ".join(exc.read(1024).decode("utf-8", errors="replace").split())[:300]
            except Exception:
                detail = ""
            if token:
                detail = detail.replace(token, "[redacted]")
            raise RuntimeError(f"Queue API trả HTTP {exc.code} cho {path}: {detail}") from None
        except URLError as exc:
            raise RuntimeError(f"Không kết nối được tới hàng đợi Backlot ({exc.reason}).") from None

    def _execute_via_queue(self, *, inputs: dict, model_type: str, prompt: str,
                           output_dir: Path, max_wait_seconds: int, settings: dict,
                           emit, cancel_requested, started: float) -> ToolResult:
        if not os.environ.get("BACKLOT_INTERNAL_TOKEN", "").strip():
            return ToolResult(success=False, error="Chưa có BACKLOT_INTERNAL_TOKEN cho chế độ queue.", model=model_type)
        request_id = str(inputs.get("client_request_id") or "").strip()
        if not (8 <= len(request_id) <= 128) or not all(ch.isalnum() or ch in "._:-" for ch in request_id):
            request_id = uuid.uuid4().hex
        submit: dict[str, Any] = {
            "model_type": model_type,
            "prompt": prompt,
            "client_request_id": request_id,
            "confirm_queue": True,
            "dispatch_now": bool(inputs.get("dispatch_now", False)),
            "max_wait_seconds": max_wait_seconds,
        }
        for key in ("width", "height", "num_frames", "num_inference_steps", "seed"):
            if inputs.get(key) is not None:
                submit[key] = int(inputs[key])
        if settings:
            submit["settings"] = settings
        emit("wan2gp_generate_submitting", model_type=model_type, queue_submit=True,
             parameters={key: submit[key] for key in
                         ("width", "height", "num_frames", "num_inference_steps", "seed") if key in submit})
        # Submit exactly once; never retry a generation POST (lost response
        # could otherwise queue a second paid job). The client_request_id
        # makes an accidental resubmit idempotent server-side anyway.
        created = self._queue_request("POST", "/api/wan2gp/jobs", payload=submit, timeout=30)
        job_id = str(created.get("job_id", "")) if isinstance(created, dict) else ""
        if not job_id or len(job_id) > 200:
            return ToolResult(success=False, error="Queue không trả job_id hợp lệ; không tự gửi lại để tránh render trùng.",
                              model=model_type)
        emit("wan2gp_generate_accepted", wan2gp_job_id=job_id, queue_job_id=job_id,
             remote_status=created.get("status") if isinstance(created, dict) else None,
             note="Job đã vào hàng đợi Wan2GP chung và hiện trong tab WanGP Jobs.")
        quoted = quote(job_id, safe="")
        deadline = time.monotonic() + max_wait_seconds
        last_state = None
        poll_failures = 0
        while time.monotonic() < deadline:
            if callable(cancel_requested) and cancel_requested():
                try:
                    self._queue_request("POST", f"/api/wan2gp/jobs/{quoted}/cancel", payload={}, timeout=30)
                except Exception:
                    pass
                return ToolResult(success=False, error="Yêu cầu đã được hủy; job trong hàng đợi đã được hủy.",
                                  data={"job_id": job_id, "queue_job_id": job_id, "status": "cancelled"}, model=model_type)
            try:
                snapshot = self._queue_request("GET", f"/api/wan2gp/jobs/{quoted}", timeout=30)
                if poll_failures:
                    poll_failures = 0
            except Exception as exc:
                poll_failures += 1
                emit("wan2gp_status_poll_retry", wan2gp_job_id=job_id, attempt=poll_failures,
                     error=str(exc)[:300], elapsed_seconds=round(time.monotonic() - started, 2))
                time.sleep(min(5, max(0.0, deadline - time.monotonic())))
                continue
            state = str(snapshot.get("status", "")).lower() if isinstance(snapshot, dict) else ""
            if state != last_state:
                emit("wan2gp_remote_job_progress", wan2gp_job_id=job_id, queue_job_id=job_id,
                     remote_status=state,
                     progress=snapshot.get("progress") if isinstance(snapshot, dict) else None,
                     remote_message=str(snapshot.get("message", ""))[:500] if isinstance(snapshot, dict) else "",
                     elapsed_seconds=round(time.monotonic() - started, 2))
                last_state = state
            if state in {"failed", "cancelled", "canceled", "error"}:
                message = str(snapshot.get("error") or snapshot.get("message") or state)[:1000] if isinstance(snapshot, dict) else state
                emit("wan2gp_remote_job_failed", wan2gp_job_id=job_id, queue_job_id=job_id, remote_status=state,
                     remote_message=message, elapsed_seconds=round(time.monotonic() - started, 2))
                return ToolResult(success=False, error=f"Wan2GP queue job {job_id} {state}: {message}",
                                  data={"job_id": job_id, "queue_job_id": job_id, "status": state}, model=model_type)
            if state == "completed":
                count = int(snapshot.get("output_count", 0) or 0) if isinstance(snapshot, dict) else 0
                if count < 1:
                    emit("wan2gp_completed_without_output", wan2gp_job_id=job_id, queue_job_id=job_id)
                    return ToolResult(success=False, error="Queue báo hoàn tất nhưng không có output.",
                                      data={"job_id": job_id, "queue_job_id": job_id}, model=model_type)
                output_paths = []
                for index in range(min(count, 20)):
                    emit("wan2gp_output_download_started", wan2gp_job_id=job_id, queue_job_id=job_id,
                         output_index=index, output_count=count)
                    target, media_type = self._download_queue_output(job_id, index, output_dir)
                    output_paths.append(target)
                    emit("wan2gp_output_downloaded", wan2gp_job_id=job_id, queue_job_id=job_id, output_index=index,
                         output_bytes=target.stat().st_size, media_type=media_type,
                         elapsed_seconds=round(time.monotonic() - started, 2))
                first = output_paths[0]
                return ToolResult(
                    success=True,
                    data={"job_id": job_id, "queue_job_id": job_id, "status": state, "output": str(first),
                          "outputs": [str(path) for path in output_paths], "output_count": len(output_paths),
                          "model_type": model_type},
                    artifacts=[str(path) for path in output_paths],
                    duration_seconds=round(time.monotonic() - started, 2),
                    model=model_type,
                )
            time.sleep(5)
        # Timed out: cancel so the queued job does not render later with no waiter.
        try:
            self._queue_request("POST", f"/api/wan2gp/jobs/{quoted}/cancel", payload={}, timeout=30)
        except Exception:
            pass
        emit("wan2gp_remote_job_timeout", wan2gp_job_id=job_id, queue_job_id=job_id,
             max_wait_seconds=max_wait_seconds, elapsed_seconds=round(time.monotonic() - started, 2))
        return ToolResult(success=False,
                          error=f"Wan2GP queue job {job_id} chưa xong sau thời hạn chờ; đã hủy job trong hàng đợi.",
                          data={"job_id": job_id, "queue_job_id": job_id, "status": "timeout"}, model=model_type)

    def _download_queue_output(self, job_id: str, index: int, output_dir: Path) -> tuple[Path, str]:
        token = os.environ.get("BACKLOT_INTERNAL_TOKEN", "").strip()
        url = self._queue_base_url() + f"/api/wan2gp/jobs/{quote(job_id, safe='')}/output?index={int(index)}"
        request = Request(url, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "*/*",
            "User-Agent": _RUNPOD_PROXY_USER_AGENT,
        })
        temp_path: Path | None = None
        target: Path | None = None
        media_type = "application/octet-stream"
        try:
            with urlopen(request, timeout=120) as response:
                content_type = response.headers.get("Content-Type", "").lower()
                if "json" in content_type:
                    raise RuntimeError("Queue output endpoint trả JSON thay vì media.")
                media_type = content_type.split(";", 1)[0].strip() or media_type
                disposition = response.headers.get("Content-Disposition", "")
                match = re.search(r"filename\*?=(?:UTF-8''|\")?([^\";]+)", disposition, re.IGNORECASE)
                filename = Path(match.group(1).strip()) if match else Path("")
                extension = filename.suffix or mimetypes.guess_extension(media_type) or ".bin"
                if not re.fullmatch(r"\.[A-Za-z0-9]{1,12}", extension):
                    extension = ".bin"
                stem = re.sub(r"[^A-Za-z0-9._-]+", "_", filename.stem)[:120] or f"output-{index}"
                target = output_dir / f"{index:02d}-{stem}{extension}"
                with tempfile.NamedTemporaryFile(prefix=".wan2gpq-", suffix=target.suffix,
                                                 dir=target.parent, delete=False) as tmp:
                    temp_path = Path(tmp.name)
                    total = 0
                    while True:
                        block = response.read(1024 * 1024)
                        if not block:
                            break
                        total += len(block)
                        if total > 2 * 1024 * 1024 * 1024:
                            raise RuntimeError("Media output vượt giới hạn lưu 2 GiB.")
                        tmp.write(block)
            if not temp_path or temp_path.stat().st_size <= 0:
                raise RuntimeError("Media output rỗng.")
            if target is not None and target.suffix.lower() == ".mp4":
                with temp_path.open("rb") as source:
                    header = source.read(12)
                if len(header) < 8 or header[4:8] != b"ftyp":
                    raise RuntimeError("Output MP4 không hợp lệ.")
            if target is None:
                raise RuntimeError("Wan2GP queue output không có đích lưu hợp lệ.")
            os.replace(temp_path, target)
        except HTTPError as exc:
            raise RuntimeError(f"Không tải được output từ queue (HTTP {exc.code}).") from None
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink(missing_ok=True)
        if target is None:
            raise RuntimeError("Wan2GP queue output không có đích lưu hợp lệ.")
        return target, media_type

    @staticmethod
    def _active_lease() -> dict[str, Any]:
        from backlot import gpu_sessions

        lease = gpu_sessions.active_lease()
        if not lease or lease.get("state") != "running" or not lease.get("pod_id"):
            raise RuntimeError("Chưa có phiên GPU OpenMontage đang chạy.")
        return lease

    @classmethod
    def _base_url(cls) -> str:
        lease = cls._active_lease()
        pod_id = str(lease["pod_id"]).strip()
        if not pod_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for ch in pod_id):
            raise RuntimeError("Pod ID của phiên GPU không hợp lệ.")
        return f"https://{pod_id}-7862.proxy.runpod.net/wangp-api/v1"

    def _request(self, method: str, path: str, payload: dict | None = None, timeout: int = 30) -> Any:
        token = os.environ.get("WANGP_API_TOKEN", "").strip()
        if not token:
            raise RuntimeError("WANGP_API_TOKEN chưa được cấp cho Backlot server.")
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = Request(
            self._base_url() + path,
            data=body,
            method=method,
            headers={"X-Wangp-Token": token, "Accept": "application/json",
                     "User-Agent": _RUNPOD_PROXY_USER_AGENT,
                     **({"Content-Type": "application/json"} if body else {})},
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                raw = response.read(8 * 1024 * 1024 + 1)
                if len(raw) > 8 * 1024 * 1024:
                    raise RuntimeError("Wan2GP response vượt giới hạn 8 MiB.")
                if not raw:
                    return {}
                return json.loads(raw.decode("utf-8"))
        except HTTPError as exc:
            if method.upper() == "GET" and path.startswith("/jobs/") and exc.code in {408, 429, 500, 502, 503, 504}:
                raise Wan2GPTransientPollError(f"Wan2GP status HTTP {exc.code}; sẽ thử đọc lại.") from None
            # Keep upstream validation details in the admin log. Do not include
            # the request payload, which can contain prompts or uploaded media.
            try:
                raw_detail = exc.read(4096).decode("utf-8", errors="replace").strip()
                parsed = json.loads(raw_detail) if raw_detail else None
                if isinstance(parsed, dict):
                    detail = next((parsed.get(key) for key in ("detail", "error", "message", "errors")
                                   if parsed.get(key)), raw_detail)
                    if not isinstance(detail, str):
                        detail = json.dumps(detail, ensure_ascii=False)
                else:
                    detail = raw_detail
            except Exception:
                detail = ""
            token = os.environ.get("WANGP_API_TOKEN", "").strip()
            if token:
                detail = detail.replace(token, "[redacted]")
            detail = " ".join(str(detail).split())[:800]
            suffix = f" Phản hồi: {detail}" if detail else ""
            raise RuntimeError(f"Wan2GP trả HTTP {exc.code} cho {path}.{suffix}") from None
        except URLError as exc:
            if method.upper() == "GET" and path.startswith("/jobs/"):
                raise Wan2GPTransientPollError(f"Wan2GP status tạm thời chưa kết nối được ({exc.reason}).") from None
            raise RuntimeError(f"Không kết nối được Wan2GP ({exc.reason}).") from None
        except TimeoutError:
            if method.upper() == "GET" and path.startswith("/jobs/"):
                raise Wan2GPTransientPollError("Đọc trạng thái Wan2GP bị timeout; sẽ thử lại.") from None
            raise

    @staticmethod
    def _project_output_dir(value: Any) -> Path:
        if not isinstance(value, str) or not value.strip():
            raise RuntimeError("Cần output_path là thư mục trong project Montage.")
        projects = (Path(__file__).resolve().parents[2] / "projects").resolve()
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            candidate = projects / candidate
        target = candidate.resolve()
        if not target.is_relative_to(projects):
            raise RuntimeError("Output phải nằm bên trong projects/<project>/.")
        relative_parts = target.relative_to(projects).parts
        if len(relative_parts) < 2 or relative_parts[1] not in {"renders", "assets"}:
            raise RuntimeError("Output phải thuộc thư mục renders/ hoặc assets/ của project.")
        if any(part in {"", ".", ".."} for part in relative_parts):
            raise RuntimeError("Đường dẫn output không hợp lệ.")
        target.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            raise RuntimeError("Không cho phép symlink trong đường dẫn output.")
        return target

    def _download_output(self, job_id: str, index: int, output_dir: Path, output_index: int) -> tuple[Path, str]:
        token = os.environ.get("WANGP_API_TOKEN", "").strip()
        url = self._base_url() + f"/jobs/{quote(job_id, safe='')}/output/{index}"
        request = Request(url, headers={"X-Wangp-Token": token,
                                       "Accept": "*/*",
                                       "User-Agent": _RUNPOD_PROXY_USER_AGENT})
        temp_path: Path | None = None
        target: Path | None = None
        media_type = "application/octet-stream"
        try:
            with urlopen(request, timeout=120) as response:
                content_type = response.headers.get("Content-Type", "").lower()
                if "json" in content_type:
                    raise RuntimeError("Wan2GP output endpoint trả JSON thay vì media.")
                media_type = content_type.split(";", 1)[0].strip() or media_type
                disposition = response.headers.get("Content-Disposition", "")
                filename_match = re.search(r"filename\*?=(?:UTF-8''|\")?([^\";]+)", disposition, re.IGNORECASE)
                filename = Path(filename_match.group(1) if filename_match else "").name
                extension = Path(filename).suffix or mimetypes.guess_extension(media_type) or ".bin"
                if not re.fullmatch(r"\.[A-Za-z0-9]{1,12}", extension):
                    extension = ".bin"
                stem = Path(filename).stem if filename else f"output-{output_index}"
                stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem)[:120] or f"output-{output_index}"
                target = output_dir / f"{output_index:02d}-{stem}{extension}"
                with tempfile.NamedTemporaryFile(prefix=".wan2gp-", suffix=target.suffix, dir=target.parent, delete=False) as tmp:
                    temp_path = Path(tmp.name)
                    total = 0
                    while True:
                        block = response.read(1024 * 1024)
                        if not block:
                            break
                        total += len(block)
                        if total > 2 * 1024 * 1024 * 1024:
                            raise RuntimeError("Media output vượt giới hạn lưu 2 GiB.")
                        tmp.write(block)
            if not temp_path or temp_path.stat().st_size <= 0:
                raise RuntimeError("Media output rỗng.")
            if target.suffix.lower() == ".mp4":
                with temp_path.open("rb") as src:
                    header = src.read(12)
                if len(header) < 8 or header[4:8] != b"ftyp":
                    raise RuntimeError("Output MP4 không hợp lệ.")
            os.replace(temp_path, target)
        except HTTPError as exc:
            raise RuntimeError(f"Không tải được output Wan2GP (HTTP {exc.code}).") from None
        finally:
            if temp_path and temp_path.exists():
                temp_path.unlink(missing_ok=True)
        if target is None:
            raise RuntimeError("Wan2GP output không có đích lưu hợp lệ.")
        return target, media_type

