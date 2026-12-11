"""FFmpeg render engine: recipe -> motion clips -> vertical master -> QA passes.

The engine is intentionally dependency-light (system FFmpeg + Pillow) so it runs
in a GitHub Actions runner with no GPU and no paid API. Three stages:

1. **Beat clips** — each beat becomes a real video segment: a designed Arabic
   frame plus a continuous Ken-Burns/camera move on the product photo, so nothing
   is a static still. Beat transitions are hard cuts, whips or flashes.
2. **Concat + audio** — segments are joined, narration and music are mixed to
   −14 LUFS / −1 dBTP.
3. **Polish** — captions are burned from the plan's cue list, and a loudness
   pass guarantees phone-speaker loudness.

All ffmpeg invocations are explicit argument lists (no shell=True) so paths with
Arabic characters or spaces are safe.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageDraw

from montage_dz import frames as framelib
from montage_dz.brand import BrandKit, hex_to_rgb
from montage_dz.settings import (
    TARGET_LUFS,
    TARGET_TRUE_PEAK_DB,
    VIDEO_FPS,
    VIDEO_HEIGHT,
    VIDEO_WIDTH,
)

# --- FFmpeg discovery -------------------------------------------------------

_ffmpeg_cache: Optional[str] = None


def ffmpeg_bin() -> str:
    """Return an ffmpeg binary: env override, PATH, then imageio-ffmpeg wheel."""
    global _ffmpeg_cache
    if _ffmpeg_cache:
        return _ffmpeg_cache
    override = os.environ.get("MONTAGE_DZ_FFMPEG")
    if override and Path(override).exists():
        _ffmpeg_cache = override
        return override
    found = shutil.which("ffmpeg")
    if found:
        _ffmpeg_cache = found
        return found
    try:  # pip-installable static build, used by CI and this sandbox
        import imageio_ffmpeg

        _ffmpeg_cache = imageio_ffmpeg.get_ffmpeg_exe()
        return _ffmpeg_cache
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "FFmpeg not found. Install it (apt-get install ffmpeg) or "
            "`pip install imageio-ffmpeg`."
        ) from exc


def _run(args: list[str], *, quiet: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0 and not quiet:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {proc.stderr[-2000:]}")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {proc.stderr[-2000:]}")
    return proc


def ffprobe_bin() -> str:
    """Find ffprobe next to the resolved ffmpeg, else on PATH."""
    candidate = Path(ffmpeg_bin()).with_name("ffprobe")
    if candidate.exists():
        return str(candidate)
    found = shutil.which("ffprobe")
    if found:
        return found
    try:
        import imageio_ffmpeg

        sibling = Path(imageio_ffmpeg.get_ffmpeg_exe()).with_name("ffprobe")
        if sibling.exists():
            return str(sibling)
    except Exception:
        pass
    return "ffprobe"


def probe_duration(path: str | Path) -> float:
    """Duration in seconds via ffprobe when available, else ffmpeg stderr."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True,
        )
        try:
            return float(proc.stdout.strip())
        except ValueError:
            pass
    proc = subprocess.run([ffmpeg_bin(), "-i", str(path)], capture_output=True, text=True)
    for line in proc.stderr.splitlines():
        if "Duration:" in line:
            stamp = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = stamp.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    return 0.0


# --- Beat rendering ---------------------------------------------------------

@dataclass
class RenderOptions:
    preset: str = "veryfast"
    crf: int = 18
    # Delivery band for the caption pass. Sparse, designed frames compress to
    # under 1 Mbps at CRF 18, which some pipelines treat as low quality, so a
    # floor keeps the source in a comfortable range without wasting much size.
    max_bitrate: str = "14M"
    min_bitrate: str = "4M"
    music_path: Optional[str] = None
    voice_path: Optional[str] = None
    music_gain_db: float = -19.0
    voice_gain_db: float = 1.5
    burn_captions: bool = False
    watermark: Optional[str] = None


