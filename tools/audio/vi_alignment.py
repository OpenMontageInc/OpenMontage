"""Ground-truth Vietnamese alignment validator for Whisper word timestamps."""

from __future__ import annotations

import difflib
import re
import unicodedata
import wave
from pathlib import Path
from typing import Any

import numpy as np


def _fold_vi(token: str) -> str:
    """Strip Vietnamese diacritics and punctuation for fuzzy token matching."""
    cleaned = token.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", cleaned)
    ascii_str = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"[^\w]", "", ascii_str).lower()


def _whisper_times(entry: dict[str, Any]) -> tuple[float, float]:
    start = float(entry.get("start_sec", entry.get("start", 0.0)))
    end = float(entry.get("end_sec", entry.get("end", start)))
    return start, max(start, end)


def _proportional_fallback(
    source_tokens: list[str], audio_duration_sec: float
) -> list[dict[str, Any]]:
    """Distribute [0.0, audio_duration_sec] monotonically by token character weight."""
    if not source_tokens:
        return []
    duration = max(0.0, float(audio_duration_sec))
    weights = [max(1, len(re.sub(r"[^\w]", "", tok)) or len(tok)) for tok in source_tokens]
    total_weight = float(sum(weights))

    words: list[dict[str, Any]] = []
    cursor = 0.0
    for idx, (tok, w) in enumerate(zip(source_tokens, weights)):
        if idx == len(source_tokens) - 1:
            end = duration
        else:
            end = round(cursor + duration * (w / total_weight), 3)
        start = round(cursor, 3)
        end = max(start, round(end, 3))
        words.append({"word": tok, "start_sec": start, "end_sec": end})
        cursor = end
    return words


def align_whisper_to_ground_truth(
    source_text: str,
    whisper_words: list[dict[str, Any]],
    audio_duration_sec: float,
    max_drift_ratio: float = 0.05,
) -> dict[str, Any]:
    """Align Whisper word timestamps to exact Vietnamese ground-truth source text.

    - If word-count drift <= max_drift_ratio, maps source tokens (with exact
      diacritics) onto Whisper's start_sec/end_sec via SequenceMatcher +
      proportional interpolation for any unmatched spans.
    - If word-count drift > max_drift_ratio or whisper_words is empty, falls back
      to monotonic syllable/character-proportional timing over [0.0, audio_duration_sec].
    """
    source_tokens = [tok for tok in source_text.strip().split() if tok]
    if not source_tokens:
        return {
            "words": [],
            "alignment_mode": "whisper_mapped" if whisper_words else "syllable_proportional_fallback",
            "drift_ratio": 0.0,
        }

    if not whisper_words:
        return {
            "words": _proportional_fallback(source_tokens, audio_duration_sec),
            "alignment_mode": "syllable_proportional_fallback",
            "drift_ratio": 1.0,
        }

    n_src = len(source_tokens)
    n_wh = len(whisper_words)
    drift_ratio = abs(n_src - n_wh) / float(n_src)

    if drift_ratio > max_drift_ratio:
        return {
            "words": _proportional_fallback(source_tokens, audio_duration_sec),
            "alignment_mode": "syllable_proportional_fallback",
            "drift_ratio": round(drift_ratio, 4),
        }

    src_folded = [_fold_vi(t) for t in source_tokens]
    wh_folded = [_fold_vi(str(w.get("word", ""))) for w in whisper_words]
    matcher = difflib.SequenceMatcher(a=src_folded, b=wh_folded, autojunk=False)

    mapped_times: list[tuple[float, float] | None] = [None] * n_src
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("equal", "replace") and (i2 - i1) == (j2 - j1):
            for offset in range(i2 - i1):
                mapped_times[i1 + offset] = _whisper_times(whisper_words[j1 + offset])
        elif tag == "replace":
            span_start, _ = _whisper_times(whisper_words[j1])
            _, span_end = _whisper_times(whisper_words[j2 - 1])
            span_dur = max(0.0, span_end - span_start)
            count = i2 - i1
            for offset in range(count):
                s = round(span_start + span_dur * (offset / count), 3)
                e = round(span_start + span_dur * ((offset + 1) / count), 3)
                mapped_times[i1 + offset] = (s, max(s, e))

    # Fill any remaining unmapped (insert/delete) source slots monotonically
    last_end = 0.0
    for idx in range(n_src):
        if mapped_times[idx] is None:
            next_start = float(audio_duration_sec)
            lookahead = idx + 1
            while lookahead < n_src and mapped_times[lookahead] is None:
                lookahead += 1
            if lookahead < n_src and mapped_times[lookahead] is not None:
                next_start = mapped_times[lookahead][0]  # type: ignore[index]
            gap_count = lookahead - idx
            step = max(0.0, next_start - last_end) / float(gap_count)
            for k in range(gap_count):
                s = round(last_end + step * k, 3)
                e = round(last_end + step * (k + 1), 3)
                mapped_times[idx + k] = (s, max(s, e))
        s, e = mapped_times[idx]  # type: ignore[misc]
        last_end = max(last_end, e)

    words = [
        {
            "word": tok,
            "start_sec": round(mapped_times[idx][0], 3),  # type: ignore[index]
            "end_sec": round(mapped_times[idx][1], 3),  # type: ignore[index]
        }
        for idx, tok in enumerate(source_tokens)
    ]

    return {
        "words": words,
        "alignment_mode": "whisper_mapped",
        "drift_ratio": round(drift_ratio, 4),
    }


