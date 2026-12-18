"""Blocking safety gate for stock/archive footage.

The gate is deliberately fail-closed:

* explicit positive flags (people / logos / watermark / foreign text) block;
* provider metadata, query, tags or alt text mentioning people/logo/watermark
  terms block;
* a ``safety_review`` attestation (manual contact-sheet review or a local
  detector backend) is required; it must explicitly set all three negative
  flags to ``False`` and include ``reviewed_by`` / ``reviewed_at``;
* if neither a valid attestation nor an available local detector exists, the
  gate blocks with ``FOOTAGE_SAFETY_UNVERIFIED`` instead of warning or
  silently replacing the asset.

No paid API is called. Optional local detector backends (if installed in the
future) can be plugged in via ``detector_results`` or ``run_available_detectors``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lib.footage_selection import STOCK_PROVIDERS

REVIEW_FLAGS = (
    "contains_identifiable_people",
    "contains_logos_or_trademarks",
    "contains_watermark_or_foreign_text",
)
ALLOWED_REVIEW_METHODS = frozenset(
    {"contact_sheet_review", "manual_frame_review", "human_review", "local_detector"}
)
ARCHIVE_PROVIDERS = frozenset(
    {"archive_org", "wikimedia", "loc", "nara", "nasa", "esa", "jaxa", "noaa", "openverse", "pond5_pd"}
)

# Conservative lexical categories for corporate-falls: no identifiable people,
# no brands/logos, no watermarks/foreign text. Word-boundary matching for
# English; substring-style word matching also works for Cyrillic.
_BANNED_TERMS: dict[str, tuple[str, ...]] = {
    "people": (
        "person", "people", "human", "man", "woman", "men", "women", "boy", "girl",
        "child", "children", "kid", "kids", "baby", "face", "faces", "portrait",
        "headshot", "selfie", "crowd", "pedestrian", "worker", "workers",
        "employee", "employees", "businessman", "businesswoman", "family",
        "student", "students", "doctor", "nurse", "chef", "athlete", "player",
        "actor", "actress", "singer", "speaker", "presenter", "anchor", "reporter",
        "politician", "celebrity", "team", "staff", "meeting", "interview",
        "человек", "люди", "мужчина", "женщина", "ребёнок", "ребенок",
        "дети", "лицо", "лица", "портрет", "толпа", "сотрудник", "работник",
        "бизнесмен", "семья", "студент", "врач", "интервью", "команда",
    ),
    "logo": (
        "logo", "logos", "brand", "brands", "trademark", "trademarks", "branding",
        "логотип", "логотипы", "бренд", "бренды", "товарный знак", "вывеска",
    ),
    "watermark": (
        "watermark", "watermarked", "watermarks", "stock watermark", "preview watermark",
        "getty", "shutterstock", "storyblocks", "videvo", "pond5", "dreamstime",
        "istock", "depositphotos", "водяной знак", "водяные знаки",
    ),
    "text": (
        "text overlay", "caption", "captions", "subtitle", "subtitles", "end screen",
        "credits", "channel bug", "signage", "billboard", "sign", "signboard",
        "надпись", "надписи", "титры", "субтитры", "вывеска", "баннер",
    ),
}


@dataclass
class FootageSafetyError(Exception):
    code: str
    message: str
    report: dict[str, Any]

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.code}: {self.message}"


def _term_matches(text: str, term: str) -> bool:
    if re.search(r"[A-Za-z]", term):
        return re.search(rf"(?<![A-Za-z]){re.escape(term)}(?![A-Za-z])", text, re.I) is not None
    return term.casefold() in text.casefold()


def find_banned_terms(text: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    if not text:
        return found
    for category, terms in _BANNED_TERMS.items():
        hits = []
        for term in terms:
            if _term_matches(text, term) and term.casefold() not in [h.casefold() for h in hits]:
                hits.append(term)
        if hits:
            found[category] = hits
    return found


def _collect_text_fields(metadata: dict[str, Any], max_depth: int = 4) -> dict[str, str]:
    """Collect text values from metadata/provider response (excluding review blobs)."""
    out: dict[str, str] = {}
    skip_keys = {
        "safety_review", "review", "detector_results", "safety_report",
        "must_avoid", "visual_beat",
    }

    def walk(value: Any, prefix: str, depth: int) -> None:
        if depth > max_depth:
            return
        if isinstance(value, str):
            text = value.strip()
            if text:
                out[prefix] = text
        elif isinstance(value, dict):
            for key, item in value.items():
                key_s = str(key)
                if key_s in skip_keys:
                    continue
                walk(item, f"{prefix}.{key_s}" if prefix else key_s, depth + 1)
        elif isinstance(value, (list, tuple)):
            for idx, item in enumerate(value):
                walk(item, f"{prefix}[{idx}]", depth + 1)

    walk(metadata, "", 0)
    return out


def is_stock_or_archive(metadata: dict[str, Any] | None, asset_path: str | Path | None = None) -> bool:
    if not isinstance(metadata, dict):
        metadata = {}
    source_kind = str(metadata.get("source_kind") or metadata.get("asset_source") or "").casefold()
    if source_kind in {"stock", "archival", "archive", "real_stock", "real_archive"}:
        return True
    subtype = str(metadata.get("subtype") or "").casefold()
    if subtype in {"stock", "archival", "archive"}:
        return True
    for key in ("provider", "source", "source_tool", "generation_source", "source_provider"):
        val = str(metadata.get(key) or "").casefold()
        if val in STOCK_PROVIDERS or val in ARCHIVE_PROVIDERS:
            return True
        if any(marker in val for marker in ("pexels", "pixabay", "stock", "archive", "wikimedia", "shutterstock", "storyblocks", "videvo", "coverr")):
            return True
    if asset_path:
        name = Path(str(asset_path)).name.casefold()
        if any(name.startswith(p) for p in ("pexels_", "pixabay_", "coverr_", "videvo_", "archive_", "wikimedia_", "nasa_", "esa_")):
            return True
    return False


def _validate_review_object(review: Any) -> tuple[list[str], dict[str, Any]]:
    failures: list[str] = []
    if not isinstance(review, dict):
        return ["safety_review must be an object"], {}
    reviewed_by = review.get("reviewed_by")
    if not isinstance(reviewed_by, str) or not reviewed_by.strip():
        failures.append("safety_review.reviewed_by is required")
    reviewed_at = review.get("reviewed_at")
    if not isinstance(reviewed_at, str) or not reviewed_at.strip():
        failures.append("safety_review.reviewed_at is required")
    method = str(review.get("method") or "").strip()
    if method not in ALLOWED_REVIEW_METHODS:
        failures.append(
            "safety_review.method must be one of: " + ", ".join(sorted(ALLOWED_REVIEW_METHODS))
        )
    for flag in REVIEW_FLAGS:
        if flag not in review:
            failures.append(f"safety_review.{flag} is required")
        elif review.get(flag) is not False:
            failures.append(f"safety_review.{flag} is true/unknown (must be explicitly false)")
    return failures, review


def _positive_flag_keys(metadata: dict[str, Any]) -> list[str]:
    checks = {
        "contains_identifiable_people": ("contains_identifiable_people", "contains_people", "has_people", "has_person", "people"),
        "contains_logos_or_trademarks": ("contains_logos_or_trademarks", "contains_logo", "has_logo", "logo"),
        "contains_watermark_or_foreign_text": (
            "contains_watermark_or_foreign_text", "contains_watermark", "contains_foreign_text",
            "has_watermark", "watermark",
        ),
    }
    failures: list[str] = []
    for category, keys in checks.items():
        for key in keys:
            val = metadata.get(key)
            if val is True:
                failures.append(f"metadata flag {key}=true ({category})")
    # Some provider payloads expose a safety dict.
    safety = metadata.get("safety")
    if isinstance(safety, dict):
        for key in REVIEW_FLAGS:
            if safety.get(key) is True:
                failures.append(f"metadata safety.{key}=true")
    return failures


def load_sidecar_review(asset_path: str | Path | None) -> dict[str, Any] | None:
    if not asset_path:
        return None
    p = Path(str(asset_path))
    candidates = [
        Path(str(p) + ".safety.json"),
        p.with_suffix(".safety.json"),
    ]
    for cand in candidates:
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                # Invalid sidecar is treated as an invalid review (fail-closed).
                return {"__invalid_sidecar__": str(cand)}
    return None


def _detector_positive(detector_results: Any) -> list[str]:
    if not isinstance(detector_results, dict):
        return []
    failures: list[str] = []
    pairs = {
        "people": ("people", "people_count", "persons", "faces", "face_count"),
        "logos": ("logos", "logo_count", "brands", "logo"),
        "watermarks": ("watermarks", "watermark_count", "watermark"),
        "text": ("text", "text_detected", "foreign_text", "ocr_text"),
    }
    for category, keys in pairs.items():
        for key in keys:
            val = detector_results.get(key)
            if isinstance(val, bool) and val:
                failures.append(f"detector:{category} ({key}=true)")
            elif isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0:
                failures.append(f"detector:{category} ({key}={val})")
            elif isinstance(val, (list, tuple, set)) and len(val) > 0:
                failures.append(f"detector:{category} ({key}={len(val)})")
    return failures


def run_available_detectors(asset_path: str | Path | None) -> dict[str, Any] | None:
    """Run optional free/local detectors when installed.

    The current environment has no OpenCV/YOLO/PaddleOCR, so this returns
    ``None`` and the gate requires an explicit ``safety_review`` attestation.
    No paid API, no network download and no model auto-download is attempted.
    """
    if not asset_path or not Path(str(asset_path)).is_file():
        return None
    try:
        import cv2  # type: ignore
    except Exception:
        return None
    try:
        cascade_path = getattr(getattr(cv2, "data", None), "haarcascades", "")
        cascade_file = Path(cascade_path) / "haarcascade_frontalface_default.xml"
        if not cascade_path or not cascade_file.is_file():
            return None
        img = cv2.imread(str(asset_path))
        if img is None:
            return None
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        cascade = cv2.CascadeClassifier(str(cascade_file))
        faces = cascade.detectMultiScale(gray, 1.1, 5)
        # OpenCV Haar only covers faces; other categories remain unverified,
        # so we do not call that a complete clean verdict unless combined with review.
        return {
            "backend": "opencv_haar",
            "complete": False,
            "faces": int(len(faces)) if faces is not None else 0,
        }
    except Exception:
        return None


def evaluate_footage_safety(
    *,
    asset_path: str | Path | None = None,
    metadata: dict[str, Any] | None = None,
    inputs: dict[str, Any] | None = None,
    safety_review: dict[str, Any] | None = None,
    detector_results: dict[str, Any] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Evaluate stock/archive footage; never warns on failure."""
    metadata = dict(metadata or {})
    inputs = inputs if isinstance(inputs, dict) else {}
    # Merge caller review from inputs if not passed explicitly.
    if safety_review is None:
        safety_review = inputs.get("safety_review") if isinstance(inputs.get("safety_review"), dict) else None
    if safety_review is None and isinstance(metadata.get("safety_review"), dict):
        safety_review = metadata.get("safety_review")
    sidecar = load_sidecar_review(asset_path)
    if sidecar is not None and safety_review is None:
        if "__invalid_sidecar__" in sidecar:
            safety_review = {"__invalid__": True}
        else:
            safety_review = sidecar

    stock = force or is_stock_or_archive(metadata, asset_path)
    report: dict[str, Any] = {
        "passed": False,
        "code": None,
        "error": None,
        "asset_path": str(asset_path) if asset_path is not None else None,
        "is_stock_or_archive": stock,
        "source_kind": metadata.get("source_kind")
        or metadata.get("provider")
        or metadata.get("source_tool")
        or metadata.get("source"),
        "reasons": [],
        "warnings": [],
        "review_method": None,
        "detector_backend": None,
    }
    if not stock:
        report["passed"] = True
        report["warnings"].append("not stock/archive: footage safety gate not required")
        return report

    reasons: list[str] = report["reasons"]

    if asset_path is not None and not Path(str(asset_path)).is_file():
        report["code"] = "FOOTAGE_SAFETY_FILE_MISSING"
        report["error"] = f"footage file not found: {asset_path}"
        reasons.append(report["error"])
        return report

    # 1) Explicit metadata flags.
    reasons.extend(_positive_flag_keys(metadata))
    # 2) Lexical checks on query/tags/alt/title/url/filename.
    text_fields = _collect_text_fields(metadata)
    for field, text in text_fields.items():
        hits = find_banned_terms(text)
        for category, terms in hits.items():
            reasons.append(
                f"banned {category} term(s) {terms!r} in metadata field {field!r}"
            )
    # 3) Detector results (injected or optional local backend).
    det = detector_results
    if det is None and asset_path is not None:
        det = run_available_detectors(asset_path)
    if isinstance(det, dict):
        report["detector_backend"] = det.get("backend") or "injected"
        reasons.extend(_detector_positive(det))
    # 4) Review attestation.
    review_valid = False
    if safety_review is not None:
        review_failures, _ = _validate_review_object(safety_review)
        if review_failures:
            reasons.extend(f"review: {f}" for f in review_failures)
        else:
            review_valid = True
            report["review_method"] = safety_review.get("method")
    # 5) Fail-closed if no valid review and detector is absent/incomplete.
    detector_complete_clean = bool(
        isinstance(det, dict)
        and det.get("complete", False)
        and not _detector_positive(det)
    )
    if not review_valid and not detector_complete_clean:
        reasons.append(
            "no valid safety_review attestation and no complete local detector backend "
            "(fail-closed; stock/archive footage cannot be used unverified)"
        )

    report["reviewed"] = review_valid or detector_complete_clean
    if reasons:
        # Unverified only when the sole problem is a missing review/detector;
        # any positive flag, banned term, detector hit or invalid review blocks.
        only_unverified = all(
            r.startswith("no valid safety_review") for r in reasons
        )
        report["code"] = "FOOTAGE_SAFETY_UNVERIFIED" if only_unverified else "FOOTAGE_SAFETY_BLOCKED"
        report["error"] = "; ".join(reasons)
        return report

    report["passed"] = True
    report["code"] = "OK"
    return report


def assert_footage_safe(**kwargs: Any) -> dict[str, Any]:
    """Return report when safe; raise FootageSafetyError with a clear code otherwise."""
    report = evaluate_footage_safety(**kwargs)
    if not report["passed"]:
        code = report.get("code") or "FOOTAGE_SAFETY_BLOCKED"
        message = report.get("error") or "footage failed safety gate"
        raise FootageSafetyError(code, message, report)
    return report
