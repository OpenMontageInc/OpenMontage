"""RunPod pilot client enforces the pinned template and no-volume policy."""
import io
import json
from urllib.request import Request

import pytest

from backlot.runpod_client import RunPodClient, pod_hourly_cost, pod_lifecycle_status
from backlot.gpu_sessions import PILOT_IMAGE, PILOT_TEMPLATE_ID


def test_runpod_v2_pod_price_and_lifecycle_fields_are_used():
    assert pod_hourly_cost({"cost": 0.42}) == 0.42
    assert pod_hourly_cost({"cost": 0, "costPerHr": 0.33}) == 0.33
    assert pod_hourly_cost({"cost": None}) is None
    assert pod_lifecycle_status({"status": "RUNNING"}) == "RUNNING"
    assert pod_lifecycle_status({"desiredStatus": "TERMINATED"}) == "TERMINATED"


class Response:
    def __init__(self, payload, status=200):
        self.data = json.dumps(payload).encode() if payload is not None else b""
        self.status = status
    def __enter__(self): return self
    def __exit__(self, *_args): return False
    def read(self): return self.data


def test_create_pilot_uses_a5000_200gb_ephemeral_disk_and_no_volume(monkeypatch):
    monkeypatch.setenv("MONTAGE_GPU_TEMPLATE_ID", PILOT_TEMPLATE_ID)
    monkeypatch.setenv("MONTAGE_GPU_WORKER_TOKEN", "worker-token")
    monkeypatch.setenv("WANGP_API_TOKEN", "wangp-token")
    monkeypatch.setenv("WANGP_AUTH_PASSWORD", "deepy-password")
    calls = []
    def opener(request: Request, timeout):
        calls.append((request, timeout))
        if request.full_url.endswith("/templates"):
            image = PILOT_IMAGE.split(":", 1)[0] + "@sha256:" + "a" * 64
            return Response([{"id": PILOT_TEMPLATE_ID, "image": image,
                              "disk": 200, "mounts": {},
                              "registry": "registry-auth-ref",
                              "env": {"WORKER_API_TOKEN": "worker-token",
                                      "WANGP_API_TOKEN": "wangp-token",
                                      "WANGP_AUTH_PASSWORD": "deepy-password"},
                              "ports": ["7862/http", "7863/http"]}])
        if "/pods?" in request.full_url:
            return Response([])
        if request.method == "POST" and request.full_url.endswith("/pods"):
            return Response({"id": "new-pod"}, 201)
        raise AssertionError((request.method, request.full_url))

    pod = RunPodClient("hidden", opener=opener).create_pilot_pod()
    assert pod["id"] == "new-pod"
    create = next(request for request, _ in calls if request.method == "POST")
    body = json.loads(create.data)
    assert body["templateId"] == PILOT_TEMPLATE_ID
    assert body["gpu"] == {"id": "NVIDIA RTX A5000", "count": 1}
    # v2 takes image/disk/registry from the validated template; do not add mounts.
    assert "disk" not in body
    assert "mounts" not in body


def test_refuses_wrong_template_and_existing_pod(monkeypatch):
    monkeypatch.setenv("MONTAGE_GPU_TEMPLATE_ID", PILOT_TEMPLATE_ID)
    monkeypatch.setenv("MONTAGE_GPU_WORKER_TOKEN", "worker-token")
    monkeypatch.setenv("WANGP_API_TOKEN", "wangp-token")
    monkeypatch.setenv("WANGP_AUTH_PASSWORD", "deepy-password")
    good = {"id": PILOT_TEMPLATE_ID,
            "image": PILOT_IMAGE.split(":", 1)[0] + "@sha256:" + "a" * 64,
            "disk": 200, "mounts": {},
            "registry": "registry-auth-ref",
            "env": {"WORKER_API_TOKEN": "worker-token",
                    "WANGP_API_TOKEN": "wangp-token",
                    "WANGP_AUTH_PASSWORD": "deepy-password"},
            "ports": ["7862/http", "7863/http"]}
    client = RunPodClient("hidden", opener=lambda req, **_: Response(
        [good] if req.full_url.endswith("/templates") else [{"name": "openmontage-gpu-pilot-abc123", "id": "old", "status": "RUNNING"}]
    ))
    reused = client.create_pilot_pod()
    assert reused["id"] == "old"

    wrong = dict(good, networkVolumeId="unexpected")
    bad_client = RunPodClient("hidden", opener=lambda req, **_: Response([wrong]))
    with pytest.raises(RuntimeError, match="không khớp"):
        bad_client.create_pilot_pod()

    wrong_mount = dict(good, networkVolumeId=None, mounts={"network": [{"path": "/workspace"}]})
    bad_mount_client = RunPodClient("hidden", opener=lambda req, **_: Response([wrong_mount]))
    with pytest.raises(RuntimeError, match="không khớp"):
        bad_mount_client.create_pilot_pod()


