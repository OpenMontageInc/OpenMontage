"""silencedetect timestamps can be negative or use exponent notation."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tools.video.silence_cutter import SilenceCutter


def detect(monkeypatch, stderr: str) -> list[dict]:
    cutter = SilenceCutter()
    monkeypatch.setattr(
        cutter, "run_command",
        lambda cmd, **_kwargs: subprocess.CompletedProcess(cmd, 0, "", stderr),
    )
    return cutter._detect_silence(Path("source.mkv"), -35, 0.5)


@pytest.mark.parametrize("first_start,expected", [
    ("-0.000166667", 0.0),
    ("-2.08333e-05", 0.0),
    ("2.08333e-05", 2.08333e-05),
    ("0", 0.0),
])
def test_first_silence_start_keeps_later_pairs_aligned(
    monkeypatch, first_start: str, expected: float,
) -> None:
    silences = detect(monkeypatch, (
        f"[silencedetect @ 0x1] silence_start: {first_start}\n"
        "[silencedetect @ 0x1] silence_end: 0.746729 | silence_duration: 0.746896\n"
        "[silencedetect @ 0x1] silence_start: 4.05863\n"
        "[silencedetect @ 0x1] silence_end: 4.7475 | silence_duration: 0.688875\n"
    ))

    assert [(s["start"], s["end"]) for s in silences] == [
        (pytest.approx(expected), 0.746729), (4.05863, 4.7475),
    ]


def test_negative_first_start_still_yields_cuts(monkeypatch) -> None:
    silences = detect(monkeypatch, (
        "silence_start: -0.000166667\n"
        "silence_end: 1.0 | silence_duration: 1.00017\n"
        "silence_start: 3.0\n"
        "silence_end: 4.0 | silence_duration: 1\n"
    ))

    segments = SilenceCutter()._compute_speech_segments(silences, 6.0, 0.08)

    assert segments[-2]["start"] == pytest.approx(0.92)
    assert segments[-2]["end"] == pytest.approx(3.08)
    assert segments[-1]["start"] == pytest.approx(3.92)
