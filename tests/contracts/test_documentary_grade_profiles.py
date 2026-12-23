"""The documentary-montage grade names must be profiles `color_grade` can run (#575).

The edit director writes `metadata.grade_profile` and the compose director maps
it to a grade. Both named looks (`warm_film_100`, ...) that no tool defines, so
the documented grade failed and the mixed-era corpus shipped un-graded.
"""

from pathlib import Path
import re

from tools.enhancement.color_grade import PROFILES, ColorGrade

SKILLS = Path(__file__).resolve().parents[2] / "skills/pipelines/documentary-montage"


def test_compose_director_offers_only_real_profiles():
    text = (SKILLS / "compose-director.md").read_text(encoding="utf-8")
    section = text.split("### 3. ", 1)[1].split("\n### ", 1)[0]
    offered = re.findall(r"^\| `(\w+)` \|", section, re.M)
    assert offered, "no profile table found; did the section move?"
    assert set(offered) <= set(PROFILES)


def test_documented_examples_use_real_profiles():
    for name in ("edit-director.md", "compose-director.md"):
        text = (SKILLS / name).read_text(encoding="utf-8")
        used = re.findall(r'"(?:grade_profile|profile|lut)": "(\w+)"', text)
        assert used, f"{name} no longer shows a grade example"
        assert set(used) <= set(PROFILES), name


def test_unknown_profile_error_lists_the_real_ones(tmp_path):
    clip = tmp_path / "body.mp4"
    clip.write_bytes(b"x")
    result = ColorGrade().execute({"input_path": str(clip), "profile": "warm_film_100"})
    assert not result.success
    assert "warm_film_100" in result.error
    assert all(name in result.error for name in PROFILES)
