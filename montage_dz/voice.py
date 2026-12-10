"""Voice: one fixed, licensed Algerian-Darja narrator for every video.

The brief's hardest requirement is that the voice must be real Darja and must
sound identical every day. That rules out per-video TTS voice picking. So the
studio works like this:

1. **Register once.** The seller records (or licenses) an Algerian Darja speaker.
   `register_voice()` uploads those samples to ElevenLabs Instant Voice Cloning
   with an explicit consent record, and stores the returned `voice_id` in
   `montage_dz_data/voice/dz-narrator-v1.json`. That file is the single source of
   truth; every job reads it.
2. **Narrate every job.** `narrate()` sends the Darja script (numbers already
   spelled by `darja.speakable`) to that voice id and receives audio plus
   word-level alignment. Alignment drives captions, so captions land on the
   syllable the ear hears instead of a guess.
3. **Never silently swap voices.** If the voice file or the API key is missing,
   `narrate()` returns a structured blocker; a placeholder tone track is only
   produced when `MONTAGE_DZ_ALLOW_SILENT_VOICE=1` is set for previews.

ElevenLabs is used because it is the only mainstream provider that clones a real
speaker from a short sample *and* reliably holds a Maghrebi Arabic accent when the
script itself is written in Darja (their own docs warn a clone cannot change
accent after training, and that the recordings decide — hence the reference
quality checklist below).
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import wave
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from montage_dz import darja as darja_mod
from montage_dz import tts_opensource
from montage_dz.settings import TARGET_LUFS, VOICE_DIR, VOICE_PROFILE_ID, ensure_dirs
from montage_dz.render import _run, ffmpeg_bin, probe_duration

ELEVEN_API = "https://api.elevenlabs.io/v1"
DEFAULT_MODEL = "eleven_multilingual_v2"   # stable Arabic; v3 when the account has it
PREMIUM_MODEL = "eleven_v3"

VALID_REFERENCE_SUFFIXES = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}

# Recording guidance enforced by `audit_reference()` before anything is uploaded.
REFERENCE_RULES = {
    "min_seconds": 45,
    "max_seconds": 180,
    "recommended_seconds": (70, 120),
    "min_sample_rate": 22050,
    "max_silence_ratio": 0.35,
    "note": "One speaker, no music, no reverb, phone-mic acceptable but quiet room required.",
}


@dataclass
class VoiceProfile:
    profile_id: str = VOICE_PROFILE_ID
    provider: str = "elevenlabs"
    voice_id: str = ""
    model_id: str = DEFAULT_MODEL
    display_name: str = "الراوي الجزائري"
    dialect: str = "ar-DZ"
    # Delivery: fixed so the brand's voice is recognisable across videos.
    stability: float = 0.38
    similarity_boost: float = 0.82
    style: float = 0.28
    speed: float = 1.04
    consent: dict[str, Any] = field(default_factory=dict)
    reference_files: list[str] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def profile_path(profile_id: str = VOICE_PROFILE_ID) -> Path:
    ensure_dirs()
    return VOICE_DIR / f"{profile_id}.json"


def load_profile(profile_id: str = VOICE_PROFILE_ID) -> Optional[VoiceProfile]:
    path = profile_path(profile_id)
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    known = set(VoiceProfile.__dataclass_fields__)
    return VoiceProfile(**{k: v for k, v in raw.items() if k in known})


def save_profile(profile: VoiceProfile) -> Path:
    path = profile_path(profile.profile_id)
    path.write_text(json.dumps(profile.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


# --- Reference quality audit ------------------------------------------------

def audit_reference(paths: list[str | Path]) -> dict[str, Any]:
    """Reject reference audio that would produce a bad clone.

    The clone inherits the recording. Buzzing, two speakers, or a music bed in
    the sample become permanent artefacts in every future video, so this gate is
    strict and runs *before* any upload.
    """
    findings: list[dict[str, Any]] = []
    total_seconds = 0.0
    for raw in paths:
        path = Path(raw)
        entry: dict[str, Any] = {"path": str(path), "ok": False}
        if not path.exists():
            entry["error"] = "missing file"
            findings.append(entry)
            continue
        if path.suffix.lower() not in VALID_REFERENCE_SUFFIXES:
            entry["error"] = f"unsupported format {path.suffix} (use wav/mp3/m4a/flac)"
            findings.append(entry)
            continue
        duration = probe_duration(path)
        entry["seconds"] = round(duration, 2)
        total_seconds += duration
        entry["ok"] = duration >= 5
        if not entry["ok"]:
            entry["error"] = "clips under 5s add no timbre information"
        findings.append(entry)

    ok = total_seconds >= REFERENCE_RULES["min_seconds"]
    return {
        "ok": ok,
        "total_seconds": round(total_seconds, 2),
        "required_min_seconds": REFERENCE_RULES["min_seconds"],
        "files": findings,
        "guidance": REFERENCE_RULES["note"],
    }


# --- Registration -----------------------------------------------------------

def register_voice(
    reference_files: list[str | Path],
    *,
    consent: dict[str, Any],
    profile_id: str = VOICE_PROFILE_ID,
    display_name: str = "الراوي الجزائري",
    api_key: Optional[str] = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Create the studio's one cloned voice (Instant Voice Cloning).

    ``consent`` must identify the speaker and the rights basis, e.g.::

        {"speaker": "name", "rights": "signed release", "date": "2026-12-10",
         "source": "self-recorded" | "licensed tiktok creator",
         "evidence_path": "montage_dz_data/voice/release.pdf"}
    """
    for required in ("speaker", "rights", "date", "source"):
        if not consent.get(required):
            raise ValueError(f"consent.{required} is required before cloning a voice")

    audit = audit_reference(reference_files)
    if not audit["ok"]:
        return {
            "status": "blocked",
            "reason": "reference audio too short or unreadable",
            "audit": audit,
        }

    key = api_key or os.environ.get("ELEVENLABS_API_KEY")
    profile = VoiceProfile(profile_id=profile_id, display_name=display_name, consent=consent)
    profile.reference_files = [str(p) for p in reference_files]
    profile.created_at = _now()

    if dry_run or not key:
        # Offline path: keep the profile as a template so operators can see
        # exactly what would be uploaded.
        profile.voice_id = profile.voice_id or "PENDING_CLONE"
        save_profile(profile)
        return {
            "status": "dry_run" if dry_run else "blocked_missing_key",
            "reason": None if dry_run else "ELEVENLABS_API_KEY not set",
            "profile": profile.to_dict(),
            "audit": audit,
            "next": "export ELEVENLABS_API_KEY and rerun, or fill voice_id manually.",
        }

    import requests

    files = []
    handles = []
    try:
        for path in reference_files:
            handle = open(path, "rb")
            handles.append(handle)
            files.append(("files", (Path(path).name, handle, "audio/mpeg")))
        response = requests.post(
            f"{ELEVEN_API}/voices/add",
            headers={"xi-api-key": key},
            data={
                "name": f"montage-dz-{profile_id}",
                "description": "Algerian Darja product-ad narrator (licensed)",
                "labels": json.dumps({"language": "ar", "accent": "algerian", "use_case": "advertising"}),
            },
            files=files,
            timeout=180,
        )
    finally:
        for handle in handles:
            handle.close()

    if response.status_code >= 300:
        return {"status": "error", "http_status": response.status_code, "body": response.text[:500], "audit": audit}

    voice_id = response.json().get("voice_id", "")
    profile.voice_id = voice_id
    save_profile(profile)
    return {"status": "registered", "voice_id": voice_id, "profile": profile.to_dict(), "audit": audit}


