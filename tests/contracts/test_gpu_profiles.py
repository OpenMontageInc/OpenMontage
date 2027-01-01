"""GPU mode keeps the existing customer pipeline manifests authoritative."""

from lib.pipeline_loader import load_pipeline
from backlot.gpu_profiles import (
    INTERNAL_PIPELINES,
    PROFILE_VERSION,
    build_pipeline_catalog,
    build_pipeline_profile,
    customer_pipeline_names,
)


def test_catalog_covers_every_customer_pipeline_and_not_internal_smoke() -> None:
    catalog = build_pipeline_catalog()
    expected = customer_pipeline_names()
    assert len(expected) >= 13
    assert "cartoon-3d-short" in expected
    assert [item["pipeline"] for item in catalog["pipelines"]] == expected
    assert "framework-smoke" in INTERNAL_PIPELINES
    assert "framework-smoke" not in expected


def test_profiles_preserve_manifest_stage_order_skills_and_approval_gates() -> None:
    for name in customer_pipeline_names():
        manifest = load_pipeline(name)
        profile = build_pipeline_profile(name)
        assert profile["version"] == PROFILE_VERSION
        assert [stage["name"] for stage in profile["stages"]] == [
            stage["name"] for stage in manifest["stages"]
        ]
        for actual, declared in zip(profile["stages"], manifest["stages"]):
            assert actual["skill"] == declared.get("skill")
            assert actual["approval_required"] is bool(declared.get("human_approval_default", False))
            assert actual["required_artifacts_in"] == declared.get("required_artifacts_in", [])
            assert actual["produces"] == declared.get("produces", [])


def test_media_generation_is_demand_driven_and_other_stages_stay_cpu() -> None:
    for name in customer_pipeline_names():
        profile = build_pipeline_profile(name)
        for stage in profile["stages"]:
            if stage["gpu_routes"]:
                assert stage["compute"] == "gpu_on_demand"
                assert stage["role"] == "gpu_media_generation_if_required"
            else:
                assert stage["compute"] == "cpu"


def test_gpu_route_candidates_are_explicit_and_not_claimed_live_ready() -> None:
    profile = build_pipeline_profile("animated-explainer")
    assets = next(stage for stage in profile["stages"] if stage["name"] == "assets")
    by_tool = {route["tool"]: route for route in assets["gpu_routes"]}
    assert by_tool["video_selector"]["model"] == "ltx2_25_22B"
    assert by_tool["video_selector"]["model_type"] == "ltx2_25_22B"
    assert by_tool["image_selector"]["model"] == "flux"
    assert by_tool["image_selector"]["model_type"] == "flux"
    assert by_tool["tts_selector"]["provider"] == "VieNeu-TTS"
    assert by_tool["tts_selector"]["verified"] is True
    assert by_tool["music_gen"]["model"] == "ace_step_v1"
    assert by_tool["music_gen"]["model_type"] == "ace_step_v1"
    assert by_tool["video_selector"]["verified"] is False
    assert by_tool["image_selector"]["verified"] is False
    assert by_tool["music_gen"]["verified"] is False
    clip_factory = build_pipeline_profile("clip-factory")
    clip_assets = next(stage for stage in clip_factory["stages"] if stage["name"] == "assets")
    assert clip_assets["gpu_routes"] == []
    assert clip_assets["compute"] == "cpu"


def test_profiles_do_not_claim_gpu_runtime_is_ready_or_provision_a_pod() -> None:
    profile = build_pipeline_profile("animation")
    assert profile["execution_ready"] is False
    assert profile["blockers"]
    assert "benchmark" in " ".join(profile["blockers"])
    assert profile["gpu_lock"] == {
        "gpu_type": "NVIDIA RTX A5000",
        "template_id": "m0g99a9469",
    }


def test_unknown_and_internal_pipeline_are_rejected() -> None:
    for name in ("missing", "framework-smoke"):
        try:
            build_pipeline_profile(name)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{name} must not be exposed as a customer GPU profile")
