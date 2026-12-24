"""Kaggle kernels transport: push kernel -> poll status -> download output.

This module is intentionally free of paid side effects unless explicitly asked
for.  Without ``KAGGLE_USERNAME``/``KAGGLE_KEY`` credentials it refuses to run
and reports a clear, actionable error (never a silent stock/other-provider
substitution).

Functions here are shared by ``kaggle_image`` (FLUX) and ``kaggle_video``
(LTX-Video) tools.  Both declare a ``mock`` input flag (and honour the
``OPENMONTAGE_KAGGLE_MOCK=1`` environment variable) for offline tests: the mock
path writes a placeholder file and marks the result ``mock: true`` in metadata.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from tools.base_tool import ToolResult, ToolStatus

KAGGLE_USERNAME_ENV = "KAGGLE_USERNAME"
KAGGLE_KEY_ENV = "KAGGLE_KEY"
KAGGLE_API_TOKEN_ENV = "KAGGLE_API_TOKEN"
KAGGLE_API_ENV = "KAGGLE_API_BASE_URL"
MOCK_ENV = "OPENMONTAGE_KAGGLE_MOCK"

# One GPU process at a time; T4 has no bf16, kernels target fp16 / offload.
DEFAULT_KAGGLE_TIMEOUT_SECONDS = 3600
DEFAULT_POLL_INTERVAL_SECONDS = 30
DEFAULT_POLL_TIMEOUT_SECONDS = 1800


class KaggleBridgeError(RuntimeError):
    """Raised when the Kaggle transport cannot proceed; surfaced verbatim to the user."""


def kaggle_configured() -> bool:
    """True when Kaggle API credentials are present in the environment."""
    return bool(os.environ.get(KAGGLE_USERNAME_ENV)) and bool(
        os.environ.get(KAGGLE_KEY_ENV)
    )


def kaggle_cli_available() -> bool:
    """True when the official ``kaggle`` CLI is on PATH."""
    return shutil.which("kaggle") is not None


def mock_enabled(inputs: dict[str, Any]) -> bool:
    """Mock mode: explicit flag or ``OPENMONTAGE_KAGGLE_MOCK=1`` env var."""
    return bool(inputs.get("mock")) or os.environ.get(MOCK_ENV) == "1"


def require_credentials() -> None:
    """Fail loudly when Kaggle is requested without credentials and without mock."""
    if kaggle_configured():
        return
    if not kaggle_cli_available():
        raise KaggleBridgeError(
            "Kaggle is not configured. Set KAGGLE_USERNAME and KAGGLE_KEY "
            "(or KAGGLE_API_TOKEN; token from https://www.kaggle.com/settings/api) and install the "
            "kaggle CLI (pip install kaggle). "
            "For offline tests pass mock=True or set OPENMONTAGE_KAGGLE_MOCK=1."
        )
    raise KaggleBridgeError(
        "Kaggle API credentials not configured. Set KAGGLE_USERNAME and "
        "KAGGLE_KEY (or KAGGLE_API_TOKEN; token from https://www.kaggle.com/settings/api). "
        "For offline tests pass mock=True or set OPENMONTAGE_KAGGLE_MOCK=1."
    )


def _cli_env() -> dict[str, str]:
    """Environment for kaggle CLI subprocesses.

    Kaggle CLI 2.x authenticates with KAGGLE_API_TOKEN (or OAuth cache) and
    ignores the legacy KAGGLE_KEY/kaggle.json pair. When only the legacy
    variables are set, map KAGGLE_KEY onto KAGGLE_API_TOKEN for the child
    process. The value is never printed or logged.
    """
    env = dict(os.environ)
    if not env.get(KAGGLE_API_TOKEN_ENV) and env.get(KAGGLE_KEY_ENV):
        env[KAGGLE_API_TOKEN_ENV] = env[KAGGLE_KEY_ENV]
    return env


def _run(cmd: list[str], *, timeout: int | None = None) -> subprocess.CompletedProcess:
    """Run a command, raising KaggleBridgeError with stderr on failure."""
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            encoding="utf-8",
            errors="replace",
            env=_cli_env(),
        )
    except FileNotFoundError as exc:
        raise KaggleBridgeError(f"Command not found: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise KaggleBridgeError(f"Command timed out: {' '.join(cmd)}") from exc


def _slug_from_push(stdout: str, expected: str | None = None) -> str:
    """Best-effort extraction of the kernel slug from ``kaggle kernels push`` output.

    CLI 2.x prints a URL like ``https://www.kaggle.com/code/<owner>/<name>``;
    a naive ``owner/name`` regex first matches ``www.kaggle.com/code``. Prefer
    the expected slug from kernel-metadata.json, then the ``/code/`` URL tail.
    """
    import re

    if expected and expected in stdout:
        return expected
    m = re.search(r"/code/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", stdout)
    if m:
        return m.group(1)
    m = re.search(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", stdout)
    if m:
        return m.group(1)
    return expected or f"openmontage-kaggle-job-{uuid.uuid4().hex[:8]}"


def push_kernel(kernel_dir: Path, *, timeout: int = 300) -> str:
    """Push a kernel directory to Kaggle. Returns the kernel slug/ref."""
    require_credentials()
    proc = _run(
        ["kaggle", "kernels", "push", "-p", str(kernel_dir)], timeout=timeout
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise KaggleBridgeError(f"kaggle kernels push failed (exit {proc.returncode}): {detail}")
    expected = None
    meta_path = kernel_dir / "kernel-metadata.json"
    if meta_path.is_file():
        try:
            expected = json.loads(meta_path.read_text(encoding="utf-8")).get("id")
        except (json.JSONDecodeError, OSError):
            expected = None
    return _slug_from_push(proc.stdout, expected)


def poll_status(slug: str, *, timeout: int, interval: int) -> str:
    """Poll ``kaggle kernels status`` until terminal. Returns final status."""
    require_credentials()
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        proc = _run(["kaggle", "kernels", "status", slug], timeout=60)
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        text = (out + " " + err).strip()
        last = text or last
        status = _parse_status(text)
        if status in {"complete", "completed", "success", "successful", "error", "failed"}:
            return status
        if "not found" in text.lower() or "does not exist" in text.lower():
            raise KaggleBridgeError(f"Kaggle kernel {slug!r} not found: {text}")
        time.sleep(min(interval, max(0.0, deadline - time.time()))
        )
    raise KaggleBridgeError(
        f"Kaggle kernel {slug!r} did not reach a terminal status within {timeout}s. "
        f"Last observed: {last}"
    )


def _parse_status(text: str) -> str:
    low = text.lower()
    for token in ("complete", "completed", "success", "successful"):
        if token in low:
            return "complete"
    for token in ("error", "failed", "failure"):
        if token in low:
            return "failed"
    for token in ("running", "queued", "pending", "processing"):
        if token in low:
            return "running"
    return "unknown"


def download_output(slug: str, out_dir: Path, *, timeout: int = 600) -> list[Path]:
    """Download kernel outputs via ``kaggle kernels output``. Returns output files."""
    require_credentials()
    out_dir.mkdir(parents=True, exist_ok=True)
    proc = _run(
        ["kaggle", "kernels", "output", slug, "-p", str(out_dir)], timeout=timeout
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise KaggleBridgeError(
            f"kaggle kernels output failed (exit {proc.returncode}): {detail}"
        )
    files = sorted([p for p in out_dir.rglob("*") if p.is_file()])
    if not files:
        raise KaggleBridgeError(
            f"kaggle kernels output returned no files for {slug!r} in {out_dir}"
        )
    return files


# --- Учёт квоты Kaggle (P0.7) ----------------------------------------------
# Каждое реальное задание моста пишется в logs/kaggle_usage.jsonl.
# Предохранитель: если сумма GPU-часов за последние 7 дней выше лимита
# (KAGGLE_WEEKLY_GPU_HOURS или kaggle.weekly_gpu_hours_limit в factory.yaml,
# по умолчанию 20 — ПРОВЕРЬ СВОЮ КВОТУ), задание не отправляется.

WEEKLY_LIMIT_ENV = "KAGGLE_WEEKLY_GPU_HOURS"
USAGE_LOG_ENV = "OPENMONTAGE_KAGGLE_USAGE_LOG"
DEFAULT_WEEKLY_GPU_HOURS = 20.0
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_USAGE_LOG = _REPO_ROOT / "logs" / "kaggle_usage.jsonl"


def usage_log_path(log_path: Path | None = None) -> Path:
    if log_path is not None:
        return Path(log_path)
    env = os.environ.get(USAGE_LOG_ENV)
    return Path(env) if env else DEFAULT_USAGE_LOG


def weekly_gpu_hours_limit() -> float:
    """Лимит GPU-часов в неделю: env -> factory.yaml -> 20 (проверь свою квоту)."""
    raw = os.environ.get(WEEKLY_LIMIT_ENV)
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    factory = _REPO_ROOT / "factory.yaml"
    if factory.is_file():
        try:
            import yaml

            data = yaml.safe_load(factory.read_text(encoding="utf-8")) or {}
            value = ((data.get("kaggle") or {}).get("weekly_gpu_hours_limit"))
            if value is not None:
                return float(value)
        except Exception:
            pass
    return DEFAULT_WEEKLY_GPU_HOURS


def _parse_timestamp(value: Any):
    from datetime import datetime, timezone

    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def weekly_gpu_hours(log_path: Path | None = None, *, now=None) -> float:
    """Сумма gpu_hours из usage-лога за последние 7 дней."""
    from datetime import datetime, timedelta, timezone

    path = usage_log_path(log_path)
    if not path.is_file():
        return 0.0
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(days=7)
    total = 0.0
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = _parse_timestamp(entry.get("ts"))
        if ts is None or ts < cutoff or ts > current:
            continue
        try:
            total += float(entry.get("gpu_hours") or 0.0)
        except (TypeError, ValueError):
            continue
    return total


def assert_within_weekly_quota(log_path: Path | None = None, *, limit: float | None = None) -> None:
    """Блокирует отправку задания при превышении недельного лимита GPU-часов."""
    effective_limit = weekly_gpu_hours_limit() if limit is None else float(limit)
    used = weekly_gpu_hours(log_path)
    if used >= effective_limit:
        raise KaggleBridgeError(
            f"Недельная квота Kaggle превышена: использовано {used:.2f} GPU-ч "
            f"при лимите {effective_limit:.2f} (KAGGLE_WEEKLY_GPU_HOURS / "
            f"factory.yaml kaggle.weekly_gpu_hours_limit; проверь свою квоту). "
            f"Задание не отправлено. Журнал: {usage_log_path(log_path)}."
        )


def log_kaggle_usage(
    *,
    job: str,
    slug: str = "",
    status: str,
    gpu_hours: float,
    log_path: Path | None = None,
) -> Path:
    """Дописывает запись о задании в usage-журнал (JSONL)."""
    from datetime import datetime, timezone

    path = usage_log_path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "job": job,
        "slug": slug,
        "status": status,
        "gpu_hours": round(float(gpu_hours), 4),
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return path


def run_kaggle_job(
    *,
    kernel_dir: Path,
    output_dir: Path,
    poll_timeout: int = DEFAULT_POLL_TIMEOUT_SECONDS,
    poll_interval: int = DEFAULT_POLL_INTERVAL_SECONDS,
    push_timeout: int = 300,
    download_timeout: int = 600,
    quota_log_path: Path | None = None,
) -> list[Path]:
    """Full transport: push -> poll -> download. Never resubmits on poll retry.

    Предохранитель квоты (P0.7): перед отправкой проверяется недельный лимит
    GPU-часов; каждое реальное задание писается в logs/kaggle_usage.jsonl.
    """
    assert_within_weekly_quota(quota_log_path)
    started = time.time()
    slug = ""
    try:
        slug = push_kernel(kernel_dir, timeout=push_timeout)
        poll_status(slug, timeout=poll_timeout, interval=poll_interval)
        files = download_output(slug, output_dir, timeout=download_timeout)
    except KaggleBridgeError:
        log_kaggle_usage(
            job=str(kernel_dir),
            slug=slug,
            status="failed",
            gpu_hours=(time.time() - started) / 3600.0,
            log_path=quota_log_path,
        )
        raise
    log_kaggle_usage(
        job=str(kernel_dir),
        slug=slug,
        status="complete",
        gpu_hours=(time.time() - started) / 3600.0,
        log_path=quota_log_path,
    )
    return files


def write_text_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def write_json_file(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def make_mock_image(output_path: Path, *, seed: int | None = None) -> dict[str, Any]:
    """Write a deterministic placeholder PNG and return its metadata (mock: true)."""
    try:
        from PIL import Image

        img = Image.new("RGB", (512, 512), color=(200, 200, 200))
        img.save(output_path, format="PNG")
    except Exception:
        # Last resort: a minimal valid PNG 1x1 (no PIL dependency).
        output_path.write_bytes(
            b"\x89PNG\r\n\x1a\n"
            b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
            b"\x90wS\xde"
            b"\x00\x00\x00\nIDATx\x9cc\xf8\x00\x00\x00\x01\x01\x00\x05\xdd\x03\xd4\xa6"
            b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return {
        "mock": True,
        "provider": "kaggle-mock",
        "model": "flux-dev (mock)",
        "width": 512,
        "height": 512,
        "format": "png",
        "seed": seed,
        "output": str(output_path),
        "note": "Mock placeholder — no Kaggle GPU used. not a substitute for real generation.",
    }


def make_mock_video(output_path: Path, *, duration_seconds: int = 5, seed: int | None = None) -> dict[str, Any]:
    """Write a deterministic placeholder MP4 via ffmpeg and return metadata (mock: true)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi",
                "-i", f"testsrc2=duration={duration_seconds}:size=640x360:rate=24",
                "-f", "lavfi",
                "-i", f"sine=frequency=440:duration={duration_seconds}",
                "-c:v", "libx264",
                "-c:a", "aac",
                "-shortest",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode != 0:
            raise KaggleBridgeError(
                f"ffmpeg mock video failed: {(proc.stderr or '').strip()}"
            )
    except FileNotFoundError as exc:
        raise KaggleBridgeError("ffmpeg not available; cannot build mock video asset") from exc
    return {
        "mock": True,
        "provider": "kaggle-mock",
        "model": "ltx-video (mock)",
        "width": 640,
        "height": 360,
        "fps": 24,
        "duration_seconds": float(duration_seconds),
        "format": "mp4",
        "seed": seed,
        "output": str(output_path),
        "note": "Mock placeholder — no Kaggle GPU used. not a substitute for real generation.",
    }


def status_for_inputs(inputs: dict[str, Any]) -> ToolStatus:
    """Tool status: AVAILABLE only when credentials are configured; mock does not count as real."""
    if mock_enabled(inputs):
        return ToolStatus.AVAILABLE
    if not kaggle_configured() or not kaggle_cli_available():
        return ToolStatus.UNAVAILABLE
    return ToolStatus.AVAILABLE
