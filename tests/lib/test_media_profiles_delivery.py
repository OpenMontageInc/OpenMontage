"""Delivery helpers: keep the source frame rate under the profile cap, tag BT.709."""

from __future__ import annotations

from fractions import Fraction

import pytest

from lib.media_profiles import (
    INSTAGRAM_REELS,
    delivery_fps,
    ffmpeg_output_args,
    format_rate,
    parse_frame_rate,
)


@pytest.mark.parametrize("source,expected", [
    (Fraction(24), Fraction(24)),
    (Fraction(25), Fraction(25)),
    (Fraction(24000, 1001), Fraction(24000, 1001)),
    (Fraction(30000, 1001), Fraction(30000, 1001)),
    (Fraction(30), Fraction(30)),
    # Above the cap: the largest whole divisor that fits, so frames drop evenly.
    (Fraction(60), Fraction(30)),
    (Fraction(50), Fraction(25)),
    (Fraction(48), Fraction(24)),
    (Fraction(60000, 1001), Fraction(30000, 1001)),
    (Fraction(120), Fraction(30)),
    # Unknown source: the profile rate, as before.
    (None, Fraction(30)),
])
def test_delivery_fps_keeps_source_rate_up_to_profile_cap(source, expected):
    assert delivery_fps(INSTAGRAM_REELS, source) == expected


@pytest.mark.parametrize("value,expected", [
    ("24/1", Fraction(24)),
    ("30000/1001", Fraction(30000, 1001)),
    ("0/0", None),
    ("", None),
    (None, None),
    ("abc", None),
])
def test_parse_frame_rate(value, expected):
    assert parse_frame_rate(value) == expected


def test_format_rate_is_exact_for_ffmpeg():
    assert format_rate(Fraction(24)) == "24"
    assert format_rate(Fraction(30000, 1001)) == "30000/1001"


def test_output_args_follow_source_rate_and_tag_bt709():
    args = ffmpeg_output_args(INSTAGRAM_REELS, source_fps=Fraction(24))
    assert args[args.index("-r") + 1] == "24"
    assert args[args.index("-pix_fmt") + 1] == "yuv420p"
    for flag in ("-colorspace", "-color_primaries", "-color_trc"):
        assert args[args.index(flag) + 1] == "bt709"
    assert args[args.index("-color_range") + 1] == "tv"
    assert args[args.index("-movflags") + 1] == "+faststart"


def test_output_args_without_source_rate_use_profile_rate():
    args = ffmpeg_output_args(INSTAGRAM_REELS)
    assert args[args.index("-r") + 1] == "30"
