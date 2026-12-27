"""Regression tests: user-controlled names must not escape their directories.

load_pipeline, load_existing_playbook and save_playbook joined names straight
into filesystem paths, so names containing separators or '..' could traverse
out of the pipelines/styles directories.
"""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import lib.playbook_generator as pg
from lib.pipeline_loader import load_pipeline


@pytest.mark.parametrize("bad_name", ["../escape", "a/b", "a\\b", "", ".", ".."])
def test_load_pipeline_rejects_traversal_names(bad_name):
    with pytest.raises(ValueError, match="Invalid pipeline name"):
        load_pipeline(bad_name)


def test_load_pipeline_still_loads_a_real_manifest():
    manifest = load_pipeline("talking-head")
    assert isinstance(manifest, dict)


@pytest.mark.parametrize("bad_name", ["../escape", "a/b", "a\\b", "..", ""])
def test_load_existing_playbook_rejects_traversal_names(bad_name):
    with pytest.raises(ValueError, match="Invalid playbook name"):
        pg.load_existing_playbook(bad_name)


def _sample_playbook():
    return pg.generate_playbook(
        "my-style",
        {
            "mood": "warm",
            "tone": "cinematic",
            "pace": "fast",
            "colors": {"primary": "#123456", "accent": "#abcdef",
                       "background": "#ffffff", "text": "#000000"},
            "fonts": {"headings": "Georgia", "body": "Inter"},
        },
    )


def test_save_playbook_rejects_traversal_and_sanitizes(tmp_path, monkeypatch):
    monkeypatch.setattr(pg, "CUSTOM_STYLES_DIR", tmp_path / "custom")
    playbook = _sample_playbook()

    with pytest.raises(ValueError, match="Invalid playbook name"):
        pg.save_playbook(playbook, project_name="../../escape")
    assert not (tmp_path / "escape.yaml").exists()

    saved = pg.save_playbook(playbook, project_name="my custom_style")
    assert saved.parent == tmp_path / "custom"
    assert saved.name == "my-custom-style.yaml"
