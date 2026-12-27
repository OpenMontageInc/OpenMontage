"""The talking-head guides only teach overlays TalkingHead draws.

An overlay type or position it does not know, or a prop it does not read, is not an error: the
overlay renders empty or in the default place, so a wrong guide goes unnoticed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GUIDES = ROOT / "skills" / "pipelines" / "talking-head"
SOURCE = (ROOT / "remotion-composer" / "src" / "TalkingHead.tsx").read_text(encoding="utf-8")
TYPES = set(re.findall(r'overlay\.type === "(\w+)"', SOURCE))
INTERFACE = re.search(r"interface TalkingHeadOverlay \{(.*?)\n\}", SOURCE, re.S).group(1)
PROPS = set(re.findall(r"^  (\w+)\??:", INTERFACE, re.M))
POSITIONS = set(re.findall(r'\| "(\w+)"', INTERFACE.split("position?:")[1].split(";")[0]))


def _section(guide: str, start: str, end: str) -> str:
    text = (GUIDES / guide).read_text(encoding="utf-8")
    assert start in text, f"{guide} no longer has {start!r}; point this test at its new heading"
    return text.split(start, 1)[1].split(end, 1)[0]


# (guide, heading of its overlay table, what follows it, column with the types)
TYPE_TABLES = [
    ("scene-director.md", "**Available overlay types:**", "**Remotion Component Constraints:**", 1),
    ("scene-director.md", "**Remotion Component Constraints:**", "When a component's", 0),
    ("scene-director.md", "**Proposed Overlays:**", "**Enhancement Chain:**", 1),
    ("asset-director.md", "**Overlay type → Remotion cut mapping:**", "**Remotion AnimatedBackground:**", 1),
    ("asset-director.md", "**Component constraints:**", "Key rules:", 0),
    ("compose-director.md", "**Overlay type → required props**", "**Important:**", 0),
]


@pytest.mark.parametrize("guide, start, end, column", TYPE_TABLES)
def test_every_overlay_type_in_the_tables_is_drawn(guide, start, end, column) -> None:
    rows = [line.strip("| ").split("|") for line in _section(guide, start, end).splitlines() if line.startswith("|")]
    taught = {name for row in rows[2:] for name in re.findall(r"\w+", row[column])}
    assert taught and taught <= TYPES, f"{guide} teaches {sorted(taught - TYPES)}"


@pytest.mark.parametrize("guide, end", [("scene-director.md", "### Step 7"), ("compose-director.md", "**Overlay type")])
def test_every_overlay_position_exists(guide, end) -> None:
    taught = set(re.findall(r"`(\w+)`", "\n".join(
        re.split("—|→", line)[0] for line in _section(guide, "**Overlay position options:**", end).splitlines()
    )))
    assert taught == POSITIONS


@pytest.mark.parametrize("guide, start, key", [
    ("asset-director.md", "Each overlay needs:\n\n```json", "remotion_cut"),
    ("scene-director.md", "create an overlay scene entry:\n```json", "content"),
])
def test_the_examples_only_use_props_talking_head_reads(guide, start, key) -> None:
    assert set(json.loads(_section(guide, start, "```"))[key]) <= PROPS


@pytest.mark.parametrize("guide", ["asset-director.md", "scene-director.md", "compose-director.md"])
def test_an_example_with_its_own_card_color_sets_the_text_color(guide) -> None:
    """With the default text color, a card in the theme's background can be unreadable."""
    text = (GUIDES / guide).read_text(encoding="utf-8")
    cards = [block for block in re.findall(r"\{[^{}]*\}", text) if '"backgroundColor"' in block and '"text"' in block]
    assert cards and all('"color"' in card for card in cards)