def _render_beat_segment(
    recipe: framelib.FrameRecipe,
    beat: dict[str, Any],
    brand: BrandKit,
    plan: dict[str, Any],
    out_path: Path,
    workdir: Path,
    options: RenderOptions,
) -> Path:
    """Render one beat: designed backdrop + animated product photo + crisp text.

    Three inputs go into FFmpeg — the backdrop, the (optional) product photo and
    the transparent typography overlay — so the photograph moves for the whole
    beat while the Arabic type stays pixel-sharp.
    """
    backdrop = framelib.build_backdrop(recipe, brand)
    backdrop_path = workdir / f"backdrop_{recipe.index:02d}.jpg"
    backdrop.save(backdrop_path, quality=93)

    overlay = framelib.build_overlay(recipe, beat, brand, plan)
    overlay_path = workdir / f"overlay_{recipe.index:02d}.png"
    overlay.save(overlay_path)

    duration = max(2.0, float(recipe.seconds))
    fps = VIDEO_FPS
    frames = max(int(duration * fps), 2)
    motion = recipe.motion

    if motion == "kenburns_in":
        zexpr, xexpr, yexpr = "min(zoom+0.0012,1.35)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif motion == "kenburns_out":
        zexpr, xexpr, yexpr = "if(lte(zoom,1.0),1.35,max(1.001,zoom-0.0012))", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif motion == "pan_left":
        zexpr, xexpr, yexpr = "1.22", f"(iw-iw/zoom)*(1-on/{frames - 1})", "ih/2-(ih/zoom/2)"
    elif motion == "push_in":
        zexpr, xexpr, yexpr = "min(zoom+0.0022,1.5)", "iw/2-(iw/zoom/2)", "ih*0.42-(ih/zoom/2)"
    elif motion == "tilt":
        zexpr, xexpr, yexpr = "1.18", "iw/2-(iw/zoom/2)", f"(ih-ih/zoom)*(on/{frames - 1})"
    elif motion == "whip":
        zexpr, xexpr, yexpr = "1.3", f"(iw-iw/zoom)*(on/{frames - 1})", "ih/2-(ih/zoom/2)"
    else:  # drift
        zexpr, xexpr, yexpr = "1.15", f"(iw-iw/zoom)*on/{frames - 1}", "ih/2-(ih/zoom/2)"

    card = framelib.build_card(recipe)
    rect = framelib.card_rect(recipe.kind)
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
           "-loop", "1", "-t", f"{duration:.3f}", "-i", str(backdrop_path),
           "-loop", "1", "-t", f"{duration:.3f}", "-i", str(overlay_path)]

    if card is not None and recipe.photo and rect is not None:
        card_x, card_y, rect_w, rect_h = rect
        card_w = rect_w // 2 * 2
        card_h = rect_h // 2 * 2
        # Pre-round the photo so the animated card keeps its corners.
        card_path = workdir / f"card_{recipe.index:02d}.png"
        framelib._rounded(
            framelib._cover(Image.open(recipe.photo).convert("RGB"), (card_w, card_h)), 44
        ).save(card_path)
        cmd += ["-loop", "1", "-t", f"{duration:.3f}", "-i", str(card_path)]
        filter_complex = (
            f"[2:v]scale={card_w * 2}:{card_h * 2}:force_original_aspect_ratio=increase,"
            f"crop={card_w * 2}:{card_h * 2},"
            f"zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':d={frames}:s={card_w}x{card_h}:fps={fps},"
            f"trim=duration={duration:.3f},setpts=PTS-STARTPTS[card];"
            f"[0:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=rgba[base];"
            f"[base][card]overlay=x={card_x}:y={card_y}:format=auto[withcard];"
            f"[withcard][1:v]overlay=0:0:format=auto,format=yuv420p[v]"
        )
    else:
        # No usable photo: animate the backdrop itself so the beat still moves.
        filter_complex = (
            f"[0:v]scale={VIDEO_WIDTH * 2}:{VIDEO_HEIGHT * 2},"
            f"zoompan=z='{zexpr}':x='{xexpr}':y='{yexpr}':d={frames}"
            f":s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:fps={fps},"
            f"trim=duration={duration:.3f},setpts=PTS-STARTPTS,format=rgba[base];"
            f"[base][1:v]overlay=0:0:format=auto,format=yuv420p[v]"
        )

    cmd += [
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-t", f"{duration:.3f}",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", options.preset, "-crf", str(options.crf),
        "-pix_fmt", "yuv420p", "-an",
        str(out_path),
    ]
    _run(cmd)
    return out_path


