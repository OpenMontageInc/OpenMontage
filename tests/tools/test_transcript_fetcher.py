import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tools.analysis.transcript_fetcher import TranscriptFetcher


def _fetch(client, **options):
    api = SimpleNamespace(YouTubeTranscriptApi=lambda: client)
    with patch.dict(sys.modules, youtube_transcript_api=api):
        return TranscriptFetcher().execute({"url_or_video_id": "abcdefghijk", **options})


def _transcript(language, generated):
    return SimpleNamespace(
        language=language,
        is_generated=generated,
        snippets=[SimpleNamespace(text="Hello", start=0.0, duration=1.0)],
    )


def test_manual_only_searches_all_requested_languages():
    client = Mock()
    client.fetch.return_value = _transcript("de", True)
    find_manual = client.list.return_value.find_manually_created_transcript
    find_manual.return_value.fetch.return_value = _transcript("en", False)

    result = _fetch(client, languages=["de", "en"], include_auto_generated=False)

    assert result.success, result.error
    assert result.data["language"] == "en"
    assert result.data["is_auto_generated"] is False
    client.list.assert_called_once_with("abcdefghijk")
    find_manual.assert_called_once_with(["de", "en"])
    client.fetch.assert_not_called()


def test_manual_only_does_not_fall_back_to_generated_captions():
    client = Mock()
    client.fetch.return_value = _transcript("en", True)
    client.list.return_value.find_manually_created_transcript.side_effect = RuntimeError(
        "Could not retrieve a transcript for the video"
    )

    result = _fetch(client, include_auto_generated=False)

    assert not result.success
    assert "manual captions" in result.error
    assert result.data["fallback_suggested"] == "transcriber"
    client.fetch.assert_not_called()


def test_generated_captions_are_allowed_by_default():
    client = Mock()
    client.fetch.return_value = _transcript("en", True)

    result = _fetch(client)

    assert result.success, result.error
    assert result.data["is_auto_generated"] is True
    client.fetch.assert_called_once_with("abcdefghijk", languages=["en"])
    client.list.assert_not_called()


def test_caption_preference_changes_cache_key():
    tool = TranscriptFetcher()
    inputs = {"url_or_video_id": "abcdefghijk", "include_auto_generated": True}
    assert tool.cache_key(inputs) != tool.cache_key({**inputs, "include_auto_generated": False})
