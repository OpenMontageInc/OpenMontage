from pathlib import Path
from dotenv import dotenv_values
from schemas.artifacts import validate_artifact

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_root_agent_docs_synced_with_karpathy_and_dual_language_rules() -> None:
    for rel in ("CLAUDE.md", "AGENTS.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for token in (
            "AGENT_GUIDE.md",
            "Think Before Coding",
            "Simplicity First",
            "Surgical Changes",
            "Goal-Driven Execution",
            "Trivial Tasks Exemption",
            "storytelling-shorts",
            "cartoon3d-composer/",
            "muse2api",
        ):
            assert token in text, f"{rel} missing {token!r}"
    for rel in ("CODEX.md", "COPILOT.md", "CURSOR.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "AGENT_GUIDE.md" in text
        assert "openmontage-cooking" in text


def test_env_example_declares_blank_voicestudio_keys() -> None:
    values = dotenv_values(REPO_ROOT / ".env.example")
    for key in (
        "VOICESTUDIO_BASE_URL",
        "VOICESTUDIO_MODEL",
        "VOICESTUDIO_VOICE_VI",
        "VOICESTUDIO_NUM_STEP",
        "VOICESTUDIO_VOICES_DIR",
        "VOICESTUDIO_TIMEOUT_SEC",
    ):
        assert key in values, f".env.example missing {key}"
        assert values[key] in (None, ""), f".env.example key {key} must be blank"


def test_decision_log_accepts_phase2_categories() -> None:
    for category, subject in (
        ("hook_selection", "Hook 3 giây đầu"),
        ("visual_mode_selection", "Storytelling visual mode"),
        ("title_selection", "YouTube title"),
    ):
        validate_artifact("decision_log", {
            "version": "1.0",
            "project_id": "phase2-test",
            "decisions": [{
                "decision_id": f"d-{category}",
                "stage": "idea",
                "category": category,
                "subject": subject,
                "options_considered": [{"option_id": "a", "label": "A", "score": 1.0, "reason": "best"}],
                "selected": "a",
                "reason": "chosen",
            }],
        })
