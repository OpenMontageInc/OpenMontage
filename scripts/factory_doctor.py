#!/usr/bin/env python3
"""scripts/factory_doctor.py — предварительный осмотр окружения фабрики (P0.2).

Выводит одну таблицу ok/warn/fail:
- версии Python / Node / FFmpeg;
- свободное место на диске;
- заданные переменные окружения (только имена, без значений);
- доступность Kaggle API (по наличию KAGGLE_USERNAME/KAGGLE_KEY + kaggle CLI);
- результат make test-contracts (по коду возврата pytest).

Никаких секретов в выводе — только имена переменных.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _cmd_version(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if out.returncode == 0:
            return (out.stdout or out.stderr or "").strip().splitlines()[0]
        return f"ошибка (exit {out.returncode})"
    except FileNotFoundError:
        return "не найден"


def _disk_free() -> str:
    try:
        st = shutil.disk_usage(REPO_ROOT)
        free_gb = st.free / (1024 ** 3)
        return f"{free_gb:.1f} GB свободно"
    except OSError:
        return "неизвестно"


def _env_var_names() -> list[str]:
    """Имена переменных окружения, связанных с фабрикой (без значений)."""
    known = [
        "KAGGLE_USERNAME", "KAGGLE_KEY", "KAGGLE_API_BASE_URL",
        "OPENMONTAGE_KAGGLE_MOCK", "OPENMONTAGE_KAGGLE_WORK_DIR",
        "FAL_KEY", "FAL_AI_API_KEY", "GOOGLE_API_KEY", "ELEVENLABS_API_KEY",
        "HEYGEN_API_KEY", "LTX_API_KEY", "REPLICATE_API_TOKEN",
        "YOUTUBE_UPLOAD_ENABLED",
    ]
    present = [v for v in known if os.environ.get(v)]
    return present


def _kaggle_available() -> tuple[str, str]:
    """Возвращает (статус ok/warn/fail, описание) для Kaggle API."""
    has_user = bool(os.environ.get("KAGGLE_USERNAME"))
    has_key = bool(os.environ.get("KAGGLE_KEY"))
    has_cli = shutil.which("kaggle") is not None
    if has_user and has_key and has_cli:
        # Реальная проверка авторизации (бесплатный вызов, без GPU).
        try:
            env = {**os.environ}
            if not env.get("KAGGLE_API_TOKEN") and env.get("KAGGLE_KEY"):
                env["KAGGLE_API_TOKEN"] = env["KAGGLE_KEY"]
            probe = subprocess.run(
                ["kaggle", "kernels", "list", "-m", "--page-size", "1"],
                capture_output=True, text=True, timeout=60,
                env=env,
            )
            if probe.returncode == 0:
                return "ok", "Kaggle API авторизован (kernels list ok)"
            detail = ((probe.stderr or probe.stdout or "").strip().splitlines() or [""])[0]
            return "warn", f"ключи есть, но авторизация Kaggle не проходит: {detail[:90]}"
        except subprocess.TimeoutExpired:
            return "warn", "ключи есть, но Kaggle API не ответил за 60 с"
    if has_user or has_key:
        return "warn", "частичные учётные данные Kaggle (нужны оба + CLI)"
    if has_cli:
        return "warn", "kaggle CLI есть, но учётные данные не заданы"
    return "fail", "kaggle CLI и учётные данные не настроены (мок-режим работает)"


def _test_contracts() -> tuple[str, str]:
    """Запускает make test-contracts (через pytest tests/contracts/) и возвращает (статус, описание)."""
    python = sys.executable or "python3"
    try:
        out = subprocess.run(
            [python, "-m", "pytest", "tests/contracts/", "-q"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=600,
        )
        # Извлекаем строку «N passed, M skipped» из вывода pytest.
        last_line = (out.stdout or "").strip().splitlines()[-1] if out.stdout else ""
        if out.returncode == 0:
            return "ok", f"test-contracts зелёный ({last_line})"
        return "fail", f"test-contracts не прошёл (exit {out.returncode}): {last_line}"
    except subprocess.TimeoutExpired:
        return "fail", "test-contracts превысил таймаут 600 с"
    except FileNotFoundError:
        return "fail", "pytest не найден"


def _visual_gate() -> tuple[str, str]:
    """Проверяет, что блокирующий визуальный гейт на месте и работает."""
    script = REPO_ROOT / "scripts" / "visual_diversity_check.py"
    if not script.is_file():
        return "fail", "visual_diversity_check.py не найден"
    try:
        out = subprocess.run(
            [sys.executable, str(script), "--self-test"],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=120,
        )
        last = (out.stdout or "").strip().splitlines()[-1] if out.stdout else ""
        if out.returncode == 0:
            return "ok", f"визуальный гейт работает ({last})"
        return "fail", f"визуальный гейт не прошёл self-test (exit {out.returncode}): {last}"
    except subprocess.TimeoutExpired:
        return "fail", "визуальный гейт: таймаут 120 с"


def main() -> int:
    rows: list[list[str]] = []

    # Python
    rows.append(["Python", _cmd_version([sys.executable, "--version"])])
    # Node
    rows.append(["Node", _cmd_version(["node", "--version"])])
    # FFmpeg
    rows.append(["FFmpeg", _cmd_version(["ffmpeg", "-version"])])
    # Disk
    rows.append(["Диск", _disk_free()])
    # Env var names
    env_names = _env_var_names()
    rows.append(
        ["Переменные окружения",
         (", ".join(env_names) if env_names else "(ни одна из известных не задана)")],
    )
    # Kaggle
    k_status, k_detail = _kaggle_available()
    rows.append(["Kaggle API", f"[{k_status}] {k_detail}"])
    # Test contracts
    t_status, t_detail = _test_contracts()
    rows.append(["make test-contracts", f"[{t_status}] {t_detail}"])
    # Visual diversity gate
    v_status, v_detail = _visual_gate()
    rows.append(["Визуальный гейт", f"[{v_status}] {v_detail}"])

    # Вывод таблицы
    col1 = max(len(r[0]) for r in rows)
    col2 = max(len(r[1]) for r in rows)
    print("\nfactory-doctor (окружение фабрики)")
    print("-" * (col1 + col2 + 5))
    for name, value in rows:
        status = "ok"
        # Определяем статус по маркерам в значении.
        if "[fail]" in value or "не найден" in value or "не прошёл" in value or "таймаут" in value:
            status = "fail"
        elif "[warn]" in value or "частичные" in value:
            status = "warn"
        marker = {"ok": "✅", "warn": "⚠️", "fail": "❌"}[status]
        print(f"  {marker} {name:<{col1}} | {value}")
    print("-" * (col1 + col2 + 5))

    fails = [r for r in rows if "[fail]" in r[1] or "не найден" in r[1] or "не прошёл" in r[1] or "таймаут" in r[1]]
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
