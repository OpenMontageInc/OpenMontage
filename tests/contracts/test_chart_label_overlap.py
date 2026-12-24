"""Bar names and line-chart legends stay apart whatever their length or script."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

COMPOSER = Path(__file__).resolve().parents[2] / "remotion-composer"
CHART_LABELS = COMPOSER / "src/components/charts/chartLabels.ts"
# Ten px per character at font size 20, so expected widths can be read off the strings.
MEASURE = "const m = (t, size) => Array.from(t).length * size / 2;"
CHART_WIDTH = 1640
LONG_NAMES = [
    "South Korea (2023)", "Bosnia and Herzegovina", "United States of America", "New Zealand", "Czech Republic",
    "Trinidad and Tobago", "Papua New Guinea", "Dominican Republic", "Central African Republic",
    "Saint Vincent and the Grenadines", "United Arab Emirates", "Equatorial Guinea",
]
LONG_SERIES = [
    "Renewable electricity generation", "Natural gas combined cycle plants", "Coal", "Nuclear power, existing fleet",
    "Hydroelectric reservoirs", "Offshore wind (North Sea)", "Imports from neighbouring countries", "Solar",
]
GIANT = "Donaudampfschifffahrtsgesellschaftskapitän" * 3


def _run(expression: str):
    """Evaluate an expression against the production chartLabels.ts in Node."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = (
        f"import {{ layoutBarLabels, layoutLegend, wrapLabel }} from {json.dumps(CHART_LABELS.as_uri())};"
        f"{MEASURE} console.log(JSON.stringify({expression}));"
    )
    proc = subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
        capture_output=True, text=True, encoding="utf-8",
    )
    if proc.returncode != 0 and "bad option" in proc.stderr:
        pytest.skip("This Node cannot strip TypeScript types")
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _bars(names: list[str]) -> dict:
    bar = min((CHART_WIDTH - 12 * (len(names) + 1)) / len(names), 120)
    return _run(f"layoutBarLabels({json.dumps(names)}, {bar}, 12, {CHART_WIDTH}, m)")


def _wrap(name: str, width: int) -> list[str]:
    return _run(f"wrapLabel({json.dumps(name)}, {width}, (t) => m(t, 20))")


def test_short_names_keep_the_original_layout() -> None:
    names = ["Chile", "Peru", "Japan"]
    assert _bars(names) == {"barWidth": 120, "labels": [{"fontSize": 20, "lines": [n]} for n in names]}
    # Longer than its bar, but its neighbours leave it room.
    assert _bars(["Peru", "Czech Republic", "Chile"])["labels"][1] == {"fontSize": 20, "lines": ["Czech Republic"]}
    assert _run('layoutLegend(["Chile", "Peru"], m)') == {
        "rows": 1,
        "entries": [{"x": 800, "row": 0, "text": "Chile"}, {"x": 960, "row": 0, "text": "Peru"}],
    }


@pytest.mark.parametrize("count", range(2, 13))
@pytest.mark.parametrize("giant", [False, True], ids=["long", "giant_word"])
def test_bar_names_never_reach_the_next_name_or_leave_the_chart(count, giant) -> None:
    names = ([GIANT] if giant else []) + LONG_NAMES
    layout = _bars(names[:count])
    pitch = layout["barWidth"] + 12
    assert count * pitch + 12 <= CHART_WIDTH + 1e-6
    for label in layout["labels"]:
        assert 1 <= len(label["lines"]) <= 3
        assert 14 <= label["fontSize"] <= 20
        assert max(len(line) for line in label["lines"]) * label["fontSize"] / 2 <= pitch - 8


def test_one_giant_word_does_not_shrink_the_other_names() -> None:
    others = ["Chile", "New Zealand", "Japan", "Peru", "Spain", "Italy", "Kenya", "India", "Cuba", "Iran", "Mali"]
    labels = _bars([GIANT] + others)["labels"]
    assert labels[0]["fontSize"] == 14 and labels[0]["lines"][0].endswith("…")
    assert labels[1:] == [{"fontSize": 20, "lines": [name]} for name in others]


def test_a_lone_name_is_only_changed_when_it_leaves_the_canvas() -> None:
    assert _bars([GIANT])["labels"] == [{"fontSize": 20, "lines": [GIANT]}]
    assert _bars([GIANT * 2])["labels"][0]["lines"][0].endswith("…")


def test_names_of_similar_length_share_one_size() -> None:
    sizes = {label["fontSize"] for label in _bars(["1990"] * 20 + ["20000"] * 10)["labels"]}
    assert len(sizes) == 1 and 17 <= sizes.pop() < 20


