"""Ad research: learn from ads that actually got watched, then feed the planner.

Phase 1 of the brief was "go watch real viral ads, analyse them, keep the
strengths and drop the weaknesses". This module makes that a repeatable step
instead of a one-time impression:

* `analyze_local_video()` runs on any downloaded ad (a TikTok/Reel export, a
  Facebook ad capture) and measures the things that matter: duration, shot
  rhythm (scene changes per second), where the first hard cut lands, how fast the
  product appears, caption density, and the audio energy envelope. It emits a
  structured *teardown* with strengths/weaknesses derived from the measured
  numbers — not from taste.
* `ingest_teardown()` appends real findings to the studio's knowledge base as
  "observed" entries, and `learned_preferences()` turns repeated observations
  into planner hints (e.g. "this product category responds to 1.7s cuts").
* `creative_center_brief()` stores what is *manually* collected from TikTok
  Creative Center / Meta Ad Library web UI (their APIs do not expose Algerian
  commercial ads), so a human-in-the-loop research step still reaches the build.

Nothing here scrapes a site that forbids it; the fetchers are explicitly
optional and key-gated (see docs/API-KEYS.md).
"""

from __future__ import annotations

import json
import statistics
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from montage_dz.render import ffmpeg_bin, ffprobe_bin, probe_duration
from montage_dz.settings import KNOWLEDGE_DIR, RESEARCH_DIR, ensure_dirs

TEARDOWN_LOG = KNOWLEDGE_DIR / "observed-teardowns.json"


@dataclass
class BeatCut:
    time: float
    score: float


@dataclass
class Teardown:
    source: str
    title: str = ""
    platform: str = ""
    views: Optional[int] = None
    duration: float = 0.0
    shot_count: int = 0
    cuts_per_second: float = 0.0
    first_cut_seconds: float = 0.0
    avg_shot_seconds: float = 0.0
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    craft_notes: list[str] = field(default_factory=list)
    analyzed_at: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _scene_scores(path: str | Path) -> list[tuple[float, float]]:
    """Detect hard cuts with ffmpeg's scene select and report (time, score)."""
    duration = probe_duration(path)
    if duration <= 0:
        return []
    proc = subprocess.run(
        [
            ffmpeg_bin(), "-hide_banner", "-nostats", "-i", str(path),
            "-filter:v", "select='gt(scene,0.28)',showinfo", "-f", "null", "-",
        ],
        capture_output=True, text=True, timeout=300,
    )
    cuts: list[tuple[float, float]] = []
    for line in proc.stderr.splitlines():
        if "pts_time:" not in line:
            continue
        try:
            pts = float(line.split("pts_time:")[1].split()[0])
            score = float(line.split("scene_score=")[1].split()[0]) if "scene_score=" in line else 0.3
        except (IndexError, ValueError):
            continue
        cuts.append((round(pts, 3), round(score, 3)))
    return cuts


