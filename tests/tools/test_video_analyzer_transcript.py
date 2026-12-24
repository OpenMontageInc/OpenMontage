"""Regression: video_analyzer must transcribe sources without a separate audio file.

Only URL downloads produce ``audio_path``, so a local video was never sent to
the transcriber and reported ``has_transcript: false``. A transcriber that
returned an error was also dropped without a trace in ``steps_failed``.
"""

from __future__ import annotations

import shutil
import subprocess

import pytest

from tools.analysis.transcriber import Transcriber
from tools.analysis.video_analyzer import VideoAnalyzer
from tools.analysis.video_downloader import VideoDownloader
from tools.base_tool import ToolResult

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg and ffprobe are required",
)

VIDEO = ["-f", "lavfi", "-i", "color=c=gray:s=160x90:d=2"]
AUDIO = ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]


def _media(path, *inputs):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *inputs, str(path)], check=True, timeout=60
    )
    return str(path)


@pytest.fixture
def whisper(monkeypatch):
    """Replace the transcriber; set ``result`` to change what it returns."""

    class Fake:
        calls = []
        result = ToolResult(
            success=True,
            data={
                "segments": [{"id": 0, "start": 0.0, "end": 1.5, "text": "hello from a local file"}],
                "language": "en",
            },
        )

    fake = Fake()

    def execute(self, inputs):
        fake.calls.append(inputs["input_path"])
        return fake.result

    monkeypatch.setattr(Transcriber, "execute", execute)
    return fake


def _analyze(source, tmp_path, depth="transcript_only"):
    result = VideoAnalyzer().execute({
        "source": source,
        "analysis_depth": depth,
        "output_dir": str(tmp_path / "analysis"),
    })
    assert result.success, result.error
    return result.data


def _whisper_failures(brief):
    return [s for s in brief["_analysis_meta"]["steps_failed"] if s.startswith("transcript_whisper")]


@pytest.mark.parametrize("depth", ["transcript_only", "standard", "deep"])
def test_local_video_is_transcribed_at_every_depth(whisper, tmp_path, depth):
    clip = _media(tmp_path / "clip.mp4", *VIDEO, *AUDIO)

    brief = _analyze(clip, tmp_path, depth)

    assert whisper.calls == [clip]
    assert "transcript_whisper" in brief["_analysis_meta"]["steps_completed"]
    assert brief["narration_transcript"] == {
        "full_text": "hello from a local file",
        "segments": [{"start": 0.0, "end": 1.5, "text": "hello from a local file"}],
        "language": "en",
        "word_count": 5,
    }
    if depth != "transcript_only":
        assert brief["_analysis_meta"]["has_transcript"] is True
        assert brief["style_profile"]["narration_style"]["words_per_minute"] == 150.0


def test_local_audio_file_is_transcribed(whisper, tmp_path):
    audio = _media(tmp_path / "voice.wav", *AUDIO)

    assert _analyze(audio, tmp_path)["narration_transcript"]["word_count"] == 5
    assert whisper.calls == [audio]


def test_video_without_audio_track_skips_whisper(whisper, tmp_path):
    clip = _media(tmp_path / "mute.mp4", *VIDEO)

    brief = _analyze(clip, tmp_path, "standard")

    assert whisper.calls == []
    assert _whisper_failures(brief) == []
    assert brief["_analysis_meta"]["has_transcript"] is False


def test_silent_audio_track_is_not_reported_as_a_transcript(whisper, tmp_path):
    clip = _media(tmp_path / "silent.mp4", *VIDEO, *AUDIO)
    whisper.result = ToolResult(success=True, data={"segments": [], "language": "en"})

    brief = _analyze(clip, tmp_path, "standard")

    assert whisper.calls == [clip]
    assert _whisper_failures(brief) == []
    assert brief["_analysis_meta"]["has_transcript"] is False
    assert brief["style_profile"]["narration_style"]["has_narration"] is False


def test_transcriber_error_is_reported(whisper, tmp_path):
    clip = _media(tmp_path / "clip.mp4", *VIDEO, *AUDIO)
    whisper.result = ToolResult(success=False, error="faster-whisper is not installed.")

    brief = _analyze(clip, tmp_path)

    assert _whisper_failures(brief) == ["transcript_whisper: faster-whisper is not installed."]


@pytest.mark.parametrize("extracted", [True, False])
def test_download_prefers_extracted_audio_over_the_video(whisper, tmp_path, monkeypatch, extracted):
    video = _media(tmp_path / "reference_video.mp4", *VIDEO, *AUDIO)
    audio = _media(tmp_path / "reference_audio.wav", *AUDIO) if extracted else None
    monkeypatch.setattr(
        VideoDownloader,
        "execute",
        lambda self, inputs: ToolResult(
            success=True,
            data={"video_path": video, "audio_path": audio, "metadata": {"duration": 2}},
        ),
    )

    brief = _analyze("https://example.com/clip", tmp_path)

    assert whisper.calls == [audio or video]
    assert brief["narration_transcript"]["word_count"] == 5
