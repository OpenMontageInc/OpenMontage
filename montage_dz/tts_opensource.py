"""Open-source TTS engines for Montage DZ (no API key, no network, no licence fee).

Two engines are supported, both fully local:

``espeak``
    eSpeak-ng (GPL-3.0) through the ``espeakng-loader`` shared library and the
    built-in Arabic voice ``ar``. Available everywhere, understands the Arabic
    script directly (it does its own phonemisation), and is the default when no
    neural model is installed. It sounds synthetic — an honest trade — but it
    speaks real Darja, and every word is intelligible.

``piper``
    Piper (MIT/GPL voice-dependent) neural VITS voices. Much more natural, but a
    voice model (``.onnx`` + ``.onnx.json``) has to be supplied: the Arabic Piper
    voices live on Hugging Face, which is not reachable from every sandbox. Point
    ``MONTAGE_DZ_PIPER_MODEL`` at the file (or drop it in
    ``<data>/voice/models/``) and this engine takes priority automatically.

Neither engine phones home. Both return per-beat WAV clips plus word timings, so
they drop into the same beat timeline as the hosted voice.
"""

from __future__ import annotations

import ctypes
import os
import re
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

SAMPLE_RATE = 22050


class TTSError(RuntimeError):
    """Raised when an engine is unavailable or fails to synthesise."""


@dataclass
class Synthesis:
    """A synthesised clip and its timing metadata."""

    path: str
    seconds: float
    words: list[dict[str, Any]] = field(default_factory=list)
    engine: str = ""
    voice: str = ""


# --- espeak-ng (ctypes, no binary needed) -----------------------------------

# espeak_AUDIO_OUTPUT_SYNCHRONOUS
_AUDIO_OUTPUT_SYNCHRONOUS = 2
# espeak parameters: 1 = rate (words/min), 4 = pitch (0-99), 2 = volume
_PARAM_RATE = 1
_PARAM_PITCH = 4
_PARAM_VOLUME = 2

_ESPEAK_LIB = None
_ESPEAK_DATA: Optional[str] = None
_ESPEAK_VOICE: Optional[str] = None


def espeak_available() -> bool:
    try:
        _load_espeak()
        return True
    except TTSError:
        return False


def _load_espeak():
    """Initialise libespeak-ng once and return the CDLL handle."""
    global _ESPEAK_LIB, _ESPEAK_DATA
    if _ESPEAK_LIB is not None:
        return _ESPEAK_LIB
    try:
        import espeakng_loader
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise TTSError(
            "espeak-ng is not installed. `pip install espeakng-loader` (GPL-3.0, "
            "fully offline) to enable the keyless Arabic voice."
        ) from exc

    lib = ctypes.CDLL(espeakng_loader.get_library_path())
    data = str(espeakng_loader.get_data_path())
    lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    lib.espeak_Initialize.restype = ctypes.c_int
    rate = lib.espeak_Initialize(_AUDIO_OUTPUT_SYNCHRONOUS, 0, data.encode(), 0)
    if rate <= 0:
        raise TTSError("espeak-ng failed to initialise")
    _ESPEAK_LIB, _ESPEAK_DATA = lib, data
    return lib


def _set_espeak_voice(lib, voice: str) -> None:
    lib.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
    lib.espeak_SetVoiceByName.restype = ctypes.c_int
    code = lib.espeak_SetVoiceByName(voice.encode())
    if code != 0:
        raise TTSError(
            f"espeak-ng has no voice {voice!r}. Arabic ships as 'ar'; list voices "
            "with `espeak-ng --voices=ar`."
        )


