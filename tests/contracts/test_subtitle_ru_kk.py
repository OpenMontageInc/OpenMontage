"""Контрактные тесты субтитров для ru и kk (кириллица, тайминги).

Проверяет, что subtitle_gen сохраняет кириллицу (русскую и казахскую)
без потерь и строит корректные тайминги из word-level сегментов.
"""

from __future__ import annotations

from tools.subtitle.subtitle_gen import SubtitleGen

RU_SEGMENTS = [
    {
        "text": "Привет, это тест субтитров.",
        "start": 0.0,
        "end": 2.5,
        "words": [
            {"word": "Привет,", "start": 0.0, "end": 0.6},
            {"word": "это", "start": 0.6, "end": 0.9},
            {"word": "тест", "start": 0.9, "end": 1.4},
            {"word": "субтитров.", "start": 1.4, "end": 2.5},
        ],
    }
]

KK_SEGMENTS = [
    {
        "text": "Сәлеметсіз бе, бұл субтитр тесті.",
        "start": 2.5,
        "end": 5.0,
        "words": [
            {"word": "Сәлеметсіз", "start": 2.5, "end": 3.3},
            {"word": "бе,", "start": 3.3, "end": 3.6},
            {"word": "бұл", "start": 3.6, "end": 3.9},
            {"word": "субтитр", "start": 3.9, "end": 4.4},
            {"word": "тесті.", "start": 4.4, "end": 5.0},
        ],
    }
]


def _render(tmp_path, segments, fmt: str) -> str:
    out = tmp_path / f"sub.{fmt}"
    result = SubtitleGen().execute(
        {"segments": segments, "format": fmt, "output_path": str(out)}
    )
    assert result.success, result.error
    return out.read_text(encoding="utf-8")


class TestRussianSubtitles:
    def test_srt_preserves_cyrillic(self, tmp_path):
        content = _render(tmp_path, RU_SEGMENTS, "srt")
        assert "Привет, это тест субтитров." in content
        assert "00:00:00,000 -->" in content

    def test_vtt_preserves_cyrillic(self, tmp_path):
        content = _render(tmp_path, RU_SEGMENTS, "vtt")
        assert content.startswith("WEBVTT")
        assert "Привет" in content


class TestKazakhSubtitles:
    def test_srt_preserves_kazakh_letters(self, tmp_path):
        content = _render(tmp_path, KK_SEGMENTS, "srt")
        # Казахские буквы ә, ұ, і должны сохраниться без искажений.
        assert "Сәлеметсіз" in content
        assert "бұл" in content
        assert "тесті." in content
        assert "00:00:02,500 -->" in content

    def test_timings_follow_word_boundaries(self, tmp_path):
        content = _render(tmp_path, KK_SEGMENTS, "srt")
        assert "00:00:05,000" in content  # конец последнего слова
