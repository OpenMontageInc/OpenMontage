from types import SimpleNamespace

from tools.audio.cartesia_tts import CartesiaTTS


def test_cartesia_tts_sends_emotion_in_generation_config(monkeypatch, tmp_path) -> None:
    sent = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        sent["url"] = url
        sent["json"] = json
        return SimpleNamespace(content=b"RIFFfakewav", raise_for_status=lambda: None)

    monkeypatch.setenv("CARTESIA_API_KEY", "test-key")
    monkeypatch.setattr("tools.audio.cartesia_tts.requests.post", fake_post)

    out_path = tmp_path / "line.wav"
    res = CartesiaTTS().execute(
        {
            "text": "Hello world",
            "voice_id": "voice-123",
            "speed": 1.1,
            "emotion": "confident",
            "output_path": str(out_path),
        }
    )

    assert res.success, res.error
    assert "emotion" in CartesiaTTS.idempotency_key_fields
    assert sent["json"]["generation_config"] == {"speed": 1.1, "emotion": "confident"}
    assert out_path.read_bytes() == b"RIFFfakewav"


def test_cartesia_tts_rejects_unknown_emotion(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("CARTESIA_API_KEY", "test-key")
    res = CartesiaTTS().execute(
        {
            "text": "Hello world",
            "voice_id": "voice-123",
            "emotion": "not-a-valid-emotion",
            "output_path": str(tmp_path / "line.wav"),
        }
    )
    assert not res.success
