"""Bounded-memory tail reads for events.jsonl."""

from __future__ import annotations

import json

from lib import events as events_mod
from lib.events import read_events


def _write_events(path, count):
    with open(path, "w", encoding="utf-8") as handle:
        for index in range(count):
            handle.write(json.dumps({"index": index}) + "\n")


def test_limit_returns_last_valid_events_oldest_first(tmp_path):
    path = tmp_path / "events.jsonl"
    _write_events(path, 5000)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("not json\n")
        handle.write(json.dumps({"index": 5000}) + "\n")
        handle.write("truncated-last-line")

    result = read_events(tmp_path, limit=3)

    assert [event["index"] for event in result] == [4998, 4999, 5000]


def test_limit_across_small_chunk_boundaries_and_no_trailing_newline(tmp_path, monkeypatch):
    monkeypatch.setattr(events_mod, "_EVENT_TAIL_CHUNK_BYTES", 7)
    path = tmp_path / "events.jsonl"
    lines = [json.dumps({"index": i, "text": "x" * 50}) for i in range(20)]
    path.write_text("\n".join(lines), encoding="utf-8")

    result = read_events(tmp_path, limit=4)

    assert [event["index"] for event in result] == [16, 17, 18, 19]


def test_limit_zero_returns_empty(tmp_path):
    _write_events(tmp_path / "events.jsonl", 3)
    assert read_events(tmp_path, limit=0) == []


def test_unlimited_read_still_returns_all_valid_events(tmp_path):
    path = tmp_path / "events.jsonl"
    path.write_text('{"ok": 1}\n\nbad\n{"ok": 2}\n', encoding="utf-8")
    assert [e["ok"] for e in read_events(tmp_path)] == [1, 2]
