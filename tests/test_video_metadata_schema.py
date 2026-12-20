"""Tests for video_metadata artifact schema and checkpoint/registry integration."""

from __future__ import annotations

import jsonschema
import pytest

from lib.checkpoint import (
    CheckpointValidationError,
    SUPPLEMENTARY_ARTIFACTS,
    read_checkpoint,
    write_checkpoint,
)
from schemas.artifacts import ARTIFACT_NAMES, list_schemas, validate_artifact


def _cooking_payload() -> dict:
    return {
        "schema_version": "2.0",
        "project_id": "com-chien-trung-01",
        "pipeline_type": "cooking-asmr",
        "language": "vi",
        "duration_sec": 45.0,
        "aspect_ratio": "9:16",
        "title_candidates": [
            "Cơm chiên trứng giòn rụm trong 5 phút",
            "Bí quyết cơm chiên tơi hạt không dính chảo",
            "Âm thanh xèo xèo cơm chiên đêm khuya",
        ],
        "scenes": [
            {
                "scene_id": "scene_01",
                "start_sec": 0.0,
                "duration_sec": 5.0,
                "step_label": "Đánh trứng",
                "ingredients": ["3 quả trứng gà"],
            },
            {
                "scene_id": "scene_02",
                "start_sec": 5.0,
                "duration_sec": 10.0,
                "step_label": "Chiên cơm lửa lớn",
                "ingredients": ["200g cơm nguội", "20g hành lá"],
            },
        ],
        "dish_name": "Cơm chiên trứng giòn",
        "ingredients": ["3 quả trứng gà", "200g cơm nguội", "20g hành lá"],
        "text_overlay_mode": "vi",
        "final_video_path": "output/com-chien-trung-01/final.mp4",
    }


def _storytelling_payload() -> dict:
    return {
        "schema_version": "2.0",
        "project_id": "chu-meo-lac-01",
        "pipeline_type": "storytelling-shorts",
        "visual_mode": "cartoon-3d",
        "language": "vi",
        "duration_sec": 62.5,
        "aspect_ratio": "9:16",
        "hook": "Con mèo này đi bộ 200km chỉ để tìm lại chủ cũ.",
        "summary": "Câu chuyện cảm động về chú mèo nhỏ vượt đường dài trở về nhà.",
        "transcript": "Con mèo này đi bộ 200km chỉ để tìm lại chủ cũ...",
        "title_candidates": [
            "Chú mèo đi bộ 200km tìm lại chủ cũ",
            "Khoảnh khắc gặp lại khiến ai cũng rơi nước mắt",
            "Hành trình kỳ diệu của chú mèo nhỏ",
        ],
        "scenes": [
            {
                "scene_id": "scene_01",
                "start_sec": 0.0,
                "duration_sec": 6.0,
                "narration": "Con mèo này đi bộ 200km chỉ để tìm lại chủ cũ.",
            }
        ],
        "final_video_path": "output/chu-meo-lac-01/final.mp4",
    }


def test_cooking_asmr_payload_validates() -> None:
    validate_artifact("video_metadata", _cooking_payload())


def test_storytelling_shorts_payload_validates() -> None:
    validate_artifact("video_metadata", _storytelling_payload())


def test_missing_project_id_fails_validation() -> None:
    payload = _cooking_payload()
    del payload["project_id"]
    with pytest.raises(jsonschema.ValidationError):
        validate_artifact("video_metadata", payload)


def test_invalid_aspect_ratio_fails_validation() -> None:
    payload = _cooking_payload()
    payload["aspect_ratio"] = "4:3"
    with pytest.raises(jsonschema.ValidationError):
        validate_artifact("video_metadata", payload)


def test_wrong_schema_version_fails_validation() -> None:
    payload = _cooking_payload()
    payload["schema_version"] = "1.0"
    with pytest.raises(jsonschema.ValidationError):
        validate_artifact("video_metadata", payload)


def test_video_metadata_registered_in_artifact_names_and_checkpoint() -> None:
    assert "video_metadata" in ARTIFACT_NAMES
    assert "video_metadata" in SUPPLEMENTARY_ARTIFACTS
    assert "video_metadata" in list_schemas()


def test_checkpoint_validates_supplementary_video_metadata(tmp_path) -> None:
    from tests.contracts.test_phase0_contracts import sample_artifact

    valid_metadata = _storytelling_payload()
    write_checkpoint(
        tmp_path,
        "proj-meta",
        "compose",
        "completed",
        artifacts={
            "render_report": sample_artifact("render_report"),
            "video_metadata": valid_metadata,
        },
    )
    cp = read_checkpoint(tmp_path, "proj-meta", "compose")
    assert cp is not None
    assert cp["artifacts"]["video_metadata"]["project_id"] == "chu-meo-lac-01"

    invalid_metadata = _cooking_payload()
    invalid_metadata["aspect_ratio"] = "21:9"
    with pytest.raises(CheckpointValidationError, match="video_metadata"):
        write_checkpoint(
            tmp_path,
            "proj-meta-bad",
            "compose",
            "completed",
            artifacts={
                "render_report": sample_artifact("render_report"),
                "video_metadata": invalid_metadata,
            },
        )