def test_create_pilot_ignores_stopped_legacy_pod_and_creates_a_new_one(monkeypatch):
    monkeypatch.setenv("MONTAGE_GPU_TEMPLATE_ID", PILOT_TEMPLATE_ID)
    monkeypatch.setenv("MONTAGE_GPU_WORKER_TOKEN", "worker-token")
    monkeypatch.setenv("WANGP_API_TOKEN", "wangp-token")
    monkeypatch.setenv("WANGP_AUTH_PASSWORD", "deepy-password")
    good = {"id": PILOT_TEMPLATE_ID,
            "image": PILOT_IMAGE.split(":", 1)[0] + "@sha256:" + "a" * 64,
            "disk": 200, "mounts": {}, "registry": "registry-auth-ref",
            "env": {"WORKER_API_TOKEN": "worker-token", "WANGP_API_TOKEN": "wangp-token",
                    "WANGP_AUTH_PASSWORD": "deepy-password"},
            "ports": ["7862/http", "7863/http"]}
    calls = []
    def opener(req: Request, timeout):
        calls.append(req)
        if req.full_url.endswith("/templates"):
            return Response([good])
        if "/pods?" in req.full_url:
            return Response([{"name": "openmontage-gpu-pilot", "id": "old", "status": "EXITED"}])
        if req.method == "POST" and req.full_url.endswith("/pods"):
            return Response({"id": "fresh", "cost": 0.27, "status": "CREATED"}, 201)
        raise AssertionError((req.method, req.full_url))

    pod = RunPodClient("hidden", opener=opener).create_pilot_pod()
    assert pod["id"] == "fresh"
    create = next(req for req in calls if req.method == "POST")
    name = json.loads(create.data)["name"]
    assert name.startswith("openmontage-gpu-pilot-")
    assert name != "openmontage-gpu-pilot"


def test_provider_http_errors_do_not_leak_body_or_credential():
    from urllib.error import HTTPError
    def fail(_request, **_kwargs):
        raise HTTPError("https://example.invalid", 401, "oops", {}, io.BytesIO(b"credential-body"))
    client = RunPodClient("secret-token", opener=fail)
    with pytest.raises(RuntimeError) as error:
        client.templates()
    assert "401" in str(error.value)
    assert "credential-body" not in str(error.value)
    assert "secret-token" not in str(error.value)


def test_provider_http_errors_keep_safe_diagnostic_fields():
    from urllib.error import HTTPError
    body = b'{"error":"No instances available","requestId":"private-id","token":"secret"}'
    def fail(_request, **_kwargs):
        raise HTTPError("https://example.invalid", 400, "oops", {}, io.BytesIO(body))
    client = RunPodClient("secret-token", opener=fail)
    with pytest.raises(RuntimeError) as error:
        client.templates()
    message = str(error.value)
    assert "No instances available" in message
    assert "private-id" not in message
    assert "secret" not in message


def test_provider_capacity_error_is_explained_without_echoing_provider_body():
    from urllib.error import HTTPError
    body = b'{"error":"create pod: There are no instances currently available"}'
    def fail(_request, **_kwargs):
        raise HTTPError("https://example.invalid", 500, "oops", {}, io.BytesIO(body))
    client = RunPodClient("secret-token", opener=fail)
    with pytest.raises(RuntimeError, match="RTX A5000") as error:
        client.templates()
    assert "HTTP 500" in str(error.value)
    assert "There are no instances currently available" in str(error.value)
    assert "secret-token" not in str(error.value)


def _good_template():
    return {"id": PILOT_TEMPLATE_ID,
            "image": PILOT_IMAGE.split(":", 1)[0] + "@sha256:" + "a" * 64,
            "disk": 200, "mounts": {}, "registry": "registry-auth-ref",
            "env": {"WORKER_API_TOKEN": "worker-token",
                    "WANGP_API_TOKEN": "wangp-token",
                    "WANGP_AUTH_PASSWORD": "deepy-password"},
            "ports": ["7862/http", "7863/http"]}


def _pilot_env(monkeypatch):
    monkeypatch.setenv("MONTAGE_GPU_TEMPLATE_ID", PILOT_TEMPLATE_ID)
    monkeypatch.setenv("MONTAGE_GPU_WORKER_TOKEN", "worker-token")
    monkeypatch.setenv("WANGP_API_TOKEN", "wangp-token")
    monkeypatch.setenv("WANGP_AUTH_PASSWORD", "deepy-password")


def test_refuses_reusing_existing_pilot_pod_on_wrong_gpu(monkeypatch):
    _pilot_env(monkeypatch)
    existing = {"name": "openmontage-gpu-pilot-abc123", "id": "old",
                "status": "RUNNING", "gpuTypeId": "NVIDIA GeForce RTX 4090"}

    def opener(req: Request, timeout):
        if req.full_url.endswith("/templates"):
            return Response([_good_template()])
        if "/pods?" in req.full_url:
            return Response([existing])
        raise AssertionError(f"must not create a pod here: {req.method} {req.full_url}")

    with pytest.raises(RuntimeError, match="khóa cứng"):
        RunPodClient("hidden", opener=opener).create_pilot_pod()


def test_refuses_new_pod_reported_on_wrong_gpu_and_requests_its_stop(monkeypatch):
    _pilot_env(monkeypatch)
    calls = []

    def opener(req: Request, timeout):
        calls.append((req.method, req.full_url))
        if req.full_url.endswith("/templates"):
            return Response([_good_template()])
        if "/pods?" in req.full_url:
            return Response([])
        if req.method == "POST" and req.full_url.endswith("/pods"):
            return Response({"id": "wrong-pod", "gpuTypeId": "NVIDIA GeForce RTX 4090"}, 201)
        if req.method == "DELETE" and req.full_url.endswith("/pods/wrong-pod"):
            return Response(None)
        if req.method == "GET" and "/pods/wrong-pod" in req.full_url:
            return Response({"id": "wrong-pod", "status": "TERMINATED"})
        raise AssertionError((req.method, req.full_url))

    with pytest.raises(RuntimeError, match="khóa cứng"):
        RunPodClient("hidden", opener=opener).create_pilot_pod()
    assert any(method == "DELETE" for method, _ in calls)
