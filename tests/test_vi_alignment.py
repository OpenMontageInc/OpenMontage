"""Tests for tools/audio/vi_alignment.py."""

from __future__ import annotations

from tools.audio.vi_alignment import align_whisper_to_ground_truth


class TestViAlignment:
    def test_low_drift_maps_exact_source_diacritics_to_whisper_timestamps(self) -> None:
        source_text = "Bạn mất ba triệu"
        whisper_words = [
            {"word": "ban", "start_sec": 0.10, "end_sec": 0.35},
            {"word": "mat", "start_sec": 0.36, "end_sec": 0.62},
            {"word": "ba", "start_sec": 0.63, "end_sec": 0.85},
            {"word": "trieu", "start_sec": 0.86, "end_sec": 1.25},
        ]

        res = align_whisper_to_ground_truth(
            source_text=source_text,
            whisper_words=whisper_words,
            audio_duration_sec=1.5,
            max_drift_ratio=0.05,
        )

        assert res["alignment_mode"] == "whisper_mapped"
        assert res["drift_ratio"] <= 0.05
        assert [w["word"] for w in res["words"]] == ["Bạn", "mất", "ba", "triệu"]
        assert res["words"][0]["start_sec"] == 0.10
        assert res["words"][0]["end_sec"] == 0.35
        assert res["words"][3]["start_sec"] == 0.86
        assert res["words"][3]["end_sec"] == 1.25

    def test_high_drift_triggers_syllable_proportional_fallback(self) -> None:
        source_text = "Một hai ba bốn năm sáu bảy tám chín mười"
        # Whisper drops 20% of words (8 vs 10 -> 0.20 > 0.05)
        whisper_words = [
            {"word": "mot", "start_sec": 0.0, "end_sec": 0.2},
            {"word": "hai", "start_sec": 0.2, "end_sec": 0.4},
            {"word": "ba", "start_sec": 0.4, "end_sec": 0.6},
            {"word": "bon", "start_sec": 0.6, "end_sec": 0.8},
            {"word": "nam", "start_sec": 0.8, "end_sec": 1.0},
            {"word": "sau", "start_sec": 1.0, "end_sec": 1.2},
            {"word": "bay", "start_sec": 1.2, "end_sec": 1.4},
            {"word": "tam", "start_sec": 1.4, "end_sec": 1.6},
        ]

        res = align_whisper_to_ground_truth(
            source_text=source_text,
            whisper_words=whisper_words,
            audio_duration_sec=2.5,
            max_drift_ratio=0.05,
        )

        assert res["alignment_mode"] == "syllable_proportional_fallback"
        assert res["drift_ratio"] > 0.05
        expected_words = source_text.split()
        assert [w["word"] for w in res["words"]] == expected_words

        prev_end = 0.0
        for w in res["words"]:
            assert 0.0 <= w["start_sec"] < w["end_sec"] <= 2.5
            assert w["start_sec"] >= prev_end - 1e-6
            prev_end = w["end_sec"]

    def test_empty_whisper_words_triggers_syllable_proportional_fallback(self) -> None:
        source_text = "Xin chào Việt Nam"
        res = align_whisper_to_ground_truth(
            source_text=source_text,
            whisper_words=[],
            audio_duration_sec=2.0,
            max_drift_ratio=0.05,
        )

        assert res["alignment_mode"] == "syllable_proportional_fallback"
        assert res["drift_ratio"] == 1.0
        assert [w["word"] for w in res["words"]] == ["Xin", "chào", "Việt", "Nam"]
        assert res["words"][0]["start_sec"] == 0.0
        assert res["words"][-1]["end_sec"] == 2.0
