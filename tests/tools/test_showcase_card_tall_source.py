"""A source that is taller than the card is fitted to the card's height."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.video.showcase_card import ShowcaseCard


@pytest.mark.parametrize(
    "source,card,scaled,offset",
    [
        # A phone recording is taller than 9:16, and a 9:16 clip is taller than a square card.
        ((1170, 2532), (1080, 1920), (888, 1920), (96, 0)),
        ((1080, 1920), (1080, 1080), (608, 1080), (236, 0)),
        # Sources that fit the width keep it.
        ((1920, 1080), (1080, 1920), (1080, 608), (0, 656)),
        ((1080, 1920), (1080, 1920), (1080, 1920), (0, 0)),
    ],
)
def test_the_scaled_source_fits_inside_the_card(monkeypatch, tmp_path, source, card, scaled, offset):
    clip = tmp_path / "in.mp4"
    clip.touch()
    filters = []
    tool = ShowcaseCard()

    def fake_run(cmd, **kwargs):
        if cmd[0] == "ffprobe":
            return SimpleNamespace(stdout=f"{source[0]},{source[1]}\n")
        filters.append(cmd[cmd.index("-vf") + 1])
        Path(cmd[-1]).touch()

    monkeypatch.setattr(tool, "run_command", fake_run)
    result = tool.execute({
        "input_path": str(clip), "output_path": str(tmp_path / "out.mp4"), "title": "Demo",
        "output_width": card[0], "output_height": card[1],
    })

    assert result.success, result.error
    scale, pad = re.match(r"scale=(\d+:\d+),pad=(\d+:\d+:\d+:\d+):", filters[0]).groups()
    assert scale == "{}:{}".format(*scaled)
    assert pad == "{}:{}:{}:{}".format(*card, *offset)