def _concat_segments(segments: list[Path], out_path: Path, workdir: Path) -> Path:
    list_file = workdir / "segments.txt"
    list_file.write_text(
        "".join(f"file '{seg.resolve().as_posix()}'\n" for seg in segments),
        encoding="utf-8",
    )
    _run([
        ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-c", "copy", str(out_path),
    ])
    return out_path


# --- Audio ------------------------------------------------------------------

def _music_bed(duration: float, workdir: Path, mood: dict[str, Any], brand: BrandKit) -> Path:
    """Synthesize a royalty-free, on-brand music bed with FFmpeg itself.

    No stock-music licence, no extra API: a filtered arpeggio + kick pattern at
    the mood's BPM. It is intentionally simple and sits under the voice at
    −19 dB, which is what a short-form ad bed should do.
    """
    bpm = int(mood.get("bpm", 120))
    beat = 60.0 / bpm
    mood_name = mood.get("mood", "modern_drive")
    out = workdir / "music.wav"

    if mood_name == "warm_acoustic":
        tones = "440 554 659 554"
        timbre = "sine"
    elif mood_name == "soft_lofi":
        tones = "330 415 494 415"
        timbre = "sine"
    elif mood_name == "percussive_energy":
        tones = "587 698 880 698"
        timbre = "triangle"
    else:
        tones = "523 659 784 659"
        timbre = "triangle"

    notes = tones.split()
    # Build a 4-note loop then repeat it with a low-passed kick.
    loop_len = beat * 4
    repeats = max(1, int(duration / loop_len) + 2)
    parts = []
    for i, note in enumerate(notes):
        parts.append(
            f"aevalsrc=if(lt(mod(t\\,{loop_len:.4f})\\,{beat:.4f}),sin(2*PI*{note}*t)*exp(-3.2*mod(t\\,{beat:.4f}))*0.22\\,0)"
            f":d={loop_len:.4f}"
        )
    chain = "".join(f"[{i}:a]" for i in range(len(parts)))
    filter_complex = (
        f"{chain}amix=inputs={len(parts)}:normalize=0,"
        f"aloop=loop={repeats}:size={int(loop_len * 44100)}:start=0,"
        "lowpass=f=3200,volume=0.9,"
        f"atrim=duration={duration:.2f}[bed]"
    )
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error"]
    for _ in parts:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono"]
    # Replace placeholder inputs with the generated sources via filter args:
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error"]
    src = "|".join(
        f"sin(2*PI*{note}*t)*exp(-3.2*mod(t\\,{beat:.4f}))*0.22" for note in notes
    )
    # One source that steps through the notes by time modulo the loop.
    expr = "0"
    for i, note in enumerate(notes):
        start = i * beat
        expr = (
            f"if(between(mod(t\\,{loop_len:.4f})\\,{start:.4f}\\,{start + beat:.4f})\\,"
            f"sin(2*PI*{note}*mod(t\\,{beat:.4f}))*exp(-3.5*mod(t\\,{beat:.4f}))*0.2\\,{expr})"
        )
    cmd += [
        "-f", "lavfi", "-i", f"aevalsrc={expr}:s=44100:d={duration:.2f}",
        "-f", "lavfi", "-i", f"aevalsrc=sin(2*PI*55*t)*exp(-12*mod(t\\,{beat*2:.4f}))*0.4:s=44100:d={duration:.2f}",
        "-filter_complex",
        "[0:a]lowpass=f=3000[lead];[1:a]lowpass=f=140[bass];[lead][bass]amix=inputs=2:normalize=0,"
        f"alimiter=limit=0.9,afade=t=in:d=0.5,afade=t=out:st={max(duration-1.5,0):.2f}:d=1.5[out]",
        "-map", "[out]", "-c:a", "pcm_s16le", str(out),
    ]
    _run(cmd)
    return out


