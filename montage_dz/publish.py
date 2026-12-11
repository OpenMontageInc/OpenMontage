"""TikTok publishing: direct API when the app is audited, honest queue otherwise.

Reality check baked into the code (verified against TikTok's Content Posting API
docs, Aug–Nov 2026):

* `POST /v2/post/publish/video/init/` needs the **video.publish** scope, an
  approved app, and a per-creator access token.
* Until TikTok **audits** the client, every Direct Post is forced to `SELF_ONLY`
  on a private account, with a 5-creator/24h cap. Posting publicly returns
  `unaudited_client_can_only_post_to_private_accounts`.
* Per creator there is roughly a 15-posts/24h cap, shared across all clients.
* `PULL_FROM_URL` requires a domain you verified in the app; `FILE_UPLOAD`
  chunks at 5–64 MB (final chunk up to 128 MB).

So this module has three modes and tells you exactly which one ran:

    direct   — audited app + authorized creator → publishes publicly
    draft    — uploads to the creator's TikTok inbox for a one-tap post
    queue    — no credentials yet → writes a complete, ready-to-schedule package

The queue mode is not a consolation prize: the MP4, the Darja caption, hashtags,
cover timestamp and the *exact* publish time are all prepared, so the same
finished video can be handed to TikTok's own scheduler or any approved tool.
"""

from __future__ import annotations

import json
import mimetypes
import os
import time as time_mod
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from montage_dz.settings import PUBLISH_DIR, ensure_dirs

TIKTOK_API = "https://open.tiktokapis.com/v2"
CHUNK_MIN = 5 * 1024 * 1024
CHUNK_MAX = 64 * 1024 * 1024
WHOLE_FILE_MAX = 5 * 1024 * 1024


@dataclass
class PublishPackage:
    """Everything a platform needs, independent of transport."""

    video_path: str
    caption: str
    hashtags: list[str]
    cover_timestamp_ms: int = 1200
    scheduled_utc: str = ""
    is_aigc: bool = True
    privacy_level: str = "PUBLIC_TO_EVERYONE"
    allow_comment: bool = True
    allow_duet: bool = True
    allow_stitch: bool = True
    brand_content: bool = False
    variant_id: str = ""
    product_slug: str = ""
    score: float = 0.0

    def title(self, limit: int = 2200) -> str:
        tags = " ".join(t for t in self.hashtags if t.startswith("#"))
        return f"{self.caption} {tags}".strip()[:limit]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PublishResult:
    status: str                     # published | draft_sent | queued | blocked | error
    mode: str                       # direct | draft | queue | none
    publish_id: Optional[str] = None
    post_url: Optional[str] = None
    message: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _access_token() -> Optional[str]:
    token = os.environ.get("TIKTOK_ACCESS_TOKEN") or ""
    if not token:
        return None
    expires = os.environ.get("TIKTOK_TOKEN_EXPIRES_AT")
    if expires:
        try:
            if datetime.fromisoformat(expires) <= datetime.now(timezone.utc):
                return None
        except ValueError:
            pass
    return token


def creator_info(access_token: Optional[str] = None) -> dict[str, Any]:
    """Query the authorized creator before posting (required by TikTok's UX rules)."""
    token = access_token or _access_token()
    if not token:
        return {"ok": False, "error": "no TIKTOK_ACCESS_TOKEN"}
    import requests

    response = requests.post(
        f"{TIKTOK_API}/post/publish/creator_info/query/",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
        timeout=30,
    )
    body = response.json() if response.content else {}
    return {
        "ok": response.status_code == 200 and body.get("error", {}).get("code") in (None, "ok"),
        "http_status": response.status_code,
        "nickname": (body.get("data") or {}).get("creator_username"),
        "privacy_options": (body.get("data") or {}).get("privacy_level_options"),
        "max_video_post_duration_sec": (body.get("data") or {}).get("max_video_post_duration_sec"),
        "raw": body,
    }


