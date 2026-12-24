"""Tests for the MiniMax H3-Base prompt builder and validator."""

from __future__ import annotations

import pytest

from tools.video.minimax_h3_prompt import (
    H3PromptError,
    MiniMaxH3Prompt,
    build_h3_prompt,
    h3_prompt_warnings,
    validate_h3_prompt,
)


def _valid_prompt() -> str:
    return build_h3_prompt(
        idea="a red panda stepping along a mossy log in a misty forest",
        duration=5,
    )


def test_build_from_idea_produces_official_three_field_prompt():
    prompt = _valid_prompt()

    assert prompt.startswith("integrated_multimodal_description: [Shot 1] ")
    assert "Live-action, cinematic," in prompt
    assert "\n\noverall_soundscape: " in prompt
    assert "\n\nnon_diegetic_music: N/A" in prompt
    assert validate_h3_prompt(prompt, duration=5) == []
    shot_one = prompt.split("overall_soundscape:")[0]
    assert "At 00:" not in shot_one


def test_build_from_script_sections_uses_cut_timestamps_and_voiceover():
    script = {
        "version": "1.0",
        "title": "Bakery",
        "total_duration_seconds": 10,
        "sections": [
            {
                "id": "s1",
                "text": "First line here.",
                "start_seconds": 0,
                "end_seconds": 5,
                "speaker_directions": "A warm female narrator",
            },
            {
                "id": "s2",
                "text": "Second line here.",
                "start_seconds": 5,
                "end_seconds": 10,
            },
        ],
    }

    prompt = build_h3_prompt(script=script, duration=10)

    assert "[Shot 1]" in prompt
    assert "[Shot 2] At 00:05.000, the camera cuts to" in prompt
    assert (
        "A warm female narrator (S1) says in an off-screen voiceover: "
        "<d>[English] First line here.</d>"
        in prompt
    )
    assert "while the lips of any on-screen character remain completely closed." in prompt
    assert "<d>[English] Second line here.</d>" in prompt
    assert "(S1)" in prompt.split("<d>[English] Second line here.</d>")[0]
    assert validate_h3_prompt(prompt, duration=10) == []


def test_build_from_scene_plan_with_script_keeps_speaker_ids_stable():
    scene_plan = {
        "version": "1.0",
        "scenes": [
            {
                "id": "sc1",
                "type": "generated",
                "description": "A wide shot of a morning market",
                "start_seconds": 0,
                "end_seconds": 4,
                "script_section_id": "sec1",
                "character_actions": [
                    {
                        "character_id": "maria",
                        "action_sequence": ["waves"],
                        "dialogue": "Buenos días.",
                    }
                ],
            },
            {
                "id": "sc2",
                "type": "generated",
                "description": "A close-up of fresh bread on the counter",
                "start_seconds": 4,
                "end_seconds": 8,
                "script_section_id": "sec2",
                "character_actions": [
                    {
                        "character_id": "maria",
                        "action_sequence": ["smiles"],
                        "dialogue": "Pan caliente.",
                    }
                ],
            },
        ],
    }
    script = {
        "version": "1.0",
        "title": "Market",
        "total_duration_seconds": 8,
        "sections": [
            {"id": "sec1", "text": "Morning starts early.", "start_seconds": 0, "end_seconds": 4},
            {"id": "sec2", "text": "The bread is ready.", "start_seconds": 4, "end_seconds": 8},
        ],
    }

    prompt = build_h3_prompt(
        scene_plan=scene_plan,
        script=script,
        duration=8,
        language="Spanish",
    )

    assert "[Shot 2] At 00:04.000, the camera cuts to" in prompt
    assert "<d>[Spanish] Buenos días.</d>" in prompt
    assert "<d>[Spanish] Pan caliente.</d>" in prompt
    assert "The on-screen character (maria) (S1)" in prompt
    assert prompt.count("(S1)") >= 2
    assert "(S2)" in prompt
    assert validate_h3_prompt(prompt, duration=8) == []


def test_build_converts_viral_timecode_template_into_shot_blocks():
    raw = (
        "Cinematic action trailer.\n"
        "[0s-1s] A runner leaps across a rooftop.\n"
        "[1s-2.5s] The runner lands and rolls.\n"
        "Audio: wind and distant traffic.\n"
        "Negative prompt: blurry, watermark"
    )

    prompt = build_h3_prompt(idea=raw, duration=5)

    assert "[0s-1s]" not in prompt
    assert "[1s-2.5s]" not in prompt
    assert "[Shot 1]" in prompt
    assert "[Shot 2] At 00:01.000, the camera cuts to" in prompt
    assert "overall_soundscape: wind and distant traffic." in prompt
    assert "blurry" not in prompt
    assert validate_h3_prompt(prompt, duration=5) == []


