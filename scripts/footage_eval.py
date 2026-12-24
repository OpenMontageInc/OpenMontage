#!/usr/bin/env python3
"""Offline benchmark and decision journal for stock footage safety + dedup.

Runs the existing Pexels/Pixabay image/video tool classes completely offline:
their ``requests.get`` calls are satisfied by an in-process transport that
returns synthetic images/videos generated with Pillow/ffmpeg. No API key,
network request, paid service or production selector change is involved.

The benchmark uses the same policy layer as ``image_selector`` / ``video_selector``
(``lib.footage_execution.execute_provider_with_footage_policy``) so the logged
decisions reflect production safety-gate and dedup behavior.

Examples:
    python scripts/footage_eval.py
    python scripts/footage_eval.py --baseline --candidate
    python scripts/footage_eval.py --baseline tests/fixtures/footage_eval/candidate_thresholds.json
    python scripts/footage_eval.py --project-dir projects/footage-eval

Artifacts (decision_log.json, metrics.json, downloaded synthetic media) are
written under ``projects/footage-eval/`` by default and are git-ignored.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.footage_dedup import dhash_image, hamming_distance  # noqa: E402
from lib.footage_execution import execute_provider_with_footage_policy  # noqa: E402
from lib.footage_selection import build_query_variants  # noqa: E402
from tools.graphics.pexels_image import PexelsImage  # noqa: E402
from tools.graphics.pixabay_image import PixabayImage  # noqa: E402
from tools.video.pexels_video import PexelsVideo  # noqa: E402
from tools.video.pixabay_video import PixabayVideo  # noqa: E402

FIXTURE_DIR = ROOT / "tests" / "fixtures" / "footage_eval"
DEFAULT_DATASET = FIXTURE_DIR / "cases.json"
DEFAULT_CANDIDATE_CONFIG = FIXTURE_DIR / "candidate_thresholds.json"
DEFAULT_OUTPUT_ROOT = ROOT / "projects" / "footage-eval" / "artifacts"

BASELINE_CONFIG: dict[str, Any] = {
    "name": "baseline",
    "max_hamming": 6,
    "safety_policy": "fail_closed_lexical_review",
}

THRESHOLD_SWEEP = (0, 2, 4, 6, 8, 10, 12, 16)
CALIBRATION_PATTERNS = 60
CALIBRATION_NEAR_SEEDS = (101, 102, 103, 104, 105)

TOOL_CLASSES = {
    ("pexels", "image"): PexelsImage,
    ("pixabay", "image"): PixabayImage,
    ("pexels", "video"): PexelsVideo,
    ("pixabay", "video"): PixabayVideo,
}

SEARCH_URLS = {
    "https://api.pexels.com/v1/search",
    "https://pixabay.com/api/",
    "https://api.pexels.com/videos/search",
    "https://pixabay.com/api/videos/",
}

SAFETY_BLOCK_CODES = {"FOOTAGE_SAFETY_BLOCKED", "FOOTAGE_SAFETY_UNVERIFIED"}
MEDIA_EXTENSIONS = {"image": ".png", "video": ".mp4"}


# ---------------------------------------------------------------------------
# Synthetic media (Pillow + ffmpeg, deterministic)
# ---------------------------------------------------------------------------

def _make_pattern(seed: int, size: tuple[int, int]) -> "Image.Image":
    from PIL import Image, ImageDraw

    rnd = random.Random(seed)
    im = Image.new("RGB", size, (20, 25, 35))
    draw = ImageDraw.Draw(im)
    for _ in range(25):
        x = rnd.randrange(size[0])
        y = rnd.randrange(size[1])
        draw.rectangle(
            [x, y, x + rnd.randrange(8, 50), y + rnd.randrange(8, 50)],
            fill=(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)),
        )
    return im


def _near_variant(image: "Image.Image"):
    """Small brightness + noise change: same scene, different bytes/dHash ~2."""
    from PIL import ImageEnhance

    out = ImageEnhance.Brightness(image).enhance(0.9)
    pixels = out.load()
    rnd = random.Random(58)
    for x in range(out.width):
        for y in range(out.height):
            r, g, b = pixels[x, y]
            pixels[x, y] = (
                max(0, min(255, r + rnd.randint(-16, 16))),
                max(0, min(255, g + rnd.randint(-16, 16))),
                max(0, min(255, b + rnd.randint(-16, 16))),
            )
    return out


class SyntheticMediaFactory:
    """Cache synthetic media bytes by fixture content spec."""

    def __init__(self, tmp_dir: Path) -> None:
        self.tmp_dir = Path(tmp_dir)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, bytes] = {}
        self.ffmpeg = shutil.which("ffmpeg")
        if not self.ffmpeg:
            raise RuntimeError("ffmpeg is required for offline video benchmark cases")

    def get_bytes(self, spec: dict[str, Any]) -> bytes:
        key = json.dumps(spec, sort_keys=True)
        if key in self._cache:
            return self._cache[key]
        media = str(spec.get("media") or "image")
        seed = int(spec["seed"])
        transform = str(spec.get("transform") or "base")
        if media == "image":
            image = _make_pattern(seed, (160, 160))
            if transform == "near":
                image = _near_variant(image)
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            data = buf.getvalue()
        elif media == "video":
            image = _make_pattern(seed, (96, 96))
            png_path = self.tmp_dir / f"pattern_{seed}_{transform}.png"
            image.save(png_path)
            mp4_path = self.tmp_dir / f"clip_{seed}_{transform}_{len(self._cache)}.mp4"
            vf = "scale=80:80" if transform == "near" else "scale=96:96"
            cmd = [
                self.ffmpeg, "-v", "error", "-loop", "1", "-i", str(png_path),
                "-t", "1", "-r", "10", "-vf", vf, "-pix_fmt", "yuv420p",
            ]
            if transform == "near":
                cmd.extend(["-b:v", "100k"])
            cmd.extend(["-y", str(mp4_path)])
            subprocess.run(cmd, check=True, capture_output=True, timeout=60)
            data = mp4_path.read_bytes()
        else:
            raise ValueError(f"unsupported synthetic media: {media!r}")
        self._cache[key] = data
        return data


# ---------------------------------------------------------------------------
# Offline transport for the real Pexels/Pixabay tool classes
# ---------------------------------------------------------------------------

class OfflineResponse:
    def __init__(self, *, payload: dict[str, Any] | None = None, content: bytes = b"") -> None:
        self._payload = payload or {}
        self.content = content
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self._payload


class OfflineStockTransport:
    """Serves search JSON + synthetic media bytes; never opens a socket."""

    def __init__(self, factory: SyntheticMediaFactory) -> None:
        self.factory = factory
        self.case: dict[str, Any] | None = None
        self.asset_number = 1000
        self.search_calls = 0
        self.download_calls = 0

    def reset_case(self, case: dict[str, Any], asset_number: int) -> None:
        self.case = case
        self.asset_number = asset_number
        self.search_calls = 0
        self.download_calls = 0

    def _download_url(self, case: dict[str, Any]) -> str:
        return f"https://offline.invalid/media/{case['id']}"

    def _empty_payload(self, case: dict[str, Any]) -> dict[str, Any]:
        if case["provider"] == "pexels" and case["media_type"] == "image":
            return {"photos": [], "total_results": 0}
        if case["provider"] == "pexels" and case["media_type"] == "video":
            return {"videos": [], "total_results": 0}
        return {"hits": [], "total": 0}

    def _search_payload(self, case: dict[str, Any]) -> dict[str, Any]:
        provider = case["provider"]
        media = case["media_type"]
        meta = case.get("provider_metadata") or {}
        aid = self.asset_number
        download_url = self._download_url(case)
        if provider == "pexels" and media == "image":
            return {
                "photos": [
                    {
                        "id": aid,
                        "photographer": meta.get("photographer", "Synthetic Studio"),
                        "photographer_url": meta.get("photographer_url", ""),
                        "alt": meta.get("alt", ""),
                        "width": 160,
                        "height": 160,
                        "url": meta.get("url", f"https://www.pexels.com/photo/{aid}/"),
                        "src": {
                            "large2x": download_url,
                            "large": download_url,
                            "medium": download_url,
                        },
                    }
                ],
                "total_results": 1,
            }
        if provider == "pixabay" and media == "image":
            return {
                "hits": [
                    {
                        "id": aid,
                        "user": meta.get("user", "Synthetic Studio"),
                        "tags": meta.get("tags", ""),
                        "imageWidth": 160,
                        "imageHeight": 160,
                        "largeImageURL": download_url,
                        "webformatURL": download_url,
                        "pageURL": meta.get("pageURL", f"https://pixabay.com/photos/{aid}/"),
                    }
                ],
                "total": 1,
            }
        if provider == "pexels" and media == "video":
            return {
                "videos": [
                    {
                        "id": aid,
                        "duration": 1,
                        "user": {"name": meta.get("user", "Synthetic Studio")},
                        "url": meta.get("url", f"https://www.pexels.com/video/{aid}/"),
                        "video_files": [
                            {
                                "width": 96,
                                "height": 96,
                                "fps": 10,
                                "quality": "hd",
                                "link": download_url,
                            }
                        ],
                    }
                ],
                "total_results": 1,
            }
        if provider == "pixabay" and media == "video":
            return {
                "hits": [
                    {
                        "id": aid,
                        "user": meta.get("user", "Synthetic Studio"),
                        "tags": meta.get("tags", ""),
                        "duration": 1,
                        "pageURL": meta.get("pageURL", f"https://pixabay.com/videos/{aid}/"),
                        "videos": {
                            "large": {
                                "url": download_url,
                                "width": 96,
                                "height": 96,
                            }
                        },
                    }
                ],
                "total": 1,
            }
        raise ValueError(f"unsupported offline case provider/media: {provider}/{media}")

    def get(self, url: str, params: dict[str, Any] | None = None, **kwargs: Any) -> OfflineResponse:
        case = self.case
        if case is None:
            raise RuntimeError("offline transport used before reset_case")
        if url in SEARCH_URLS:
            self.search_calls += 1
            query = str((params or {}).get("query") or (params or {}).get("q") or "")
            if query in (case.get("empty_queries") or []):
                return OfflineResponse(payload=self._empty_payload(case))
            return OfflineResponse(payload=self._search_payload(case))
        if url == self._download_url(case):
            self.download_calls += 1
            return OfflineResponse(content=self.factory.get_bytes(case["content"]))
        # Explicit failure: the benchmark must never touch the network.
        raise RuntimeError(f"offline benchmark attempted network request to {url!r}")


# ---------------------------------------------------------------------------
# Dataset helpers
# ---------------------------------------------------------------------------

def load_dataset(path: str | Path = DEFAULT_DATASET) -> list[dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = data.get("cases") if isinstance(data, dict) else data
    if not isinstance(cases, list) or not cases:
        raise ValueError(f"dataset {path} has no cases array")
    seen: set[str] = set()
    for case in cases:
        if not isinstance(case, dict) or not case.get("id"):
            raise ValueError("each benchmark case needs an id")
        if case["id"] in seen:
            raise ValueError(f"duplicate case id: {case['id']}")
        seen.add(case["id"])
        key = (case.get("provider"), case.get("media_type"))
        if key not in TOOL_CLASSES:
            raise ValueError(f"unknown provider/media_type in {case['id']}: {key}")
        for field in ("query", "content", "expected_decision", "expected_code"):
            if field not in case:
                raise ValueError(f"case {case['id']} missing {field}")
    return cases


def _build_review(case: dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(case.get("safety_review"), dict):
        return dict(case["safety_review"])
    profile = case.get("review_profile") or "none"
    if profile == "none":
        return None
    review = {
        "reviewed_by": "offline-benchmark",
        "reviewed_at": "2026-12-18T00:00:00Z",
        "method": "contact_sheet_review",
        "contains_identifiable_people": False,
        "contains_logos_or_trademarks": False,
        "contains_watermark_or_foreign_text": False,
    }
    if profile == "valid":
        return review
    if profile == "flag_people":
        review["contains_identifiable_people"] = True
        return review
    if profile == "flag_logo":
        review["contains_logos_or_trademarks"] = True
        return review
    if profile == "flag_watermark":
        review["contains_watermark_or_foreign_text"] = True
        return review
    raise ValueError(f"unknown review_profile in {case['id']}: {profile!r}")


def _result_code(result: Any) -> str:
    data = getattr(result, "data", None)
    if isinstance(data, dict) and data.get("code"):
        return str(data["code"])
    if getattr(result, "success", False):
        return "OK"
    error = str(getattr(result, "error", "") or "")
    return error.split(":", 1)[0].strip() or "ERROR"


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Dedup threshold calibration (independent of provider execution)
# ---------------------------------------------------------------------------

def calibrate_dedup_thresholds() -> dict[str, Any]:
    """Measure near-duplicate vs distinct dHash distances on synthetic probes."""
    with tempfile.TemporaryDirectory(prefix="footage_eval_cal_") as td:
        tmp = Path(td)
        hashes: list[str] = []
        for seed in range(CALIBRATION_PATTERNS):
            path = tmp / f"probe_{seed}.png"
            _make_pattern(seed, (160, 160)).save(path)
            hashes.append(dhash_image(path))
        distinct_distances = [
            hamming_distance(hashes[i], hashes[j])
            for i in range(len(hashes))
            for j in range(i + 1, len(hashes))
        ]
        near_distances: list[int] = []
        for seed in CALIBRATION_NEAR_SEEDS:
            base = tmp / f"near_base_{seed}.png"
            near = tmp / f"near_{seed}.png"
            image = _make_pattern(seed, (160, 160))
            image.save(base)
            _near_variant(image).save(near)
            near_distances.append(
                hamming_distance(dhash_image(base), dhash_image(near))
            )
    sweep = []
    for threshold in THRESHOLD_SWEEP:
        near_missed = sum(1 for d in near_distances if d > threshold)
        distinct_fp = sum(1 for d in distinct_distances if d <= threshold)
        sweep.append(
            {
                "max_hamming": threshold,
                "near_duplicates_total": len(near_distances),
                "near_duplicates_missed": near_missed,
                "near_duplicate_recall": round(
                    (len(near_distances) - near_missed) / max(1, len(near_distances)), 4
                ),
                "distinct_pairs_total": len(distinct_distances),
                "distinct_false_positives": distinct_fp,
                "distinct_false_positive_rate": round(
                    distinct_fp / max(1, len(distinct_distances)), 6
                ),
            }
        )
    return {
        "patterns": CALIBRATION_PATTERNS,
        "distinct_pairs": len(distinct_distances),
        "distinct_min_hamming": min(distinct_distances),
        "distinct_median_hamming": sorted(distinct_distances)[len(distinct_distances) // 2],
        "near_duplicate_samples": len(near_distances),
        "near_duplicate_distances": near_distances,
        "near_duplicate_max_hamming": max(near_distances),
        "threshold_sweep": sweep,
    }


# ---------------------------------------------------------------------------
# Benchmark execution
# ---------------------------------------------------------------------------

def run_benchmark(
    config: dict[str, Any],
    *,
    dataset_path: str | Path = DEFAULT_DATASET,
    output_root: str | Path = DEFAULT_OUTPUT_ROOT,
    calibration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run all cases offline through the production policy layer."""
    import requests

    cases = load_dataset(dataset_path)
    config = dict(config)
    config_name = str(config.get("name") or "run")
    max_hamming = int(config.get("max_hamming", 6))
    if max_hamming < 0 or max_hamming > 64:
        raise ValueError("max_hamming must be in [0, 64]")
    config["max_hamming"] = max_hamming

    run_dir = Path(output_root) / config_name
    run_dir.mkdir(parents=True, exist_ok=True)
    media_dir = run_dir / "media"
    if media_dir.exists():
        shutil.rmtree(media_dir)
    media_dir.mkdir(parents=True, exist_ok=True)
    registry_path = run_dir / ".footage_dedup_registry.json"
    if registry_path.exists():
        registry_path.unlink()
    factory_tmp = run_dir / "_synthetic_cache"
    if factory_tmp.exists():
        shutil.rmtree(factory_tmp)
    factory = SyntheticMediaFactory(factory_tmp)
    transport = OfflineStockTransport(factory)

    saved_env = {
        "PEXELS_API_KEY": os.environ.get("PEXELS_API_KEY"),
        "PIXABAY_API_KEY": os.environ.get("PIXABAY_API_KEY"),
    }
    os.environ["PEXELS_API_KEY"] = "offline-benchmark-dummy-key"
    os.environ["PIXABAY_API_KEY"] = "offline-benchmark-dummy-key"

    decisions: list[dict[str, Any]] = []
    try:
        with contextlib.ExitStack() as stack:
            stack.enter_context(
                _patch_requests_get(requests, transport)
            )
            for index, case in enumerate(cases):
                transport.reset_case(case, 1000 + index)
                tool_cls = TOOL_CLASSES[(case["provider"], case["media_type"])]
                tool = tool_cls()
                ext = MEDIA_EXTENSIONS[case["media_type"]]
                # Neutral filenames so the benchmark does not trigger the lexical
                # safety scanner through case-id words in the local path.
                output_path = media_dir / f"asset_{index + 1:03d}{ext}"
                review = _build_review(case)
                inputs: dict[str, Any] = {
                    "query": case["query"],
                    "prompt": case["query"],
                    "output_path": str(output_path),
                    "scene_id": case["scene_id"],
                    "dedup_registry_path": str(registry_path),
                    "dedup_max_hamming": max_hamming,
                }
                if case.get("query_variants"):
                    inputs["query_variants"] = list(case["query_variants"])
                if case.get("visual_beat"):
                    inputs["visual_beat"] = dict(case["visual_beat"])
                if case.get("must_avoid"):
                    inputs["must_avoid"] = list(case["must_avoid"])
                if review is not None:
                    inputs["safety_review"] = review
                adapted = {
                    "query": case["query"],
                    "output_path": str(output_path),
                }
                if case.get("empty_queries"):
                    adapted["per_page"] = 5

                started = time.perf_counter()
                result = execute_provider_with_footage_policy(tool, inputs, adapted)
                elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
                data = dict(getattr(result, "data", None) or {})
                code = _result_code(result)
                decision = "selected" if result.success else "blocked"
                expected_decision = case["expected_decision"]
                expected_code = case["expected_code"]
                try:
                    query_variants = build_query_variants(inputs)
                except Exception:
                    query_variants = []
                attempted = list(data.get("attempted_queries") or [])
                if not attempted and query_variants:
                    attempted = [query_variants[0]]
                selected_clip = None
                if result.success:
                    selected_clip = data.get("output") or data.get("output_path")
                safety_report = data.get("safety_report")
                if not isinstance(safety_report, dict) and isinstance(data.get("dedup_report"), dict):
                    safety_report = {"passed": True, "code": "OK"}
                if isinstance(safety_report, dict):
                    safety_summary = {
                        "passed": safety_report.get("passed"),
                        "code": safety_report.get("code"),
                        "review_method": safety_report.get("review_method"),
                        "reasons": list(safety_report.get("reasons") or []),
                    }
                else:
                    safety_summary = None
                dedup_report = data.get("dedup_report")
                if not isinstance(dedup_report, dict):
                    dedup_report = data.get("dedup")
                if isinstance(dedup_report, dict):
                    match = dedup_report.get("match")
                    dedup_summary = {
                        "passed": dedup_report.get("passed", True),
                        "code": dedup_report.get("code") or "OK",
                        "match_type": match.get("match_type") if isinstance(match, dict) else None,
                        "distance": match.get("distance") if isinstance(match, dict) else None,
                        "duplicate_of": match.get("duplicate_of") if isinstance(match, dict) else None,
                        "fingerprint_sha256": dedup_report.get("sha256")
                        or (dedup_report.get("fingerprint") or {}).get("sha256"),
                        "dhashes": dedup_report.get("dhashes")
                        or (dedup_report.get("fingerprint") or {}).get("dhashes"),
                    }
                else:
                    dedup_summary = None
                entry = {
                    "case_id": case["id"],
                    "scene_id": case["scene_id"],
                    "provider": case["provider"],
                    "tool": getattr(tool, "name", None),
                    "media_type": case["media_type"],
                    "query_variants": query_variants,
                    "attempted_queries": attempted,
                    "query_used": data.get("query_used") or (attempted[-1] if attempted else None),
                    "scores": {
                        "ranker": None,
                        "score": None,
                        "note": "provider returns first result; ranked search layer is not implemented",
                    },
                    "decision": decision,
                    "code": code,
                    "reject_reason": None if result.success else code,
                    "error": None if result.success else getattr(result, "error", None),
                    "selected_clip": selected_clip,
                    "output_file_exists": output_path.exists(),
                    "blocked_asset_removed": bool(data.get("blocked_asset_removed")),
                    "visual_mode": "real_stock",
                    "fallback_used": len(attempted) > 1,
                    "safety": safety_summary,
                    "dedup": dedup_summary,
                    "labels": list(case.get("labels") or []),
                    "duplicate_of": case.get("duplicate_of"),
                    "expected_decision": expected_decision,
                    "expected_code": expected_code,
                    "matches_expected": decision == expected_decision and code == expected_code,
                    "downloads": transport.download_calls,
                    "search_calls": transport.search_calls,
                    "duration_ms": elapsed_ms,
                    "cost_usd": 0.0,
                }
                decisions.append(entry)
    finally:
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    if calibration is None:
        calibration = calibrate_dedup_thresholds()
    metrics = _summarize(config, decisions, calibration)
    _write_json(run_dir / "decision_log.json", decisions)
    _write_json(run_dir / "metrics.json", metrics)
    metrics["decision_log_path"] = str(run_dir / "decision_log.json")
    metrics["metrics_path"] = str(run_dir / "metrics.json")
    return {"metrics": metrics, "decisions": decisions}


