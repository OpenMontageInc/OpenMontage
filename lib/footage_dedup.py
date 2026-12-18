"""Hash-based footage de-duplication for one video / one project.

* SHA-256 for exact file duplicates;
* 64-bit dHash sampled from 1 frame (image) or 3 frames (video) for
  near-duplicates (re-encoded, resized, slightly different crop);
* JSON registry so the same clip cannot appear twice in the same edit.

Raises ``FootageDuplicateError`` (blocking, with the duplicate asset id) instead
of warning or silently substituting a different clip.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


@dataclass
class FootageDuplicateError(Exception):
    code: str
    message: str
    report: dict[str, Any]

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.code}: {self.message}"


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def dhash_image(path: str | Path) -> str:
    """Return 64-bit difference hash hex string."""
    from PIL import Image

    with Image.open(path) as im:
        im = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = list(im.tobytes())
    value = 0
    bit = 0
    for row in range(8):
        base = row * 9
        for col in range(8):
            left = pixels[base + col]
            right = pixels[base + col + 1]
            if left > right:
                value |= 1 << bit
            bit += 1
    return f"{value:016x}"


def hamming_distance(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _video_duration(path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe not found on PATH")
    proc = subprocess.run(
        [
            ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {proc.stderr.strip()}")
    return float(proc.stdout.strip())


def _video_dhashes(path: Path, frames: int = 3) -> list[str]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH")
    duration = _video_duration(path)
    if duration <= 0:
        raise RuntimeError(f"non-positive video duration: {path}")
    fractions = [0.15, 0.5, 0.85] if frames >= 3 else [0.5]
    hashes: list[str] = []
    with tempfile.TemporaryDirectory(prefix="footage_dedup_") as td:
        for i, frac in enumerate(fractions[: max(1, frames)]):
            t = max(0.0, min(duration - 0.05, duration * frac))
            frame_path = Path(td) / f"frame_{i}.png"
            proc = subprocess.run(
                [
                    ffmpeg, "-v", "error", "-ss", f"{t:.3f}", "-i", str(path),
                    "-frames:v", "1", "-y", str(frame_path),
                ],
                capture_output=True, text=True, timeout=60,
            )
            if proc.returncode != 0 or not frame_path.is_file():
                raise RuntimeError(
                    f"ffmpeg frame extraction failed for {path}: {proc.stderr.strip()}"
                )
            hashes.append(dhash_image(frame_path))
    return hashes


def compute_footage_fingerprint(path: str | Path, frames: int = 3) -> dict[str, Any]:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"asset not found: {p}")
    suffix = p.suffix.casefold()
    if suffix in IMAGE_EXTENSIONS:
        kind = "image"
        dhashes = [dhash_image(p)]
    elif suffix in VIDEO_EXTENSIONS:
        kind = "video"
        dhashes = _video_dhashes(p, frames=frames)
    else:
        raise ValueError(f"unsupported media type for footage dedup: {p.suffix}")
    return {
        "path": str(p),
        "kind": kind,
        "sha256": sha256_file(p),
        "dhashes": dhashes,
        "size_bytes": p.stat().st_size,
    }


def _min_hamming(a: list[str], b: list[str]) -> int:
    if not a or not b:
        return 64
    return min(hamming_distance(x, y) for x in a for y in b)


class FootageDedupRegistry:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.data: dict[str, Any] = {"version": 1, "entries": []}
        if self.path.is_file():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("entries"), list):
                    self.data = loaded
            except Exception:
                # Corrupt registry must not silently disable de-dup.
                raise RuntimeError(f"corrupt dedup registry: {self.path}")

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def evaluate(
        self,
        fingerprint: dict[str, Any],
        *,
        max_hamming: int = 6,
    ) -> dict[str, Any] | None:
        sha = fingerprint["sha256"]
        dhashes = list(fingerprint.get("dhashes") or [])
        for entry in self.data.get("entries", []):
            if not isinstance(entry, dict):
                continue
            if entry.get("sha256") == sha:
                return {
                    "match_type": "sha256",
                    "duplicate_of": entry.get("asset_id") or entry.get("path"),
                    "entry": entry,
                    "distance": 0,
                }
            dist = _min_hamming(dhashes, list(entry.get("dhashes") or []))
            if dist <= max_hamming:
                return {
                    "match_type": "perceptual_dhash",
                    "duplicate_of": entry.get("asset_id") or entry.get("path"),
                    "entry": entry,
                    "distance": dist,
                }
        return None

    def register(
        self,
        fingerprint: dict[str, Any],
        *,
        metadata: dict[str, Any] | None = None,
        max_hamming: int = 6,
    ) -> dict[str, Any]:
        match = self.evaluate(fingerprint, max_hamming=max_hamming)
        metadata = metadata if isinstance(metadata, dict) else {}
        asset_id = (
            metadata.get("asset_id")
            or metadata.get("id")
            or Path(fingerprint["path"]).name
        )
        if match is not None:
            report = {
                "passed": False,
                "code": "FOOTAGE_DUPLICATE_BLOCKED",
                "reason": (
                    f"asset {asset_id!r} duplicates {match['duplicate_of']!r} "
                    f"({match['match_type']}, distance={match['distance']}, "
                    f"registry={self.path})"
                ),
                "fingerprint": fingerprint,
                "match": match,
            }
            raise FootageDuplicateError("FOOTAGE_DUPLICATE_BLOCKED", report["reason"], report)
        entry = {
            "asset_id": asset_id,
            "path": fingerprint["path"],
            "kind": fingerprint.get("kind"),
            "sha256": fingerprint["sha256"],
            "dhashes": fingerprint.get("dhashes") or [],
            "source_url": metadata.get("source_url") or metadata.get("page_url") or metadata.get("pexels_url") or metadata.get("pixabay_url") or "",
            "provider": metadata.get("provider") or metadata.get("source_tool") or "",
            "query_used": metadata.get("query_used") or metadata.get("query") or "",
            "scene_id": metadata.get("scene_id") or "",
        }
        self.data.setdefault("entries", []).append(entry)
        self.save()
        return {
            "passed": True,
            "asset_id": asset_id,
            "sha256": fingerprint["sha256"],
            "dhashes": fingerprint.get("dhashes") or [],
            "registry": str(self.path),
            "duplicate_check": "passed",
        }


def register_footage_asset(
    asset_path: str | Path,
    registry_path: str | Path,
    *,
    metadata: dict[str, Any] | None = None,
    max_hamming: int = 6,
) -> dict[str, Any]:
    fp = compute_footage_fingerprint(asset_path)
    registry = FootageDedupRegistry(registry_path)
    return registry.register(fp, metadata=metadata, max_hamming=max_hamming)


def resolve_dedup_registry_path(
    inputs: dict[str, Any] | None,
    asset_path: str | Path,
) -> Path:
    inputs = inputs if isinstance(inputs, dict) else {}
    explicit = inputs.get("dedup_registry_path")
    if isinstance(explicit, str) and explicit.strip():
        return Path(explicit)
    project_dir = inputs.get("project_dir")
    if isinstance(project_dir, str) and project_dir.strip():
        return Path(project_dir) / "artifacts" / ".footage_dedup_registry.json"
    p = Path(str(asset_path))
    try:
        resolved = p.resolve()
    except Exception:
        resolved = p
    parts = resolved.parts
    if "projects" in parts:
        idx = parts.index("projects")
        if idx + 1 < len(parts):
            return Path(*parts[: idx + 2]) / "artifacts" / ".footage_dedup_registry.json"
    return resolved.parent / ".footage_dedup_registry.json"
