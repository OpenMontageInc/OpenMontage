"""Print a Markdown run summary for the GitHub Actions step summary."""

from __future__ import annotations

import json
import sys
from pathlib import Path

LATEST = Path("montage_dz_data/jobs/latest-run.json")


def main() -> int:
    if not LATEST.exists():
        return 1
    data = json.loads(LATEST.read_text(encoding="utf-8"))
    print("## Montage DZ — run summary\n")
    products = data.get("products") or []
    names = [p["name"] if isinstance(p, dict) else p for p in products]
    print(f"- Products: **{', '.join(names) or '—'}**")
    print(f"- Ready: **{data.get('total_ready', 0)}** · Blocked: **{data.get('total_blocked', 0)}**\n")
    for run in data.get("runs", []):
        print(f"### {run.get('product_name', run.get('product'))}\n")
        if run.get("job_dir"):
            print(f"Artifacts: `{run['job_dir']}`\n")
        print("| Variant | Status | QA | Publish | Video |")
        print("|---|---|---|---|---|")
        for variant in run.get("variants", []):
            publish = variant.get("publish") or {}
            qa = f"{variant.get('qa_verdict') or '—'} / {variant.get('qa_score') if variant.get('qa_score') is not None else '—'}"
            print(
                f"| `{variant['variant_id']}` | {variant['status']} | {qa} | "
                f"{publish.get('status', '—')} ({publish.get('mode', '—')}) | "
                f"{'yes' if variant.get('video_path') else '—'} |"
            )
        notes = [e for v in run.get("variants", []) for e in v.get("errors", [])]
        if notes:
            print("\n**Warnings**")
            for note in notes:
                print(f"- ⚠️ {note}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
