"""HeroTitle wraps between words and accents the first word, whatever its length.

Renders real frames and reads them back as text shapes: one string per line, "A" for a letter in
the accent color, "t" for one in the text color, a space where there is a word gap. Uses only the
font bundled with the repo. Skipped when Remotion is not installed.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

COMPOSER = Path(__file__).resolve().parents[2] / "remotion-composer"
LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
WORD_GAP = 14  # px; a space is 0.3em = 21.6 px, letters sit closer than this
RED, GREEN = "#FF0000", "#00FF00"


@pytest.fixture(scope="module")
def bundle(tmp_path_factory) -> Path:
    if not (shutil.which("npx") and (COMPOSER / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    out = tmp_path_factory.mktemp("bundle")
    # HeroTitle needs no media: an empty public dir avoids copying the user's own.
    public = tmp_path_factory.mktemp("public")
    subprocess.run(
        ["npx", "remotion", "bundle", "src/index.tsx", f"--out-dir={out}", f"--public-dir={public}", "--log=error"],
        cwd=COMPOSER, check=True, capture_output=True,
    )
    return out


def _runs(flags, max_gap: int = 0) -> list[tuple[int, int]]:
    """(first, last) of each run of true flags, joining runs at most max_gap apart."""
    runs: list[tuple[int, int]] = []
    for pos, flag in enumerate(flags):
        if not flag:
            continue
        if runs and pos - runs[-1][1] <= max_gap + 1:
            runs[-1] = (runs[-1][0], pos)
        else:
            runs.append((pos, pos))
    return runs


def _ink(band, axis: int) -> list[bool]:
    """Which columns (axis 0) or rows (axis 1) of a grayscale band hold a lit pixel."""
    width, height = band.size
    data = band.point(lambda v: 255 if v > 100 else 0)
    if axis == 0:
        return [data.crop((x, 0, x + 1, height)).getbbox() is not None for x in range(width)]
    return [data.crop((0, y, width, y + 1)).getbbox() is not None for y in range(height)]


def _read(bundle: Path, tmp_path: Path, title: str, size: tuple[int, int]) -> tuple[list[str], list[tuple[int, int]]]:
    """Render the settled title; return the shape and the (left, right) ink edges of each line."""
    props = tmp_path / "props.json"
    props.write_text(json.dumps({
        "title": title, "subtitle": "", "accentColor": GREEN, "textColor": RED, "scrimBackground": "#000000",
    }))
    png = tmp_path / "title.png"
    subprocess.run(
        ["npx", "remotion", "still", str(bundle), "HeroTitle", str(png), f"--props={props}", "--frame=150",
         f"--width={size[0]}", f"--height={size[1]}", "--log=error"],
        cwd=COMPOSER, check=True, capture_output=True,
    )
    frame = Image.open(png).convert("RGB")
    assert frame.size == size
    red, green, _ = frame.split()
    lit = Image.merge("RGB", (red, green, Image.new("L", size))).convert("L", (1, 1, 0, 0))

    shapes, edges = [], []
    for top, bottom in _runs(_ink(lit, 1))[:-1]:  # the last band is the underline
        box = (0, top, size[0], bottom + 1)
        letters = _runs(_ink(lit.crop(box), 0))
        shape = ""
        for n, (left, right) in enumerate(letters):
            if n and left - letters[n - 1][1] > WORD_GAP:
                shape += " "
            column = (left, top, right + 1, bottom + 1)
            shape += "A" if green.crop(column).getextrema()[1] > red.crop(column).getextrema()[1] else "t"
        shapes.append(shape)
        edges.append((letters[0][0], letters[-1][1]))
    return shapes, edges


def _shape(*lines: str) -> list[str]:
    """Expected shape of a title laid out in these lines, first word accented."""
    first, *rest = lines
    word, _, tail = first.partition(" ")
    plain = ["".join(" " if c.isspace() else "t" for c in line) for line in [tail, *rest]]
    return [f"{'A' * len(word)} {plain[0]}".rstrip(), *plain[1:]]


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        pytest.param("THE NORTHERN COAST", _shape("THE NORTHERN COAST"), id="short first word"),
        pytest.param("CONSTELLATION MAP", _shape("CONSTELLATION MAP"), id="long first word"),
        pytest.param("CONSTELLATION", _shape("CONSTELLATION"), id="single word"),
        pytest.param(" THE  NORTHERN COAST ", _shape("THE NORTHERN COAST"), id="leading, double and trailing spaces"),
        pytest.param("THE\nNORTHERN COAST", _shape("THE NORTHERN COAST"), id="newline"),
        pytest.param("25 KM OF COAST", ["AA AA tt ttttt"], id="no-break space stays in the word"),
    ],
)
def test_the_accent_covers_exactly_the_first_word(bundle, tmp_path, title, expected) -> None:
    assert _read(bundle, tmp_path, title, LANDSCAPE)[0] == expected


@pytest.mark.parametrize(
    ("size", "lines"),
    [
        pytest.param(LANDSCAPE, ("THE NORTHERN COAST AND THE UNDERWATER", "MOUNTAINS"), id="16:9"),
        pytest.param(PORTRAIT, ("THE NORTHERN COAST", "AND THE UNDERWATER", "MOUNTAINS"), id="9:16"),
    ],
)
def test_lines_wrap_between_words_and_stay_centered(bundle, tmp_path, size, lines) -> None:
    shapes, edges = _read(bundle, tmp_path, " ".join(lines), size)
    assert shapes == _shape(*lines)
    for left, right in edges:
        assert abs((left + right) / 2 - size[0] / 2) <= 4


def test_a_word_wider_than_the_frame_breaks_instead_of_being_clipped(bundle, tmp_path) -> None:
    word = "ELECTROENCEPHALOGRAPHICALLY"
    shapes, edges = _read(bundle, tmp_path, word, PORTRAIT)
    assert len(shapes) == 2
    assert "".join(shapes) == "A" * len(word)
    for left, right in edges:
        assert 0.07 * PORTRAIT[0] <= left and right <= 0.93 * PORTRAIT[0]
