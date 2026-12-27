"""TalkingHead overlays fit their panel, stay off the face and the captions, and can be read.

The panels were fixed for 1080x1920 and the components' own text colors for light cards. In
landscape the thirds covered the face, chart text was dark on the dark default card, and KPI
cards were cut off. The render tests are skipped when Remotion is not installed.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

COMPOSER = Path(__file__).resolve().parents[2] / "remotion-composer"
SRC = COMPOSER / "src"
PORTRAIT, LANDSCAPE = (1080, 1920), (1920, 1080)
SIZES = [PORTRAIT, LANDSCAPE, (720, 1280), (1280, 720), (1080, 1080), (3840, 2160)]
POSITIONS = ["lower_third", "upper_third", "left_panel", "right_panel", "full_overlay"]
CAPTIONS = {"bottom": 80, "height": 52 * 1.4 + 28}
CAPTION_TOP = CAPTIONS["bottom"] + CAPTIONS["height"] + 20
LATE = [{"word": "later", "startMs": 3500, "endMs": 3900}]  # Reserves the space, draws nothing yet.
CARD_COLOR = (249, 250, 251)  # KPIGrid's default card background, #F9FAFB.
POINTS = [{"label": f"L{i}", "value": i + 1} for i in range(4)]
METRICS = [{"label": f"Metric {i}", "value": 1000 + i, "change": 1.5} for i in range(6)]
TITLED = {
    "comparison": {"leftLabel": "Old", "rightLabel": "New", "leftValue": "1", "rightValue": "2"},
    "bar_chart": {"chartData": POINTS},
    "line_chart": {"chartSeries": [{"label": "A", "data": [{"x": i, "y": i + 1} for i in range(4)]}]},
    "pie_chart": {"chartData": POINTS},
    "kpi_grid": {"chartData": METRICS},
}


def _node(expression: str, module: str = "talkingHeadLayout.ts"):
    """Evaluate the production code, not a copy of it."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = f"import * as m from {json.dumps((SRC / module).as_uri())};console.log(JSON.stringify({expression}));"
    proc = subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
        capture_output=True, text=True,
    )
    if proc.returncode != 0 and "bad option" in proc.stderr:
        pytest.skip("This Node cannot strip TypeScript types")
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _layouts(size: tuple[int, int], captions: dict | None, overlay: dict, positions=POSITIONS) -> dict[str, dict]:
    calls = [
        {"overlay": {**overlay, "position": p}, "frame": {"width": size[0], "height": size[1]}, "captions": captions}
        for p in positions
    ]
    return dict(zip(positions, _node(f"{json.dumps(calls)}.map((c) => m.overlayLayout({{ ...c, captions: c.captions ?? undefined }}))")))


def _boxes(size: tuple[int, int], captions: dict | None = CAPTIONS) -> dict[str, dict]:
    layouts = _layouts(size, captions, {"type": "text_card", "text": "Hi"})
    return {p: {k: round(v) for k, v in layout["box"].items()} for p, layout in layouts.items()}


def test_portrait_panels_stay_where_they_were() -> None:
    assert _boxes(PORTRAIT) == _boxes(PORTRAIT, None) == {
        "lower_third": {"left": 40, "top": 1120, "width": 1000, "height": 480},
        "upper_third": {"left": 40, "top": 80, "width": 1000, "height": 480},
        "left_panel": {"left": 40, "top": 200, "width": 480, "height": 1320},
        "right_panel": {"left": 560, "top": 200, "width": 480, "height": 1320},
        "full_overlay": {"left": 0, "top": 0, "width": 1080, "height": 1920},
    }


def test_landscape_panels_leave_the_middle_of_the_frame_free() -> None:
    boxes = _boxes(LANDSCAPE)
    assert boxes["upper_third"]["top"] + boxes["upper_third"]["height"] < 0.3 * 1080
    assert boxes["lower_third"]["top"] > 0.55 * 1080
    assert boxes["left_panel"]["left"] + boxes["left_panel"]["width"] < 0.3 * 1920
    assert boxes["right_panel"]["left"] > 0.7 * 1920


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
def test_panels_stay_inside_the_frame_and_above_the_captions(size) -> None:
    for position, box in _boxes(size).items():
        assert box["left"] >= 0 and box["top"] >= 0, position
        assert box["left"] + box["width"] <= size[0], position
        limit = size[1] if position == "full_overlay" else size[1] - CAPTION_TOP
        assert box["top"] + box["height"] <= limit + 1, position


@pytest.mark.parametrize("bottom", [480, 600, 670])
def test_raised_captions_leave_the_card_below_them(bottom) -> None:
    box = _boxes(PORTRAIT, {**CAPTIONS, "bottom": bottom})["lower_third"]
    assert box["top"] >= 1920 - bottom and box["top"] + box["height"] <= 1920


