import sys
from types import SimpleNamespace

import numpy as np

from tools.analysis.transcriber import Transcriber


class _Info:
    language = "en"
    duration = 1.0


def test_transcriber_verbatim_mode_offsets_chunks_and_sets_options(monkeypatch, tmp_path) -> None:
    calls = []

    class FakeWhisperModel:
        def __init__(self, model_size, *, device, compute_type):
            pass

        def transcribe(self, source, **kwargs):
            calls.append((source, kwargs))
            word = SimpleNamespace(word="um", start=0.2, end=0.4, probability=0.95)
            seg = SimpleNamespace(id=0, start=0.2, end=0.4, text=" um ", words=[word])
            return iter([seg]), _Info()

    fake_audio = np.ones(16000 * 4, dtype=np.float32) * 0.2
    monkeypatch.setitem(
        sys.modules,
        "faster_whisper",
        SimpleNamespace(WhisperModel=FakeWhisperModel),
    )
    monkeypatch.setitem(
        sys.modules,
        "faster_whisper.audio",
        SimpleNamespace(decode_audio=lambda path, sampling_rate=16000: fake_audio),
    )
    monkeypatch.setitem(
        sys.modules,
        "ctranslate2",
        SimpleNamespace(get_cuda_device_count=lambda: 0),
    )
    monkeypatch.setattr(
        Transcriber,
        "_verbatim_chunks",
        staticmethod(lambda input_path, audio, max_seconds=12.0: [(0.0, 1.5), (2.0, 4.0)]),
    )

    input_path = tmp_path / "clip.wav"
    input_path.write_bytes(b"fake")

    res = Transcriber().execute(
        {"input_path": str(input_path), "output_dir": str(tmp_path), "verbatim": True}
    )

    assert res.success, res.error
    assert "verbatim" in Transcriber.idempotency_key_fields
    assert len(calls) == 2
    for _, kwargs in calls:
        assert kwargs["vad_filter"] is False
        assert kwargs["condition_on_previous_text"] is False
        assert "Um, uh" in kwargs["initial_prompt"]

    segs = res.data["segments"]
    assert [s["id"] for s in segs] == [0, 1]
    assert segs[0]["start"] == 0.2
    assert segs[1]["start"] == 2.2
    assert res.data["duration_seconds"] == 4.0
