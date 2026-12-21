"""Env-override tests for the headless (Meta Muse) profile in docs/muse.md.

These cover the four overrides a headless personal-agent deployment needs:
budget cap via env, pinned HyperFrames binary, existing-browser executable
for Remotion demos, and disabling the auto-open Backlot board. No network,
no subprocess rendering.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import render_demo
from backlot.__main__ import _backlot_disabled, cmd_open
from lib.config_model import BudgetMode, OpenMontageConfig
from tools.video.hyperframes_compose import HyperFramesCompose


# ----------------------------------------------------------------------
# Budget env overrides (lib/config_model.py)
# ----------------------------------------------------------------------


def test_budget_env_overrides_cap_at_zero(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENMONTAGE_BUDGET_MODE", "cap")
    monkeypatch.setenv("OPENMONTAGE_BUDGET_TOTAL_USD", "0")
    monkeypatch.setenv("OPENMONTAGE_BUDGET_SINGLE_ACTION_APPROVAL_USD", "0")
    config = OpenMontageConfig.load(tmp_path / "missing.yaml")
    assert config.budget.mode is BudgetMode.CAP
    assert config.budget.total_usd == 0
    assert config.budget.single_action_approval_usd == 0


def test_budget_defaults_unchanged_without_env(monkeypatch, tmp_path):
    for key in (
        "OPENMONTAGE_BUDGET_MODE",
        "OPENMONTAGE_BUDGET_TOTAL_USD",
        "OPENMONTAGE_BUDGET_SINGLE_ACTION_APPROVAL_USD",
    ):
        monkeypatch.delenv(key, raising=False)
    config = OpenMontageConfig.load(tmp_path / "missing.yaml")
    assert config.budget.mode is BudgetMode.WARN
    assert config.budget.total_usd == 10.0


# ----------------------------------------------------------------------
# Pinned HyperFrames binary (tools/video/hyperframes_compose.py)
# ----------------------------------------------------------------------


def test_hyperframes_pinned_bin_command(monkeypatch):
    monkeypatch.setenv("OPENMONTAGE_HYPERFRAMES_BIN", "/opt/hf/hyperframes")
    assert HyperFramesCompose._cli_command(["doctor", "--json"]) == [
        "/opt/hf/hyperframes",
        "doctor",
        "--json",
    ]


def test_hyperframes_unpinned_uses_npx(monkeypatch):
    monkeypatch.delenv("OPENMONTAGE_HYPERFRAMES_BIN", raising=False)
    monkeypatch.setattr(
        "tools.video.hyperframes_compose.shutil.which", lambda name: "/usr/bin/npx"
    )
    assert HyperFramesCompose._cli_command(["render"]) == [
        "/usr/bin/npx",
        "--yes",
        "hyperframes",
        "render",
    ]


def test_run_hf_defaults_telemetry_off(monkeypatch):
    monkeypatch.setenv("OPENMONTAGE_HYPERFRAMES_BIN", "/opt/hf/hyperframes")
    monkeypatch.delenv("HYPERFRAMES_NO_TELEMETRY", raising=False)
    monkeypatch.delenv("DO_NOT_TRACK", raising=False)
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["env"] = kwargs.get("env") or {}
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(
        "tools.video.hyperframes_compose.subprocess.run", fake_run
    )
    HyperFramesCompose()._run_hf(["lint"], cwd=None, timeout=5, check=False)
    assert captured["cmd"][0] == "/opt/hf/hyperframes"
    assert captured["env"]["HYPERFRAMES_NO_TELEMETRY"] == "1"
    assert captured["env"]["DO_NOT_TRACK"] == "1"


# ----------------------------------------------------------------------
# Remotion demo command (render_demo.py)
# ----------------------------------------------------------------------


def test_render_command_browser_executable(monkeypatch):
    monkeypatch.setenv("OPENMONTAGE_BROWSER_EXECUTABLE", "/opt/chromium/chrome")
    cmd = render_demo.build_render_command(
        ["/repo/node_modules/.bin/remotion"],
        Path("props.json"),
        Path("out.mp4"),
    )
    assert cmd[:2] == ["/repo/node_modules/.bin/remotion", "render"]
    assert cmd[-2:] == ["--browser-executable", "/opt/chromium/chrome"]


def test_render_command_no_browser_by_default(monkeypatch):
    monkeypatch.delenv("OPENMONTAGE_BROWSER_EXECUTABLE", raising=False)
    cmd = render_demo.build_render_command(
        ["npx", "remotion"], Path("props.json"), Path("out.mp4")
    )
    assert "--browser-executable" not in cmd


# ----------------------------------------------------------------------
# Backlot disable (backlot/__main__.py)
# ----------------------------------------------------------------------


def test_backlot_disabled_env(monkeypatch):
    monkeypatch.delenv("BACKLOT_DISABLE", raising=False)
    monkeypatch.setenv("OPENMONTAGE_NO_BACKLOT", "1")
    assert _backlot_disabled() is True
    # cmd_open is a non-fatal no-op: no server spawn, no browser.
    assert cmd_open("some-project") == 0


def test_backlot_enabled_by_default(monkeypatch):
    monkeypatch.delenv("OPENMONTAGE_NO_BACKLOT", raising=False)
    monkeypatch.delenv("BACKLOT_DISABLE", raising=False)
    assert _backlot_disabled() is False
