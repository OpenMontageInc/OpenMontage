"""Publishing: no token means a complete queue package, never a silent failure."""

from __future__ import annotations

import json

import pytest

from montage_dz import publish
from montage_dz.brand import BrandKit


@pytest.fixture()
def package(tmp_path, plan, brand):
    video = tmp_path / "final.mp4"
    video.write_bytes(b"\x00" * 2048)
    caption, tags = publish.build_caption(plan, brand, "speaker")
    return publish.PublishPackage(
        video_path=str(video),
        caption=caption,
        hashtags=tags,
        scheduled_utc="2026-12-11T20:00+00:00",
        variant_id="speaker-v1",
        product_slug="speaker",
        score=93.0,
    )


def test_caption_is_darja_and_carries_algeria_tags(package, brand):
    assert "الجزائر" in " ".join(package.hashtags)
    assert brand.cta in package.caption
    assert package.caption[:1] != " "


def test_title_includes_hashtags_and_respects_limit(package):
    assert "#" in package.title()
    assert len(package.title()) <= 2200


def test_missing_token_queues_a_complete_package(package, monkeypatch):
    monkeypatch.delenv("TIKTOK_ACCESS_TOKEN", raising=False)
    result = publish.publish(package)
    assert result.status == "queued"
    assert result.mode == "queue"
    queue_dir = publish.PUBLISH_DIR / "queue" / "speaker-v1"
    assert queue_dir.exists()
    meta = json.loads((queue_dir / "tiktok.json").read_text(encoding="utf-8"))
    assert meta["scheduled_utc"] == "2026-12-11T20:00+00:00"
    assert meta["title"]
    assert meta["how_to_post"]
    assert (queue_dir / "video.mp4").exists()


def test_direct_mode_without_token_blocks_instead_of_pretending(package, monkeypatch):
    monkeypatch.delenv("TIKTOK_ACCESS_TOKEN", raising=False)
    result = publish.publish(package, mode="direct")
    assert result.status == "blocked"


def test_missing_video_is_blocked(package):
    package.video_path = "/nonexistent/video.mp4"
    result = publish.publish(package)
    assert result.status == "blocked"


def test_expired_token_is_treated_as_missing(package, monkeypatch):
    monkeypatch.setenv("TIKTOK_ACCESS_TOKEN", "t")
    monkeypatch.setenv("TIKTOK_TOKEN_EXPIRES_AT", "2020-01-01T00:00:00+00:00")
    assert publish._access_token() is None


def test_ai_content_flag_defaults_on(package):
    # TikTok's is_aigc field must be set for AI-heavy creative.
    assert package.is_aigc is True
    assert package.privacy_level == "PUBLIC_TO_EVERYONE"


def test_pull_from_url_without_verified_base_queues(package, monkeypatch):
    monkeypatch.setenv("TIKTOK_ACCESS_TOKEN", "token")
    monkeypatch.delenv("TIKTOK_VIDEO_PUBLIC_BASE_URL", raising=False)
    result = publish.publish(package, mode="direct", use_url=True)
    assert result.status == "queued"
