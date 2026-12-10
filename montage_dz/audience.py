"""Algerian audience monitor + peak-hour scheduler.

Goal: a video for Algerians, posted when Algerians are scrolling — and only then.
Two halves:

* **Audience signal.** `AudienceSignal` is a per-day, per-hour activity profile
  for Algeria (Africa/Algiers). It starts from the researched priors in
  `knowledge/timing.json` (+ DataReportal reach figures) and is then *corrected*
  by what actually happened: the monitor reads the account's own analytics
  exports (TikTok Studio "Viewers → most active times" CSV, or a JSON snapshot)
  and blends observed activity into the prior with a floor, so a bad week of data
  cannot schedule posts at 3am.

* **Scheduler.** `plan_schedule()` picks posting moments for a set of videos,
  honoring the minimum gap per product, the daily cap, avoidance windows,
  Ramadan shift, and the day-of-week weights. Every decision is explainable:
  it returns the slot, the score, and the reason string that the audit log stores.
"""

from __future__ import annotations

import csv
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional
from zoneinfo import ZoneInfo

from montage_dz.settings import ANALYTICS_DIR, KNOWLEDGE_DIR

DZ_TZ = ZoneInfo("Africa/Algiers")

# Fraction of the day's activity each local hour carries when we have no observed
# data at all. Derived from the evening-peak research (18:00-23:00 dominant) with
# a small pre-dawn floor so a forced slot is still possible.
DEFAULT_HOUR_WEIGHTS: dict[int, float] = {
    0: 0.5, 1: 0.25, 2: 0.15, 3: 0.1, 4: 0.1, 5: 0.2,
    6: 0.35, 7: 0.5, 8: 0.6, 9: 0.65, 10: 0.75, 11: 0.8,
    12: 0.6, 13: 0.65, 14: 0.75, 15: 0.8, 16: 0.85, 17: 0.95,
    18: 1.05, 19: 1.25, 20: 1.35, 21: 1.45, 22: 1.35, 23: 1.0,
}

DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


@dataclass
class PostingSlot:
    date: str            # ISO date, Africa/Algiers
    start: str           # "21:00"
    end: str
    window_id: str
    label: str
    score: float
    reason: str

    def start_dt(self) -> datetime:
        day = date.fromisoformat(self.date)
        hour, minute = (int(x) for x in self.start.split(":"))
        return datetime.combine(day, time(hour, minute), tzinfo=DZ_TZ)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["utc"] = self.start_dt().astimezone(timezone.utc).isoformat(timespec="minutes")
        return data


@dataclass
class AudienceSignal:
    """Per-hour activity weight for Algeria, plus provenance."""

    hour_weights: dict[int, float] = field(default_factory=lambda: dict(DEFAULT_HOUR_WEIGHTS))
    day_weights: dict[str, float] = field(default_factory=dict)
    observed_hours: dict[int, float] = field(default_factory=dict)
    source: str = "prior:timing.json+DataReportal"
    reach: dict[str, Any] = field(default_factory=lambda: {
        "tiktok_18plus_millions": 24.8,
        "facebook_millions": 27.5,
        "youtube_millions": 25.4,
        "note": "DataReportal Digital 2026 (late 2025 data) — Algeria ad reach",
    })

    def weight_at(self, when: datetime) -> float:
        local = when.astimezone(DZ_TZ)
        hour = self.hour_weights.get(local.hour, 0.2)
        day = self.day_weights.get(DAY_KEYS[local.weekday()], 1.0)
        return hour * day

    def as_dict(self) -> dict[str, Any]:
        return {
            "hour_weights": {str(k): round(v, 3) for k, v in sorted(self.hour_weights.items())},
            "day_weights": self.day_weights,
            "observed_hours": {str(k): round(v, 3) for k, v in sorted(self.observed_hours.items())},
            "source": self.source,
            "reach": self.reach,
        }


# --- priors -----------------------------------------------------------------

def _load_timing() -> dict[str, Any]:
    return json.loads((KNOWLEDGE_DIR / "timing.json").read_text(encoding="utf-8"))


def baseline_signal() -> AudienceSignal:
    timing = _load_timing()
    days = {k: float(v) for k, v in (timing.get("day_weights") or {}).items()}
    return AudienceSignal(day_weights=days or {d: 1.0 for d in DAY_KEYS})


# --- observed data ----------------------------------------------------------

