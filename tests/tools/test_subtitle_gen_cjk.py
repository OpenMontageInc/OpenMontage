"""Japanese is written without inter-word spaces; Korean is written with them.

Chinese token joining is covered by the tests added in #828.
"""

import pytest

from tools.subtitle.subtitle_gen import SubtitleGen


def _render(tokens: list[str], highlight: str, tmp_path) -> str:
    words = [
        {"word": w, "start": i * 0.4, "end": (i + 1) * 0.4} for i, w in enumerate(tokens)
    ]
    path = tmp_path / "out.srt"
    result = SubtitleGen().execute(
        {"segments": [{"words": words}], "highlight_style": highlight, "output_path": str(path)}
    )
    assert result.success, result.error
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (["これ", "は", "ペン", "です"], "これはペンです"),
        (["日本語", "の", "字幕"], "日本語の字幕"),
        (["「", "これ", "」"], "「これ」"),
        ([" 오늘", " 날씨가", " 정말", " 좋네요."], "오늘 날씨가 정말 좋네요."),
        (["한국어", "자막"], "한국어 자막"),
        (["일본어", "ありがとう", "라고"], "일본어 ありがとう 라고"),
        (["the", "word", "すし", "means", "rice"], "the word すし means rice"),
    ],
)
def test_cue_spacing(tokens, expected, tmp_path):
    assert expected in _render(tokens, "none", tmp_path).splitlines()


def test_karaoke_kana_tokens_are_not_spaced(tmp_path):
    assert "<b>これ</b>はペン" in _render(["これ", "は", "ペン"], "karaoke", tmp_path)


def test_karaoke_hangul_tokens_keep_their_spaces(tmp_path):
    assert "<b>한국어</b> 자막" in _render(["한국어", "자막"], "karaoke", tmp_path)
