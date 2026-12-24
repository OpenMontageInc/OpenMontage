#!/usr/bin/env python3
"""Voice-over workflow: write → generate → listen (verify) → mix with ducking → preview.

Driven by a VO spec JSON (see skills: .claude/skills/voiceover-director/SKILL.md):

{
  "provider": "auto",              # auto | edge | elevenlabs | openai
  "voice": "fr-FR-HenriNeural",    # edge voice (or provider voice id)
  "rate": "+8%",  "pitch": "+0Hz", # edge prosody
  "language": "fr",
  "max_words": 36,
  "segments": [
    {"id": "sc1", "start": 0.0, "end": 3.0,
     "text": "À découvert dès le 14 du mois ?",      # what the viewer should hear
     "tts_text": "À découvert dès le quatorze du mois ?", # optional: spelled-out for the engine
     "expect": ["14|quatorze"]}                     # regexes the transcript MUST contain
  ],
  "music": "public/audio/music.wav",  # optional, ducked under the voice
  "sfx": "public/audio/sfx.wav",      # optional, never ducked
  "video": "renders/final.mp4",       # optional, audio is replaced in the export
  "out_dir": "assets/audio/vo"
}

Relative paths resolve against the spec's folder.

Commands:
  generate <spec>                 one MP3 per segment, auto-tightens rate until it fits its scene
  verify   <spec>                 faster-whisper transcript + ffprobe duration per segment → vo_report.json
  mix      <spec> [--export MP4]  VO track + ducked music + sfx, loudnorm −14 LUFS; optional mux into video
  play     <file>                 afplay preview on the Mac speakers
  all      <spec> [--export MP4]  generate → verify (stops on failure) → mix
"""
from __future__ import annotations

import argparse
import asyncio
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

SR = 48000
HEAD = 0.12          # silence before a segment starts speaking (s)
TAIL_MARGIN = 0.20   # the voice must end this long before the scene cut (s)
MAX_RATE_BOOST = 25  # never speed edge voices beyond +25 %


# ---------------------------------------------------------------- helpers
def load_spec(path: str) -> tuple[dict, Path]:
    p = Path(path).resolve()
    return json.loads(p.read_text(encoding="utf-8")), p.parent


def rel(base: Path, value: str | None) -> Path | None:
    if not value:
        return None
    v = Path(value)
    return v if v.is_absolute() else (base / v).resolve()


def run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"command failed: {' '.join(cmd)}\n{r.stderr[-2000:]}")
    return r.stdout + r.stderr


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(out.strip().splitlines()[0])


def speech_bounds(path: Path) -> tuple[float, float]:
    """First and last non-silent instants (silencedetect at −40 dB)."""
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
               "silencedetect=noise=-40dB:d=0.08", "-f", "null", "-"])
    total = duration(path)
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    spans = [(s, ends[i] if i < len(ends) else total) for i, s in enumerate(starts)]
    first, last = 0.0, total
    if spans and spans[0][0] < 0.02:
        first = spans[0][1]
    if spans and spans[-1][1] >= total - 0.02 and spans[-1][0] > first:
        last = spans[-1][0]
    return first, last


def load_env() -> None:
    env = REPO / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def word_count(text: str) -> int:
    return len(re.findall(r"[\wÀ-ÿ’'-]+", text))


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("’", "'")
    return re.sub(r"[^a-z0-9,' ]+", " ", t).strip()


# ---------------------------------------------------------------- generate
def pick_provider(spec: dict) -> str:
    want = spec.get("provider", "auto")
    if want != "auto":
        return want
    load_env()
    if os.environ.get("ELEVENLABS_API_KEY"):
        return "elevenlabs"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return "edge"


def pct(rate: str) -> int:
    return int(re.sub(r"[^\d-]", "", rate) or 0)


async def _edge(text: str, voice: str, rate: str, pitch: str, out: Path) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))


def synth(provider: str, spec: dict, text: str, rate: str, out: Path) -> None:
    if provider == "edge":
        asyncio.run(_edge(text, spec.get("voice", "fr-FR-HenriNeural"), rate, spec.get("pitch", "+0Hz"), out))
        return
    speed = 1 + pct(rate) / 100
    if provider == "elevenlabs":
        from tools.audio.elevenlabs_tts import ElevenLabsTTS as Tool
        inputs = {"text": text, "speed": max(0.7, min(1.2, speed)), "language_code": spec.get("language", "fr"),
                  "output_path": str(out)}
        if spec.get("voice_id"):
            inputs["voice_id"] = spec["voice_id"]
    elif provider == "openai":
        from tools.audio.openai_tts import OpenAITTS as Tool
        inputs = {"text": text, "speed": speed, "format": "mp3", "output_path": str(out),
                  "instructions": spec.get("instructions", "Voix off publicitaire française, dynamique et chaleureuse.")}
        if spec.get("openai_voice"):
            inputs["voice"] = spec["openai_voice"]
    else:
        raise SystemExit(f"unknown provider {provider}")
    res = Tool().execute(inputs)
    if not res.success:
        raise SystemExit(f"{provider} failed: {res.error}")
    produced = Path((res.data or {}).get("output_path") or (res.data or {}).get("audio_path") or out)
    if produced != out:
        shutil.copy(produced, out)


