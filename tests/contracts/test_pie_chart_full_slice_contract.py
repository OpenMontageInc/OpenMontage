"""A pie slice of 100% is a whole circle."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "remotion-composer/src/components" / "charts/arc.ts"


def _run(expression: str):
    """Evaluate an expression against the production module in Node."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = (
        f"import {{ describeArc }} from {json.dumps(SOURCE.as_uri())};"
        f"console.log(JSON.stringify({expression}));"
    )
    proc = subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 and "bad option" in proc.stderr:
        pytest.skip("This Node cannot strip TypeScript types")
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _arc(inner_radius: int, share: float) -> list[str]:
    """Path commands of a slice that starts at the top, with rounded coordinates."""
    path = _run(
        f"describeArc(0, 0, 100, {inner_radius}, -Math.PI / 2, -Math.PI / 2 + {share} * 2 * Math.PI)"
        ".replace(/-?[0-9.]+(e-?[0-9]+)?/g, (n) => String(Math.round(Number(n)) || 0))"
    )
    return path.split(" ")


def test_a_full_pie_is_drawn_as_two_half_circles() -> None:
    # An arc whose end is its start draws nothing, so the path has to pass the other side.
    assert " ".join(_arc(0, 1)) == "M 0 -100 A 100 100 0 0 1 0 100 A 100 100 0 0 1 0 -100 Z"


def test_a_full_donut_keeps_its_hole() -> None:
    # The inner circle runs the other way round, which leaves it unfilled.
    assert " ".join(_arc(50, 1)) == (
        "M 0 -100 A 100 100 0 0 1 0 100 A 100 100 0 0 1 0 -100 Z "
        "M 0 -50 A 50 50 0 0 0 0 50 A 50 50 0 0 0 0 -50 Z"
    )


def test_smaller_slices_are_unchanged() -> None:
    assert " ".join(_arc(0, 0.75)) == "M 0 0 L 0 -100 A 100 100 0 1 1 -100 0 Z"
    assert " ".join(_arc(50, 0.25)) == "M 0 -100 A 100 100 0 0 1 100 0 L 50 0 A 50 50 0 0 0 0 -50 Z"