def test_alignment_instructions_for_reference_modes():
    i2va = build_h3_prompt(
        idea="a woman looks out of a train window",
        duration=5,
        alignment_mode="i2va",
    )
    assert i2va.startswith(
        "For the target video, at 0.00 seconds into the target video, "
        "<Picture 1> (from [Shot 1]) is fully referenced.\n\n"
        "integrated_multimodal_description:"
    )
    assert validate_h3_prompt(i2va, duration=5) == []

    shots = [
        {"description": "A cyclist holds an umbrella.", "start_seconds": 0},
        {"description": "The umbrella opens in the rain.", "start_seconds": 4},
    ]
    fl2va = build_h3_prompt(
        shots=shots,
        duration=8,
        alignment_mode="fl2va",
    )
    assert fl2va.startswith("How the reference pictures align with the target video")
    assert "Picture 2 (from [Shot 2]) aligns with the 8.00-second mark" in fl2va
    assert validate_h3_prompt(fl2va, duration=8) == []

    l2va = build_h3_prompt(
        idea="a glass tips off the table and shatters",
        duration=6,
        alignment_mode="l2va",
    )
    assert "<Picture 1> (from [Shot 1]) aligns with the 6.00-second mark" in l2va
    assert validate_h3_prompt(l2va, duration=6) == []

    ref2va = build_h3_prompt(
        idea="<Picture 1> walks through the market as <Audio 1> plays",
        duration=5,
        alignment_mode="ref2va",
    )
    assert ref2va.startswith("integrated_multimodal_description:")
    assert validate_h3_prompt(ref2va, duration=5) == []


def test_formatted_prompt_is_validated_and_reused():
    official = (
        "integrated_multimodal_description: [Shot 1] Live-action, cinematic, "
        "a medium-wide shot frames a baker opening the shutters. The "
        "middle-aged baker (S1) says: <d>[English] First batch.</d>\n\n"
        "overall_soundscape: Wooden shutters scrape open over a quiet street.\n\n"
        "non_diegetic_music: Soft acoustic guitar at a moderate tempo."
    )

    assert build_h3_prompt(official, duration=5) == official

    with pytest.raises(H3PromptError) as exc:
        build_h3_prompt(
            official.replace("[Shot 1]", "[Shot 1] At 00:00.000,"), duration=5
        )
    assert any("[Shot 1]" in error for error in exc.value.errors)


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        (
            "integrated_multimodal_description: [Shot 1] At 00:00.000, the camera "
            "cuts to a room.\n\noverall_soundscape: Rain.\n\nnon_diegetic_music: N/A",
            "[Shot 1] must not carry a timestamp",
        ),
        (
            "integrated_multimodal_description: [Shot 1] [0s-2s] A room.\n\n"
            "overall_soundscape: Rain.\n\nnon_diegetic_music: N/A",
            "timecode",
        ),
        (
            "integrated_multimodal_description: [Shot 1] A room.\n\n"
            "overall_soundscape: Rain.\n\nnon_diegetic_music: N/A\n\n"
            "Negative prompt: blurry, watermark",
            "negative prompt",
        ),
        (
            "integrated_multimodal_description: [Shot 1] A room.\n\n"
            "non_diegetic_music: N/A",
            "missing required field 'overall_soundscape:'",
        ),
        (
            "integrated_multimodal_description: [Shot 1] A man speaks: "
            "<d>[English] Hello.</d>\n\noverall_soundscape: Rain.\n\n"
            "non_diegetic_music: N/A",
            "speaker ID",
        ),
        (
            "integrated_multimodal_description: [Shot 1] The man (S1) says: "
            "<d>Hello.</d>\n\noverall_soundscape: Rain.\n\n"
            "non_diegetic_music: N/A",
            "language tag",
        ),
        (
            "integrated_multimodal_description: [Shot 1] A room. [Shot 2] At "
            "00:03.000, the camera cuts to a door. [Shot 3] At 00:02.000, the "
            "camera cuts to a window.\n\noverall_soundscape: Rain.\n\n"
            "non_diegetic_music: N/A",
            "strictly greater",
        ),
        (
            "integrated_multimodal_description: [Shot 1] A room. [Shot 2] At "
            "00:06.000, the camera cuts to a door.\n\noverall_soundscape: Rain.\n\n"
            "non_diegetic_music: N/A",
            "must fall within",
        ),
        (
            "integrated_multimodal_description: [Shot 1] A room.\n\n"
            "overall_soundscape: One. Two. Three. Four. Five.\n\n"
            "non_diegetic_music: N/A",
            "1-4 sentences",
        ),
        (
            "integrated_multimodal_description: [Shot 1] A room.\n\n"
            "overall_soundscape: One. Two. Three. Four.\n\n"
            "non_diegetic_music: One. Two. Three. Four.",
            "1-3 sentences",
        ),
        (
            "integrated_multimodal_description: [Shot 1] A room.\n\n"
            "overall_soundscape: A man says <d>[English] Hi.</d>\n\n"
            "non_diegetic_music: N/A",
            "dialogue belongs in integrated_multimodal_description",
        ),
    ],
)
def test_validation_rejects_bad_prompt_shapes(prompt, expected):
    errors = validate_h3_prompt(prompt, duration=5)
    assert errors, "expected validation to fail"
    assert any(expected in error for error in errors), errors


