"""Regression tests: pipeline names must not escape the pipelines directory.

load_pipeline joined names straight into filesystem paths, so names
containing separators or '..' could traverse out of the pipelines directory.
"""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from lib.pipeline_loader import load_pipeline


@pytest.mark.parametrize("bad_name", ["../escape", "a/b", "a\\b", "", ".", ".."])
def test_load_pipeline_rejects_traversal_names(bad_name):
    with pytest.raises(ValueError, match="Invalid pipeline name"):
        load_pipeline(bad_name)


def test_load_pipeline_still_loads_a_real_manifest():
    manifest = load_pipeline("talking-head")
    assert isinstance(manifest, dict)
