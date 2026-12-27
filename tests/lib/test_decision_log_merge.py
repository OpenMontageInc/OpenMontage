"""Regression tests: _merge_decision_log must dedupe, tolerate malformed entries, write atomically.

Previously d["decision_id"] raised KeyError when an existing entry lacked an
id, duplicate ids within one new_log were appended twice, and the file was
written in place (non-atomically) before the checkpoint swap.
"""

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from lib.checkpoint import _merge_decision_log


def test_merge_tolerates_missing_id_and_dedupes_within_batch(tmp_path):
    log_path = tmp_path / "proj" / "decision_log.json"
    log_path.parent.mkdir(parents=True)
    log_path.write_text(json.dumps({
        "version": "1.0",
        "project_id": "proj",
        "decisions": [{"stage": "legacy-entry"}],
    }), encoding="utf-8")

    _merge_decision_log(tmp_path, "proj", {
        "decisions": [
            {"decision_id": "d1", "stage": "a"},
            {"decision_id": "d1", "stage": "a-duplicate"},
            {"stage": "no-id"},
            "not-a-dict",
            {"decision_id": "d2", "stage": "b"},
        ]
    })

    data = json.loads(log_path.read_text(encoding="utf-8"))
    ids = [entry.get("decision_id") for entry in data["decisions"]]
    assert ids == [None, "d1", None, "d2"]
    assert data["decisions"][0]["stage"] == "legacy-entry"
    assert not list(log_path.parent.glob("*.tmp"))
