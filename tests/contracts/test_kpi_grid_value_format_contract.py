"""KPIGrid's count-up shows each value at the precision it was written with."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

FORMAT = Path(__file__).resolve().parents[2] / "remotion-composer/src/components/charts/format.ts"
# Where remotion's spring() settles for KPIGrid's two configs: just under 1.
SPRING_ENDS = (0.9999999999999998, 0.9999999999999999)


def _format(calls: list[tuple[float, ...]], function: str = "formatKpiValue") -> list[str]:
    """Run the production formatter in Node, not a copy of it."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = (
        f"import {{ {function} }} from {json.dumps(FORMAT.as_uri())};"
        f"console.log(JSON.stringify({json.dumps(calls)}.map((args) => {function}(...args))));"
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


@pytest.mark.parametrize(
    "target, shown",
    [
        (12.5, "12.5"),
        (1.76, "1.76"),
        (0.72, "0.72"),
        (0.4, "0.4"),
        (42, "42"),
        (14_000, "14.0K"),
        (2_500_000, "2.5M"),
    ],
)
def test_final_value_keeps_its_precision(target, shown) -> None:
    assert _format([(target, end) for end in SPRING_ENDS] + [(target, 1)]) == [shown] * 3


def test_count_up_keeps_the_target_digits_and_scale() -> None:
    assert _format([(1.76, 0), (1.76, 0.5), (14_000, 0.5), (2_500_000, 0.5)]) == [
        "0.00", "0.88", "7.0K", "1.3M",
    ]


@pytest.mark.parametrize(
    "change, shown",
    [
        # One decimal turned these into "0.3", "0.0" and "1.0".
        (0.25, "0.25"),
        (0.04, "0.04"),
        (-0.995, "0.995"),
        (1e-7, "0.0000001"),
        # These look the same as before.
        (3.2, "3.2"),
        (-12, "12.0"),
        (1234.5, "1234.5"),
    ],
)
def test_change_keeps_its_precision_and_at_least_one_decimal(change, shown) -> None:
    assert _format([(change,)], "formatKpiChange") == [shown]


LONG_DECIMALS = [
    # Computed values, which carry up to 17 digits.
    (100 / 3, "33.3333"),
    (-100 / 3, "-33.3333"),
    (0.1 + 0.2, "0.3"),
    (2.0000000000000004, "2"),
    # Below 1 the limit is four significant digits, so a small value never reads as 0.
    (1 / 30, "0.03333"),
    (1 / 30_000, "0.00003333"),
    (0.0004, "0.0004"),
    (0.00001, "0.00001"),
    # Four decimals or fewer stay as they are written.
    (99.9999, "99.9999"),
    (-0.0625, "-0.0625"),
    # Rounding up to a thousand gives the same text as a thousand.
    (999.99999, "1.0K"),
]


@pytest.mark.parametrize("target, shown", LONG_DECIMALS)
def test_long_decimals_are_limited_without_reaching_zero(target, shown) -> None:
    assert _format([(target, end) for end in SPRING_ENDS] + [(target, 1)]) == [shown] * 3


def test_count_up_to_a_long_decimal_keeps_four_digits_on_every_frame() -> None:
    assert _format([(100 / 3, 0), (100 / 3, 0.5), (100 / 3, 1)]) == ["0.0000", "16.6667", "33.3333"]


@pytest.mark.parametrize(
    "change, shown",
    [
        (10 / 3, "3.3333"), (-10 / 3, "3.3333"), (0.1 + 0.2, "0.3"), (2.0000000000000004, "2.0"),
        (1 / 30_000, "0.00003333"), (0.0004, "0.0004"),
    ],
)
def test_change_has_the_same_limit(change, shown) -> None:
    assert _format([(change,)], "formatKpiChange") == [shown]


def test_rendered_card_shows_the_decimals(tmp_path) -> None:
    """12.5, 1.76 and 0.72 used to render exactly like 12, 2 and 1, and a change of 0.25 like 0.3."""
    image = pytest.importorskip("PIL.Image")
    chops = pytest.importorskip("PIL.ImageChops")
    composer = FORMAT.parents[3]
    if not (shutil.which("npx") and (composer / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    bundle = tmp_path / "bundle"
    subprocess.run(
        ["npx", "remotion", "bundle", "src/index.tsx", f"--out-dir={bundle}", "--log=error"],
        cwd=composer, check=True, capture_output=True,
    )

    def still(values: list[float], change: float = 0):
        cut = {
            "id": "k", "in_seconds": 0, "out_seconds": 6, "type": "kpi_grid", "title": "KPI",
            "chartData": [{"label": f"M{i}", "value": v, "change": change} for i, v in enumerate(values)],
        }
        props = tmp_path / "props.json"
        props.write_text(json.dumps({"cuts": [cut], "theme": "clean-professional"}))
        png = tmp_path / f"{len(list(tmp_path.glob('*.png')))}.png"
        subprocess.run(
            ["npx", "remotion", "still", str(bundle), "Explainer", str(png), f"--props={props}",
             "--frame=120", "--log=error"],
            cwd=composer, check=True, capture_output=True,
        )
        return image.open(png).convert("RGB")

    assert chops.difference(still([12.5, 1.76, 0.72]), still([12, 2, 1])).getbbox() is not None
    assert chops.difference(still([7], change=0.25), still([7], change=0.3)).getbbox() is not None
