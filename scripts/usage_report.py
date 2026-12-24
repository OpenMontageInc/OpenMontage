#!/usr/bin/env python3
"""scripts/usage_report.py — сводка по квоте Kaggle за неделю (P0.7).

Читает logs/kaggle_usage.jsonl (или OPENMONTAGE_KAGGLE_USAGE_LOG), печатает:
сумму GPU-часов за 7 дней, лимит (KAGGLE_WEEKLY_GPU_HOURS / factory.yaml),
число заданий по статусам. Код возврата 1, если лимит превышен.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools.graphics._kaggle_bridge import (  # noqa: E402
    _parse_timestamp,
    usage_log_path,
    weekly_gpu_hours,
    weekly_gpu_hours_limit,
)


def main(argv: list[str]) -> int:
    path = usage_log_path(Path(argv[1]) if len(argv) > 1 else None)
    limit = weekly_gpu_hours_limit()
    used = weekly_gpu_hours(path)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=7)

    statuses: Counter[str] = Counter()
    recent: list[dict] = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = _parse_timestamp(entry.get("ts"))
            if ts is not None and cutoff <= ts <= now:
                statuses[str(entry.get("status", "?"))] += 1
                recent.append(entry)

    print("Kaggle usage — последние 7 дней")
    print("=" * 40)
    print(f"журнал:          {path}")
    print(f"использовано:    {used:.2f} GPU-ч")
    print(f"лимит в неделю:  {limit:.2f} GPU-ч (проверь свою квоту)")
    print(f"остаток:         {max(limit - used, 0.0):.2f} GPU-ч")
    print("задания по статусам:")
    if statuses:
        for status, count in sorted(statuses.items()):
            print(f"  {status}: {count}")
    else:
        print("  (нет заданий за неделю)")
    if recent:
        print("последние задания:")
        for entry in recent[-5:]:
            print(
                f"  {entry.get('ts')}  {entry.get('status')}  "
                f"{entry.get('gpu_hours')} GPU-ч  {entry.get('slug') or entry.get('job')}"
            )
    over = used >= limit
    print("-" * 40)
    print("СТАТУС:", "ПРЕВЫШЕН ЛИМИТ" if over else "ok")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
