"""save_playbook() and the playbook loaders must agree on UTF-8, whatever the OS locale."""

import pytest

import lib.playbook_generator as generator
from styles.playbook_loader import load_playbook


@pytest.mark.parametrize("mood", ["café — íntimo", "温暖"])
def test_saved_playbook_round_trips_non_ascii(tmp_path, monkeypatch, mood):
    monkeypatch.setattr(generator, "CUSTOM_STYLES_DIR", tmp_path)
    playbook = generator.generate_playbook("demo", {"mood": mood})

    path = generator.save_playbook(playbook)

    assert load_playbook(path.stem, tmp_path)["identity"]["mood"] == mood


def test_load_existing_playbook_matches_the_render_loader():
    assert generator.load_existing_playbook("anime-ghibli") == load_playbook("anime-ghibli")
