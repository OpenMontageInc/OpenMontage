"""Contract: edit_decisions accepts the overlays TalkingHead draws, only where they are drawn.

`renderer_family: presenter` maps to the TalkingHead composition, which draws the
card and chart components as overlays. No other composition does, so for any other
family they must keep failing at the edit checkpoint. Validation only: this does not
cover how a presenter edit reaches the render.
"""

import re
from pathlib import Path

import jsonschema
import pytest

from lib.checkpoint import CheckpointValidationError, read_checkpoint, write_checkpoint
from schemas.artifacts import load_schema, validate_artifact
from tools.video.video_compose import VideoCompose

SRC = Path(__file__).resolve().parent.parent.parent / "remotion-composer" / "src"
TALKING_HEAD = (SRC / "TalkingHead.tsx").read_text(encoding="utf-8")
EXPLAINER = (SRC / "Explainer.tsx").read_text(encoding="utf-8")

SCHEMA = load_schema("edit_decisions")
PRESENTER_PROPS = SCHEMA["properties"]["overlays"]["items"].get("then", {}).get("properties", {})
FAMILIES = SCHEMA["properties"]["renderer_family"]["enum"]
OTHER_FAMILIES = [f for f in FAMILIES if VideoCompose.RENDERER_FAMILY_MAP[f] != "TalkingHead"]

TIMING = {"in_seconds": 35, "out_seconds": 39}
ROWS = [{"label": "2025", "value": 3.5}, {"label": "2026", "value": 4.8}]
SERIES = [{"label": "Users", "data": [{"x": 2025, "y": 3.5}, {"x": 2026, "y": 4.8}]}]
CHART = {"title": "AI agent market ($B)", "chartColors": ["#22D3EE", "#A78BFA"], "backgroundColor": "#0F172A"}

# One realistic overlay per type only TalkingHead draws.
PRESENTER_ONLY = {
    "text_card": {"text": "Agentic AI", "fontSize": 64, "color": "#FFFFFF", "backgroundColor": "#0F172A"},
    "stat_card": {"stat": "$4.8B", "subtitle": "Global market (2026)", "accentColor": "#22D3EE"},
    "callout": {"text": "Acts toward goals", "callout_type": "info", "title": "Definition", "accentColor": "#22D3EE"},
    "comparison": {"leftLabel": "Before", "rightLabel": "After", "leftValue": "3 h", "rightValue": "5 min", "title": "Setup"},
    "bar_chart": {"chartData": ROWS, "chartAnimation": "grow-up", "showValues": True, **CHART},
    "line_chart": {"chartSeries": SERIES, "showGrid": True, "showMarkers": False, "showLegend": True, **CHART},
    "pie_chart": {"chartData": ROWS, "donut": True, "centerLabel": "Total", "centerValue": "8.3", "showLegend": True, **CHART},
    "kpi_grid": {"chartData": ROWS, "columns": 2, "chartAnimation": "count-up", **CHART},
}
# Drawn by both compositions.
SHARED = {
    "hero_title": {"text": "Chapter one", "subtitle": "The basics"},
    "section_title": {"text": "THE DATA", "subtitle": "Source: Eurostat", "accentColor": "#22D3EE"},
    "stat_reveal": {"text": "10x", "subtitle": "faster", "accentColor": "#22D3EE"},
}
EXPLAINER_OVERLAYS = {**SHARED, "provider_chip": {"providers": ["a", "b"], "cycleSeconds": 2, "label": "Model"}}
ASSET_OVERLAY = {"asset_id": "a", "start_seconds": 0, "end_seconds": 1, "position": {"x": 0, "y": 0}}


def _dispatched(source: str) -> set[str]:
    types = set(re.findall(r'overlay\.type === "(\w+)"', source))
    assert types
    return types


def _edit(overlay: dict, family: str | None = "presenter") -> dict:
    edit = {
        "version": "1.0",
        "render_runtime": "remotion",
        "cuts": [{"id": "c1", "source": "host.mp4", "in_seconds": 0, "out_seconds": 60}],
        "overlays": [overlay],
    }
    if family:
        edit["renderer_family"] = family
    return edit


def _overlay(type_: str, **extra) -> dict:
    return {"type": type_, **TIMING, **{**PRESENTER_ONLY, **EXPLAINER_OVERLAYS}.get(type_, {}), **extra}


