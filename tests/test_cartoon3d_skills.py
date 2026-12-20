from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent.parent
C3D = ROOT / "skills" / "cartoon-3d"


def test_cartoon3d_knowledge_pack_complete():
    required = [
        "SKILL.md",
        "bible/characters.md",
        "bible/camera.md",
        "bible/environment.md",
        "bible/style.md",
        "presets/acting_presets.json",
        "presets/camera_recipes.json",
        "presets/vfx_recipes.json",
        "presets/REVIEW_RUBRIC.md",
        "references/STYLE_BIBLE.md",
        "references/ATTRIBUTIONS.md",
    ]
    for rel in required:
        p = C3D / rel
        assert p.is_file() and p.stat().st_size > 100, f"Missing or empty: {rel}"


def test_presets_valid_json_and_attributions_present():
    for name in ("acting_presets.json", "camera_recipes.json", "vfx_recipes.json"):
        data = json.loads((C3D / "presets" / name).read_text(encoding="utf-8"))
        assert isinstance(data, dict) and len(data) >= 4
    attr = (C3D / "references" / "ATTRIBUTIONS.md").read_text(encoding="utf-8")
    for token in (
        "fahniazz/claude-shorts-skills",
        "mromidev/claude-animated-shorts",
        "Vincentwei1021/video-shotcraft",
        "MIT",
        "Apache-2.0",
    ):
        assert token in attr
    # Ensure zero private reference images were copied into skills/cartoon-3d
    images = [p for p in C3D.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
    assert images == [], f"Unexpected vendored images: {images}"


def test_storytelling_directors_reference_storyshort3d():
    for name in (
        "scene-plan-director.md",
        "assets-director.md",
        "edit-director.md",
        "compose-director.md",
    ):
        text = (ROOT / "skills" / "pipelines" / "storytelling-shorts" / name).read_text(
            encoding="utf-8"
        )
        assert "StoryShort3D" in text or "story_spec.json" in text, (
            f"{name} missing StoryShort3D guidance"
        )