def _load_wav_16k_mono_float32(wav_path: Path) -> tuple[np.ndarray, float]:
    """Decode PCM WAV into 16kHz mono float32 NumPy array (bypasses PyAV)."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sampwidth == 2:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        audio = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)

    duration_sec = len(audio) / float(framerate) if framerate > 0 else 0.0

    if framerate != 16000 and len(audio) > 0:
        target_len = max(1, int(round(len(audio) * 16000.0 / framerate)))
        x_old = np.linspace(0.0, 1.0, num=len(audio), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        audio = np.interp(x_new, x_old, audio).astype(np.float32)

    return audio, round(duration_sec, 3)


def transcribe_wav_words(
    wav_path: Path | str, model_size: str = "small"
) -> tuple[list[dict[str, Any]], float]:
    """Transcribe a WAV file with faster-whisper using raw 16kHz float32 NumPy input.

    Avoids the faster-whisper 1.2.1 + av 19.1.0 `metadata_errors` container bug
    by decoding the WAV directly via Python's `wave` module.
    """
    from faster_whisper import WhisperModel

    path = Path(wav_path)
    audio, duration_sec = _load_wav_16k_mono_float32(path)

    device = "cpu"
    compute_type = "int8"
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() > 0:
            supported = ctranslate2.get_supported_compute_types("cuda")
            for candidate in ("float16", "int8_float16", "float32"):
                if candidate in supported:
                    device = "cuda"
                    compute_type = candidate
                    break
    except Exception:
        pass

    def _run_on(dev: str, ctype: str) -> list[dict[str, Any]]:
        model = WhisperModel(model_size, device=dev, compute_type=ctype)
        segments_iter, _ = model.transcribe(
            audio,
            language="vi",
            word_timestamps=True,
            vad_filter=False,
        )
        out: list[dict[str, Any]] = []
        for seg in segments_iter:
            if not seg.words:
                continue
            for w in seg.words:
                text = w.word.strip()
                if not text:
                    continue
                out.append(
                    {
                        "word": text,
                        "start_sec": round(float(w.start), 3),
                        "end_sec": round(float(w.end), 3),
                    }
                )
        return out

    try:
        words = _run_on(device, compute_type)
    except RuntimeError:
        if device == "cpu":
            raise
        words = _run_on("cpu", "int8")
    return words, duration_sec