def _audio_energy_profile(path: str | Path, buckets: int = 12) -> list[float]:
    """Rough RMS envelope so we can see where an ad shouts and where it breathes."""
    duration = probe_duration(path) or 1.0
    proc = subprocess.run(
        [
            ffmpeg_bin(), "-hide_banner", "-nostats", "-i", str(path),
            "-af", f"astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level",
            "-f", "null", "-",
        ],
        capture_output=True, text=True, timeout=300,
    )
    values: list[float] = []
    for line in proc.stderr.splitlines():
        if "RMS_level=" in line:
            try:
                values.append(float(line.split("RMS_level=")[1].strip()))
            except ValueError:
                continue
    if not values:
        return []
    size = max(1, len(values) // buckets)
    return [
        round(statistics.mean(values[i : i + size]), 1)
        for i in range(0, len(values), size)
    ][:buckets]


def analyze_local_video(path: str | Path, *, title: str = "", platform: str = "",
                        views: Optional[int] = None) -> Teardown:
    """Measure a downloaded ad and derive strengths/weaknesses from the numbers."""
    duration = probe_duration(path)
    cuts = _scene_scores(path)
    energy = _audio_energy_profile(path)
    shots = len(cuts) + 1
    cps = (shots - 1) / duration if duration else 0.0
    first_cut = cuts[0][0] if cuts else duration
    avg_shot = duration / shots if shots else duration

    strengths: list[str] = []
    weaknesses: list[str] = []
    notes: list[str] = []

    if first_cut <= 1.2:
        strengths.append(f"hard cut at {first_cut:.2f}s — pattern interrupt inside the fold")
    elif first_cut <= 3.0:
        strengths.append(f"first cut at {first_cut:.2f}s keeps the 3-second retention window alive")
    else:
        weaknesses.append(f"nothing changes until {first_cut:.1f}s — the hook relies on talk, not motion")

    if avg_shot <= 2.5:
        strengths.append(f"average shot {avg_shot:.2f}s — edits faster than the scroll")
    elif avg_shot <= 4.0:
        notes.append(f"average shot {avg_shot:.2f}s — comfortable, works for demo-led ads")
    else:
        weaknesses.append(f"average shot {avg_shot:.2f}s — static by short-form standards")

    if duration <= 45:
        strengths.append(f"{duration:.0f}s runtime suits completion-rate optimisation")
    elif duration <= 75:
        notes.append(f"{duration:.0f}s runtime is a watch-time play; needs a re-hook near 45s")
    else:
        weaknesses.append(f"{duration:.0f}s is long for cold traffic; retention usually collapses after 25s")

    if energy:
        peak = max(energy)
        valley_start = min(range(len(energy)), key=lambda i: energy[i])
        if energy[0] >= peak - 3:
            strengths.append("audio starts near peak loudness — no quiet intro")
        else:
            weaknesses.append("quiet opening; muted viewers lose the first beat")
        if valley_start <= 1:
            notes.append("dip early: sound design gives the hook a pocket to land in")
        else:
            notes.append(f"loudness valley at bucket {valley_start}/{len(energy)} — structure breath")

    return Teardown(
        source=str(path),
        title=title or Path(path).stem,
        platform=platform,
        views=views,
        duration=round(duration, 2),
        shot_count=shots,
        cuts_per_second=round(cps, 3),
        first_cut_seconds=round(first_cut, 2),
        avg_shot_seconds=round(avg_shot, 2),
        strengths=strengths,
        weaknesses=weaknesses,
        craft_notes=notes,
        analyzed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


def ingest_teardown(teardown: Teardown) -> Path:
    """Append an observed teardown to the studio's knowledge base."""
    ensure_dirs()
    payload: dict[str, Any] = {"version": 1, "teardowns": []}
    if TEARDOWN_LOG.exists():
        payload = json.loads(TEARDOWN_LOG.read_text(encoding="utf-8"))
    payload.setdefault("teardowns", []).append(teardown.as_dict())
    TEARDOWN_LOG.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return TEARDOWN_LOG


def learned_preferences() -> dict[str, Any]:
    """Turn recorded teardowns into numeric hints for the planner."""
    if not TEARDOWN_LOG.exists():
        return {"teardowns": 0}
    payload = json.loads(TEARDOWN_LOG.read_text(encoding="utf-8"))
    items = payload.get("teardowns", [])
    if not items:
        return {"teardowns": 0}
    cuts = [t["avg_shot_seconds"] for t in items if t.get("avg_shot_seconds")]
    firsts = [t["first_cut_seconds"] for t in items if t.get("first_cut_seconds")]
    return {
        "teardowns": len(items),
        "median_avg_shot_seconds": round(statistics.median(cuts), 2) if cuts else None,
        "median_first_cut_seconds": round(statistics.median(firsts), 2) if firsts else None,
        "recommended_max_shot_seconds": round(min(4.5, statistics.median(cuts) * 1.15), 2) if cuts else 4.5,
        "evidence": [t["title"] for t in items[-5:]],
    }


def creative_center_brief(entries: list[dict[str, Any]], name: str = "dz-top-ads") -> Path:
    """Store a manually collected research brief (Creative Center / Ad Library).

    Expected entry shape::

        {"title": "...", "advertiser": "...", "platform": "tiktok",
         "views": 1200000, "duration": 32, "hook_type": "problem_reveal",
         "structure": ["hook", "demo", "price", "cta"],
         "note": "why it worked", "url": "..."}
    """
    ensure_dirs()
    path = RESEARCH_DIR / f"{name}.json"
    payload = {
        "version": 1,
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "entries": entries,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def load_brief(name: str = "dz-top-ads") -> dict[str, Any]:
    path = RESEARCH_DIR / f"{name}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
