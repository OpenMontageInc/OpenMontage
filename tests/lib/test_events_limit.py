"""Regression test: read_events(limit=0) must return no events, not all of them.

events[-0:] is events[0:], so a zero limit returned the entire stream.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from lib.events import emit_event, read_events


def test_limit_zero_and_negative_return_no_events(tmp_path):
    for i in range(3):
        emit_event(tmp_path, {"event": "test", "index": i})

    assert read_events(tmp_path, limit=0) == []
    assert read_events(tmp_path, limit=-1) == []


def test_positive_limit_returns_most_recent_events(tmp_path):
    for i in range(3):
        emit_event(tmp_path, {"event": "test", "index": i})

    recent = read_events(tmp_path, limit=2)
    assert [event["index"] for event in recent] == [1, 2]
    assert len(read_events(tmp_path)) == 3