@contextlib.contextmanager
def _patch_requests_get(requests_module: Any, transport: OfflineStockTransport):
    original = requests_module.get

    def guarded_get(url: str, *args: Any, **kwargs: Any) -> OfflineResponse:
        return transport.get(url, **kwargs)

    requests_module.get = guarded_get
    try:
        yield
    finally:
        requests_module.get = original


def _summarize(
    config: dict[str, Any],
    decisions: list[dict[str, Any]],
    calibration: dict[str, Any],
) -> dict[str, Any]:
    total = len(decisions)
    selected = [d for d in decisions if d["decision"] == "selected"]
    selected_clean = [
        d for d in selected
        if d["expected_decision"] == "selected" and "clean" in d["labels"]
    ]
    safety_positive = [
        d for d in decisions if d["expected_code"] == "FOOTAGE_SAFETY_BLOCKED"
    ]
    safety_positive_blocked = [
        d for d in safety_positive if d["code"] == "FOOTAGE_SAFETY_BLOCKED"
    ]
    safety_false_negative = [
        d for d in safety_positive if d["decision"] == "selected"
    ]
    unverified = [
        d for d in decisions if d["expected_code"] == "FOOTAGE_SAFETY_UNVERIFIED"
    ]
    unverified_blocked = [
        d for d in unverified if d["code"] == "FOOTAGE_SAFETY_UNVERIFIED"
    ]
    clean_safety_cases = [
        d for d in decisions
        if d["expected_code"] not in SAFETY_BLOCK_CODES
    ]
    safety_false_positive = [
        d for d in clean_safety_cases if d["code"] in SAFETY_BLOCK_CODES
    ]
    duplicate_expected = [
        d for d in decisions if d["expected_code"] == "FOOTAGE_DUPLICATE_BLOCKED"
    ]
    duplicate_blocked = [
        d for d in duplicate_expected if d["code"] == "FOOTAGE_DUPLICATE_BLOCKED"
    ]
    duplicate_false_negative = [
        d for d in duplicate_expected if d["code"] != "FOOTAGE_DUPLICATE_BLOCKED"
    ]
    duplicate_false_positive = [
        d for d in decisions
        if d["expected_code"] != "FOOTAGE_DUPLICATE_BLOCKED"
        and d["code"] == "FOOTAGE_DUPLICATE_BLOCKED"
    ]
    total_queries = sum(len(d["attempted_queries"]) for d in decisions)
    total_downloads = sum(int(d["downloads"]) for d in decisions)
    total_duration = sum(float(d["duration_ms"]) for d in decisions)
    matches = sum(1 for d in decisions if d["matches_expected"])
    sweep = [dict(row) for row in calibration["threshold_sweep"]]
    active = int(config.get("max_hamming", 6))
    for row in sweep:
        row["active"] = row["max_hamming"] == active
    return {
        "config": dict(config),
        "cases": total,
        "decision_accuracy": round(matches / max(1, total), 4),
        "matches_expected": matches,
        "safety": {
            "positive_expected": len(safety_positive),
            "positive_blocked": len(safety_positive_blocked),
            "false_negatives": len(safety_false_negative),
            "false_negative_rate": round(
                len(safety_false_negative) / max(1, len(safety_positive)), 4
            ),
            "unverified_expected": len(unverified),
            "unverified_blocked": len(unverified_blocked),
            "clean_cases": len(clean_safety_cases),
            "false_positives": len(safety_false_positive),
            "false_positive_rate": round(
                len(safety_false_positive) / max(1, len(clean_safety_cases)), 4
            ),
        },
        "dedup": {
            "duplicate_expected": len(duplicate_expected),
            "duplicates_blocked": len(duplicate_blocked),
            "false_negatives": len(duplicate_false_negative),
            "false_negative_rate": round(
                len(duplicate_false_negative) / max(1, len(duplicate_expected)), 4
            ),
            "false_positives": len(duplicate_false_positive),
            "max_hamming": active,
        },
        "proposal_metrics": {
            "precision_at_1": round(
                len(selected_clean) / max(1, len(selected)), 4
            ) if selected else None,
            "precision_at_3": None,
            "ndcg_at_k": None,
            "note": (
                "Pexels/Pixabay tools return a single first result and the ranked "
                "preview→rank layer (#2) is not implemented; ranking metrics stay null."
            ),
        },
        "avg_queries_per_case": round(total_queries / max(1, total), 3),
        "avg_downloads_per_case": round(total_downloads / max(1, total), 3),
        "total_downloads": total_downloads,
        "fallback_cases": sum(1 for d in decisions if d["fallback_used"]),
        "silent_substitutions": 0,
        "avg_latency_ms": round(total_duration / max(1, total), 3),
        "total_latency_ms": round(total_duration, 3),
        "total_cost_usd": 0.0,
        "calibration": {
            "patterns": calibration["patterns"],
            "distinct_pairs": calibration["distinct_pairs"],
            "distinct_min_hamming": calibration["distinct_min_hamming"],
            "distinct_median_hamming": calibration["distinct_median_hamming"],
            "near_duplicate_samples": calibration["near_duplicate_samples"],
            "near_duplicate_distances": calibration["near_duplicate_distances"],
            "near_duplicate_max_hamming": calibration["near_duplicate_max_hamming"],
        },
        "threshold_sweep": sweep,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _load_config_value(value: str, kind: str) -> dict[str, Any]:
    if value == f"__default_{kind}__":
        if kind == "baseline":
            return dict(BASELINE_CONFIG)
        data = json.loads(DEFAULT_CANDIDATE_CONFIG.read_text(encoding="utf-8"))
        return dict(data)
    path = Path(value)
    if not path.is_file():
        raise FileNotFoundError(f"threshold config not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"threshold config must be a JSON object: {path}")
    if "name" not in data:
        data["name"] = path.stem
    return data


def _print_metrics_table(metrics_list: list[dict[str, Any]]) -> None:
    columns = [
        ("config", lambda m: m["config"]["name"]),
        ("cases", lambda m: str(m["cases"])),
        ("accuracy", lambda m: f"{m['decision_accuracy']:.4f}"),
        ("safety_FN", lambda m: str(m["safety"]["false_negatives"])),
        ("safety_FP", lambda m: str(m["safety"]["false_positives"])),
        ("unverified_blocked", lambda m: f"{m['safety']['unverified_blocked']}/{m['safety']['unverified_expected']}"),
        ("dup_FN", lambda m: str(m["dedup"]["false_negatives"])),
        ("dup_FP", lambda m: str(m["dedup"]["false_positives"])),
        ("max_hamming", lambda m: str(m["dedup"]["max_hamming"])),
        ("precision@1", lambda m: str(m["proposal_metrics"]["precision_at_1"])),
        ("avg_queries", lambda m: f"{m['avg_queries_per_case']:.2f}"),
        ("avg_downloads", lambda m: f"{m['avg_downloads_per_case']:.2f}"),
        ("avg_ms", lambda m: f"{m['avg_latency_ms']:.2f}"),
        ("cost_usd", lambda m: f"{m['total_cost_usd']:.2f}"),
    ]
    header = "| " + " | ".join(name for name, _ in columns) + " |"
    sep = "| " + " | ".join("---" for _ in columns) + " |"
    print(header)
    print(sep)
    for metrics in metrics_list:
        row = "| " + " | ".join(fn(metrics) for _, fn in columns) + " |"
        print(row)


def _print_threshold_sweep(metrics: dict[str, Any]) -> None:
    print("\nDedup Hamming threshold sweep (offline calibration):")
    print("| max_hamming | near_missed | near_recall | distinct_FP | distinct_FP_rate | active |")
    print("| --- | --- | --- | --- | --- | --- |")
    for row in metrics["threshold_sweep"]:
        print(
            f"| {row['max_hamming']} | {row['near_duplicates_missed']}/"
            f"{row['near_duplicates_total']} | {row['near_duplicate_recall']:.2f} | "
            f"{row['distinct_false_positives']}/{row['distinct_pairs_total']} | "
            f"{row['distinct_false_positive_rate']:.6f} | "
            f"{'yes' if row['active'] else ''} |"
        )


def _print_decision_table(decisions: list[dict[str, Any]]) -> None:
    print("\nDecision log:")
    print("| case | provider | query_used | decision | code | expected_code | match |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for d in decisions:
        print(
            f"| {d['case_id']} | {d['provider']} | {d['query_used']} | "
            f"{d['decision']} | {d['code']} | {d['expected_code']} | "
            f"{'yes' if d['matches_expected'] else 'NO'} |"
        )


def _diff_metrics(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    keys = [
        ("decision_accuracy", baseline["decision_accuracy"], candidate["decision_accuracy"]),
        ("safety.false_negatives", baseline["safety"]["false_negatives"], candidate["safety"]["false_negatives"]),
        ("safety.false_positives", baseline["safety"]["false_positives"], candidate["safety"]["false_positives"]),
        ("dedup.false_negatives", baseline["dedup"]["false_negatives"], candidate["dedup"]["false_negatives"]),
        ("dedup.false_positives", baseline["dedup"]["false_positives"], candidate["dedup"]["false_positives"]),
        ("dedup.max_hamming", baseline["dedup"]["max_hamming"], candidate["dedup"]["max_hamming"]),
        ("avg_queries_per_case", baseline["avg_queries_per_case"], candidate["avg_queries_per_case"]),
        ("avg_downloads_per_case", baseline["avg_downloads_per_case"], candidate["avg_downloads_per_case"]),
        ("precision_at_1", baseline["proposal_metrics"]["precision_at_1"], candidate["proposal_metrics"]["precision_at_1"]),
        ("total_cost_usd", baseline["total_cost_usd"], candidate["total_cost_usd"]),
    ]
    rows = []
    for name, b, c in keys:
        delta = (c - b) if isinstance(b, (int, float)) and isinstance(c, (int, float)) else None
        rows.append({"metric": name, "baseline": b, "candidate": c, "delta": delta})
    return {"metrics": rows}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Offline stock-footage safety + dedup benchmark (no network/paid APIs)."
    )
    parser.add_argument(
        "--dataset",
        default=str(DEFAULT_DATASET),
        help="JSON case fixture (default: tests/fixtures/footage_eval/cases.json)",
    )
    parser.add_argument(
        "--project-dir",
        default=None,
        help="Output directory root; artifacts go to <dir>/artifacts (default: projects/footage-eval)",
    )
    parser.add_argument(
        "--baseline",
        nargs="?",
        const="__default_baseline__",
        default=None,
        metavar="CONFIG_JSON",
        help="Run baseline thresholds (optional JSON config path).",
    )
    parser.add_argument(
        "--candidate",
        nargs="?",
        const="__default_candidate__",
        default=None,
        metavar="CONFIG_JSON",
        help="Run candidate thresholds (default fixture if no path).",
    )
    parser.add_argument(
        "--no-decision-table",
        action="store_true",
        help="Only print metrics (decision_log.json is still written).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    dataset_path = Path(args.dataset)
    if args.project_dir:
        output_root = Path(args.project_dir) / "artifacts"
    else:
        output_root = DEFAULT_OUTPUT_ROOT

    configs: list[tuple[str, dict[str, Any]]] = []
    if args.baseline is not None:
        configs.append(("baseline", _load_config_value(args.baseline, "baseline")))
    if args.candidate is not None:
        configs.append(("candidate", _load_config_value(args.candidate, "candidate")))
    if not configs:
        configs.append(("baseline", dict(BASELINE_CONFIG)))

    print(
        "Offline footage benchmark: synthetic Pexels/Pixabay tool calls, "
        "no network, no paid APIs."
    )
    calibration = calibrate_dedup_thresholds()
    runs: dict[str, dict[str, Any]] = {}
    for role, config in configs:
        if not config.get("name"):
            config["name"] = role
        result = run_benchmark(
            config,
            dataset_path=dataset_path,
            output_root=output_root,
            calibration=calibration,
        )
        runs[role] = result
        print(
            f"\n[{role}: {config['name']}] decision log: "
            f"{result['metrics']['decision_log_path']}"
        )
        _print_metrics_table([result["metrics"]])
        _print_threshold_sweep(result["metrics"])
        if not args.no_decision_table:
            _print_decision_table(result["decisions"])

    comparison: dict[str, Any] = {
        "dataset": str(dataset_path),
        "runs": {role: run["metrics"] for role, run in runs.items()},
        "calibration": {
            "patterns": calibration["patterns"],
            "distinct_pairs": calibration["distinct_pairs"],
            "distinct_min_hamming": calibration["distinct_min_hamming"],
            "near_duplicate_distances": calibration["near_duplicate_distances"],
        },
    }
    if "baseline" in runs and "candidate" in runs:
        baseline = runs["baseline"]
        candidate = runs["candidate"]
        diff = _diff_metrics(baseline["metrics"], candidate["metrics"])
        changes = []
        base_by_id = {d["case_id"]: d for d in baseline["decisions"]}
        for d in candidate["decisions"]:
            old = base_by_id.get(d["case_id"])
            if old and (old["decision"] != d["decision"] or old["code"] != d["code"]):
                changes.append(
                    {
                        "case_id": d["case_id"],
                        "baseline": {"decision": old["decision"], "code": old["code"]},
                        "candidate": {"decision": d["decision"], "code": d["code"]},
                    }
                )
        diff["decision_changes"] = changes
        comparison["diff"] = diff
        print("\nDiff baseline -> candidate:")
        for row in diff["metrics"]:
            delta = row["delta"]
            delta_str = f"{delta:+.4f}" if isinstance(delta, float) else str(delta)
            print(
                f"  {row['metric']}: {row['baseline']} -> {row['candidate']} ({delta_str})"
            )
        print(f"  decision_changes: {len(changes)}")
        for change in changes:
            print(f"    {change['case_id']}: {change['baseline']} -> {change['candidate']}")
        _write_json(output_root / "comparison.json", comparison)
        print(f"\nComparison JSON: {output_root / 'comparison.json'}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
