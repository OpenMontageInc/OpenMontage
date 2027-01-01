"""Small direct OpenRouter renderer used by Montage jobs.

The selected OpenRouter model is called directly; no Qwen CLI is involved.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import requests


def main() -> int:
    root = Path(os.environ["OPENMONTAGE_PROJECTS_DIR"])
    source = Path(os.environ["OPENMONTAGE_INPUT_FILE"])
    project = root / "direct-openrouter-project"
    renders = project / "renders"
    renders.mkdir(parents=True, exist_ok=True)
    model = os.environ.get("OPENROUTER_MODEL", "openrouter/free")
    prompt = os.environ.get("OPENMONTAGE_PROMPT", "Create a concise montage plan.")
    key = os.environ["OPENROUTER_API_KEY"]
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": int(os.environ.get("OPENMONTAGE_MAX_TOKENS", "2048"))},
        timeout=120,
    )
    response.raise_for_status()
    (project / "model-response.json").write_text(json.dumps(response.json(), ensure_ascii=False, indent=2), encoding="utf-8")
    duration = max(1, min(60, int(os.environ.get("OPENMONTAGE_DURATION", "5"))))
    output = renders / "final.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", str(source), "-t", str(duration), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(output)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