def test_cards_keep_their_proportions_at_other_resolutions() -> None:
    scales = [
        _layouts(size, None, {"type": "text_card", "text": "Hi"})["lower_third"]["scale"]
        for size in ((720, 1280), PORTRAIT, LANDSCAPE, (3840, 2160))
    ]
    assert scales == pytest.approx([2 / 3, 1, 1, 2])


def test_text_shrinks_only_when_it_does_not_fit() -> None:
    short = {"type": "text_card", "text": "Ana Torres"}
    long = {"type": "text_card", "text": "one\ntwo\nthree\nfour\nfive"}
    assert _layouts(LANDSCAPE, CAPTIONS, short)["lower_third"]["scale"] == 1
    layout = _layouts(LANDSCAPE, CAPTIONS, long)["lower_third"]
    assert layout["scale"] < 1 and layout["area"]["height"] >= 5 * 64 * 1.3


@pytest.mark.parametrize("kind", ["bar_chart", "line_chart", "pie_chart"])
def test_chart_numbers_stay_readable_in_the_thirds(kind) -> None:
    # Chart labels are 18 to 22px at scale 1. They were drawn at 0.44 in portrait and 0.37 in landscape.
    overlay = {"type": kind, "title": "Share", **TITLED[kind]}
    assert _layouts(PORTRAIT, CAPTIONS, overlay)["lower_third"]["scale"] > 0.9
    assert _layouts(LANDSCAPE, CAPTIONS, overlay)["lower_third"]["scale"] > 0.6


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
@pytest.mark.parametrize("count, columns", [(1, 3), (3, 3), (4, 2), (6, 3), (8, 4)])
@pytest.mark.parametrize("icon", [None, "X"], ids=["plain", "icons"])
def test_every_kpi_card_fits_and_holds_its_content(size, count, columns, icon) -> None:
    metrics = [{"label": f"M{i}", "value": i, **({"icon": icon} if icon else {})} for i in range(count)]
    layouts = _layouts(size, CAPTIONS, {"type": "kpi_grid", "title": "T", "columns": columns, "chartData": metrics})
    grids = _node(json.dumps([
        {"count": count, "columns": x["columns"], "hasTitle": True, "bottomInset": 0, **x["area"]} for x in layouts.values()
    ]) + ".map((g) => m.kpiGridLayout(g))", "components/charts/kpiLayout.ts")
    for (position, layout), grid in zip(layouts.items(), grids):
        cards, area = grid["cards"], layout["area"]
        assert 1 <= layout["columns"] <= columns, position
        assert max(c["left"] for c in cards) + grid["cardWidth"] <= area["width"], position
        assert max(c["top"] for c in cards) + grid["cardHeight"] <= area["height"], position
        assert grid["cardWidth"] >= 249 and grid["cardHeight"] >= (229 if icon else 179), position


@pytest.mark.parametrize("card, text", [
    ("#0F172A", "#FFFFFF"), ("#000", "#FFFFFF"), ("#F8FAFC", "#1F2937"), ("#fff", "#1F2937"),
    ("#0F172AE6", "#FFFFFF"), ("rgba(0, 0, 0, 0.8)", "#FFFFFF"), ("rgb(250 250 250)", "#1F2937"), ("navy", None),
])
def test_text_color_follows_the_card(card, text) -> None:
    assert _node(f"m.readableTextColor({json.dumps(card)}) ?? null") == text


@pytest.fixture(scope="module")
def bundle(tmp_path_factory) -> Path:
    pytest.importorskip("PIL.Image")
    if not (shutil.which("npx") and shutil.which("ffmpeg") and (COMPOSER / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    public = tmp_path_factory.mktemp("public")
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x334455:s=1080x1920:r=30:d=5",
         "-pix_fmt", "yuv420p", str(public / "host.mp4")],
        check=True,
    )
    out = tmp_path_factory.mktemp("bundle")
    subprocess.run(
        ["npx", "remotion", "bundle", "src/index.tsx", f"--out-dir={out}", f"--public-dir={public}", "--log=error"],
        cwd=COMPOSER, check=True, capture_output=True,
    )
    return out


def _render(bundle: Path, tmp_path: Path, size: tuple[int, int], captions=(), caption_props=None, **overlay):
    from PIL import Image

    props_file = tmp_path / "props.json"
    props_file.write_text(json.dumps({
        "videoSrc": "host.mp4", "captions": list(captions), "captionProps": caption_props or {},
        "overlays": [{"in_seconds": 0, "out_seconds": 4, **overlay}],
    }))
    png = tmp_path / "frame.png"
    subprocess.run(
        ["npx", "remotion", "still", str(bundle), "TalkingHead", str(png), f"--props={props_file}",
         "--frame=75", f"--width={size[0]}", f"--height={size[1]}", "--log=error"],
        cwd=COMPOSER, check=True, capture_output=True,
    )
    return Image.open(png).convert("RGB")