def _read_viewer_csv(path: Path) -> dict[int, float]:
    """TikTok Studio 'most active times' export: hour -> viewer share."""
    total: dict[int, float] = {}
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                lowered = {k.strip().lower(): v for k, v in row.items() if k}
                hour_raw = lowered.get("hour") or lowered.get("heure") or lowered.get("الساعة")
                value_raw = lowered.get("viewers") or lowered.get("percentage") or lowered.get("value")
                if hour_raw is None or value_raw is None:
                    continue
                hour = int(str(hour_raw).split(":")[0])
                value = float(str(value_raw).replace("%", "").strip() or 0)
                total[hour % 24] = total.get(hour % 24, 0.0) + value
    except Exception:
        return {}
    return _normalize(total)


def _normalize(values: dict[int, float]) -> dict[int, float]:
    if not values:
        return {}
    peak = max(values.values()) or 1.0
    return {h: round(v / peak, 3) for h, v in values.items()}


def read_observed(analytics_dir: Optional[Path] = None) -> dict[str, Any]:
    """Find the newest analytics snapshot the seller dropped in `analytics/`."""
    root = analytics_dir or ANALYTICS_DIR
    if not root.exists():
        return {"hours": {}, "source": None}
    candidates = sorted(
        [p for p in root.iterdir() if p.suffix.lower() in {".csv", ".json"}],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for path in candidates:
        if path.suffix.lower() == ".csv":
            hours = _read_viewer_csv(path)
        else:
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                raw = payload.get("hours") or payload.get("hour_weights") or {}
                hours = _normalize({int(k): float(v) for k, v in raw.items()})
            except Exception:
                hours = {}
        if hours:
            return {"hours": hours, "source": str(path)}
    return {"hours": {}, "source": None}


def build_signal(analytics_dir: Optional[Path] = None, observed_weight: float = 0.7) -> AudienceSignal:
    """Blend prior + observed activity, never letting observed data zero a window.

    The account's own viewer data outranks the national prior once it exists
    (the seller's followers are the audience that actually converts), but the
    prior still surfaces hours the export did not report.
    """
    signal = baseline_signal()
    observed = read_observed(analytics_dir)
    hours = observed.get("hours") or {}
    if not hours:
        return signal

    blended = dict(DEFAULT_HOUR_WEIGHTS)
    for hour, prior in DEFAULT_HOUR_WEIGHTS.items():
        seen = hours.get(hour)
        if seen is None:
            continue
        blended[hour] = round((1 - observed_weight) * prior + observed_weight * max(seen, 0.15), 3)
    signal.hour_weights = blended
    signal.observed_hours = hours
    signal.source = f"prior+observed:{Path(observed['source']).name}"
    return signal


# --- scheduling -------------------------------------------------------------

def _parse_hhmm(value: str) -> time:
    hour, minute = (int(x) for x in value.split(":"))
    return time(hour, minute)


def is_avoided(local_dt: datetime, timing: dict[str, Any]) -> Optional[str]:
    current = local_dt.time()
    for window in timing.get("avoid_windows", []):
        start, end = _parse_hhmm(window["start"]), _parse_hhmm(window["end"])
        inside = start <= current <= end if start <= end else (current >= start or current <= end)
        if inside:
            return window.get("reason", "avoided window")
    return None


def _ramadan_active(day: date) -> bool:
    """Ramadan window override via env (MONTAGE_DZ_RAMADAN_START/END, ISO dates)."""
    start = os.environ.get("MONTAGE_DZ_RAMADAN_START")
    end = os.environ.get("MONTAGE_DZ_RAMADAN_END")
    if not (start and end):
        return False
    try:
        return date.fromisoformat(start) <= day <= date.fromisoformat(end)
    except ValueError:
        return False


def candidate_slots(day: date, timing: dict[str, Any], signal: AudienceSignal) -> list[PostingSlot]:
    """Every legal slot on a day, scored for the Algerian audience."""
    slots: list[PostingSlot] = []
    day_key = DAY_KEYS[day.weekday()]
    ramadan = _ramadan_active(day)
    for window in timing.get("slots", []):
        if day_key not in window.get("days", DAY_KEYS):
            continue
        start = datetime.combine(day, _parse_hhmm(window["start"]), tzinfo=DZ_TZ)
        end = datetime.combine(day, _parse_hhmm(window["end"]), tzinfo=DZ_TZ)
        if ramadan and int(window["start"].split(":")[0]) >= 17:
            start += timedelta(minutes=90)
            end += timedelta(minutes=90)
            if start.date() != day:
                continue

        reason_block = is_avoided(start, timing)
        if reason_block:
            continue

        # Score = window prior x day weight x hourly audience signal at the start
        # (and halfway through, so a window isn't rewarded for a peak it misses).
        mid = start + (end - start) / 2
        score = (
            float(window.get("base_score", 0.5))
            * signal.day_weights.get(day_key, 1.0)
            * (0.6 * signal.weight_at(start) + 0.4 * signal.weight_at(mid))
        )
        if ramadan:
            score *= 1.06
            reason = "Ramadan shift +90min, post-Iftar scroll"
        else:
            reason = f"{window.get('label', window['id'])} on {day_key} (day weight {signal.day_weights.get(day_key, 1.0):.2f})"
        slots.append(
            PostingSlot(
                date=day.isoformat(),
                start=start.strftime("%H:%M"),
                end=end.strftime("%H:%M"),
                window_id=window["id"],
                label=window.get("label", window["id"]),
                score=round(score, 4),
                reason=reason,
            )
        )
    return sorted(slots, key=lambda s: s.score, reverse=True)


def plan_schedule(
    video_count: int,
    *,
    days: Iterable[date],
    product_slug: Optional[str] = None,
    analytics_dir: Optional[Path] = None,
    already_scheduled: Optional[list[dict[str, Any]]] = None,
    forced_slot: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Choose posting moments for `video_count` videos across `days`.

    Returns one dict per video with slot details + an explanation, ready for the
    publish queue and the audit log. Honors:
      * max_posts_per_day (default 3)
      * min_gap_minutes between posts of the same product
      * the daily dead zones
      * diversity across windows (never two videos in the same window)
    """
    if not product_slug:
        # Never invent a placeholder slug in a publish record: a bare "product"
        # would collapse every client's history into one queue folder.
        raise ValueError("plan_schedule needs the real product_slug (it is written to the publish log)")

    timing = _load_timing()
    signal = build_signal(analytics_dir)
    max_per_day = int(timing.get("max_posts_per_day", 3))
    min_gap = timedelta(minutes=int(timing.get("min_gap_minutes", 210)))

    taken: list[PostingSlot] = []
    for item in already_scheduled or []:
        try:
            taken.append(PostingSlot(
                date=item["date"], start=item["start"], end=item.get("end", item["start"]),
                window_id=item.get("window_id", "external"), label=item.get("label", ""),
                score=float(item.get("score", 0)), reason=item.get("reason", "already scheduled"),
            ))
        except KeyError:
            continue

    plan: list[dict[str, Any]] = []
    chosen: list[PostingSlot] = []
    day_list = list(days)
    for index in range(video_count):
        choice: Optional[PostingSlot] = None
        for day in day_list:
            day_posts = [s for s in chosen if s.date == day.isoformat()]
            if len(day_posts) >= max_per_day:
                continue
            for slot in candidate_slots(day, timing, signal):
                if any(s.window_id == slot.window_id for s in day_posts):
                    continue  # diversify windows: one video per window per day
                start_dt = slot.start_dt()
                if any(abs((c.start_dt() - start_dt)) < min_gap for c in chosen + taken):
                    continue
                if forced_slot and index == 0:
                    forced_time = _parse_hhmm(forced_slot)
                    start_dt = datetime.combine(day, forced_time, tzinfo=DZ_TZ)
                    slot = PostingSlot(
                        date=day.isoformat(), start=forced_slot, end=forced_slot,
                        window_id="forced", label="forced by operator",
                        score=round(signal.weight_at(start_dt), 3),
                        reason="operator override",
                    )
                choice = slot
                break
            if choice:
                break
        if choice is None:
            # Saturated schedule: refuse rather than post at a dead hour.
            plan.append({
                "video_index": index,
                "slot": None,
                "status": "unscheduled",
                "explain": "No legal slot left in the window; add days or reduce videos per day.",
            })
            continue
        chosen.append(choice)
        plan.append({
            "video_index": index,
            "product_slug": product_slug,
            "slot": choice.as_dict(),
            "status": "scheduled",
            "explain": f"score {choice.score:.2f} — {choice.reason}",
        })
    return plan


def next_days(count: int, start: Optional[date] = None) -> list[date]:
    start = start or datetime.now(DZ_TZ).date()
    return [start + timedelta(days=i) for i in range(count)]


def save_signal(signal: AudienceSignal, path: Optional[Path] = None) -> Path:
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    target = path or (ANALYTICS_DIR / "signal.json")
    target.write_text(json.dumps(signal.as_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target