def test_wrapping_follows_the_script() -> None:
    assert _wrap("South Korea (2023)", 120) == ["South Korea", "(2023)"]
    # Chinese has no spaces; brackets stay with what they enclose.
    assert _wrap("大不列颠联合王国（2023年）", 40) == ["大不列颠", "联合王国", "（2023", "年）"]
    assert _wrap("المملكة العربية السعودية", 160) == ["المملكة العربية", "السعودية"]
    assert _wrap("", 120) == []


@pytest.mark.parametrize("count", range(2, 9))
@pytest.mark.parametrize("suffix", ["", " and a very long explanation that does not end" * 3], ids=["long", "huge"])
def test_legend_entries_stay_apart_and_inside_the_canvas(count, suffix) -> None:
    layout = _run(f"layoutLegend({json.dumps([name + suffix for name in LONG_SERIES[:count]])}, m)")
    assert len(layout["entries"]) == count
    assert layout["rows"] <= 4
    for row in range(layout["rows"]):
        entries = [e for e in layout["entries"] if e["row"] == row]
        assert entries
        ends = [e["x"] + 32 + 10 * len(e["text"]) for e in entries]
        assert entries[0]["x"] >= 160 and ends[-1] <= 1760
        assert all(end + 40 <= e["x"] + 1e-6 for end, e in zip(ends, entries[1:]))


@pytest.fixture(scope="module")
def render(tmp_path_factory):
    """Render one Explainer chart cut. Skipped without Remotion, as in the Python-only CI job."""
    image = pytest.importorskip("PIL.Image")
    if not (shutil.which("npx") and (COMPOSER / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    tmp = tmp_path_factory.mktemp("charts")
    public, bundle = tmp / "public", tmp / "bundle"
    public.mkdir()
    subprocess.run(
        ["npx", "remotion", "bundle", "src/index.tsx", f"--out-dir={bundle}", f"--public-dir={public}", "--log=error"],
        cwd=COMPOSER, check=True, capture_output=True,
    )

    def still(cut: dict):
        props, png = tmp / "props.json", tmp / "frame.png"
        cut = {"id": "c", "in_seconds": 0, "out_seconds": 4, "title": "Title", **cut}
        props.write_text(json.dumps({"cuts": [cut], "theme": "clean-professional"}))
        subprocess.run(
            ["npx", "remotion", "still", str(bundle), "Explainer", str(png), f"--props={props}",
             "--frame=90", "--log=error"],
            cwd=COMPOSER, check=True, capture_output=True,
        )
        return image.open(png).convert("RGB")

    yield still
    shutil.rmtree(tmp, ignore_errors=True)


def _blank(frame, box) -> bool:
    return len(frame.crop(box).getcolors(maxcolors=100_000)) == 1


def _runs(flags: list[bool]) -> list[tuple[int, int]]:
    """Start and end of every run of True."""
    edges = [i for i in range(len(flags) + 1) if (i < len(flags) and flags[i]) != (i > 0 and flags[i - 1])]
    return list(zip(edges[::2], edges[1::2]))


def test_rendered_bar_names_leave_a_gap_between_bars(render) -> None:
    red = (255, 0, 0)
    frame = render({
        "type": "bar_chart", "chartColors": ["#FF0000"],
        "chartData": [{"label": name, "value": 10} for name in LONG_NAMES[:5]],
    })
    width, height = frame.size
    bars = _runs([frame.getpixel((x, height // 2)) == red for x in range(width)])
    assert len(bars) == 5
    axis = max(y for y in range(height) if frame.getpixel((bars[0][0] + 20, y)) == red)
    for (_, left), (right, _) in zip(bars, bars[1:]):
        middle = (left + right) // 2
        assert _blank(frame, (middle - 1, axis + 10, middle + 2, height)), "a name crosses into the next bar's space"


def test_rendered_legend_has_its_own_row_below_the_x_label(render) -> None:
    frame = render({
        "type": "line_chart", "xLabel": "Year",
        "chartSeries": [
            {"label": name, "data": [{"x": x, "y": x + i + 1} for x in range(5)]} for i, name in enumerate("AB")
        ],
    })
    width, height = frame.size
    rows = _runs([not _blank(frame, (200, y, width - 200, y + 1)) for y in range(int(height * 0.7), height)])
    # From the bottom up: legend, x label, x ticks.
    (_, x_label_end), (legend_start, _) = rows[-2:]
    assert legend_start - x_label_end >= 10, f"x label and legend are {legend_start - x_label_end} px apart"
