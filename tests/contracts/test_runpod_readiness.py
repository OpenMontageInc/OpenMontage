from backlot.runpod_readiness import inspect_runpod_readiness


TEMPLATE_ID = "verified-template"


def test_missing_server_configuration_fails_closed_without_api_call() -> None:
    def unexpected_call(_url: str, _token: str):
        raise AssertionError("RunPod must not be called without server configuration")

    result = inspect_runpod_readiness({}, get_json=unexpected_call)
    assert result["ready"] is False
    assert result["read_only"] is True
    assert result["provisioning_enabled"] is False
    assert result["checks"]["api_credential_configured"] is False
    assert result["checks"]["worker_credential_configured"] is False
    assert not any("secret" in key.lower() or "token" in key.lower() for key in result)


def test_matching_worker_template_uses_200gb_temporary_disk_and_no_volume() -> None:
    calls: list[tuple[str, str]] = []

    def fake_get_json(url: str, token: str):
        calls.append((url, token))
        assert url.endswith("/templates")
        return {"templates": [{
            "id": TEMPLATE_ID,
            "image": "ghcr.io/trangiabao-vip/ai-video-engine@sha256:" + "a" * 64,
            "disk": 200,
            "mounts": {},
            "ports": ["7862/http", "7863/http"],
            "registry": "registry-auth-ref",
            "env": {
                "WORKER_API_TOKEN": "also-do-not-return-this",
                "WANGP_API_TOKEN": "wangp-secret",
                "WANGP_AUTH_PASSWORD": "studio-secret",
            },
        }]}

    result = inspect_runpod_readiness({
        "RUNPOD_API_KEY": "do-not-return-this",
        "MONTAGE_GPU_TEMPLATE_ID": TEMPLATE_ID,
        "MONTAGE_GPU_WORKER_TOKEN": "also-do-not-return-this",
        "WANGP_API_TOKEN": "wangp-secret",
        "WANGP_AUTH_PASSWORD": "studio-secret",
    }, get_json=fake_get_json)

    assert len(calls) == 1
    assert result["checks"]["runpod_api_reachable"] is True
    assert result["checks"]["template_matches"] is True
    assert result["checks"]["container_disk_matches"] is True
    assert result["checks"]["no_persistent_volume"] is True
    assert result["checks"]["worker_ports_match"] is True
    assert result["checks"]["template_registry_auth_configured"] is True
    assert result["checks"]["template_worker_credential_matches"] is True
    assert result["checks"]["template_wangp_api_credential_matches"] is True
    assert result["checks"]["template_wangp_auth_credential_matches"] is True
    assert result["checks"]["worker_runtime_verified"] is False
    assert result["ready"] is True
    assert result["provisioning_enabled"] is True
    assert "do-not-return-this" not in repr(result)
    assert "also-do-not-return-this" not in repr(result)


def test_wrong_image_disk_or_volume_remains_unavailable() -> None:
    def wrong_template(_url: str, _token: str):
        return [{
            "id": TEMPLATE_ID,
            "image": "ghcr.io/trangiabao-vip/ai-video-engine:baobaooo-studio",
            "disk": 120,
            "volumeInGb": 20,
            "networkVolumeId": "must-not-be-attached",
            "ports": ["7862/http"],
        }]

    result = inspect_runpod_readiness({
        "RUNPOD_API_KEY": "hidden",
        "MONTAGE_GPU_TEMPLATE_ID": TEMPLATE_ID,
    }, get_json=wrong_template)
    assert result["checks"]["template_matches"] is False
    assert result["checks"]["container_disk_matches"] is False
    assert result["checks"]["no_persistent_volume"] is False
    assert result["checks"]["worker_ports_match"] is False
    assert result["checks"]["template_registry_auth_configured"] is False
    assert result["ready"] is False
    assert "must-not-be-attached" not in repr(result)


def test_runpod_v2_rejects_any_configured_mount() -> None:
    result = inspect_runpod_readiness(
        {"RUNPOD_API_KEY": "hidden", "MONTAGE_GPU_TEMPLATE_ID": TEMPLATE_ID},
        get_json=lambda *_: [{
            "id": TEMPLATE_ID,
            "image": "ghcr.io/trangiabao-vip/ai-video-engine@sha256:" + "b" * 64,
            "disk": 200,
            "mounts": {"network": [{"id": "private-volume", "path": "/workspace"}]},
            "registry": "private-registry",
        }],
    )
    assert result["checks"]["template_matches"] is True
    assert result["checks"]["container_disk_matches"] is True
    assert result["checks"]["no_persistent_volume"] is False
    assert result["ready"] is False


def test_api_errors_remain_unavailable_without_leaking_credential() -> None:
    failed = inspect_runpod_readiness(
        {"RUNPOD_API_KEY": "hidden"},
        get_json=lambda *_: (_ for _ in ()).throw(TimeoutError()),
    )
    assert failed["checks"]["runpod_api_reachable"] is False
    assert failed["ready"] is False
    assert "hidden" not in repr(failed)


def test_readiness_uses_runpod_v2_endpoint_and_template_fields() -> None:
    calls = []

    def fake_get_json(url: str, _token: str):
        calls.append(url)
        return [{"id": TEMPLATE_ID, "image": "image", "disk": 200, "mounts": {}, "registry": "auth"}]

    inspect_runpod_readiness({"RUNPOD_API_KEY": "hidden", "MONTAGE_GPU_TEMPLATE_ID": TEMPLATE_ID},
                             get_json=fake_get_json)
    assert calls == ["https://api.runpod.io/v2/templates"]
