"""Each SRT block needs a unique sequential counter, even across cue groups."""

import pytest

from tools.subtitle.subtitle_gen import SubtitleGen


@pytest.mark.parametrize(("count", "group_size"), [(3, 2), (102, 101)])
def test_karaoke_srt_numbers_emitted_blocks(tmp_path, count, group_size):
    words = [{"word": "a", "start": i, "end": i + 1} for i in range(count)]
    output = tmp_path / "karaoke.srt"
    result = SubtitleGen().execute({
        "segments": [{"words": words}],
        "highlight_style": "karaoke",
        "max_words_per_cue": group_size,
        "max_chars_per_line": 2 * group_size,
        "output_path": str(output),
    })
    assert result.success, result.error
    blocks = output.read_text(encoding="utf-8").strip().split("\n\n")
    counters = [int(block.splitlines()[0]) for block in blocks]
    assert len(set(counters)) == count
    assert counters == list(range(1, count + 1))
    assert all(block.count("<b>a</b>") == 1 for block in blocks)