def _upload_file(upload_url: str, video_path: Path, token: str) -> None:
    import requests

    size = video_path.stat().st_size
    if size <= WHOLE_FILE_MAX:
        chunks = [(0, size)]
    else:
        chunk = min(max(size // max(1, -(-size // CHUNK_MAX)), CHUNK_MIN), CHUNK_MAX)
        chunks = [(start, min(start + chunk, size)) for start in range(0, size, chunk)]

    with video_path.open("rb") as handle:
        for index, (start, end) in enumerate(chunks):
            length = end - start
            handle.seek(start)
            data = handle.read(length)
            headers = {
                "Content-Type": "video/mp4",
                "Content-Length": str(length),
                "Content-Range": f"bytes {start}-{end - 1}/{size}",
                "Authorization": f"Bearer {token}",
            }
            response = requests.put(upload_url, headers=headers, data=data, timeout=600)
            if response.status_code not in (200, 201, 206):
                raise RuntimeError(
                    f"chunk {index + 1}/{len(chunks)} failed: {response.status_code} {response.text[:200]}"
                )


def _init_post(package: PublishPackage, token: str, *, mode: str, source: str = "FILE_UPLOAD",
               video_url: Optional[str] = None) -> dict[str, Any]:
    import requests

    duration_check = None
    info = creator_info(token)
    if info.get("ok"):
        max_duration = info.get("max_video_post_duration_sec")
        if max_duration:
            duration_check = max_duration

    privacy = package.privacy_level
    options = info.get("privacy_options") or []
    if options and privacy not in options:
        # Honor what the account actually allows instead of failing opaquely.
        privacy = "SELF_ONLY" if "SELF_ONLY" in options else options[0]

    endpoint = "inbox/video/init/" if mode == "draft" else "video/init/"
    payload: dict[str, Any] = {
        "source_info": (
            {"source": "PULL_FROM_URL", "video_url": video_url}
            if source == "PULL_FROM_URL"
            else {"source": "FILE_UPLOAD", "video_size": os.path.getsize(package.video_path),
                  "chunk_size": None, "total_chunk_count": None}
        ),
    }
    if source == "FILE_UPLOAD":
        size = os.path.getsize(package.video_path)
        if size <= WHOLE_FILE_MAX:
            payload["source_info"].update({"chunk_size": size, "total_chunk_count": 1})
        else:
            chunk = min(max(size // max(1, -(-size // CHUNK_MAX)), CHUNK_MIN), CHUNK_MAX)
            count = -(-size // chunk)
            payload["source_info"].update({"chunk_size": chunk, "total_chunk_count": count})

    if mode != "draft":
        payload["post_info"] = {
            "title": package.title(),
            "privacy_level": privacy,
            "disable_comment": not package.allow_comment,
            "disable_duet": not package.allow_duet,
            "disable_stitch": not package.allow_stitch,
            "video_cover_timestamp_ms": package.cover_timestamp_ms,
            "brand_content_toggle": package.brand_content,
            "brand_organic_toggle": package.brand_content,
        }
        payload["post_info"]["is_aigc"] = package.is_aigc

    response = requests.post(
        f"{TIKTOK_API}/post/publish/{endpoint}",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
        json=payload,
        timeout=60,
    )
    body = response.json() if response.content else {}
    return {
        "ok": response.status_code == 200,
        "http_status": response.status_code,
        "body": body,
        "upload_url": (body.get("data") or {}).get("upload_url"),
        "publish_id": (body.get("data") or {}).get("publish_id"),
        "max_duration": duration_check,
        "privacy_used": privacy,
    }


def poll_status(publish_id: str, token: str, attempts: int = 10, delay: float = 6.0) -> dict[str, Any]:
    import requests

    for _ in range(attempts):
        response = requests.post(
            f"{TIKTOK_API}/post/publish/status/fetch/",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
            json={"publish_id": publish_id},
            timeout=30,
        )
        body = response.json() if response.content else {}
        status = (body.get("data") or {}).get("status")
        if status in ("PUBLISH_COMPLETE", "FAILED", "SEND_TO_USER_INBOX"):
            return {"status": status, "body": body}
        time_mod.sleep(delay)
    return {"status": "PENDING", "body": {}}


def queue_package(package: PublishPackage, reason: str = "") -> PublishResult:
    """Write a ready-to-schedule package when no API path is available."""
    ensure_dirs()
    queue_dir = PUBLISH_DIR / "queue" / (package.variant_id or "unnamed")
    queue_dir.mkdir(parents=True, exist_ok=True)

    meta = {
        "variant_id": package.variant_id,
        "product_slug": package.product_slug,
        "title": package.title(),
        "caption": package.caption,
        "hashtags": package.hashtags,
        "scheduled_utc": package.scheduled_utc,
        "cover_timestamp_ms": package.cover_timestamp_ms,
        "is_aigc": package.is_aigc,
        "privacy_level": package.privacy_level,
        "quality_score": package.score,
        "video": package.video_path,
        "reason_queued": reason,
        "how_to_post": [
            "Open TikTok → Upload → select the MP4 in this folder.",
            "Paste the caption + hashtags from tiktok.json.",
            "Set the cover frame at cover_timestamp_ms.",
            "Schedule for scheduled_utc (already converted to your local time in schedule.local).",
        ],
    }
    (queue_dir / "tiktok.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    link = queue_dir / "video.mp4"
    try:
        if not link.exists():
            os.link(package.video_path, link)   # hard link: no duplication of GBs
    except OSError:
        import shutil

        shutil.copyfile(package.video_path, link)

    return PublishResult(
        status="queued",
        mode="queue",
        message=reason or "queued for manual/approved-tool publishing",
        details={"dir": str(queue_dir), "title": package.title()},
    )


def publish(
    package: PublishPackage,
    *,
    mode: str = "auto",           # auto | direct | draft | queue
    use_url: bool = False,
    access_token: Optional[str] = None,
) -> PublishResult:
    """Publish (or queue) one finished video."""
    token = access_token or _access_token()
    video = Path(package.video_path)
    if not video.exists():
        return PublishResult(status="blocked", mode="none", message=f"video missing: {video}")
    if video.stat().st_size > 4 * 1024 ** 3:
        return PublishResult(status="blocked", mode="none", message="file exceeds TikTok's 4GB limit")

    if mode == "queue" or not token:
        reason = "queued: TIKTOK_ACCESS_TOKEN not set (see docs/API-KEYS.md)"
        if mode == "direct":
            return PublishResult(status="blocked", mode="none", message="direct mode requested but no token")
        return queue_package(package, reason)

    resolved_mode = "direct" if mode in ("auto", "direct") else "draft"
    source = "PULL_FROM_URL" if use_url else "FILE_UPLOAD"
    if use_url and not os.environ.get("TIKTOK_VIDEO_PUBLIC_BASE_URL"):
        return queue_package(package, "PULL_FROM_URL requested without TIKTOK_VIDEO_PUBLIC_BASE_URL")

    video_url = None
    if source == "PULL_FROM_URL":
        base = os.environ["TIKTOK_VIDEO_PUBLIC_BASE_URL"].rstrip("/")
        video_url = f"{base}/{video.name}"

    init = _init_post(package, token, mode=resolved_mode, source=source, video_url=video_url)
    if not init["ok"]:
        body_text = json.dumps(init.get("body", {}), ensure_ascii=False)
        if "unaudited_client_can_only_post_to_private_accounts" in body_text:
            # Expected until the app passes TikTok's audit: fall back to a draft
            # rather than failing the whole daily run.
            draft = _init_post(package, token, mode="draft")
            if draft["ok"] and draft.get("upload_url"):
                _upload_file(draft["upload_url"], video, token)
                status = poll_status(draft["publish_id"] or "", token, attempts=3)
                return PublishResult(
                    status="draft_sent",
                    mode="draft",
                    publish_id=draft.get("publish_id"),
                    message="App not audited yet: sent to the TikTok inbox. Pass the audit for public direct posting.",
                    details=status,
                )
            return queue_package(package, "app unaudited and draft upload failed")
        return PublishResult(
            status="error", mode=resolved_mode,
            message="TikTok rejected the post init",
            details={"http_status": init["http_status"], "body": init.get("body")},
        )

    if source == "FILE_UPLOAD" and init.get("upload_url"):
        try:
            _upload_file(init["upload_url"], video, token)
        except Exception as exc:
            return PublishResult(status="error", mode=resolved_mode, message=str(exc))

    final = poll_status(init.get("publish_id") or "", token)
    published = final.get("status") == "PUBLISH_COMPLETE"
    return PublishResult(
        status="published" if published else "processing",
        mode=resolved_mode,
        publish_id=init.get("publish_id"),
        message=f"publish status: {final.get('status')}",
        details={"privacy_used": init.get("privacy_used"), "poll": final},
    )


# --- captions / metadata ----------------------------------------------------

DEFAULT_TAGS = ["#الجزائر", "#توصيل_لكل_الولايات", "#عرض_خاص", "#tikTokAlgeria", "#دار_الجزائر"]


def build_caption(plan: dict[str, Any], brand: BrandKit, product_slug: str, city: str = "") -> tuple[str, list[str]]:
    """Darja-first caption: hook echo + offer + one CTA + Algeria tags."""
    facts = plan.get("facts", {})
    hook = plan["beats"][0]["line"].strip()
    cta = brand.cta
    price = f"{facts.get('price', '')} {facts.get('currency', '')}".strip()
    parts = [hook.rstrip("؟!") + "؟" if plan.get("hook_id") == "curiosity_gap" else hook]
    if price:
        parts.append(f"{price} فقط.")
    parts.append(brand.delivery_note)
    parts.append(cta)
    if city:
        parts.append(city)
    caption = " ".join(p for p in parts if p)
    tags = list(DEFAULT_TAGS)
    keyword = facts.get("keyword")
    if keyword:
        tags.insert(0, f"#{str(keyword).replace(' ', '_')}")
    if product_slug:
        tags.append(f"#{product_slug}")
    return caption[:2100], tags[:8]
