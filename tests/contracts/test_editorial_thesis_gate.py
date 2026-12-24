"""Тесты Editorial Thesis Gate (GOAL_EVIDENCE трек D).

Проверяет:
  - схема proposal_packet валидирует пакет с 9 новыми полями;
  - пустое/placeholder поле блокирует гейт;
  - заполненный пакет проходит.
"""

from __future__ import annotations

import copy

import jsonschema
import pytest

from lib.editorial_thesis_gate import (
    REQUIRED_EDITORIAL_FIELDS,
    assert_editorial_thesis,
    is_placeholder,
    validate_editorial_thesis,
)
from schemas.artifacts import load_schema

THESIS_TEXT = {
    "editorial_thesis": "Падение Sears показывает, как продажа недвижимости и долги ускорили уход с рынка.",
    "central_question": "Почему Sears потерял лидерство, хотя владел лучшими магазинами?",
    "business_paradox": "Компания владела недвижимостью на миллиарды, но не могла платить по счетам.",
    "economic_mechanism": "Розница финансировала долг за счёт продажи активов, пока выручка падала.",
    "causal_hypothesis": "Продажа магазинов в Seritage лишила Sears будущих активов и подняла аренду.",
    "counterargument": "Можно возразить, что виноват e-commerce; но Sears терял покупателей ещё до Amazon.",
    "unique_evidence": "8-K SEC о сделке Seritage и данные о выручке по годам из годовых отчётов.",
    "visual_explainability": "График выручки 2008-2017 и схема продажи магазинов в Seritage.",
    "difference_from_channel": "Разбор финансового механизма, а не хронология закрытий магазинов.",
}


def _minimal_packet() -> dict:
    return {
        "version": "1.0",
        "concept_options": [
            {
                "id": f"c{i}",
                "title": f"Концепт {i}",
                "hook": f"Хук {i}",
                "narrative_structure": "timeline",
                "visual_approach": "графика и хронология",
                "target_duration_seconds": 600,
                "why_this_works": "опирается на исследование",
            }
            for i in (1, 2, 3)
        ],
        "selected_concept": {"concept_id": "c1", "rationale": "лучший баланс"},
        "production_plan": {"pipeline": "corporate-falls", "stages": []},
        "cost_estimate": {
            "total_estimated_usd": 0.0,
            "line_items": [],
            "budget_verdict": "no_budget_set",
        },
        "approval": {"status": "pending"},
    }


class TestSchema:
    def test_packet_with_editorial_fields_validates(self):
        packet = _minimal_packet()
        packet.update(THESIS_TEXT)
        jsonschema.validate(instance=packet, schema=load_schema("proposal_packet"))

    def test_schema_declares_all_editorial_fields(self):
        props = load_schema("proposal_packet")["properties"]
        for field in REQUIRED_EDITORIAL_FIELDS:
            assert field in props, field

    def test_old_packet_still_validates(self):
        # Поля опциональны в схеме -> старые пакеты не ломаются.
        jsonschema.validate(instance=_minimal_packet(), schema=load_schema("proposal_packet"))


class TestGate:
    def test_full_packet_passes(self):
        result = validate_editorial_thesis(dict(THESIS_TEXT))
        assert result["passed"] is True
        assert result["missing"] == [] and result["placeholder"] == []
        assert_editorial_thesis(dict(THESIS_TEXT))

    def test_empty_field_blocks(self):
        packet = dict(THESIS_TEXT)
        packet["causal_hypothesis"] = ""
        result = validate_editorial_thesis(packet)
        assert result["passed"] is False
        assert result["missing"] == ["causal_hypothesis"]

    def test_missing_field_blocks(self):
        packet = dict(THESIS_TEXT)
        del packet["unique_evidence"]
        result = validate_editorial_thesis(packet)
        assert result["passed"] is False
        assert "unique_evidence" in result["missing"]

    @pytest.mark.parametrize(
        "placeholder",
        ["[ПЛЕЙСХОЛДЕР]", "TODO", "tbd", "placeholder", "...", "xxx", "{{thesis}}", "заполнить позже"],
    )
    def test_placeholder_blocks(self, placeholder):
        packet = dict(THESIS_TEXT)
        packet["editorial_thesis"] = placeholder
        result = validate_editorial_thesis(packet)
        assert result["passed"] is False
        assert "editorial_thesis" in result["placeholder"]

    def test_assert_raises_on_failure(self):
        packet = dict(THESIS_TEXT)
        packet["counterargument"] = ""
        with pytest.raises(ValueError):
            assert_editorial_thesis(packet)

    def test_is_placeholder_heuristics(self):
        assert is_placeholder("") is True
        assert is_placeholder("n/a") is True
        assert is_placeholder("коротко") is True  # < MIN_LENGTH
        assert is_placeholder("Полноценный тезис о механизме падения компании") is False