def espeak_voices() -> list[str]:
    """Arabic-capable voice names in the installed eSpeak-ng build."""
    lib = _load_espeak()
    lib.espeak_ListVoices.argtypes = [ctypes.c_void_p]
    # espeak_ListVoices returns espeak_VOICE ** (a NULL-terminated array), so the
    # restype must be a pointer-to-pointer of the struct, not void *.
    lib.espeak_ListVoices.restype = ctypes.POINTER(ctypes.POINTER(_EspeakVoice))

    ptr = lib.espeak_ListVoices(None)
    out: list[str] = []
    index = 0
    while ptr[index]:
        voice = ptr[index].contents
        # `languages` is a \x05-separated priority-prefixed list, e.g. "\x05ar".
        language = (voice.languages or b"").decode("utf-8", "ignore").replace("\x05", "")
        if language.startswith("ar"):
            name = (voice.name or b"").decode("utf-8", "ignore")
            out.append(name)
        index += 1
        if index > 500:  # paranoia: never loop forever on a malformed table
            break
    return out


class _EspeakVoice(ctypes.Structure):
    """espeak_VOICE layout from espeak-ng's include/espeak-ng/speak_lib.h."""

    _fields_ = [
        ("name", ctypes.c_char_p),
        ("languages", ctypes.c_char_p),
        ("identifier", ctypes.c_char_p),
        ("gender", ctypes.c_ubyte),
        ("age", ctypes.c_ubyte),
        ("variant", ctypes.c_ubyte),
        ("xx1", ctypes.c_ubyte),
        ("score", ctypes.c_int),
        ("spare", ctypes.c_void_p),
    ]


def _words_proportional(text: str, seconds: float) -> list[dict[str, Any]]:
    """Even word timings weighted by length (eSpeak exposes no word marks here)."""
    words = [w for w in re.split(r"\s+", (text or "").strip()) if w]
    if not words or seconds <= 0:
        return []
    weights = [max(1, len(re.sub(r"[^\w\u0600-\u06FF]", "", w))) for w in words]
    total = sum(weights)
    cursor = 0.0
    out: list[dict[str, Any]] = []
    for word, weight in zip(words, weights):
        span = seconds * weight / total
        out.append({"word": word, "start": round(cursor, 3), "end": round(cursor + span, 3)})
        cursor += span
    return out


def synthesize_espeak(
    text: str,
    out_path: str | Path,
    *,
    voice: str = "ar",
    wpm: int = 148,
    pitch: int = 46,
    volume: int = 100,
    target_seconds: Optional[float] = None,
) -> Synthesis:
    """Speak Arabic text with eSpeak-ng and write a mono WAV.

    ``target_seconds`` nudges the speaking rate so one sentence lands near its
    beat: the studio's timeline can stretch 15%, but starting close keeps the
    voice natural instead of time-compressed.
    """
    lib = _load_espeak()
    _set_espeak_voice(lib, voice)

    if target_seconds and target_seconds > 0:
        # ~2.8 words/second at the nominal rate for Arabic; scale the rate.
        words = max(1, len(text.split()))
        natural = words / 2.8
        ratio = natural / float(target_seconds)
        wpm = int(max(115, min(215, wpm * max(0.85, min(1.45, ratio)))))
    lib.espeak_SetParameter.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.espeak_SetParameter(_PARAM_RATE, int(wpm), 0)
    lib.espeak_SetParameter(_PARAM_PITCH, int(pitch), 0)
    lib.espeak_SetParameter(_PARAM_VOLUME, int(volume), 0)

    chunks: list[bytes] = []
    callback_type = ctypes.CFUNCTYPE(
        ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p
    )

    def _collect(wav_ptr, n_samples, _events):
        if wav_ptr and n_samples > 0:
            chunks.append(ctypes.string_at(wav_ptr, n_samples * 2))
        return 0

    callback = callback_type(_collect)
    lib.espeak_SetSynthCallback.argtypes = [callback_type]
    lib.espeak_SetSynthCallback(callback)
    lib.espeak_Synth.argtypes = [
        ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int,
        ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p,
    ]
    lib.espeak_Synth.restype = ctypes.c_int

    payload = text.encode("utf-8")
    code = lib.espeak_Synth(payload, len(payload), 0, 0, 0, 0, None)
    if code != 0:
        raise TTSError(f"espeak-ng failed to synthesise text (code {code})")
    raw = b"".join(chunks)
    if not raw:
        raise TTSError("espeak-ng returned no audio")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(raw)

    seconds = round(len(raw) / 2 / SAMPLE_RATE, 2)
    return Synthesis(
        path=str(out),
        seconds=seconds,
        words=_words_proportional(text, seconds),
        engine="espeak",
        voice=voice,
    )