def test_dialogue_density_warns_over_guide_limit():
    prompt = (
        "integrated_multimodal_description: [Shot 1] The woman (S1) says: "
        "<d>[English] One. Two. Three.</d>\n\n"
        "overall_soundscape: Rain.\n\nnon_diegetic_music: N/A"
    )
    assert validate_h3_prompt(prompt, duration=5) == []
    warnings = h3_prompt_warnings(prompt, duration=5)
    assert any("1-2 sentences per 5s" in warning for warning in warnings)


def test_tool_builds_and_validates():
    tool = MiniMaxH3Prompt()
    built = tool.execute(
        {"mode": "build", "idea": "a lantern flickers in a dark corridor", "duration": 5}
    )
    assert built.success, built.error
    assert built.data["valid"] is True
    assert built.data["prompt"].startswith("integrated_multimodal_description:")

    invalid = tool.execute({"mode": "validate", "prompt": "just a vague idea"})
    assert not invalid.success
    assert invalid.data["valid"] is False
    assert invalid.data["errors"]


def test_ref2va_six_section_prompt_uses_reference_roles():
    from tools.video.minimax_h3_prompt import has_ref_fields, references_for_refs

    refs = references_for_refs(
        "flf2v", [{"kind": "picture"}, {"kind": "picture"}]
    )
    assert [ref["role"] for ref in refs] == ["first_frame", "last_frame"]
    prompt = build_h3_prompt(
        idea="<Picture 1> runs toward <Picture 2> in the rain",
        duration=5,
        alignment_mode="ref2va",
        references=refs,
    )
    assert has_ref_fields(prompt)
    assert prompt.startswith(
        "subject_definitions:\n<Picture 1> is the first frame for the target video."
    )
    assert "<Picture 2> is the last frame for the target video." in prompt
    assert "retention_analysis:" in prompt
    assert "detailed_description:\n[Shot 1]" in prompt
    assert validate_h3_prompt(prompt, duration=5) == []


def test_ref2va_adds_definition_for_reference_cited_only_in_description():
    refs = [{"kind": "picture", "role": "reference_image"}]
    prompt = build_h3_prompt(
        idea="<Picture 1> and <Audio 1> share the same room",
        duration=5,
        alignment_mode="ref2va",
        references=refs,
    )
    assert "<Picture 1> is the identity and appearance reference" in prompt
    assert "<Audio 1> is an identity and appearance reference" in prompt
    assert validate_h3_prompt(prompt, duration=5) == []


def test_ref2va_validation_rejects_undefined_reference_and_wrong_order():
    base = (
        "subject_definitions:\n<Picture 1> is the first frame for the target video."
        "\n\nsummary:\nA clip.\n\nretention_analysis:\nKeep <Picture 1>."
        "\n\ndetailed_description:\n[Shot 1] <Picture 2> waves."
        "\n\noverall_soundscape: Rain.\n\nnon_diegetic_music: N/A"
    )
    errors = validate_h3_prompt(base, duration=5)
    assert any("<Picture 2> has no definition" in error for error in errors)

    reordered = base.replace(
        "subject_definitions:\n<Picture 1> is the first frame for the target video.",
        "detailed_description:\n[Shot 1] A room.",
    ).replace(
        "\n\ndetailed_description:\n[Shot 1] <Picture 2> waves.",
        "\n\nsubject_definitions:\n<Picture 1> is the first frame.",
    )
    errors = validate_h3_prompt(reordered, duration=5)
    assert any("ref2va fields must appear in order" in error for error in errors)


def test_hosted_helpers_never_call_without_api_key(monkeypatch):
    from tools.video.minimax_h3_prompt import context_ir, regenerate_2k

    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    called = []
    monkeypatch.setattr(
        "requests.request", lambda *args, **kwargs: called.append((args, kwargs))
    )
    with pytest.raises(H3PromptError, match="MINIMAX_API_KEY"):
        context_ir("a woman waves")
    with pytest.raises(H3PromptError, match="MINIMAX_API_KEY"):
        regenerate_2k(b"video", "a woman waves")
    assert called == []