def _mix_audio(
    video_path: Path,
    out_path: Path,
    duration: float,
    options: RenderOptions,
    mood: dict[str, Any],
    brand: BrandKit,
    workdir: Path,
) -> Path:
    music = Path(options.music_path) if options.music_path else _music_bed(duration, workdir, mood, brand)
    voice = Path(options.voice_path) if options.voice_path else None

    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_path)]
    if voice and voice.exists():
        cmd += ["-i", str(voice), "-i", str(music)]
        filter_complex = (
            f"[1:a]aresample=48000,volume={options.voice_gain_db}dB,"
            f"acompressor=threshold=-18dB:ratio=3:attack=8:release=180[voice];"
            f"[2:a]aresample=48000,volume={options.music_gain_db}dB[bed];"
            f"[voice][bed]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TRUE_PEAK_DB}:LRA=9[a]"
        )
        cmd += ["-filter_complex", filter_complex, "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-i", str(music)]
        filter_complex = (
            f"[1:a]aresample=48000,volume={options.music_gain_db}dB,"
            f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TRUE_PEAK_DB}:LRA=9[a]"
        )
        cmd += ["-filter_complex", filter_complex, "-map", "0:v", "-map", "[a]"]

    cmd += [
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-t", f"{duration:.3f}", "-shortest",
        "-movflags", "+faststart",
        str(out_path),
    ]
    _run(cmd)
    return out_path


# --- Captions ---------------------------------------------------------------

def render_captions_video(
    video_path: Path,
    captions: list[dict[str, Any]],
    out_path: Path,
    brand: BrandKit,
    plan: dict[str, Any],
    workdir: Path,
    crf: int = 18,
    preset: str = "medium",
    maxrate: str = "14M",
    minrate: str = "4M",
    bufsize: str = "28M",
) -> Path:
    """Burn Arabic caption cues as transparent PNG overlays with time windows.

    drawtext cannot shape Arabic, so each cue is drawn with Pillow (shaped,
    RTL-safe, inside the safe zone) and composited with enable=between(t,...).
    """
    if not captions:
        shutil.copyfile(video_path, out_path)
        return out_path

    style = plan.get("caption_style", "pill_bottom")
    accent = brand.color(_accent_key(plan))

    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_path)]
    usable: list[dict[str, Any]] = []
    for i, cue in enumerate(captions):
        overlay = framelib.caption_overlay_rgba(cue["text"], style, accent, i)
        if overlay is None:
            continue
        path = workdir / f"cap_{i:03d}.png"
        overlay.save(path)
        usable.append({**cue, "path": str(path)})
        cmd += ["-loop", "1", "-t", f"{max(cue['end'] - cue['start'], 0.2):.2f}", "-i", str(path)]

    if not usable:
        shutil.copyfile(video_path, out_path)
        return out_path

    parts = []
    last = "[0:v]"
    for i, cue in enumerate(usable):
        label = f"[v{i}]" if i < len(usable) - 1 else "[vout]"
        parts.append(
            f"{last}[{i + 1}:v]overlay=0:0:enable='between(t,{cue['start']:.2f},{cue['end']:.2f})'{label}"
        )
        last = label

    cmd += [
        "-filter_complex", ";".join(parts),
        "-map", "[vout]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", preset,
        "-crf", str(crf), "-maxrate", maxrate, "-minrate", minrate, "-bufsize", bufsize,
        "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart",
        str(out_path),
    ]
    _run(cmd)
    return out_path


