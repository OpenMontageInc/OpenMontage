"""Regression test for check_scene_variation consecutive-run counting.

The "consecutive same-size shots" check summed every equal adjacent pair across
the whole plan instead of measuring the longest actual run, so an editorially
varied plan of separate 2-shot groups (wide,wide,cu,cu,med,med) falsely tripped
a "3 consecutive same-size shots" violation.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from lib.variation_checker import check_scene_variation  # noqa: E402


def _scenes(sizes):
    return [{"shot_language": {"shot_size": s}} for s in sizes]


def test_non_consecutive_same_size_pairs_do_not_trip_run_check():
    # Three separate 2-shot groups — longest run is 2, not 3.
    res = check_scene_variation(_scenes(["wide", "wide", "cu", "cu", "medium", "medium"]))
    assert not any("consecutive same-size" in v for v in res["violations"])


def test_true_run_of_three_is_flagged():
    res = check_scene_variation(_scenes(["wide", "wide", "wide", "cu", "medium"]))
    assert any("3 consecutive same-size" in v for v in res["violations"])


def test_unspecified_shots_do_not_form_a_run():
    res = check_scene_variation(
        _scenes(["unspecified", "unspecified", "unspecified", "unspecified"])
    )
    assert not any("consecutive same-size" in v for v in res["violations"])


def test_hero_matching_both_neighbors_is_flagged_once():
    scenes = [
        {"id": "s1", "shot_language": {"shot_size": "wide"}},
        {"id": "s2", "hero_moment": True, "shot_language": {"shot_size": "wide"}},
        {"id": "s3", "shot_language": {"shot_size": "wide"}},
    ]
    res = check_scene_variation(scenes)
    hero_violations = [v for v in res["violations"] if "Hero scene 's2'" in v]
    assert len(hero_violations) == 1


def test_duplicate_hero_scene_dicts_check_each_position():
    hero_a = {"id": "hero", "hero_moment": True, "shot_language": {"shot_size": "wide"}}
    hero_b = {"id": "hero", "hero_moment": True, "shot_language": {"shot_size": "wide"}}
    scenes = [
        {"id": "s1", "shot_language": {"shot_size": "cu"}},
        hero_a,
        {"id": "s3", "shot_language": {"shot_size": "medium"}},
        hero_b,
        {"id": "s5", "shot_language": {"shot_size": "wide"}},
    ]
    res = check_scene_variation(scenes)
    hero_violations = [v for v in res["violations"] if "Hero scene 'hero'" in v]
    assert len(hero_violations) == 1


def test_hero_with_unspecified_shot_size_not_flagged_as_matching_neighbor():
    scenes = [
        {"id": "s1", "shot_language": {"shot_size": "unspecified"}},
        {"id": "s2", "hero_moment": True, "shot_language": {"shot_size": "unspecified"}},
        {"id": "s3", "shot_language": {"shot_size": "cu"}},
    ]
    res = check_scene_variation(scenes)
    assert not any("same shot size as neighbor" in v for v in res["violations"])


def test_explicit_null_fields_do_not_crash():
    scenes = [
        {"id": "s1", "shot_language": None, "description": None},
        {"id": "s2", "hero_moment": True, "shot_language": {"shot_size": None, "camera_movement": None}},
        {"id": "s3", "shot_language": {"shot_size": None}, "description": "rain-slicked street"},
        {"id": "s4", "shot_language": {"shot_size": "cu", "camera_movement": "dolly_in", "lighting_key": "low_key"}},
    ]
    res = check_scene_variation(scenes)
    assert any("Shot size 'unspecified' used in 3/4 scenes" in v for v in res["violations"])
    assert any("3/4 scenes are static or unspecified movement" in v for v in res["violations"])
    assert not any("same shot size as neighbor" in v for v in res["violations"])