def test_context_ir_sends_official_payload_and_polls(monkeypatch):
    from tools.video.minimax_h3_prompt import context_ir

    monkeypatch.setenv("MINIMAX_API_KEY", "test-key")
    official = (
        "integrated_multimodal_description: [Shot 1] A woman waves at a ferry."
        "\n\noverall_soundscape: Ferry horn and water.\n\nnon_diegetic_music: N/A"
    )
    replies = iter(
        [
            {"task_id": "t1"},
            {"task": {"status": "running"}},
            {"task": {"status": "success", "content": {"prompt": official}}},
        ]
    )
    seen = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return next(replies)

    def fake_request(method, url, json=None, headers=None, timeout=None):
        seen.append((method, url, json, headers))
        return Response()

    monkeypatch.setattr("requests.request", fake_request)
    refs = [
        {"kind": "picture", "role": "first_frame", "url": "https://example.test/a.png"}
    ]
    result = context_ir("a woman waves", duration=5, references=refs, poll_interval_s=0)

    assert result["prompt"] == official
    assert result["task_id"] == "t1"
    assert seen[0][0] == "POST" and seen[0][1].endswith("/v2/h3_context_ir")
    assert seen[0][2]["model"] == "MiniMax-H3"
    assert seen[0][2]["content"][0] == {"type": "text", "text": "a woman waves"}
    assert seen[0][2]["content"][1] == {
        "type": "image_url",
        "image_url": {"url": "https://example.test/a.png"},
        "role": "first_frame",
    }
    assert seen[0][3]["Authorization"] == "Bearer test-key"
    assert seen[1][0] == "GET" and seen[1][1].endswith("/v2/query/video_generation/t1")


def test_regenerate_2k_payload_and_call(monkeypatch):
    from tools.video.minimax_h3_prompt import regenerate_2k, regenerate_2k_payload

    payload = regenerate_2k_payload("the official prompt", b"abc")
    assert payload["resolution"] == "2K"
    assert payload["content"][1]["role"] == "base_video"
    assert payload["content"][1]["video_url"]["url"].startswith(
        "data:video/mp4;base64,"
    )

    calls = []

    def fake_call(method, path, payload=None, timeout_s=30.0):
        calls.append((method, path, payload))
        if method == "POST":
            return {"task_id": "t2"}
        return {"task": {"status": "success", "content": {"url": "https://example.test/2k.mp4"}}}

    monkeypatch.setattr("tools.video.minimax_h3_prompt._minimax_call", fake_call)
    result = regenerate_2k(b"abc", "prompt", poll_interval_s=0)
    assert result["url"] == "https://example.test/2k.mp4"
    assert calls[0][1] == "/v2/video_regeneration"
    assert calls[1][1] == "/v2/query/video_generation/t2"


def test_prepare_h3_prompt_hosted_fallback_and_structured(monkeypatch):
    from tools.video.minimax_h3_prompt import prepare_h3_prompt

    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    local = prepare_h3_prompt("a lantern flickers", duration_s=5)
    assert local["source"] == "local"
    assert local["prompt"].startswith("integrated_multimodal_description:")

    monkeypatch.setenv("MINIMAX_API_KEY", "test-key")
    called = []

    def fake_context_ir(prompt, **kwargs):
        called.append(prompt)
        return {
            "prompt": (
                "integrated_multimodal_description: [Shot 1] A lantern flickers "
                "in a dark corridor.\n\noverall_soundscape: Wind.\n\n"
                "non_diegetic_music: N/A"
            ),
            "task_id": "t3",
        }

    monkeypatch.setattr(
        "tools.video.minimax_h3_prompt.context_ir", fake_context_ir
    )
    hosted = prepare_h3_prompt("a lantern flickers", duration_s=5)
    assert hosted["source"] == "context_ir"
    assert "A lantern flickers in a dark corridor." in hosted["prompt"]

    called.clear()
    script = {
        "sections": [
            {
                "id": "s1",
                "text": "Hello.",
                "start_seconds": 0,
                "end_seconds": 5,
                "visual": "A baker opens the shutters.",
            }
        ]
    }
    structured = prepare_h3_prompt("ignored", script=script, duration_s=5)
    assert structured["source"] == "local"
    assert called == []

    def failing_context_ir(*args, **kwargs):
        raise H3PromptError("boom")

    monkeypatch.setattr(
        "tools.video.minimax_h3_prompt.context_ir", failing_context_ir
    )
    fallback = prepare_h3_prompt("a lantern flickers", duration_s=5)
    assert fallback["source"] == "local"
    assert fallback["prompt"].startswith("integrated_multimodal_description:")
    assert validate_h3_prompt(fallback["prompt"], duration=5) == []
