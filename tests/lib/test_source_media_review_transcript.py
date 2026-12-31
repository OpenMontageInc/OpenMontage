"""The transcript summary is built from the transcriber's segments."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from lib.source_media_review import _transcribe_if_available  # noqa: E402


def test_transcript_summary_joins_segments():
    data = {"segments": [{"text": " Hello "}, {"text": "world."}]}
    tool = SimpleNamespace(
        get_status=lambda: SimpleNamespace(value="available"),
        execute=lambda inputs: SimpleNamespace(success=True, data=data),
    )
    result = _transcribe_if_available(Path("a.wav"), "audio", {"transcriber": tool})
    assert result == "Hello world."
