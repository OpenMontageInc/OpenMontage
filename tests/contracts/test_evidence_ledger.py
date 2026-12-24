"""Тесты Evidence Ledger (GOAL_EVIDENCE трек A) и claim-гейта script (трек B).

Без сети: журнал пишется во временную директорию.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lib.evidence_ledger import (
    EvidenceLedgerError,
    add_claim,
    get_claim,
    get_claims,
    ledger_path,
    script_approval_blocked,
    unverified_risky_claims,
    update_verification,
    validate_claim,
)


def _claim(claim_id: str = "clm-001", claim_type: str = "financial", **overrides) -> dict:
    record = {
        "claim_id": claim_id,
        "claim": "Sears потерял $6.8 млрд за пять лет до банкротства",
        "claim_type": claim_type,
        "event_date": "2018-10-15",
        "source_date": "2018-10-12",
        "source": {
            "url": "https://www.latimes.com/business/la-fi-sears-bankruptcy-20181012-story.html",
            "source_type": "news",
            "publisher": "Los Angeles Times",
            "page": None,
        },
        "verification": {"status": "verified", "confidence": 0.9, "limitations": [], "reviewer": "agent-1"},
        "scene_id": "scene-2",
        "narration_range": "00:12.5-00:18.0",
        "on_screen_credit": "Source: LA Times, 2018",
    }
    record.update(overrides)
    if record.get("source") is None:
        record.pop("source", None)
    return record


class TestLedger:
    def test_add_and_get(self, tmp_path):
        add_claim("demo", _claim(), projects_dir=tmp_path)
        claims = get_claims("demo", projects_dir=tmp_path)
        assert len(claims) == 1
        assert claims[0]["claim_id"] == "clm-001"
        assert ledger_path("demo", tmp_path).name == "evidence_ledger.json"

    def test_persisted_as_json(self, tmp_path):
        add_claim("demo", _claim(), projects_dir=tmp_path)
        data = json.loads(ledger_path("demo", tmp_path).read_text(encoding="utf-8"))
        assert data["version"] == "1.0"
        assert len(data["claims"]) == 1

    def test_get_claim_by_id(self, tmp_path):
        add_claim("demo", _claim(), projects_dir=tmp_path)
        assert get_claim("demo", "clm-001", projects_dir=tmp_path)["claim_id"] == "clm-001"
        assert get_claim("demo", "nope", projects_dir=tmp_path) is None

    def test_empty_when_no_ledger(self, tmp_path):
        assert get_claims("missing", projects_dir=tmp_path) == []

    def test_duplicate_claim_id_rejected(self, tmp_path):
        add_claim("demo", _claim(), projects_dir=tmp_path)
        with pytest.raises(EvidenceLedgerError):
            add_claim("demo", _claim(), projects_dir=tmp_path)

    def test_update_verification(self, tmp_path):
        add_claim("demo", _claim(verification={"status": "unverified"}), projects_dir=tmp_path)
        updated = update_verification(
            "demo", "clm-001",
            {"status": "verified", "confidence": 0.8, "reviewer": "human"},
            projects_dir=tmp_path,
        )
        assert updated["verification"]["status"] == "verified"
        assert updated["verification"]["reviewer"] == "human"

    def test_update_unknown_claim_raises(self, tmp_path):
        with pytest.raises(EvidenceLedgerError):
            update_verification("demo", "nope", {"status": "verified"}, projects_dir=tmp_path)


class TestSchemaValidation:
    def test_valid_claim_passes(self):
        validate_claim(_claim())

    def test_missing_required_field_rejected(self):
        bad = _claim()
        del bad["claim_type"]
        with pytest.raises(EvidenceLedgerError):
            validate_claim(bad)

    def test_bad_claim_id_rejected(self):
        with pytest.raises(EvidenceLedgerError):
            validate_claim(_claim(claim_id="bad id!"))

    def test_bad_verification_status_rejected(self):
        with pytest.raises(EvidenceLedgerError):
            validate_claim(_claim(verification={"status": "maybe"}))

    def test_unknown_field_rejected(self):
        with pytest.raises(EvidenceLedgerError):
            validate_claim(_claim(unknown_field="x"))

    def test_add_invalid_claim_rejected(self, tmp_path):
        with pytest.raises(EvidenceLedgerError):
            add_claim("demo", _claim(claim_type="nonsense"), projects_dir=tmp_path)
        assert get_claims("demo", projects_dir=tmp_path) == []


class TestScriptGate:
    """Трек B: непроверенный финансовый claim без источника блокирует approval script."""

    def test_unverified_financial_claim_without_source_blocks(self, tmp_path):
        add_claim(
            "demo",
            _claim(
                source=None,
                verification={"status": "unverified"},
            ),
            projects_dir=tmp_path,
        )
        gate = script_approval_blocked("demo", projects_dir=tmp_path)
        assert gate["allowed"] is False
        assert "clm-001" in gate["reason"]
        assert len(unverified_risky_claims("demo", projects_dir=tmp_path)) == 1

    def test_sourced_financial_claim_passes(self, tmp_path):
        add_claim("demo", _claim(), projects_dir=tmp_path)  # с источником и verified
        gate = script_approval_blocked("demo", projects_dir=tmp_path)
        assert gate["allowed"] is True

    def test_causal_claim_without_source_blocks(self, tmp_path):
        add_claim(
            "demo",
            _claim(claim_id="clm-002", claim_type="causal", source=None,
                   verification={"status": "unverified"}),
            projects_dir=tmp_path,
        )
        assert script_approval_blocked("demo", projects_dir=tmp_path)["allowed"] is False

    def test_non_risky_claim_without_source_allowed(self, tmp_path):
        add_claim(
            "demo",
            _claim(claim_id="clm-003", claim_type="date", source=None,
                   verification={"status": "unverified"}),
            projects_dir=tmp_path,
        )
        assert script_approval_blocked("demo", projects_dir=tmp_path)["allowed"] is True

    def test_verified_without_source_still_blocks(self, tmp_path):
        # "verified" без источника не считается: источник обязателен.
        add_claim(
            "demo",
            _claim(source=None, verification={"status": "verified"}),
            projects_dir=tmp_path,
        )
        assert script_approval_blocked("demo", projects_dir=tmp_path)["allowed"] is False
