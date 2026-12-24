"""HeyGen Avatar 6 on POST /v3/videos, checked against developers.heygen.com (2026-12-15).

Offline: every HeyGen call is mocked.
"""

import pytest

import tools.avatar.heygen_avatar as module
from tools.avatar.heygen_avatar import HeyGenAvatar

BASE = {"avatar_id": "look", "script": "Hello", "voice_id": "voice"}


def _payload(**extra):
    return HeyGenAvatar.build_payload({**BASE, **extra})


@pytest.mark.parametrize("engine", ["heygen-avatar-6", "heygen-avatar-6-turbo"])
def test_avatar_6_engine_config(engine):
    payload = _payload(
        engine=engine,
        resolution="2k",
        motion_expressiveness="less",
        reference_look_id="twin",
        service_tier="fast",
        motion_prompt="Small open-handed gestures",
    )
    assert payload["engine"] == {
        "type": engine,
        "motion_expressiveness": "less",
        "reference_look_id": "twin",
    }
    assert payload["resolution"] == "2k"
    assert payload["service_tier"] == "fast"
    assert payload["motion_prompt"] == "Small open-handed gestures"
    # HeyGen rejects unknown top-level fields (additionalProperties: false).
    assert "reference_look_id" not in payload
    assert "motion_expressiveness" not in payload
    assert "expressiveness" not in payload


def test_avatar_6_defaults_to_1080p_and_omits_unset_options():
    payload = _payload(engine="heygen-avatar-6")
    assert payload["engine"] == {"type": "heygen-avatar-6"}
    assert payload["resolution"] == "1080p"
    assert "service_tier" not in payload


@pytest.mark.parametrize("resolution", ["720p", "4k"])
def test_avatar_6_rejects_unsupported_resolutions(resolution):
    with pytest.raises(ValueError, match="1080p or 2k"):
        _payload(engine="heygen-avatar-6", resolution=resolution)


@pytest.mark.parametrize(
    "extra, message",
    [
        ({"resolution": "2k"}, "2k resolution requires Avatar 6"),
        ({"motion_expressiveness": "less"}, "motion_expressiveness requires Avatar 6"),
        ({"service_tier": "fast"}, "service_tier=fast requires Avatar 6"),
    ],
)
@pytest.mark.parametrize("engine", ["avatar_v", "avatar_iv"])
def test_avatar_6_only_options_are_rejected_on_other_engines(engine, extra, message):
    with pytest.raises(ValueError, match=message):
        _payload(engine=engine, **extra)


def test_avatar_v_reference_look_goes_inside_engine():
    payload = _payload(reference_look_id="twin")
    assert payload["engine"] == {"type": "avatar_v", "reference_look_id": "twin"}
    assert "reference_look_id" not in payload


def test_reference_look_is_rejected_on_avatar_iv():
    with pytest.raises(ValueError, match="Avatar V or Avatar 6"):
        _payload(engine="avatar_iv", reference_look_id="twin")


@pytest.mark.parametrize("engine", ["avatar_v", "avatar_iv", "heygen-avatar-6"])
def test_engine_is_always_explicit(engine):
    # HeyGen's omitted-engine default changes to Avatar 6 on 2027-01-01.
    assert _payload(engine=engine)["engine"]["type"] == engine
    assert _payload()["engine"]["type"] == "avatar_v"


def _mock(monkeypatch, look, reference=None):
    monkeypatch.setenv("HEYGEN_API_KEY", "test")
    calls = []

    def request(method, url, **kw):
        calls.append((method, url, kw))
        if url.endswith("/avatars/looks/look"):
            return {"data": look}
        if url.endswith("/avatars/looks/twin"):
            return {"data": reference or {}}
        if method == "POST":
            return {"data": {"video_id": "v6"}}
        return {
            "data": {
                "status": "completed",
                "video_url": "data:video/mp4;base64,dmlkZW8=",
                "duration": 3.2,
            }
        }

    monkeypatch.setattr(module, "request_json", request)
    return calls


def test_avatar_6_photo_look_generates_and_resumes(monkeypatch, tmp_path):
    calls = _mock(
        monkeypatch,
        {
            "avatar_type": "photo_avatar",
            "supported_api_engines": ["avatar_iv", "heygen-avatar-6", "heygen-avatar-6-turbo"],
        },
    )
    result = HeyGenAvatar().execute(
        {
            **BASE,
            "engine": "heygen-avatar-6-turbo",
            "resolution": "2k",
            "output_path": str(tmp_path / "a6.mp4"),
        }
    )
    assert result.success, result.error
    post = [c for c in calls if c[0] == "POST"]
    assert len(post) == 1 and post[0][1].endswith("/v3/videos")
    assert post[0][2]["json"]["engine"] == {"type": "heygen-avatar-6-turbo"}
    assert result.model == "heygen-avatar-6-turbo"
    assert result.cost_usd is None and result.data["cost_status"] == "unquoted"

    again = HeyGenAvatar().execute(
        {"resume_job": result.data["resume_job"], "output_path": str(tmp_path / "b.mp4")}
    )
    assert again.success, again.error
    assert sum(c[0] == "POST" for c in calls) == 1


def test_avatar_6_ineligible_look_never_posts(monkeypatch, tmp_path):
    calls = _mock(
        monkeypatch,
        {"avatar_type": "photo_avatar", "supported_api_engines": ["avatar_iv"]},
    )
    result = HeyGenAvatar().execute(
        {**BASE, "engine": "heygen-avatar-6", "output_path": str(tmp_path / "x.mp4")}
    )
    assert not result.success
    assert "does not support heygen-avatar-6" in result.error
    assert not any(c[0] == "POST" for c in calls)


def test_avatar_6_reference_must_be_twin_in_same_group(monkeypatch, tmp_path):
    look = {
        "avatar_type": "video_avatar",
        "group_id": "g1",
        "supported_api_engines": ["heygen-avatar-6"],
    }
    calls = _mock(monkeypatch, look, {"avatar_type": "digital_twin", "group_id": "g2"})
    inputs = {
        **BASE,
        "engine": "heygen-avatar-6",
        "reference_look_id": "twin",
        "output_path": str(tmp_path / "x.mp4"),
    }
    rejected = HeyGenAvatar().execute(inputs)
    assert not rejected.success and "same verified avatar group" in rejected.error
    assert not any(c[0] == "POST" for c in calls)

    calls = _mock(monkeypatch, look, {"avatar_type": "digital_twin", "group_id": "g1"})
    result = HeyGenAvatar().execute(inputs)
    assert result.success, result.error
    body = next(c[2]["json"] for c in calls if c[0] == "POST")
    assert body["engine"] == {"type": "heygen-avatar-6", "reference_look_id": "twin"}


def test_cost_needs_a_quote():
    from tools.provider_pricing import PriceQuoteRequired

    with pytest.raises(PriceQuoteRequired):
        HeyGenAvatar().estimate_cost({**BASE, "engine": "heygen-avatar-6"})