def write_srt(captions: list[dict[str, Any]], out_path: str | Path) -> str:
    """Write the plan's cues as an SRT (RTL-safe plain text, no shaping)."""
    def stamp(seconds: float) -> str:
        ms = int(round(seconds * 1000))
        h, rem = divmod(ms, 3_600_000)
        m, rem = divmod(rem, 60_000)
        s, ms = divmod(rem, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    lines: list[str] = []
    for i, cue in enumerate(captions, start=1):
        lines.append(str(i))
        lines.append(f"{stamp(float(cue['start']))} --> {stamp(float(cue['end']))}")
        lines.append(cue["text"].strip())
        lines.append("")
    out_path = Path(out_path)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return str(out_path)


def _accent_key(plan: dict[str, Any]) -> str:
    return (plan.get("palette") or {}).get("accent_key", "accent")


# --- Public API -------------------------------------------------------------

def render_video(
    plan: dict[str, Any],
    brand: BrandKit,
    output_path: str | Path,
    options: Optional[RenderOptions] = None,
    workdir: Optional[str | Path] = None,
) -> dict[str, Any]:
    """Render a full script plan to a vertical MP4. Returns a render report."""
    options = options or RenderOptions()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    recipes = framelib.build_recipes(plan, brand)

    owns_workdir = workdir is None
    work = Path(workdir or tempfile.mkdtemp(prefix="montage_dz_"))
    work.mkdir(parents=True, exist_ok=True)

    try:
        segments: list[Path] = []
        for recipe in recipes:
            beat = plan["beats"][recipe.beat_index]
            seg = work / f"seg_{recipe.index:02d}.mp4"
            _render_beat_segment(recipe, beat, brand, plan, seg, work, options)
            segments.append(seg)

        stitched = _concat_segments(segments, work / "stitched.mp4", work)
        duration = probe_duration(stitched)

        with_audio = _mix_audio(stitched, work / "with_audio.mp4", duration, options, plan.get("music", {}), brand, work)

        final_tmp = work / "final.mp4"
        if options.burn_captions:
            render_captions_video(
                with_audio, plan.get("captions", []), final_tmp, brand, plan, work,
                crf=16, preset=options.preset,
                maxrate=options.max_bitrate, minrate=options.min_bitrate, bufsize="28M",
            )
        else:
            shutil.copyfile(with_audio, final_tmp)

        shutil.copyfile(final_tmp, output_path)
        plan["burn_captions"] = bool(options.burn_captions)
        report = {
            "output": str(output_path),
            "duration_seconds": round(probe_duration(output_path), 2),
            "beats": len(plan["beats"]),
            "shots": len(recipes),
            "segments": [str(s) for s in segments],
            "size_bytes": output_path.stat().st_size,
            "fps": VIDEO_FPS,
            "resolution": f"{VIDEO_WIDTH}x{VIDEO_HEIGHT}",
            "loudness_target": f"{TARGET_LUFS} LUFS / {TARGET_TRUE_PEAK_DB} dBTP",
            "captions_burned": bool(options.burn_captions and plan.get("captions")),
            "captions_srt": write_srt(plan.get("captions", []), Path(output_path).with_suffix(".srt"))
            if plan.get("captions") else None,
            "audio": "voice+music" if options.voice_path else "music-only",
        }
        (work / "render_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report
    finally:
        if owns_workdir and os.environ.get("MONTAGE_DZ_KEEP_WORKDIR") != "1":
            shutil.rmtree(work, ignore_errors=True)


def make_contact_sheet(plan: dict[str, Any], brand: BrandKit, output_path: str | Path) -> str:
    """Render one still per beat into a contact sheet — fast visual review."""
    recipes = framelib.build_recipes(plan, brand)
    thumbs = []
    for recipe in recipes:
        beat = plan["beats"][recipe.beat_index]
        frame = framelib.render_beat_frame(recipe, beat, brand, plan)
        thumbs.append(frame.resize((VIDEO_WIDTH // 5, VIDEO_HEIGHT // 5), Image.LANCZOS))

    cols = min(8, max(4, len(thumbs)))
    rows = (len(thumbs) + cols - 1) // cols
    tw, th = VIDEO_WIDTH // 4, VIDEO_HEIGHT // 4
    sheet = Image.new("RGB", (cols * tw, rows * th), (8, 9, 12))
    for i, thumb in enumerate(thumbs):
        sheet.paste(thumb, ((i % cols) * tw, (i // cols) * th))
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path)
    return str(output_path)