@pytest.mark.parametrize("kind", TITLED)
def test_titles_can_be_read_on_the_default_card(bundle, tmp_path, kind) -> None:
    frame = _render(bundle, tmp_path, PORTRAIT, type=kind, position="lower_third", title="MARKET SHARE", **TITLED[kind])
    # Upper part of the panel, above the plot and the light KPI and comparison cards.
    title = frame.crop((40, 1120, 1040, 1230)).convert("L")
    assert title.getextrema()[1] > 200, "the title is as dark as the card"
    if kind.endswith("_chart"):
        _, top, _, bottom = title.point(lambda v: 255 * (v > 200)).getbbox()
        assert bottom - top >= 30, "the chart is laid out for a larger frame and shrunk"


@pytest.mark.parametrize("kind, props", [
    ("text_card", {"text": "MARKET SHARE"}),
    ("stat_card", {"stat": "7", "subtitle": "MARKET SHARE"}),
    ("callout", {"text": "MARKET SHARE"}),
])
@pytest.mark.parametrize("card, wanted", [("#0F172A", "light"), ("#F8FAFC", "dark")])
def test_text_can_be_read_on_a_chosen_card_color(bundle, tmp_path, kind, props, card, wanted) -> None:
    frame = _render(bundle, tmp_path, PORTRAIT, type=kind, position="lower_third", backgroundColor=card,
                    accentColor="#888888", **props)
    # Right half: leaves out the callout's icon.
    darkest, lightest = frame.crop((500, 1130, 1030, 1590)).convert("L").getextrema()
    assert lightest > 240 if wanted == "light" else darkest < 60


@pytest.mark.parametrize("size, position, panel, columns", [
    (PORTRAIT, "lower_third", (40, 1120, 1040, 1600), 3),
    (PORTRAIT, "left_panel", (40, 200, 520, 1520), 1),
    (LANDSCAPE, "lower_third", (40, 609, 1880, 879), 3),
], ids=["portrait", "portrait side", "landscape"])
def test_kpi_cards_are_whole_inside_the_panel(bundle, tmp_path, size, position, panel, columns) -> None:
    from PIL import Image, ImageChops

    frame = _render(
        bundle, tmp_path, size, LATE, type="kpi_grid", position=position, title="Quarter", chartData=METRICS,
    ).crop(panel)
    cards = ImageChops.difference(frame, Image.new("RGB", frame.size, CARD_COLOR)).convert("L").point(lambda v: 255 * (v == 0))
    left, top, right, bottom = cards.getbbox()
    assert left > 10 and top > 10 and right < frame.width - 10 and bottom < frame.height - 10
    row = cards.crop((0, bottom - 4, frame.width, bottom - 3)).tobytes()
    assert sum(a < b for a, b in zip(b"\0" + row, row)) == columns, "whole cards in the last row"


@pytest.mark.parametrize("kind", ["bar_chart", "kpi_grid"])
@pytest.mark.parametrize("card", ["#0F172A", "rgba(248, 250, 252, 0.7)"])
def test_a_full_frame_chart_ends_above_the_captions(bundle, tmp_path, kind, card) -> None:
    frame = _render(bundle, tmp_path, LANDSCAPE, LATE, type=kind, position="full_overlay", title="Share",
                    backgroundColor=card, **TITLED[kind])
    band = frame.crop((0, 1080 - 180, 1920, 1080)).getcolors(maxcolors=100_000)
    assert len(band) == 1
    # One card color down the whole frame, with no seam where the captions start.
    edge = frame.crop((2, 300, 3, 1080)).convert("L").getextrema()
    assert edge[1] - edge[0] <= 2


def test_the_card_follows_the_caption_props(bundle, tmp_path) -> None:
    frame = _render(bundle, tmp_path, PORTRAIT, LATE, {"bottomOffset": 600}, type="text_card", text="Hi",
                    position="lower_third", backgroundColor="#FF0000")
    assert frame.getpixel((60, 1920 - 600 + 100))[0] > 200 and frame.getpixel((60, 1920 - 600 - 60))[0] < 100


@pytest.mark.parametrize("overlay", [
    {"type": "section_title", "text": "Chapter 1"}, {"type": "stat_reveal", "text": "73%"},
], ids=lambda o: o["type"])
def test_floating_text_has_no_empty_frame_around_it(bundle, tmp_path, overlay) -> None:
    frame = _render(bundle, tmp_path, PORTRAIT, position="lower_third", **overlay)
    # Around the bottom edge of the panel, away from the text.
    assert len(frame.crop((200, 1590, 700, 1700)).getcolors(maxcolors=100_000)) == 1
