"""BarChart and LineChart keep negative values inside the plot."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "remotion-composer/src/components" / "charts/valueAxis.ts"


def _run(expression: str):
    """Evaluate an expression against the production module in Node."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = (
        f"import {{ valueAxis }} from {json.dumps(SOURCE.as_uri())};"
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


def _axis(low: float, high: float):
    """Tick values, their y positions, and the y of the zero line for a plot from y=100 to y=900."""
    return _run(
        f"(() => {{ const axis = valueAxis({low}, {high}, 100, 900);"
        " return [axis.ticks.map((t) => t.value), axis.ticks.map((t) => t.y), axis.toY(0)]; })()"
    )


def test_negative_values_get_room_below_the_zero_line() -> None:
    assert _axis(-20, 80) == [[-20, 0, 20, 40, 60, 80], [900, 740, 580, 420, 260, 100], 740]


def test_only_negative_values_hang_from_the_top() -> None:
    assert _axis(-50, -10) == [[-50, -40, -30, -20, -10, 0], [900, 740, 580, 420, 260, 100], 100]


def test_positive_values_keep_zero_at_the_bottom() -> None:
    assert _axis(20, 100) == [[0, 20, 40, 60, 80, 100], [900, 740, 580, 420, 260, 100], 900]


def test_a_chart_of_zeros_does_not_divide_by_zero() -> None:
    assert _axis(0, 0) == [[0] * 6, [900] * 6, 900]
