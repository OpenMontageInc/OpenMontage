"""Contract tests for the fal-hosted Kling tool (tools/video/kling_video.py).

Payloads are checked against a snapshot of fal's published input schemas
(tests/fixtures/fal_kling_video_input_schemas.json), not against the tool's
own table, so a field-name or enum drift shows up here. No network: the
session guard in tests/conftest.py blocks it.

Regression cover for the Dec 2026 defects: v3 image-to-video start frame sent
as ``image_url``; ``generate_audio`` left to fal's default (true, billed
higher); durations limited to 5/10; v3 standard priced at $0.10 per 5 s.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.video.kling_video import VARIANTS, KlingVideo

SNAPSHOT = json.loads(
    (Path(__file__).parents[1] / "fixtures/fal_kling_video_input_schemas.json").read_text(
        encoding="utf-8"
    )
)["endpoints"]

IMAGE = "https://example.com/start.png"


@pytest.fixture
def tool() -> KlingVideo:
    return KlingVideo()


def _routes():
    for variant, spec in VARIANTS.items():
        for operation in spec["operations"]:
            yield variant, operation


def _inputs(variant: str, operation: str, **extra):
    inputs = {"prompt": "a lantern sways", "model_variant": variant, "operation": operation}
    if operation == "image_to_video":
        inputs["image_url"] = IMAGE
    else:
        inputs["aspect_ratio"] = "9:16"
    inputs.update(extra)
    return inputs


# ------------------------------------------------------------------
# Payload field names
# ------------------------------------------------------------------


@pytest.mark.parametrize("variant,operation", list(_routes()))
def test_every_route_exists_on_fal(tool, variant, operation):
    endpoint, _ = tool.build_payload(_inputs(variant, operation))
    assert endpoint in SNAPSHOT, f"{endpoint} is not a published fal endpoint"


@pytest.mark.parametrize("variant,operation", list(_routes()))
def test_payload_uses_only_schema_fields_and_meets_required(tool, variant, operation):
    endpoint, payload = tool.build_payload(_inputs(variant, operation))
    schema = SNAPSHOT[endpoint]
    unknown = set(payload) - set(schema["properties"])
    assert not unknown, f"{endpoint} does not accept {sorted(unknown)}"
    missing = set(schema["required"]) - set(payload)
    assert not missing, f"{endpoint} requires {sorted(missing)}"
    duration_enum = schema["properties"]["duration"]["enum"]
    assert payload["duration"] in duration_enum


@pytest.mark.parametrize("variant", ["v3/standard", "v3/pro"])
def test_v3_image_to_video_sends_start_image_url(tool, variant):
    endpoint, payload = tool.build_payload(_inputs(variant, "image_to_video"))
    assert endpoint == f"fal-ai/kling-video/{variant}/image-to-video"
    assert payload["start_image_url"] == IMAGE
    assert "image_url" not in payload
    assert "aspect_ratio" not in payload  # not in the i2v schema


@pytest.mark.parametrize("variant", ["v2.1/master", "v2.1/pro", "v2.1/standard"])
def test_v21_image_to_video_keeps_image_url(tool, variant):
    _, payload = tool.build_payload(_inputs(variant, "image_to_video"))
    assert payload["image_url"] == IMAGE
    assert "start_image_url" not in payload


def test_image_field_table_matches_fal_schema():
    for variant, spec in VARIANTS.items():
        if "image_to_video" not in spec["operations"]:
            continue
        props = SNAPSHOT[f"fal-ai/kling-video/{variant}/image-to-video"]["properties"]
        assert spec["image_field"] in props
        other = {"image_url", "start_image_url"} - {spec["image_field"]}
        assert not other & set(props)


def test_image_to_video_without_image_is_rejected(tool):
    inputs = _inputs("v3/standard", "image_to_video")
    del inputs["image_url"]
    with pytest.raises(ValueError, match="image_url"):
        tool.build_payload(inputs)


@pytest.mark.parametrize("variant", ["v2.1/pro", "v2.1/standard"])
def test_text_to_video_rejected_where_fal_has_no_endpoint(tool, variant):
    with pytest.raises(ValueError, match="does not support text_to_video"):
        tool.build_payload(_inputs(variant, "text_to_video"))


# ------------------------------------------------------------------
# generate_audio
# ------------------------------------------------------------------


def test_generate_audio_input_defaults_false(tool):
    prop = tool.input_schema["properties"]["generate_audio"]
    assert prop["type"] == "boolean" and prop["default"] is False


@pytest.mark.parametrize("variant", ["v3/standard", "v3/pro"])
@pytest.mark.parametrize("operation", ["text_to_video", "image_to_video"])
def test_v3_sends_generate_audio_false_by_default(tool, variant, operation):
    _, payload = tool.build_payload(_inputs(variant, operation))
    # Must be explicit: fal's own default is true.
    assert payload["generate_audio"] is False
    endpoint = f"fal-ai/kling-video/{variant}/{operation.replace('_', '-')}"
    assert SNAPSHOT[endpoint]["properties"]["generate_audio"]["default"] is True


def test_v3_generate_audio_opt_in(tool):
    _, payload = tool.build_payload(
        _inputs("v3/standard", "image_to_video", generate_audio=True)
    )
    assert payload["generate_audio"] is True


def test_v21_never_sends_generate_audio_and_rejects_opt_in(tool):
    _, payload = tool.build_payload(_inputs("v2.1/master", "image_to_video"))
    assert "generate_audio" not in payload
    with pytest.raises(ValueError, match="no native audio"):
        tool.build_payload(_inputs("v2.1/master", "image_to_video", generate_audio=True))


# ------------------------------------------------------------------
# Duration validation
# ------------------------------------------------------------------


def test_input_schema_duration_enum_is_3_to_15(tool):
    assert tool.input_schema["properties"]["duration"]["enum"] == [
        str(s) for s in range(3, 16)
    ]


def test_duration_tables_match_fal_schema():
    for variant, spec in VARIANTS.items():
        for operation in spec["operations"]:
            endpoint = f"fal-ai/kling-video/{variant}/{operation.replace('_', '-')}"
            fal_enum = SNAPSHOT[endpoint]["properties"]["duration"]["enum"]
            assert list(spec["durations"]) == fal_enum, endpoint


@pytest.mark.parametrize("duration", ["3", "8", "15"])
def test_v3_accepts_full_range(tool, duration):
    _, payload = tool.build_payload(
        _inputs("v3/standard", "image_to_video", duration=duration)
    )
    assert payload["duration"] == duration


@pytest.mark.parametrize("duration", [8, 8.0])
def test_numeric_duration_is_normalized(tool, duration):
    _, payload = tool.build_payload(
        _inputs("v3/standard", "text_to_video", duration=duration)
    )
    assert payload["duration"] == "8"


@pytest.mark.parametrize("duration", ["2", "16", "7.5"])
def test_v3_rejects_out_of_range(tool, duration):
    with pytest.raises(ValueError, match="duration"):
        tool.build_payload(_inputs("v3/standard", "text_to_video", duration=duration))


def test_v21_rejects_v3_only_duration(tool):
    with pytest.raises(ValueError, match="allowed: 5, 10"):
        tool.build_payload(_inputs("v2.1/standard", "image_to_video", duration="8"))


# ------------------------------------------------------------------
# Cost estimate (USD/s from fal model pages, checked 2026-12-18/19)
# ------------------------------------------------------------------


@pytest.mark.parametrize(
    "variant,duration,audio,expected",
    [
        ("v3/standard", "5", False, 0.42),
        ("v3/standard", "10", False, 0.84),
        ("v3/standard", "3", False, 0.252),
        ("v3/standard", "5", True, 0.63),
        ("v3/pro", "5", False, 0.56),
        ("v3/pro", "15", False, 1.68),
        ("v3/pro", "5", True, 0.84),
        ("v2.1/master", "5", False, 1.40),
        ("v2.1/pro", "5", False, 0.49),
        ("v2.1/standard", "10", False, 0.56),
    ],
)
def test_estimate_cost(tool, variant, duration, audio, expected):
    inputs = _inputs(variant, "image_to_video", duration=duration, generate_audio=audio)
    assert tool.estimate_cost(inputs) == pytest.approx(expected)


def test_estimate_cost_defaults_to_v3_standard_5s_audio_off(tool):
    assert tool.estimate_cost({"prompt": "x"}) == pytest.approx(0.42)


# ------------------------------------------------------------------
# Dry run
# ------------------------------------------------------------------


def test_dry_run_v3_i2v_payload(tool):
    report = tool.dry_run(
        {
            "prompt": "a lantern sways",
            "operation": "image_to_video",
            "model_variant": "v3/standard",
            "image_url": IMAGE,
            "duration": "7",
        }
    )
    assert report["endpoint"] == "fal-ai/kling-video/v3/standard/image-to-video"
    assert report["payload"] == {
        "prompt": "a lantern sways",
        "duration": "7",
        "start_image_url": IMAGE,
        "generate_audio": False,
    }
    assert report["estimated_cost_usd"] == pytest.approx(0.588)
    assert report["cost_status"] == "estimated"


def test_execute_rejects_bad_request_before_any_network(tool, monkeypatch):
    monkeypatch.setenv("FAL_KEY", "test-key")
    result = tool.execute(
        {"prompt": "x", "model_variant": "v2.1/pro", "operation": "text_to_video"}
    )
    assert not result.success
    assert "does not support text_to_video" in result.error


def test_every_snapshot_endpoint_is_routed():
    routed = {
        f"fal-ai/kling-video/{v}/{op.replace('_', '-')}" for v, op in _routes()
    }
    assert set(SNAPSHOT) == routed
