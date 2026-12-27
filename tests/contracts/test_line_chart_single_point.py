"""LineChart draws the marker of a series that has only one point."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

COMPOSER = Path(__file__).resolve().parents[2] / "remotion-composer"


def test_rendered_series_with_one_point_shows_its_marker(tmp_path) -> None:
    image = pytest.importorskip("PIL.Image")
    npx = shutil.which("npx")
    if not (npx and (COMPOSER / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    series = [{"label": "A", "color": "#FF00FF", "data": [{"x": 2024, "y": 5}]}]
    cut = {"id": "l", "in_seconds": 0, "out_seconds": 4, "type": "line_chart", "chartSeries": series}
    props = tmp_path / "props.json"
    props.write_text(json.dumps({"cuts": [cut], "theme": "clean-professional"}))
    png = tmp_path / "chart.png"
    subprocess.run(
        [npx, "remotion", "still", "src/index.tsx", "Explainer", str(png), f"--props={props}",
         "--frame=60", "--log=error"],
        cwd=COMPOSER, check=True, capture_output=True,
    )
    frame = image.open(png).convert("RGB")
    colors = {color for _, color in frame.getcolors(frame.width * frame.height)}
    assert any(r > 200 and g < 60 and b > 200 for r, g, b in colors)