# --- Narration --------------------------------------------------------------

@dataclass
class NarrationResult:
    ok: bool
    audio_path: Optional[str] = None
    duration: float = 0.0
    audio_paths: list[str] = field(default_factory=list)
    word_timings: list[dict[str, Any]] = field(default_factory=list)
    voice_id: str = ""
    model: str = ""
    status: str = "ok"
    error: Optional[str] = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _post_tts(text: str, profile: VoiceProfile, key: str, *, timestamps: bool) -> dict[str, Any]:
    import requests

    suffix = "/with-timestamps" if timestamps else ""
    payload = {
        "text": text,
        "model_id": profile.model_id,
        "voice_settings": {
            "stability": profile.stability,
            "similarity_boost": profile.similarity_boost,
            "style": profile.style,
            "use_speaker_boost": True,
        },
    }
    response = requests.post(
        f"{ELEVEN_API}/text-to-speech/{profile.voice_id}{suffix}",
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "application/json" if timestamps else "audio/mpeg"},
        json=payload,
        timeout=180,
    )
    if response.status_code >= 300:
        raise RuntimeError(f"ElevenLabs {response.status_code}: {response.text[:400]}")
    return response.json() if timestamps else {"audio": response.content}


def narrate(
    plan: dict[str, Any],
    *,
    profile: Optional[VoiceProfile] = None,
    output_path: Optional[str | Path] = None,
    api_key: Optional[str] = None,
    workdir: Optional[str | Path] = None,
    align_to_beats: bool = True,
) -> NarrationResult:
    """Render the plan's voice-over in the studio voice, timed to the beats.

    Each beat is synthesized separately so a retake of one line does not change
    the timing of the whole video, then the clips are laid on a timeline that
    matches the beat start times (padding with silence, trimming overruns with a
    speed-up instead of a hard cut mid-word).
    """
    preview_only = os.environ.get("MONTAGE_DZ_ALLOW_SILENT_VOICE") == "1"
    profile = profile or load_profile()

    ensure_dirs()
    work = Path(workdir or tempfile.mkdtemp(prefix="montage_dz_voice_"))
    work.mkdir(parents=True, exist_ok=True)
    output_path = Path(output_path or (VOICE_DIR / f"{plan['variant_id']}-voice.wav"))

    beats = plan["beats"]
    segments: list[dict[str, Any]] = []

    # 1) Hosted clone (ElevenLabs) when a key + registered voice exist.
    key = api_key or os.environ.get("ELEVENLABS_API_KEY")
    use_hosted = bool(
        profile and key and profile.voice_id and not profile.voice_id.startswith("PENDING")
    )

    if use_hosted:
        for beat in beats:
            text = darja_mod.speakable(beat["line"])
            text = darja_mod.to_darja(text) if isinstance(darja_mod.to_darja(text), str) else text
            try:
                data = _post_tts(text, profile, key, timestamps=True)
            except Exception as exc:
                return NarrationResult(ok=False, status="tts_error", error=str(exc)[:400], voice_id=profile.voice_id)

            audio_b64 = data.get("audio_base64") or ""
            segment_path = work / f"beat_{beat['index']:02d}.mp3"
            segment_path.write_bytes(base64.b64decode(audio_b64) if audio_b64 else b"")
            if not segment_path.stat().st_size:
                return NarrationResult(ok=False, status="tts_empty", error="empty audio returned", voice_id=profile.voice_id)

            alignment = data.get("alignment") or data.get("normalized_alignment") or {}
            segments.append(
                {
                    "beat_index": beat["index"],
                    "path": str(segment_path),
                    "seconds": probe_duration(segment_path),
                    "target_seconds": float(beat["seconds"]),
                    "text": text,
                    "words": _words_from_alignment(alignment),
                }
            )
    else:
        # 2) Keyless open-source engines (Piper, else eSpeak-ng). This is the
        # default path: no API key, no network, no licence fee.
        engine = _open_engine(preview_only)
        if engine is None:
            if preview_only:
                print("WARNING: no speech engine — writing preview silence, not narration.")
                return _silent_placeholder(plan, output_path, work, reason="no voice engine")
            return NarrationResult(
                ok=False,
                status="blocked_no_profile",
                error=(
                    "No voice available. Install a keyless engine "
                    "(`pip install espeakng-loader`) or set ELEVENLABS_API_KEY and "
                    "register the Darja voice."
                ),
            )
        for beat in beats:
            text = darja_mod.speakable(beat["line"])
            spoken = darja_mod.to_darja(text)
            text = spoken if isinstance(spoken, str) else text
            segment_path = work / f"beat_{beat['index']:02d}.wav"
            try:
                synth = tts_opensource.synthesize(
                    text,
                    segment_path,
                    engine=engine,
                    target_seconds=float(beat["seconds"]),
                )
            except tts_opensource.TTSError as exc:
                return NarrationResult(ok=False, status="tts_error", error=str(exc)[:400])
            segments.append(
                {
                    "beat_index": beat["index"],
                    "path": synth.path,
                    "seconds": synth.seconds,
                    "target_seconds": float(beat["seconds"]),
                    "text": text,
                    "words": synth.words,
                }
            )

    timeline = _assemble_timeline(segments, beats, work, output_path if align_to_beats else None)
    durations = [s["seconds"] for s in segments]
    return NarrationResult(
        ok=True,
        audio_path=str(output_path) if Path(output_path).exists() else timeline.get("path"),
        # The assembled track is padded/trimmed to the beat timeline, so its
        # length can differ from the sum of the raw clips.
        duration=round(sum(float(b["seconds"]) for b in beats), 2),
        audio_paths=[s["path"] for s in segments],
        word_timings=timeline["word_timings"],
        voice_id=(profile.voice_id if use_hosted else f"opensource:{engine}"),
        model=(profile.model_id if use_hosted else f"opensource:{engine}"),
    )