# --- Piper (neural, needs a model file) -------------------------------------


def piper_model_path() -> Optional[str]:
    """Locate a Piper voice model: env var first, then <data>/voice/models/."""
    explicit = os.environ.get("MONTAGE_DZ_PIPER_MODEL", "").strip()
    if explicit and Path(explicit).is_file():
        return explicit
    try:
        from montage_dz import settings

        folder = settings.DATA_ROOT / "voice" / "models"
    except Exception:  # pragma: no cover
        return None
    for candidate in sorted(folder.glob("*.onnx")):
        if candidate.with_suffix(".onnx.json").exists():
            return str(candidate)
    return None


def piper_available() -> bool:
    try:
        import piper_tts  # noqa: F401
    except ImportError:
        return False
    return piper_model_path() is not None


def synthesize_piper(text: str, out_path: str | Path, *, model: Optional[str] = None,
                     length_scale: float = 1.0) -> Synthesis:
    """Speak the text with a local Piper voice model."""
    model_path = model or piper_model_path()
    if not model_path:
        raise TTSError(
            "No Piper model found. Download an Arabic Piper voice "
            "(e.g. ar_JO-kareem-low.onnx + .json) and set MONTAGE_DZ_PIPER_MODEL."
        )
    from piper_tts import PiperVoice  # noqa: PLC0415 - optional dependency

    voice = PiperVoice.load(model_path)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as handle:
        voice.synthesize_wav(text, handle, length_scale=length_scale)
    with wave.open(str(out), "rb") as handle:
        seconds = round(handle.getnframes() / max(1, handle.getframerate()), 2)
    return Synthesis(
        path=str(out),
        seconds=seconds,
        words=_words_proportional(text, seconds),
        engine="piper",
        voice=Path(model_path).stem,
    )


# --- Engine selection -------------------------------------------------------

ENGINES = ("auto", "espeak", "piper")


def resolve_engine(preferred: str | None = None) -> str:
    """Pick a usable engine, honouring an explicit request first.

    ``auto`` prefers Piper when a model is installed (better voice) and falls
    back to eSpeak-ng, which needs no download at all.
    """
    choice = (preferred or os.environ.get("MONTAGE_DZ_VOICE_ENGINE") or "auto").strip().lower()
    if choice not in ENGINES:
        raise TTSError(f"unknown voice engine {choice!r}; expected one of {ENGINES}")
    if choice == "espeak":
        if not espeak_available():
            raise TTSError("eSpeak-ng requested but unavailable; `pip install espeakng-loader`")
        return "espeak"
    if choice == "piper":
        if not piper_available():
            raise TTSError("Piper requested but no model is installed (MONTAGE_DZ_PIPER_MODEL)")
        return "piper"
    if piper_available():
        return "piper"
    if espeak_available():
        return "espeak"
    raise TTSError(
        "No local TTS engine available. Install one of: `pip install espeakng-loader` "
        "(keyless) or a Piper voice model."
    )


def synthesize(text: str, out_path: str | Path, *, engine: str = "auto",
               target_seconds: Optional[float] = None, **kwargs: Any) -> Synthesis:
    """Synthesise with the chosen (or best available) open-source engine."""
    picked = resolve_engine(engine)
    if picked == "piper":
        length_scale = 1.0
        if target_seconds and target_seconds > 0:
            words = max(1, len(text.split()))
            natural = words / 2.6
            length_scale = max(0.85, min(1.4, natural / float(target_seconds)))
        return synthesize_piper(text, out_path, length_scale=length_scale, **kwargs)
    return synthesize_espeak(text, out_path, target_seconds=target_seconds, **kwargs)