def test_schema_types_match_what_each_composition_dispatches():
    # Fails when either side changes: add the type a composition gains to its list.
    items = SCHEMA["properties"]["overlays"]["items"]
    presenter_only = set(items["if"]["properties"]["type"]["enum"])
    explainer = set(items["else"]["oneOf"][1]["properties"]["type"]["enum"])
    other_families = set(SCHEMA["else"]["properties"]["overlays"]["items"]["properties"]["type"]["enum"])
    assert explainer == other_families == _dispatched(EXPLAINER)
    assert presenter_only == _dispatched(TALKING_HEAD) - explainer
    assert presenter_only == set(PRESENTER_ONLY)


@pytest.mark.parametrize("type_", [*PRESENTER_ONLY, *SHARED])
def test_every_overlay_talkinghead_draws_validates(type_):
    validate_artifact("edit_decisions", _edit(_overlay(type_, id="o1", position="upper_third")))


def test_every_overlay_prop_talkinghead_declares_is_accepted():
    # Fails when TalkingHeadOverlay and the schema disagree on a prop, in either direction.
    body = re.search(r"^export interface TalkingHeadOverlay \{(.*?)^\}", TALKING_HEAD, re.S | re.M)
    declared = re.findall(r"^  (\w+)\??:", body.group(1), re.M)
    full = _overlay("text_card", id="o1", position="lower_third")
    for props in PRESENTER_ONLY.values():
        full.update(props)
    assert set(declared) == set(PRESENTER_PROPS) == set(full)
    validate_artifact("edit_decisions", _edit({**full, "type": "text_card"}))


def test_positions_match_the_presets():
    # An unknown position falls back to lower_third without a word.
    presets = re.search(r"POSITION_STYLES[^=]*= \{(.*?)^\};", TALKING_HEAD, re.S | re.M).group(1)
    assert set(re.findall(r"^  (\w+): \{", presets, re.M)) == set(PRESENTER_PROPS["position"]["enum"])
    with pytest.raises(jsonschema.ValidationError, match="side_panel"):
        validate_artifact("edit_decisions", _edit(_overlay("bar_chart", position="side_panel")))


@pytest.mark.parametrize(
    "overlay, named",
    [
        (_overlay("text-card", text="x"), "text-card"),
        (_overlay("progress_bar", text="x"), "progress_bar"),
        (_overlay("stat_card", subtitel="x"), "subtitel"),
        (_overlay("callout", icon="i"), "icon"),
        (_overlay("callout", callout_type="note"), "note"),
        (_overlay("kpi_grid", columns=5), "5"),
        ({"type": "text_card", "text": "x"}, "in_seconds"),
        ({**_overlay("text_card"), **ASSET_OVERLAY}, None),
    ],
    ids=["type_typo", "undrawn_type", "key_typo", "unread_prop", "callout_type", "columns", "no_times", "mixed_with_asset"],
)
def test_invalid_presenter_overlays_are_rejected(overlay, named):
    with pytest.raises(jsonschema.ValidationError, match=named):
        validate_artifact("edit_decisions", _edit(overlay))


@pytest.mark.parametrize("family", OTHER_FAMILIES)
def test_presenter_overlays_are_rejected_where_they_would_not_be_drawn(family):
    for type_ in PRESENTER_ONLY:
        with pytest.raises(jsonschema.ValidationError, match=f"'{type_}' is not one of"):
            validate_artifact("edit_decisions", _edit(_overlay(type_), family))


def test_presenter_overlays_validate_without_a_family():
    # renderer_family is optional here, and video_compose's render operation refuses to run without it.
    validate_artifact("edit_decisions", _edit(_overlay("text_card"), family=None))


@pytest.mark.parametrize("family", [None, *FAMILIES])
def test_overlays_that_validated_before_still_do(family):
    for type_ in EXPLAINER_OVERLAYS:
        validate_artifact("edit_decisions", _edit(_overlay(type_, position="top-left"), family))
    validate_artifact("edit_decisions", _edit(ASSET_OVERLAY, family))


def test_presenter_edit_round_trips_through_the_checkpoint(tmp_path):
    edit = _edit(_overlay("text_card", id="o1"))
    edit["overlays"] += [_overlay(type_, id=type_) for type_ in [*PRESENTER_ONLY, *SHARED]]
    write_checkpoint(tmp_path, "p", "edit", "completed", {"edit_decisions": edit})
    assert read_checkpoint(tmp_path, "p", "edit")["artifacts"]["edit_decisions"] == edit


def test_edit_checkpoint_rejects_a_presenter_overlay_typo(tmp_path):
    edit = _edit(_overlay("stat_card", subtitel="x"))
    with pytest.raises(CheckpointValidationError, match="subtitel"):
        write_checkpoint(tmp_path, "p", "edit", "completed", {"edit_decisions": edit})
