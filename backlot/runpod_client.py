"""Minimal redacted RunPod REST client for the Montage pilot.

The client intentionally creates only the pinned A5000 template configuration
and never attaches a persistent or network volume. It does not log response
bodies or authorization details.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
import uuid
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from backlot import gpu_sessions

API_ROOT = "https://api.runpod.io/v2"


def _safe_provider_error(raw: bytes) -> str:
    """Extract useful provider diagnostics without retaining credentials."""
    try:
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = None

    messages: list[str] = []
    allowed_keys = {"error", "message", "detail", "errors", "code", "reason"}

    def collect(value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for child_key, child in value.items():
                if child_key.casefold() in allowed_keys:
                    collect(child, child_key)
        elif isinstance(value, list):
            for child in value[:5]:
                collect(child, key)
        elif isinstance(value, (str, int, float)) and key.casefold() in allowed_keys:
            messages.append(str(value))

    if payload is not None:
        collect(payload)
    detail = " ".join(dict.fromkeys(item.strip() for item in messages if item.strip()))
    detail = re.sub(r"(?i)bearer\s+[^\s,;]+", "Bearer [redacted]", detail)
    detail = re.sub(r"(?i)(api[_-]?key|token|secret|password)(\s*[=:]\s*)[^\s,;]+", r"\1\2[redacted]", detail)
    detail = re.sub(r"https?://\S+", "[url redacted]", detail)
    return detail[:500]


def pod_hourly_cost(pod: dict | None) -> float | None:
    """Read v2's `cost` while retaining compatibility with v1-shaped fixtures."""
    if not isinstance(pod, dict):
        return None
    for key in ("cost", "costPerHr", "adjustedCostPerHr"):
        try:
            value = float(pod.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value) and value > 0:
            return value
    return None


def pod_lifecycle_status(pod: dict | None) -> str:
    """Return the current v2 status (or legacy desiredStatus) consistently."""
    if not isinstance(pod, dict):
        return ""
    return str(pod.get("status") or pod.get("desiredStatus") or "").strip().upper()


def pod_claimed_gpu_template(pod: dict | None) -> tuple[str, str]:
    """Best-effort (template_id, gpu_type) claimed by a provider pod payload.

    Provider shapes vary between API versions, so every known field is
    checked. Empty strings mean "not reported" and never block reuse;
    a reported value that disagrees with the hard-pinned pilot config
    must fail closed (see create_pilot_pod).
    """
    if not isinstance(pod, dict):
        return "", ""
    template_id = str(pod.get("templateId") or pod.get("template_id") or "").strip()
    if not template_id and isinstance(pod.get("template"), dict):
        template_id = str(pod["template"].get("id") or "").strip()
    gpu = pod.get("gpuTypeId") or pod.get("gpu_type") or pod.get("gpuModel") or pod.get("gpuType")
    if not gpu and isinstance(pod.get("gpu"), dict):
        gpu = pod["gpu"].get("id")
    if not gpu and isinstance(pod.get("gpu"), str):
        gpu = pod["gpu"]
    return template_id, str(gpu or "").strip()


