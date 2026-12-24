"""Read-only RunPod inventory checks for Montage GPU preflight.

This module never provisions, starts, stops, or updates a Pod. Its response is
safe to expose to an authenticated administrator: provider IDs and credentials
are reduced to boolean checks and human-readable blockers.
"""

from __future__ import annotations

import json
import hmac
import os
from typing import Any, Callable
from urllib.request import Request, urlopen

RUNPOD_REST = "https://api.runpod.io/v2"
EXPECTED_IMAGE = "ghcr.io/trangiabao-vip/ai-video-engine:montage-gpu-pipeline-fixed"
EXPECTED_CONTAINER_DISK_GB = 200
EXPECTED_PORTS = {"7862/http", "7863/http"}


def _matches_worker_image(value: Any) -> bool:
    image = str(value or "")
    if image == EXPECTED_IMAGE:
        return True
    repository = EXPECTED_IMAGE.split(":", 1)[0]
    digest = image.removeprefix(repository + "@sha256:")
    return image.startswith(repository + "@sha256:") and len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest.lower())


def _get_json(url: str, token: str, opener: Callable[..., Any] = urlopen) -> Any:
    request = Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "openmontage-backlot/1.0",
    })
    with opener(request, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))


def inspect_runpod_readiness(env: dict[str, str] | None = None,
                             get_json: Callable[[str, str], Any] | None = None) -> dict[str, Any]:
    """Check configured RunPod assets without triggering any billable action."""
    env = os.environ if env is None else env
    get_json = _get_json if get_json is None else get_json
    token = env.get("RUNPOD_API_KEY", "").strip()
    template_id = env.get("MONTAGE_GPU_TEMPLATE_ID", "").strip()
    worker_token = env.get("MONTAGE_GPU_WORKER_TOKEN", "").strip()
    wangp_token = env.get("WANGP_API_TOKEN", "").strip()
    wangp_auth_password = env.get("WANGP_AUTH_PASSWORD", "").strip()
    checks = {
        "api_credential_configured": bool(token),
        "template_configured": bool(template_id),
        "worker_credential_configured": bool(worker_token),
        "runpod_api_reachable": False,
        "template_matches": False,
        "container_disk_matches": False,
        "no_persistent_volume": False,
        "worker_ports_match": False,
        "template_registry_auth_configured": False,
        "worker_runtime_verified": False,
        "template_worker_credential_matches": False,
        "wangp_api_credential_configured": bool(wangp_token),
        "wangp_auth_credential_configured": bool(wangp_auth_password),
        "template_wangp_api_credential_matches": False,
        "template_wangp_auth_credential_matches": False,
    }
    blockers: list[str] = []
    if not token:
        blockers.append("RunPod API credential chưa được cấu hình ở server.")
    if not template_id:
        blockers.append("Chưa cấu hình MONTAGE_GPU_TEMPLATE_ID.")
    if not worker_token:
        blockers.append("Chưa cấu hình MONTAGE_GPU_WORKER_TOKEN phía Backlot để gọi worker có xác thực.")
    if not wangp_token:
        blockers.append("Chưa cấu hình WANGP_API_TOKEN để xác thực API model Wan2GP.")
    if not wangp_auth_password:
        blockers.append("Chưa cấu hình WANGP_AUTH_PASSWORD để khóa Deepy/Studio trên Pod.")
    if token:
        try:
            templates = get_json(f"{RUNPOD_REST}/templates", token)
            if isinstance(templates, dict):
                templates = templates.get("templates", [])
            checks["runpod_api_reachable"] = True
            template = next((item for item in templates if item.get("id") == template_id), None) if template_id else None
            if template:
                checks["container_disk_matches"] = template.get("disk", template.get("containerDiskInGb")) == EXPECTED_CONTAINER_DISK_GB
                # RunPod REST v2 represents mounts as one object; reject any
                # non-empty mount config instead of checking only removed v1 fields.
                checks["no_persistent_volume"] = (
                    not template.get("volumeInGb") and not template.get("networkVolumeId")
                    and not template.get("mounts")
                )
                checks["template_matches"] = _matches_worker_image(template.get("image", template.get("imageName")))
                ports = {str(port).strip().lower() for port in template.get("ports", [])}
                checks["worker_ports_match"] = EXPECTED_PORTS.issubset(ports)
                checks["template_registry_auth_configured"] = bool(str(template.get("registry", template.get("containerRegistryAuthId")) or "").strip())
                template_env = template.get("env") if isinstance(template.get("env"), dict) else {}
                template_worker_token = str(template_env.get("WORKER_API_TOKEN", ""))
                checks["template_worker_credential_matches"] = bool(worker_token) and hmac.compare_digest(template_worker_token, worker_token)
                template_wangp_token = str(template_env.get("WANGP_API_TOKEN", ""))
                template_auth_password = str(template_env.get("WANGP_AUTH_PASSWORD", ""))
                checks["template_wangp_api_credential_matches"] = bool(wangp_token) and hmac.compare_digest(template_wangp_token, wangp_token)
                checks["template_wangp_auth_credential_matches"] = bool(wangp_auth_password) and hmac.compare_digest(template_auth_password, wangp_auth_password)
                if not checks["template_matches"]:
                    blockers.append("Template Montage chưa dùng image worker riêng `montage-gpu-pipeline`.")
                if not checks["container_disk_matches"]:
                    blockers.append("Template worker phải cấu hình container disk tạm đúng 200 GB.")
                if not checks["no_persistent_volume"]:
                    blockers.append("Template worker pilot không được gắn volume bền vững/network volume.")
                if not checks["worker_ports_match"]:
                    blockers.append("Template phải mở đúng các cổng HTTP worker 7862 và 7863.")
                if not checks["template_registry_auth_configured"]:
                    blockers.append("Template image private chưa gắn Container Registry Credential để RunPod pull image.")
                if not checks["template_worker_credential_matches"]:
                    blockers.append("Worker token trong template không khớp credential cấu hình ở Backlot.")
                if not checks["template_wangp_api_credential_matches"]:
                    blockers.append("Wan2GP API token trong template không khớp cấu hình Backlot.")
                if not checks["template_wangp_auth_credential_matches"]:
                    blockers.append("Mật khẩu Deepy/Studio trên template không khớp secret riêng ở Backlot.")
            elif template_id:
                blockers.append("Không tìm thấy template GPU đã cấu hình trong tài khoản RunPod.")
        except Exception as exc:  # Do not serialize provider response or request headers.
            blockers.append(f"Không kiểm tra được RunPod API ({type(exc).__name__}).")

    static_ready = all(checks[key] for key in (
        "api_credential_configured", "template_configured", "worker_credential_configured",
        "runpod_api_reachable", "template_matches", "container_disk_matches",
        "no_persistent_volume", "worker_ports_match", "template_registry_auth_configured",
        "template_worker_credential_matches",
        "wangp_api_credential_configured", "wangp_auth_credential_configured",
        "template_wangp_api_credential_matches", "template_wangp_auth_credential_matches",
    ))
    if not static_ready:
        blockers.append("Cấu hình tĩnh GPU chưa đạt; chưa được phép tạo Pod.")
    return {
        "ready": static_ready,
        "read_only": True,
        "provisioning_enabled": static_ready,
        "checks": checks,
        "blockers": blockers,
    }
