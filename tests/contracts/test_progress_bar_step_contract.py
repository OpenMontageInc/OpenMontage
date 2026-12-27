"""The "step" animation of ProgressBar ends on the progress it was given."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "remotion-composer/src/components" / "progressStep.ts"


def _run(expression: str):
    """Evaluate an expression against the production module in Node."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = (
        f"import {{ steppedProgress }} from {json.dumps(SOURCE.as_uri())};"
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


def test_the_last_step_is_the_requested_progress() -> None:
    assert _run("[75, 50, 33, 100, 0].map((p) => steppedProgress(1, 5, p))") == [75, 50, 33, 100, 0]


def test_the_bar_moves_in_equal_steps() -> None:
    assert _run("[0, 0.19, 0.2, 0.5, 0.99].map((t) => steppedProgress(t, 5, 75))") == [0, 0, 15, 30, 60]
