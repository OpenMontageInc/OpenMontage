"""Correction values are literal text, not regular-expression replacements."""

import pytest

from tools.subtitle.subtitle_gen import SubtitleGen


@pytest.mark.parametrize("replacement", [r"C:\Users\speaker", r"\1", r"line\ntext"])
def test_segment_corrections_preserve_backslashes(tmp_path, replacement):
    segments = [{"text": "Use folder.", "start": 0, "end": 1}]
    output = tmp_path / "captions.srt"
    result = SubtitleGen().execute({
        "segments": segments,
        "corrections": {"folder": replacement},
        "output_path": str(output),
    })
    assert result.success, result.error
    assert f"Use {replacement}." in output.read_text()
    assert segments[0]["text"] == "Use folder."


def test_segment_and_word_corrections_agree():
    replacement = r"C:\Users\speaker"
    segments = [
        {"text": "FOLDER", "start": 0, "end": 1},
        {"words": [{"word": "FOLDER", "start": 1, "end": 2}]},
    ]
    corrected = SubtitleGen._apply_corrections(segments, {"folder": replacement})
    assert corrected[0]["text"] == corrected[1]["words"][0]["word"] == replacement


@pytest.mark.parametrize("key", ["istanbul", "İstanbul", "İSTANBUL"])
def test_turkish_dotted_capital_i_preserves_punctuation_and_matches(key):
    segments = [
        {"text": "İSTANBUL, güzel şehir.", "start": 0, "end": 1},
        {
            "words": [
                {"word": "İSTANBUL,", "start": 1, "end": 1.5},
                {"word": "güzel", "start": 1.5, "end": 2.0},
                {"word": "şehir.", "start": 2.0, "end": 2.5},
            ]
        },
    ]
    corrected = SubtitleGen._apply_corrections(segments, {key: "İstanbul"})
    assert corrected[0]["text"] == "İstanbul, güzel şehir."
    assert corrected[1]["words"][0]["word"] == "İstanbul,"


def test_multiple_turkish_dotted_i_and_trailing_ellipsis():
    segments = [{"words": [{"word": "İZMİR...", "start": 0, "end": 1}]}]
    corrected = SubtitleGen._apply_corrections(segments, {"İzmir": "İzmir"})
    assert corrected[0]["words"][0]["word"] == "İzmir..."


def test_decomposed_dotted_i_matches_in_words_and_segments():
    decomposed = "i\u0307stanbul"
    segments = [
        {"text": f"{decomposed}, güzel şehir; cami\u0307.", "start": 0, "end": 1},
        {
            "words": [
                {"word": f"{decomposed},", "start": 1, "end": 1.5},
                {"word": "cami\u0307.", "start": 1.5, "end": 2.0},
            ]
        },
    ]
    corrected = SubtitleGen._apply_corrections(
        segments, {"İstanbul": "İstanbul", "Cami": "Camii"}
    )
    assert corrected[0]["text"] == "İstanbul, güzel şehir; Camii."
    assert corrected[1]["words"][0]["word"] == "İstanbul,"
    assert corrected[1]["words"][1]["word"] == "Camii."


def test_dotless_i_is_not_replaced_by_dotted_i_correction():
    segments = [
        {"text": "ıstanbul ve kır ayrı kalmalı.", "start": 0, "end": 1},
        {
            "words": [
                {"word": "ıstanbul", "start": 1, "end": 1.5},
                {"word": "kır", "start": 1.5, "end": 2.0},
            ]
        },
    ]
    corrected = SubtitleGen._apply_corrections(
        segments, {"İstanbul": "İstanbul", "kir": "KIR"}
    )
    assert corrected[0]["text"] == "ıstanbul ve kır ayrı kalmalı."
    assert corrected[1]["words"][0]["word"] == "ıstanbul"
    assert corrected[1]["words"][1]["word"] == "kır"


@pytest.mark.parametrize("key", ["ışık", "Işık"])
def test_dotless_i_correction_matches_capitalized_and_all_caps_text(key):
    segments = [
        {"text": "Işık geldi, IŞIK parladı, İşık kaldı.", "start": 0, "end": 1},
        {
            "words": [
                {"word": "Işık,", "start": 1, "end": 1.5},
                {"word": "IŞIK!", "start": 1.5, "end": 2.0},
                {"word": "İşık", "start": 2.0, "end": 2.5},
            ]
        },
    ]
    corrected = SubtitleGen._apply_corrections(segments, {key: "X"})
    assert corrected[0]["text"] == "X geldi, X parladı, İşık kaldı."
    assert corrected[1]["words"][0]["word"] == "X,"
    assert corrected[1]["words"][1]["word"] == "X!"
    assert corrected[1]["words"][2]["word"] == "İşık"


def test_caption_json_writes_utf8_without_ascii_escaping(tmp_path):
    output = tmp_path / "captions.caption.json"
    result = SubtitleGen().execute({
        "segments": [{"text": "İstanbul'da yağmur yağıyor, ışıklar güzel.", "start": 0, "end": 2}],
        "format": "json",
        "output_path": str(output),
    })
    assert result.success, result.error
    raw_json = output.read_text(encoding="utf-8")
    assert "İstanbul'da yağmur yağıyor, ışıklar güzel." in raw_json
    assert "\\u0130" not in raw_json
