"""The validator accepts the asset sources that the Remotion composer can load."""
import json

import pytest

from tools.analysis.composition_validator import CompositionValidator


def _validate(tmp_path, **composition):
    path = tmp_path / "composition.json"
    path.write_text(json.dumps(composition), encoding="utf-8")
    return CompositionValidator().execute({
        "composition_path": str(path), "assets_root": str(tmp_path),
    })


def _cut(**fields):
    return {"id": "a", "in_seconds": 0, "out_seconds": 3, **fields}


@pytest.mark.parametrize("source", ["https://example.com/clip.mp4", "data:image/png;base64,AAAA"])
def test_remote_sources_are_not_missing_files(tmp_path, source):
    result = _validate(
        tmp_path,
        cuts=[_cut(source=source), _cut(id="b", backgroundImage=source)],
        audio={"narration": {"src": source}, "music": {"src": source}},
    )
    assert result.success, result.error


def test_file_urls_point_to_the_file(tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.touch()
    assert _validate(tmp_path, cuts=[_cut(source=clip.as_uri())]).success
    missing = _validate(tmp_path, cuts=[_cut(source=(tmp_path / "gone.mp4").as_uri())])
    assert "Missing asset" in missing.error


def test_missing_local_files_are_still_errors(tmp_path):
    result = _validate(
        tmp_path,
        cuts=[_cut(source="clip.mp4", backgroundImage="bg.png")],
        audio={"narration": {"src": "voice.mp3"}, "music": {"src": "song.mp3"}},
    )
    assert result.data["error_count"] == 4