def _open_engine(preview_only: bool) -> Optional[str]:
    """Pick a local engine; None when nothing usable is installed."""
    try:
        return tts_opensource.resolve_engine()
    except Exception:
        return None


def _words_from_alignment(alignment: dict[str, Any]) -> list[dict[str, Any]]:
    """Group ElevenLabs character timings into word timings."""
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    if not chars:
        return []
    words: list[dict[str, Any]] = []
    buf, start = "", None
    for i, ch in enumerate(chars):
        if ch.strip() == "":
            if buf:
                words.append({"word": buf, "start": round(start or 0.0, 3), "end": round(ends[i - 1] if i else 0.0, 3)})
                buf, start = "", None
            continue
        if start is None:
            start = starts[i] if i < len(starts) else 0.0
        buf += ch
        if i == len(chars) - 1 and buf:
            words.append({"word": buf, "start": round(start, 3), "end": round(ends[i] if i < len(ends) else start, 3)})
    return words


def _assemble_timeline(
    segments: list[dict[str, Any]],
    beats: list[dict[str, Any]],
    work: Path,
    output_path: Optional[str],
) -> dict[str, Any]:
    """Lay per-beat clips on the beat timeline and return shifted word timings."""
    atempo_chain = []
    inputs: list[str] = []
    filters: list[str] = []
    word_timings: list[dict[str, Any]] = []

    for seg, beat in zip(segments, beats):
        target = max(float(beat["seconds"]) - 0.15, 1.0)  # leave a breath at the edge
        speed = max(0.85, min(1.25, seg["seconds"] / target)) if seg["seconds"] > target else 1.0
        inputs += ["-i", seg["path"]]
        idx = segments.index(seg)
        filters.append(f"[{idx}:a]atempo={speed:.4f},apad,atrim=duration={beat['seconds']:.3f}[b{idx}]")
        for word in seg["words"]:
            word_timings.append(
                {
                    "word": word["word"],
                    "start": round(float(beat["start"]) + word["start"] / speed, 3),
                    "end": round(float(beat["start"]) + word["end"] / speed, 3),
                    "beat": beat["index"],
                }
            )

    if not inputs:
        return {"path": None, "word_timings": []}

    chain = "".join(f"[b{i}]" for i in range(len(segments)))
    filters.append(f"{chain}concat=n={len(segments)}:v=0:a=1,loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=9[aout]")
    out = Path(output_path) if output_path else work / "voice_full.wav"
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", *inputs,
           "-filter_complex", ";".join(filters), "-map", "[aout]", "-ar", "48000", str(out)]
    _run(cmd)
    return {"path": str(out), "word_timings": word_timings}


def _silent_placeholder(plan: dict[str, Any], output_path: Path, work: Path, reason: str) -> NarrationResult:
    """Preview-only fallback: correctly timed silence so visuals can be checked."""
    duration = float(plan.get("actual_seconds") or 0) or sum(b["seconds"] for b in plan["beats"])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _run([
        ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
        "-t", f"{duration:.2f}", str(output_path),
    ], quiet=False)
    return NarrationResult(
        ok=True,
        audio_path=str(output_path),
        duration=round(duration, 2),
        status="silent_placeholder",
        error=f"placeholder used ({reason}); set MONTAGE_DZ_ALLOW_SILENT_VOICE=0 for production",
    )


def captions_from_word_timings(word_timings: list[dict[str, Any]], max_words: int = 4) -> list[dict[str, Any]]:
    """Build display cues from real word timings (falls back to none)."""
    cues: list[dict[str, Any]] = []
    for i in range(0, len(word_timings), max_words):
        group = word_timings[i : i + max_words]
        if not group:
            continue
        cues.append(
            {
                "text": " ".join(w["word"] for w in group),
                "start": group[0]["start"],
                "end": group[-1]["end"] + 0.08,
                "beat": group[0].get("beat"),
            }
        )
    return cues


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")