class RunPodClient:
    def __init__(self, token: str | None = None, *, opener: Callable[..., Any] = urlopen):
        self._token = (os.environ.get("RUNPOD_API_KEY", "") if token is None else token).strip()
        if not self._token:
            raise RuntimeError("RunPod API credential chưa cấu hình trên Backlot")
        self._opener = opener

    def _request(self, method: str, path: str, body: dict | None = None) -> Any:
        data = None if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
        request = Request(
            API_ROOT + path,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/json",
                "User-Agent": "openmontage-backlot/1.0",
                **({"Content-Type": "application/json"} if data is not None else {}),
            },
        )
        try:
            with self._opener(request, timeout=20) as response:
                raw = response.read()
                if not raw:
                    return None
                return json.loads(raw.decode("utf-8"))
        except HTTPError as exc:
            # Never propagate provider body verbatim: it may contain identifiers
            # or account-specific details. Give capacity failures a useful,
            # deliberately generic customer-facing message.
            raw_body = exc.read(4096)
            body = raw_body.decode("utf-8", errors="replace").casefold()
            if exc.code in {400, 500} and "instance" in body and "available" in body:
                detail = _safe_provider_error(raw_body)
                suffix = f" (HTTP {exc.code}: {detail})" if detail else f" (HTTP {exc.code})"
                raise RuntimeError(
                    "RunPod hiện không còn máy RTX A5000 khả dụng; chưa tạo Pod." + suffix
                ) from None
            detail = _safe_provider_error(raw_body)
            suffix = f": {detail}" if detail else ""
            raise RuntimeError(f"RunPod API trả HTTP {exc.code}{suffix}") from None
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Không gọi được RunPod API ({type(exc).__name__})") from None

    def templates(self) -> list[dict]:
        result = self._request("GET", "/templates")
        if isinstance(result, dict):
            return result.get("templates", []) if isinstance(result.get("templates"), list) else []
        return result if isinstance(result, list) else []

    def pods(self) -> list[dict]:
        result = self._request("GET", "/pods?includeTemplate=true&includeNetworkVolume=true")
        if isinstance(result, dict):
            return result.get("pods", []) if isinstance(result.get("pods"), list) else []
        return result if isinstance(result, list) else []

    def get_pod(self, pod_id: str) -> dict | None:
        try:
            result = self._request("GET", f"/pods/{pod_id}?includeTemplate=true")
        except RuntimeError as exc:
            if "HTTP 404" in str(exc):
                return None
            raise
        return result if isinstance(result, dict) else None

    def create_pilot_pod(self) -> dict:
        template_id = os.environ.get("MONTAGE_GPU_TEMPLATE_ID", gpu_sessions.PILOT_TEMPLATE_ID).strip()
        if template_id != gpu_sessions.PILOT_TEMPLATE_ID:
            raise RuntimeError("Template GPU không đúng template pilot đã xác minh")
        template = next((item for item in self.templates() if item.get("id") == template_id), None)
        if not template:
            raise RuntimeError("Không tìm thấy template GPU pilot")
        actual_image = str(template.get("image") or "")
        expected_repo = gpu_sessions.PILOT_IMAGE.split(":")[0]
        image_ok = (
            actual_image == gpu_sessions.PILOT_IMAGE
            or (actual_image.startswith(expected_repo + "@sha256:")
                and len(actual_image.split("@sha256:", 1)[1]) == 64)
        )
        if (not image_ok
                or template.get("disk") != gpu_sessions.PILOT_DISK_GB
                or template.get("volumeInGb") not in (None, 0)
                or template.get("networkVolumeId")
                or template.get("mounts")):
            raise RuntimeError("Cấu hình template GPU không khớp image/disk/no-volume yêu cầu")
        ports = {str(port).strip().lower() for port in template.get("ports", [])}
        if not {"7862/http", "7863/http"}.issubset(ports):
            raise RuntimeError("Template GPU pilot chưa mở đủ cổng Wan2GP và Montage worker")
        # containerRegistryAuthId maps to API's "registry" field
        if not str(template.get("registry") or "").strip():
            raise RuntimeError("Template chưa gắn Container Registry Credential cho image private")
        template_env = template.get("env") if isinstance(template.get("env"), dict) else {}
        worker_token = os.environ.get("MONTAGE_GPU_WORKER_TOKEN", "").strip()
        if not worker_token or str(template_env.get("WORKER_API_TOKEN", "")) != worker_token:
            raise RuntimeError("Worker token của template chưa khớp cấu hình Backlot")
        wangp_token = os.environ.get("WANGP_API_TOKEN", "").strip()
        if not wangp_token or str(template_env.get("WANGP_API_TOKEN", "")) != wangp_token:
            raise RuntimeError("Wan2GP API token của template chưa khớp cấu hình Backlot")
        auth_password = os.environ.get("WANGP_AUTH_PASSWORD", "").strip()
        if not auth_password or str(template_env.get("WANGP_AUTH_PASSWORD", "")) != auth_password:
            raise RuntimeError("Deepy/Studio chưa được khóa bằng mật khẩu riêng khớp cấu hình Backlot")
        # Never resume the old fixed-name Pod. Bao requested a fresh Pod for
        # queued customer jobs. A non-terminal Pod with our new prefix can be
        # the result of a prior create whose response timed out, so reuse that
        # in-flight allocation to prevent duplicate billable Pods.
        managed_prefix = "openmontage-gpu-pilot-"
        for existing in self.pods():
            if not str(existing.get("name") or "").startswith(managed_prefix):
                continue
            status = pod_lifecycle_status(existing)
            runtime = existing.get("runtime") if isinstance(existing.get("runtime"), dict) else {}
            runtime_status = str(runtime.get("status") or "").strip().upper()
            if (status not in {"EXITED", "TERMINATED", "STOPPED"}
                    and runtime_status not in {"EXITED", "TERMINATED", "STOPPED"}):
                claimed_template, claimed_gpu = pod_claimed_gpu_template(existing)
                if ((claimed_template and claimed_template != template_id)
                        or (claimed_gpu and claimed_gpu != gpu_sessions.PILOT_GPU_TYPE)):
                    raise RuntimeError(
                        "Pod pilot đang tồn tại không khớp khóa cứng "
                        f"template/GPU A5000 (template={claimed_template or '?'}, gpu={claimed_gpu or '?'}); "
                        "từ chối dùng lại để tránh chạy job hàng đợi trên GPU khác"
                    )
                return existing
        payload = {
            "templateId": template_id,
            "name": managed_prefix + uuid.uuid4().hex[:12],
            "gpu": {"id": gpu_sessions.PILOT_GPU_TYPE, "count": 1,
                     "minRamPerGpu": gpu_sessions.PILOT_MIN_RAM_GB},
        }
        result = self._request("POST", "/pods", payload)
        if not isinstance(result, dict) or not result.get("id"):
            raise RuntimeError("RunPod không trả thông tin Pod hợp lệ")
        claimed_template, claimed_gpu = pod_claimed_gpu_template(result)
        if ((claimed_template and claimed_template != template_id)
                or (claimed_gpu and claimed_gpu != gpu_sessions.PILOT_GPU_TYPE)):
            try:
                self.delete_pod(str(result["id"]))
            except Exception:
                pass
            raise RuntimeError(
                "RunPod trả Pod không khớp khóa cứng template/GPU A5000; "
                "đã gửi lệnh dừng Pod và từ chối dùng Pod này cho hàng đợi"
            )
        return result

    @staticmethod
    def worker_url(pod_id: str) -> str:
        """Return RunPod's HTTPS proxy URL for the authenticated worker port."""
        safe_id = str(pod_id).strip()
        if not safe_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for ch in safe_id):
            raise ValueError("RunPod Pod ID không hợp lệ")
        return f"https://{safe_id}-7863.proxy.runpod.net"

    def delete_pod(self, pod_id: str) -> dict[str, bool]:
        self._request("DELETE", f"/pods/{pod_id}")
        # DELETE is asynchronous. Do not tell the UI the clock stopped until
        # RunPod reports the instance gone/terminated.
        for _ in range(8):
            pod = self.get_pod(pod_id)
            if pod is None:
                return {"confirmed": True}
            desired = pod_lifecycle_status(pod)
            runtime = pod.get("runtime") if isinstance(pod.get("runtime"), dict) else {}
            current = str(runtime.get("status", "")).upper()
            if desired == "TERMINATED" or current in {"EXITED", "TERMINATED"}:
                return {"confirmed": True}
            time.sleep(1)
        return {"confirmed": False}
