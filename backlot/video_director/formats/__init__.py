"""Video Director format handlers (lazily imported to avoid circular imports)."""

from __future__ import annotations

from . import stickman  # noqa: F401  (implemented first per spec step 3)

__all__ = ["stickman", "ghost_editor", "animate_shorts"]


def _format_handler(format: str):
    """Return the ``run_<format>`` coroutine for a format name."""
    registry = {
        "stickman": "run_stickman",
        "procedural": "run_procedural",
        "webgl": "run_webgl",
        "cinematic": "run_cinematic",
        "viral_clone": "run_viral_clone",
        "ghost_editor": "run_ghost_editor",
        "animate_shorts": "run_animate_shorts",
    }
    name = registry.get(format)
    if name is None:
        raise ValueError(f"Không xác định format video: {format}")

    # Import the format module on demand so missing/future formats never
    # break the import of this package.
    import importlib

    mod = importlib.import_module(f"backlot.video_director.formats.{format}")
    return getattr(mod, name)
