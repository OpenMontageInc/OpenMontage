"""Subtitle metadata counts the cues in the exported file."""

import json

import pytest

from tools.subtitle.subtitle_gen import SubtitleGen


@pytest.mark.parametrize("fmt", ["srt", "vtt", "json"])
@pytest.mark.parametrize("style", ["none", "word_by_word", "karaoke"])
def test_cue_count_matches_output(tmp_path, fmt, style):
    output = tmp_path / f"captions.{fmt}"
    result = SubtitleGen().execute({
        "segments": [{"words": [
            {"word": "one", "start": 0, "end": 1},
            {"word": "two", "start": 1, "end": 2},
            {"word": "three", "start": 2, "end": 3},
        ]}],
        "format": fmt,
        "highlight_style": style,
        "max_words_per_cue": 2,
        "output_path": str(output),
    })

    assert result.success, result.error
    content = output.read_text(encoding="utf-8")
    if fmt == "json":
        emitted = len(json.loads(content)["cues"])
    else:
        emitted = content.count(" --> ")
    assert emitted == (2 if fmt == "json" or style == "none" else 3)
    assert result.data["cue_count"] == emitted
