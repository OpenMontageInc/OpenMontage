#!/usr/bin/env python3
"""scripts/kaggle_wait.py — ждать терминального статуса ядер Kaggle и скачать output.

Ничего не отправляет на Kaggle: только опрос `kernels status` и, при
COMPLETE/ERROR, скачивание output. Устойчив к рестартам: состояние пишется
в JSON-маркер после каждого раунда; повторный запуск пропускает готовые ядра.

Пример:
  python scripts/kaggle_wait.py forts845/om-kaggle-flux-image forts845/om-kaggle-ltx-video

Аутентификация: CLI 2.x принимает KAGGLE_API_TOKEN; если задан только legacy
KAGGLE_KEY, он подставляется в env дочернего процесса (значение не печатается).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TERMINAL = ("COMPLETE", "ERROR", "CANCELLED")


def _env() -> dict[str, str]:
    env = dict(os.environ)
    if not env.get("KAGGLE_API_TOKEN") and env.get("KAGGLE_KEY"):
        env["KAGGLE_API_TOKEN"] = env["KAGGLE_KEY"]
    return env


def kernel_status(slug: str, env: dict[str, str]) -> str:
    proc = subprocess.run(
        ["kaggle", "kernels", "status", slug],
        env=env, capture_output=True, text=True, timeout=180,
    )
    m = re.search(r"KernelWorkerStatus\.(\w+)", proc.stdout + proc.stderr)
    return m.group(1) if m else f"UNKNOWN(exit={proc.returncode})"


def fetch_output(slug: str, dest: Path, env: dict[str, str]) -> dict:
    dest.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["kaggle", "kernels", "output", slug, "-p", str(dest)],
        env=env, capture_output=True, text=True, timeout=600,
    )
    files = sorted(
        str(p.relative_to(REPO_ROOT)) for p in dest.rglob("*") if p.is_file()
    )
    return {"exit": proc.returncode, "files": files}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Ждать ядра Kaggle и скачать output.")
    parser.add_argument("slugs", nargs="+", help="ref вида username/kernel-slug")
    parser.add_argument("--out-dir", default="projects/kaggle-live-smoke/kaggle_out")
    parser.add_argument("--marker", default="/tmp/opencode/kaggle_poll_done.json")
    parser.add_argument("--interval", type=int, default=600, help="интервал опроса, секунд")
    parser.add_argument("--max-rounds", type=int, default=72, help="макс. раундов (~12 ч при 600 с)")
    parser.add_argument("--once", action="store_true", help="один проход без ожидания")
    args = parser.parse_args(argv[1:])

    env = _env()
    out_dir = (REPO_ROOT / args.out_dir) if not Path(args.out_dir).is_absolute() else Path(args.out_dir)
    marker = Path(args.marker)
    results: dict[str, dict] = {}
    if marker.is_file():
        try:
            results = json.loads(marker.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            results = {}

    rounds = 1 if args.once else args.max_rounds
    for rnd in range(1, rounds + 1):
        now = datetime.now(timezone.utc).isoformat()
        pending = []
        for slug in args.slugs:
            prev = results.get(slug, {})
            if prev.get("status") in TERMINAL:
                continue
            st = kernel_status(slug, env)
            print(f"[{now}] round {rnd} {slug} -> {st}", flush=True)
            entry = {"status": st, "checked_at": now}
            if st in TERMINAL:
                entry["output"] = fetch_output(slug, out_dir / slug.split("/")[-1], env)
            results[slug] = entry
            if st not in TERMINAL:
                pending.append(slug)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps(results, indent=2), encoding="utf-8")
        if not pending:
            print("ALL TERMINAL")
            return 0
        if not args.once:
            time.sleep(args.interval)
    print("TIMEOUT_ROUNDS")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
