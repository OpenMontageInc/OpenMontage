"""TerminalScene keeps the newest line in view once the window is full."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

COMPOSER = Path(__file__).resolve().parents[2] / "remotion-composer"


def test_the_body_is_anchored_to_its_last_line() -> None:
    """A fixed line count can't know how many lines fit: 16 do at 1920x1080, and long ones wrap."""
    source = (COMPOSER / "src/components/TerminalScene.tsx").read_text(encoding="utf-8")
    assert "MAX_VISIBLE" not in source
    body = source[source.index("{/* Terminal body */}") : source.index("{visibleLines.map(")]
    assert 'justifyContent: "flex-end"' in body
    assert 'minHeight: "100%"' in body


def test_rendered_window_shows_the_last_output_line(tmp_path) -> None:
    image = pytest.importorskip("PIL.Image")
    chops = pytest.importorskip("PIL.ImageChops")
    npx = shutil.which("npx")
    if not (npx and (COMPOSER / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    bundle = tmp_path / "bundle"
    subprocess.run(
        [npx, "remotion", "bundle", "src/index.tsx", f"--out-dir={bundle}", "--log=error"],
        cwd=COMPOSER, check=True, capture_output=True,
    )

    def still(last_line: str):
        steps = [{"kind": "out", "text": f"line {i}", "holdSeconds": 0} for i in range(17)]
        steps.append({"kind": "out", "text": last_line, "holdSeconds": 0})
        cut = {"id": "t", "in_seconds": 0, "out_seconds": 6, "type": "terminal_scene", "steps": steps}
        props = tmp_path / "props.json"
        props.write_text(json.dumps({"cuts": [cut], "theme": "clean-professional"}))
        png = tmp_path / f"{last_line}.png"
        subprocess.run(
            [npx, "remotion", "still", str(bundle), "Explainer", str(png), f"--props={props}",
             "--frame=120", "--log=error"],
            cwd=COMPOSER, check=True, capture_output=True,
        )
        return image.open(png).convert("RGB")

    assert chops.difference(still("AAAA"), still("BBBB")).getbbox() is not None
