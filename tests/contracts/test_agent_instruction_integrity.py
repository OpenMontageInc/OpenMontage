from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def _read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_music_plans_discover_all_music_capabilities() -> None:
    instruction_files = [
        "AGENT_GUIDE.md",
        "skills/pipelines/cinematic/idea-director.md",
        "skills/pipelines/cinematic/proposal-director.md",
        "skills/pipelines/documentary-montage/idea-director.md",
        "skills/pipelines/explainer/proposal-director.md",
    ]

    for relative_path in instruction_files:
        text = _read(relative_path)
        for capability in ("music_library", "music_search", "music_generation"):
            assert f'get_by_capability("{capability}")' in text, (
                f"{relative_path} omits the {capability!r} music source"
            )


def test_explainer_directors_do_not_reference_fictitious_submit_functions() -> None:
    for stage in ("idea", "script", "scene"):
        text = _read(f"skills/pipelines/explainer/{stage}-director.md")
        assert "handle_explainer_" not in text


def test_video_reference_analyst_step4_does_not_default_runtime_or_tts() -> None:
    """Issue #1077: Step 4 must not default composition to Remotion or TTS to Chirp3-HD."""
    text = _read("skills/meta/video-reference-analyst.md")
    start = text.index("### Step 4: Creative Proposals")
    end = text.index("### Step 4b:")
    step4 = text[start:end]

    assert "default when available" not in text
    assert "Default recommendation" not in text

    composition_line = next(
        line for line in step4.splitlines() if line.startswith("- Composition:")
    )
    assert "Remotion" in composition_line
    assert "HyperFrames" in composition_line
    assert "FFmpeg" not in composition_line
    assert "tradeoff" in composition_line
    assert "recommendation" in composition_line
    assert "user chooses" in composition_line
    assert "only one is available" in composition_line

    tts_block = step4.split("- TTS provider:", 1)[1].split("- Music:", 1)[0]
    assert "preflight" in tts_block.lower()
    assert "configured" in tts_block.lower()
    assert "hardcode a provider" in tts_block.lower()
    assert "Chirp3-HD" not in tts_block
    assert "Google Chirp3" not in tts_block


def test_bfl_api_skill_no_secret_echoing_or_chat_credentials() -> None:
    bfl_skill_files = [
        ".agents/skills/bfl-api/SKILL.md",
        ".claude/skills/bfl-api/SKILL.md",
        ".agents/skills/bfl-api/references/api-key-setup.md",
        ".claude/skills/bfl-api/references/api-key-setup.md",
    ]

    for relative_path in bfl_skill_files:
        text = _read(relative_path)
        assert "echo $BFL_API_KEY" not in text, f"{relative_path} echoes $BFL_API_KEY"
        assert "Paste it here" not in text, f"{relative_path} requests raw API key in chat"
        assert "ask the user" not in text.lower() or "paste" not in text.lower(), f"{relative_path} asks for key paste in chat"
        for line in text.splitlines():
            if "grep" in line and "BFL_API_KEY" in line and ".env" in line:
                assert "grep -q" in line or "$(grep" in line, (
                    f"{relative_path} prints BFL_API_KEY from .env: {line.strip()}"
                )