def cmd_generate(spec_path: str) -> dict:
    spec, base = load_spec(spec_path)
    out_dir = rel(base, spec.get("out_dir", "vo"))
    out_dir.mkdir(parents=True, exist_ok=True)
    words = sum(word_count(s["text"]) for s in spec["segments"])
    limit = spec.get("max_words", 36)
    if words > limit:
        raise SystemExit(f"script too long: {words} words > {limit}. Cut it before generating.")
    provider = pick_provider(spec)
    print(f"provider={provider} voice={spec.get('voice')} words={words}/{limit}")
    base_rate = pct(spec.get("rate", "+0%"))
    for seg in spec["segments"]:
        window = seg["end"] - seg["start"] - HEAD - TAIL_MARGIN
        out = out_dir / f"{seg['id']}.mp3"
        rate = base_rate
        while True:
            r = f"{rate:+d}%"
            synth(provider, spec, seg.get("tts_text", seg["text"]), r, out)
            first, last = speech_bounds(out)
            spoken = last - first
            print(f"  {seg['id']}: rate {r} speech {spoken:.2f}s / window {window:.2f}s")
            if spoken <= window:
                seg["rate_used"] = r
                break
            if provider != "edge" or rate >= MAX_RATE_BOOST:
                raise SystemExit(f"{seg['id']} does not fit its scene ({spoken:.2f}s > {window:.2f}s): shorten the line.")
            rate = min(MAX_RATE_BOOST, rate + 5)
    (out_dir / "generated.json").write_text(json.dumps({"provider": provider, "segments": spec["segments"]},
                                                       indent=2, ensure_ascii=False))
    return spec


# ---------------------------------------------------------------- verify
_whisper = None


def whisper(model: str):
    global _whisper
    if _whisper is None:
        from faster_whisper import WhisperModel
        _whisper = WhisperModel(model, device="cpu", compute_type="int8")
    return _whisper


def cmd_verify(spec_path: str, model: str = "small") -> bool:
    spec, base = load_spec(spec_path)
    out_dir = rel(base, spec.get("out_dir", "vo"))
    report, ok = [], True
    for seg in spec["segments"]:
        f = out_dir / f"{seg['id']}.mp3"
        segments, _ = whisper(model).transcribe(str(f), language=spec.get("language", "fr"), beam_size=5,
                                                vad_filter=False)
        heard = " ".join(s.text.strip() for s in segments).strip()
        first, last = speech_bounds(f)
        window = seg["end"] - seg["start"] - HEAD - TAIL_MARGIN
        sim = difflib.SequenceMatcher(None, norm(seg["text"]), norm(heard)).ratio()
        sim_tts = difflib.SequenceMatcher(None, norm(seg.get("tts_text", seg["text"])), norm(heard)).ratio()
        missing = [rx for rx in seg.get("expect", []) if not re.search(rx, heard, re.I)]
        issues = []
        if last - first > window:
            issues.append(f"overflow: speech {last - first:.2f}s > window {window:.2f}s")
        if max(sim, sim_tts) < 0.70:
            issues.append(f"transcript differs from script (similarity {max(sim, sim_tts):.2f})")
        if missing:
            issues.append(f"expected tokens not heard: {missing}")
        ok &= not issues
        report.append({"id": seg["id"], "file": str(f), "duration_s": round(duration(f), 3),
                       "speech_s": round(last - first, 3), "window_s": round(window, 3),
                       "script": seg["text"], "heard": heard, "similarity": round(max(sim, sim_tts), 3),
                       "issues": issues})
        flag = "OK " if not issues else "FIX"
        print(f"[{flag}] {seg['id']} {last - first:.2f}s/{window:.2f}s  heard: «{heard}»  {'; '.join(issues)}")
    (out_dir / "vo_report.json").write_text(json.dumps({"passed": ok, "segments": report}, indent=2, ensure_ascii=False))
    print("VERIFY", "PASSED" if ok else "FAILED", "→", out_dir / "vo_report.json")
    return ok


# ---------------------------------------------------------------- mix
def duck_expr(windows: list[tuple[float, float]], duck_db: float, attack=0.08, release=0.30) -> str:
    """volume expression: 1 outside speech, 10^(duck_db/20) inside, with linear ramps."""
    g = 10 ** (duck_db / 20)
    ws = [f"clip(min((t-{s - attack:.3f})/{attack},({e + release:.3f}-t)/{release}),0,1)" for s, e in windows]
    w = ws[0]
    for x in ws[1:]:
        w = f"max({w},{x})"
    return f"1-{1 - g:.4f}*{w}"


