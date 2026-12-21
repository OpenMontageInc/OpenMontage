"""CLIP embedder can release its shared model and caches."""

from __future__ import annotations

from lib import clip_embedder


def test_unload_model_clears_globals():
    clip_embedder._MODEL = object()
    clip_embedder._PROCESSOR = object()
    clip_embedder._DEVICE = "cuda"

    clip_embedder.unload_model()

    assert clip_embedder._MODEL is None
    assert clip_embedder._PROCESSOR is None
    assert clip_embedder._DEVICE == "cpu"
