"""`numberLocale` on a chart cut writes its numbers with that locale's separators."""
import json
import shutil
import subprocess
from pathlib import Path

import jsonschema
import pytest

from schemas.artifacts import validate_artifact

COMPOSER = Path(__file__).resolve().parents[2] / "remotion-composer"
FORMAT = COMPOSER / "src/components/charts/format.ts"


def _node(expression: str) -> subprocess.CompletedProcess:
    """Evaluate an expression against the production format.ts, not a copy of it."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    script = f"import * as f from {json.dumps(FORMAT.as_uri())};console.log(JSON.stringify({expression}));"
    proc = subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script],
        capture_output=True,
        encoding="utf-8",
    )
    if proc.returncode != 0 and "bad option" in proc.stderr:
        pytest.skip("This Node cannot strip TypeScript types")
    return proc


def _format(expression: str):
    proc = _node(expression)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.mark.parametrize(
    "locale, shown",
    [
        # Spanish only groups from five digits on.
        ("es", ["0", "2000", "14.000", "0,99", "-14.000", "2,5M", "-2,5M", "0,0000001"]),
        ("de", ["0", "2.000", "14.000", "0,99", "-14.000", "2,5M", "-2,5M", "0,0000001"]),
        ("en-US", ["0", "2,000", "14,000", "0.99", "-14,000", "2.5M", "-2.5M", "0.0000001"]),
        # Intl puts an invisible direction mark before the minus sign of right-to-left locales.
        ("he", ["0", "2,000", "14,000", "0.99", "‎-14,000", "2.5M", "‎-2.5M", "0.0000001"]),
        ("ar-EG", ["٠", "٢٬٠٠٠", "١٤٬٠٠٠", "٠٫٩٩", "؜-١٤٬٠٠٠", "٢٫٥M", "؜-٢٫٥M", "٠٫٠٠٠٠٠٠١"]),
    ],
)
def test_numbers_follow_the_locale(locale, shown) -> None:
    numbers = [0, 2000, 14_000, 0.99, -14_000, 2_500_000, -2_500_000, 1e-7]
    assert _format(f"{json.dumps(numbers)}.map((n) => f.formatLocaleNumber(n, {json.dumps(locale)}))") == shown


def test_a_locale_without_data_does_not_depend_on_the_machine() -> None:
    assert _format('f.formatLocaleNumber(14000.5, "xx")') == "14,000.5"


def test_a_malformed_locale_is_an_error() -> None:
    # Only some Node versions name the code in the message.
    proc = _node('f.formatLocaleNumber(1, "es_ES")')
    assert proc.returncode != 0
    assert "RangeError" in proc.stderr


def test_the_kpi_counter_keeps_one_scale_and_never_shows_minus_zero() -> None:
    end = 0.9999999999999998  # Where remotion's spring() settles.
    calls = [(2_500_000, 0.39), (2_500_000, end), (12.5, end), (14_000, end), (-5, 0), (-2_500_000, 0.01)]
    assert _format(f'{json.dumps(calls)}.map(([t, p]) => f.formatKpiValue(t, p, "es"))') == [
        "1,0M", "2,5M", "12,5", "14.000", "0", "0,0M",
    ]


def test_the_kpi_change_follows_the_locale() -> None:
    assert _format('[0.25, -12, 1234.5].map((n) => f.formatKpiChange(n, "de"))') == ["0,25", "12,0", "1.234,5"]


def test_long_kpi_decimals_have_the_same_limit_with_a_locale() -> None:
    numbers = [100 / 3, -100 / 3, 0.1 + 0.2, 1 / 30_000, 0.0004]
    value = f'{json.dumps(numbers)}.map((n) => f.formatKpiValue(n, 0.9999999999999998, "es"))'
    assert _format(value) == ["33,3333", "-33,3333", "0,3", "0,00003333", "0,0004"]
    change = f'{json.dumps(numbers)}.map((n) => f.formatKpiChange(n, "es"))'
    assert _format(change) == ["33,3333", "33,3333", "0,3", "0,00003333", "0,0004"]


def test_axis_ticks_have_one_decimal_at_most_and_years_are_not_grouped() -> None:
    assert _format('[0, 0.308, 2000.0000000000002, 12320].map((n) => f.formatLocaleTick(n, "de"))') == [
        "0", "0,3", "2.000", "12.320",
    ]
    assert _format('[2020, 0.5].map((n) => f.formatLocaleTick(n, "de", false))') == ["2020", "0,5"]


def _edit_decisions(number_locale) -> dict:
    cut = {"id": "c", "source": "a.mp4", "in_seconds": 0, "out_seconds": 4, "numberLocale": number_locale}
    return {"version": "1.0", "render_runtime": "remotion", "cuts": [cut]}


@pytest.mark.parametrize("locale", ["es", "pt-BR", "es-419", "zh-Hant-TW", "ar-EG-u-nu-latn"])
def test_schema_accepts_a_locale(locale) -> None:
    validate_artifact("edit_decisions", _edit_decisions(locale))


@pytest.mark.parametrize("locale", ["es_ES", "spanish", "", 3])
def test_schema_rejects_what_is_not_a_locale(locale) -> None:
    with pytest.raises(jsonschema.ValidationError, match="numberLocale"):
        validate_artifact("edit_decisions", _edit_decisions(locale))


@pytest.fixture(scope="module")
def bundle(tmp_path_factory) -> Path:
    if not (shutil.which("npx") and (COMPOSER / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    out = tmp_path_factory.mktemp("bundle")
    subprocess.run(
        ["npx", "remotion", "bundle", "src/index.tsx", f"--out-dir={out}", "--log=error"],
        cwd=COMPOSER, check=True, capture_output=True,
    )
    return out


@pytest.mark.parametrize(
    "cut",
    [
        {"type": "bar_chart", "showGrid": False, "chartData": [{"label": "A", "value": 0.72}]},
        {"type": "bar_chart", "showValues": False, "chartData": [{"label": "A", "value": 1.5}]},
        # Only the x axis has decimals, then only the y axis.
        {"type": "line_chart", "chartSeries": [{"label": "A", "data": [{"x": 0, "y": 0}, {"x": 0.5, "y": 0}]}]},
        {"type": "line_chart", "chartSeries": [{"label": "A", "data": [{"x": 0, "y": 1}, {"x": 1, "y": 2}]}]},
        {"type": "pie_chart", "chartData": [{"label": "A", "value": 12.5}, {"label": "B", "value": 87.5}]},
        {"type": "kpi_grid", "chartData": [{"label": "A", "value": 1.76}]},
        {"type": "kpi_grid", "chartData": [{"label": "A", "value": 7, "change": 0.25}]},
        {"type": "kpi_grid", "chartAnimation": "cascade", "chartData": [{"label": "A", "value": 1.76}]},
    ],
    ids=["bar_value", "bar_axis", "line_x_axis", "line_y_axis", "pie", "kpi_value", "kpi_change", "kpi_cascade"],
)
def test_the_locale_reaches_every_chart_number(bundle, tmp_path, cut) -> None:
    """The only decimal separator in each frame is the one under test; a lost locale gives equal frames."""
    image = pytest.importorskip("PIL.Image")
    chops = pytest.importorskip("PIL.ImageChops")

    def still(name: str, **extra):
        props = tmp_path / f"{name}.json"
        props.write_text(json.dumps({"cuts": [{"id": "c", "in_seconds": 0, "out_seconds": 4, **cut, **extra}]}))
        png = tmp_path / f"{name}.png"
        subprocess.run(
            ["npx", "remotion", "still", str(bundle), "Explainer", str(png), f"--props={props}",
             "--frame=75", "--log=error"],
            cwd=COMPOSER, check=True, capture_output=True,
        )
        return image.open(png).convert("RGB")

    assert chops.difference(still("default"), still("spanish", numberLocale="es")).getbbox() is not None