def lufs(path: Path) -> float:
    out = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=framelog=quiet", "-f", "null", "-"])
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])


def cmd_mix(spec_path: str, export: str | None, duck_db: float, music_db: float, sfx_db: float) -> Path:
    spec, base = load_spec(spec_path)
    out_dir = rel(base, spec.get("out_dir", "vo"))
    total = max(s["end"] for s in spec["segments"])
    video = rel(base, spec.get("video"))
    if video:
        total = duration(video)
    # 1) the VO track: each segment placed at scene start + HEAD (leading silence trimmed)
    inputs, filters, windows = [], [], []
    for i, seg in enumerate(spec["segments"]):
        f = out_dir / f"{seg['id']}.mp3"
        first, last = speech_bounds(f)
        at = seg["start"] + HEAD
        windows.append((at, at + (last - first)))
        inputs += ["-i", str(f)]
        filters.append(f"[{i}:a]atrim=start={first:.3f},asetpts=PTS-STARTPTS,aresample={SR},"
                       f"aformat=channel_layouts=stereo,adelay={int(at * 1000)}|{int(at * 1000)}[v{i}]")
    n = len(spec["segments"])
    filters.append("".join(f"[v{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,apad,atrim=0:{total:.3f}[vo]")
    vo_wav = out_dir / "vo_track.wav"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[vo]", "-ar", str(SR), str(vo_wav)])
    # 2) bring the voice to a broadcast level, then duck the music under it
    vo_norm = out_dir / "vo_track_norm.wav"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(vo_wav), "-af",
         "highpass=f=80,acompressor=threshold=-20dB:ratio=3:attack=5:release=120,loudnorm=I=-16:TP=-2:LRA=7",
         "-ar", str(SR), str(vo_norm)])
    ins = ["-i", str(vo_norm)]
    chains = ["[0:a]volume=1[voice]"]
    mixin = ["[voice]"]
    music, sfx = rel(base, spec.get("music")), rel(base, spec.get("sfx"))
    if music:
        ins += ["-i", str(music)]
        k = len(ins) // 2 - 1
        chains.append(f"[{k}:a]aresample={SR},volume={music_db}dB,"
                      f"volume='{duck_expr(windows, duck_db)}':eval=frame[mus]")
        mixin.append("[mus]")
    if sfx:
        ins += ["-i", str(sfx)]
        k = len(ins) // 2 - 1
        chains.append(f"[{k}:a]aresample={SR},volume={sfx_db}dB[fx]")
        mixin.append("[fx]")
    chains.append("".join(mixin) + f"amix=inputs={len(mixin)}:normalize=0,atrim=0:{total:.3f},"
                  "loudnorm=I=-14:TP=-1:LRA=9[out]")
    final_wav = out_dir / "mix_vo.wav"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *ins, "-filter_complex", ";".join(chains),
         "-map", "[out]", "-ar", str(SR), str(final_wav)])
    print(f"mix: {final_wav}  ({lufs(final_wav):.1f} LUFS, music ducked {duck_db} dB under voice)")
    if export:
        if not video:
            raise SystemExit("--export needs 'video' in the spec")
        exp = Path(export).resolve()
        exp.parent.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-i", str(final_wav),
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
             "-movflags", "+faststart", str(exp)])
        print(f"export: {exp}  ({duration(exp):.2f}s, {lufs(exp):.1f} LUFS)")
    return final_wav


# ---------------------------------------------------------------- play
def cmd_play(path: str) -> None:
    if not shutil.which("afplay"):
        raise SystemExit("afplay is macOS-only")
    print(f"▶ afplay {path}")
    subprocess.run(["afplay", path], check=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("generate", "verify", "mix", "all"):
        p = sub.add_parser(name)
        p.add_argument("spec")
        p.add_argument("--model", default="small", help="faster-whisper model (tiny/base/small/medium)")
        p.add_argument("--export", help="mux the mix into the spec's video at this MP4 path")
        p.add_argument("--duck-db", type=float, default=-24.0, help="music gain while the voice speaks")
        p.add_argument("--music-db", type=float, default=0.0, help="music gain outside the voice")
        p.add_argument("--sfx-db", type=float, default=-4.0, help="sfx gain (never ducked)")
    pp = sub.add_parser("play")
    pp.add_argument("file")
    a = ap.parse_args()
    if a.cmd == "play":
        return cmd_play(a.file)
    if a.cmd in ("generate", "all"):
        cmd_generate(a.spec)
    if a.cmd in ("verify", "all"):
        if not cmd_verify(a.spec, a.model):
            raise SystemExit("verification failed: fix the script or the tts_text, then regenerate")
    if a.cmd in ("mix", "all"):
        cmd_mix(a.spec, a.export, a.duck_db, a.music_db, a.sfx_db)


if __name__ == "__main__":
    main()
