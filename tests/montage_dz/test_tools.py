"""The OpenMontage tool adapters must behave like the library they wrap."""

from __future__ import annotations

import json

import pytest

from tools.tool_registry import registry


@pytest.fixture(scope="module", autouse=True)
def _discovered():
    registry.discover()


DZ_TOOLS = [
    "dz_intake",
    "dz_creative_plan",
    "dz_voice_narrate",
    "dz_render",
    "dz_quality_gate",
    "dz_schedule",
    "dz_publish",
    "dz_ad_research",
]


@pytest.mark.parametrize("name", DZ_TOOLS)
def test_tool_is_registered_with_a_resolvable_skill(name):
    tool = registry.get(name)
    assert tool is not None, f"{name} did not register"
    info = tool.get_info()
    assert info["capability"]
    assert info["agent_skills"]
    for skill in info["agent_skills"]:
        assert (
            __import__("pathlib").Path(".agents/skills") / skill / "SKILL.md"
        ).exists() or (
            __import__("pathlib").Path(".agents/skills") / f"{skill}.md"
        ).exists()


@pytest.mark.parametrize("name", DZ_TOOLS)
def test_tool_reports_an_input_schema(name):
    schema = registry.get(name).get_info()["input_schema"]
    assert schema.get("type") == "object"
    assert inner_required_ok(schema)


def inner_required_ok(schema: dict) -> bool:
    required = schema.get("required") or []
    return all(key in (schema.get("properties") or {}) for key in required)


def test_intake_reports_photo_sizes(product_dir):
    result = registry.get("dz_intake").execute({"product": str(product_dir)})
    assert result.success
    assert result.data["photos"]
    assert result.data["product"]["slug"]
    for warning in result.data["warnings"]:
        assert "width" in warning or "soft" in warning


def test_intake_fails_loudly_for_a_missing_product(tmp_path):
    result = registry.get("dz_intake").execute({"product": str(tmp_path / "nope")})
    assert not result.success
    assert result.error


def test_plan_then_qa_roundtrip(product_dir):
    plan_result = registry.get("dz_creative_plan").execute(
        {"product": str(product_dir), "variants": 2, "target_seconds": 40, "seed": 11}
    )
    assert plan_result.success
    plans = plan_result.data["plans"]
    assert len(plans) == 2
    assert len({json.dumps(p["signature"], sort_keys=True) for p in plans}) == 2

    qa = registry.get("dz_quality_gate").execute(
        {"plan": plans[0], "product": str(product_dir), "siblings": plans[1:], "write_report": False}
    )
    assert qa.success, qa.data.get("blocking")
    assert qa.data["verdict"] in {"ship", "review"}


def test_qa_blocks_an_msa_script(product_dir):
    plan_result = registry.get("dz_creative_plan").execute(
        {"product": str(product_dir), "variants": 1, "target_seconds": 30, "seed": 2}
    )
    plan = plan_result.data["plans"][0]
    for beat in plan["beats"]:
        beat["line"] = "سوف نقدم لكم منتجاً مميزاً لأنكم تستحقون الأفضل"
    qa = registry.get("dz_quality_gate").execute(
        {"plan": plan, "product": str(product_dir), "write_report": False}
    )
    assert qa.success is False
    assert qa.data["verdict"] == "block"
    assert any("MSA" in message or "دارجة" in message for message in qa.data["blocking"])


def test_schedule_is_in_the_algerian_evening():
    result = registry.get("dz_schedule").execute({"count": 2, "days": 2})
    assert result.success
    for slot in result.data["slots"]:
        assert int(slot["slot"]["start"].split(":")[0]) >= 14
        assert slot["slot"]["reason"]


def test_publish_without_a_token_queues_a_full_package(product_dir, tmp_path, monkeypatch):
    plan = registry.get("dz_creative_plan").execute(
        {"product": str(product_dir), "variants": 1, "target_seconds": 12, "seed": 5}
    ).data["plans"][0]
    video = tmp_path / "final.mp4"
    video.write_bytes(b"\x00" * 4096)
    monkeypatch.delenv("TIKTOK_ACCESS_TOKEN", raising=False)
    result = registry.get("dz_publish").execute(
        {"video_path": str(video), "plan": plan, "scheduled_utc": "2026-12-11T20:00+00:00"}
    )
    assert result.success
    assert result.data["status"] == "queued"
    assert result.data["mode"] == "queue"


def test_voice_works_without_any_api_key(product_dir, monkeypatch, tmp_path):
    """The narration path is keyless: a local engine must voice the plan."""
    from montage_dz import tts_opensource

    plan = registry.get("dz_creative_plan").execute(
        {"product": str(product_dir), "variants": 1, "target_seconds": 8, "seed": 6}
    ).data["plans"][0]
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("MONTAGE_DZ_ALLOW_SILENT_VOICE", raising=False)

    result = registry.get("dz_voice_narrate").execute(
        {"plan": plan, "output_path": str(tmp_path / "voice.wav"), "allow_placeholder": True}
    )
    if tts_opensource.espeak_available():
        assert result.success, result.error
        assert result.data["status"] == "ok"
        assert result.data["voice_id"].startswith("opensource:")
        assert result.data["duration"] > 0
    else:
        assert result.success  # preview silence when no engine is installed
        assert result.data["status"] == "silent_placeholder"


def test_research_summarises_the_corpus():
    result = registry.get("dz_ad_research").execute({})
    assert result.success
    learned = result.data["learned"]
    assert "teardowns" in learned
    if learned["teardowns"]:
        assert learned["median_avg_shot_seconds"] > 0
