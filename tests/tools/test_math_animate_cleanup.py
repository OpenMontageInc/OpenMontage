"""MathAnimate must remove its mkdtemp workspace even on unexpected failure."""

from __future__ import annotations

from pathlib import Path

from tools.graphics.math_animate import MathAnimate


def test_unexpected_exception_still_cleans_workdir(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: "/usr/bin/manim")

    created = []
    real_mkdtemp = __import__("tempfile").mkdtemp

    def fake_mkdtemp(*args, **kwargs):
        path = real_mkdtemp(prefix="manim-test-", dir=tmp_path)
        created.append(Path(path))
        return path

    monkeypatch.setattr("tempfile.mkdtemp", fake_mkdtemp)

    class FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr("subprocess.run", lambda *a, **k: FakeProc())
    monkeypatch.setattr(
        MathAnimate, "_find_output",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    try:
        MathAnimate().execute({
            "scene_code": "from manim import *\nclass S(Scene):\n pass\n",
            "scene_name": "S",
        })
    except RuntimeError:
        pass

    assert created
    assert not any(path.exists() for path in created)
