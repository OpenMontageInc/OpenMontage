"""Audio mixer tool wrapping FFmpeg and pydub.

Mixes speech, music, and SFX tracks with support for ducking, fades,
and volume normalization. Falls back to FFmpeg-only mode if pydub is
not installed.
"""

from __future__ import annotations

import math
import re
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolStability,
    ToolStatus,
    ToolTier,
)


# amix ignores a late first timestamp, so filters that depend on time must count
# samples to agree with it. Unrounded, the values can drift and drop samples.
_NUMBER_SAMPLES = "asetpts='round(N/SR/TB)'"


class AudioMixer(BaseTool):
    name = "audio_mixer"
    version = "0.1.3"
    tier = ToolTier.CORE
    capability = "audio_processing"
    provider = "ffmpeg"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["cmd:ffmpeg"]
    install_instructions = (
        "FFmpeg is required. pydub is optional for advanced mixing:\n"
        "pip install pydub"
    )
    agent_skills = ["ffmpeg", "video-toolkit"]

    capabilities = ["mix", "duck", "fade", "normalize", "extract_audio", "segmented_music"]

    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["mix", "duck", "extract", "full_mix", "segmented_music"],
                "description": (
                    "mix: layer multiple tracks with volume/delay/fades. "
                    "duck: lower music volume when speech is present. "
                    "extract: extract audio from video file. "
                    "full_mix: combine narration tracks + music with ducking + normalize "
                    "in a single call (preferred for compose-director). "
                    "segmented_music: mix music into a video only during specified "
                    "time segments (e.g. music during talking head, silence during "
                    "showcase clips)."
                ),
            },
            "tracks": {
                "type": "array",
                "description": (
                    "Audio tracks for mix/duck operations (advanced format). "
                    "For duck, each track needs a 'role' of 'speech' or 'music'. "
                    "For the simple duck API, use primary_audio/secondary_audio instead."
                ),
                "items": {
                    "type": "object",
                    "required": ["path", "role"],
                    "properties": {
                        "path": {"type": "string"},
                        "role": {
                            "type": "string",
                            "enum": ["speech", "music", "sfx", "primary", "secondary"],
                        },
                        "volume": {
                            "type": "number",
                            "minimum": 0,
                            "maximum": 1.0,
                            "default": 1.0,
                        },
                        "start_seconds": {"type": "number", "minimum": 0},
                        "fade_in_seconds": {"type": "number", "minimum": 0},
                        "fade_out_seconds": {"type": "number", "minimum": 0},
                    },
                },
            },
            "primary_audio": {
                "type": "string",
                "description": (
                    "Path to primary/speech audio track (duck operation, simple format). "
                    "This is the track that stays at full volume (e.g. narration/dialogue). "
                    "Use with secondary_audio as an alternative to the tracks array."
                ),
            },
            "secondary_audio": {
                "type": "string",
                "description": (
                    "Path to secondary/music audio track (duck operation, simple format). "
                    "This track gets ducked (volume lowered) when primary audio is present. "
                    "Use with primary_audio as an alternative to the tracks array."
                ),
            },
            "duck_level": {
                "type": "number",
                "description": (
                    "Ducking attenuation in dB for the secondary track (duck operation, "
                    "simple format). Negative values reduce volume, e.g. -12 means duck "
                    "by 12dB. Converted to a linear ratio internally. Default: -12."
                ),
                "default": -12,
            },
            "input_path": {"type": "string", "description": "Input for extract operation"},
            "output_path": {"type": "string"},
            "ducking": {
                "type": "object",
                "description": (
                    "Advanced ducking parameters. Works with both the simple "
                    "(primary_audio/secondary_audio) and advanced (tracks) formats."
                ),
                "properties": {
                    "enabled": {"type": "boolean", "default": True},
                    "music_volume_during_speech": {
                        "type": "number", "minimum": 0, "maximum": 1.0, "default": 0.15,
                        "description": (
                            "full_mix: gain applied to the music while speech is "
                            "present, on top of the track's own volume (0.15 is "
                            "-16.5 dB). Music outside speech keeps its track volume."
                        ),
                    },
                    "attack_ms": {"type": "number", "default": 200},
                    "release_ms": {"type": "number", "default": 500},
                },
            },
            "normalize": {"type": "boolean", "default": True},
            "loudnorm_target": {
                "type": "number",
                "default": -16,
                "minimum": -40,
                "maximum": 0,
                "description": (
                    "Integrated loudness target (LUFS) for the loudnorm filter when "
                    "normalize=true. Default -16 (Apple Podcasts). Pass -14 for "
                    "YouTube/TikTok/IG per sound-design.md. Matches the "
                    "edit_decisions.metadata.loudnorm_target convention — directors "
                    "should forward that field here so the executed loudness matches "
                    "the platform the asset targets."
                ),
            },
            "video_path": {
                "type": "string",
                "description": (
                    "Path to the assembled video (segmented_music operation). "
                    "Music is mixed into this video's audio at specified segments."
                ),
            },
            "music_path": {
                "type": "string",
                "description": "Path to background music file (segmented_music operation).",
            },
            "music_volume": {
                "type": "number",
                "minimum": 0,
                "maximum": 1.0,
                "default": 0.20,
                "description": "Volume level for music during active segments.",
            },
            "segments": {
                "type": "array",
                "description": (
                    "Time segments where music should play (segmented_music operation). "
                    "Each segment: {start: seconds, end: seconds}. Music fades in/out "
                    "at segment boundaries. Outside these segments, music is silent."
                ),
                "items": {
                    "type": "object",
                    "required": ["start", "end"],
                    "properties": {
                        "start": {"type": "number", "minimum": 0},
                        "end": {"type": "number", "minimum": 0},
                    },
                },
            },
            "fade_duration": {
                "type": "number",
                "default": 0.5,
                "description": (
                    "Duration of fade in/out at segment boundaries (seconds). "
                    "Capped at half each segment length for short cues."
                ),
            },
            "target_duration": {
                "type": "number",
                "exclusiveMinimum": 0,
                "description": (
                    "full_mix only. Exact output length in seconds. Pads a short "
                    "mix and trims a long mix so audio matches the composition."
                ),
            },
        },
    }

    resource_profile = ResourceProfile(cpu_cores=2, ram_mb=1024, vram_mb=0, disk_mb=500)
    idempotency_key_fields = [
        "operation", "tracks", "ducking", "primary_audio", "secondary_audio",
        "duck_level", "input_path", "normalize", "loudnorm_target",
        "video_path", "music_path", "music_volume", "segments",
        "fade_duration", "target_duration",
    ]
    side_effects = ["writes mixed audio file to output_path"]
    user_visible_verification = [
        "Listen to mixed output and verify speech clarity and music ducking",
    ]

    @staticmethod
    def _loudnorm_filter(inputs: dict[str, Any], in_label: str, out_label: str) -> str:
        """Build a loudnorm filter graph edge honoring the per-call LUFS target.

        The integrated loudness target (``I=``) was historically hard-coded to
        -16 (podcast/Apple). sound-design.md targets -14 for YouTube/TikTok/IG,
        and edit_decisions.metadata.loudnorm_target is the declarative form.
        Forward that value (or pass loudnorm_target directly) so the executed
        loudness matches the target platform instead of silently defaulting.
        """
        target = inputs.get("loudnorm_target", -16)
        try:
            target = float(target)
        except (TypeError, ValueError):
            target = -16.0
        # Clamp to a sane loudness range to avoid malformed ffmpeg args.
        target = max(-40.0, min(0.0, target))
        # loudnorm upsamples to 192 kHz internally; resample back so the mix
        # lands at a delivery rate instead of a 4x-oversized file.
        return f"[{in_label}]loudnorm=I={target}:LRA=11:TP=-1.5,aresample=48000[{out_label}]"

    @staticmethod
    def _limiter_filter(in_label: str, out_label: str) -> str:
        """Clip guard for output paths that skip loudnorm.

        Every amix here runs with normalize=0 so tracks keep the levels the
        caller set, which means overlapping tracks can sum past full scale.
        With normalize=true, loudnorm's true-peak limiter absorbs that; without
        it the overs would hard-clip when the float mix is written as integer
        PCM. limit=1 only engages above 0 dBFS, so in-range audio passes at
        its original level; level=0 stops alimiter from re-gaining the output.
        The 5 ms lookahead delay is left uncompensated because the ``latency``
        option is missing from older FFmpeg builds (e.g. 4.x).
        """
        return f"[{in_label}]alimiter=limit=1:level=0[{out_label}]"

    def _probe_seconds(self, path: str) -> float | None:
        """Container duration in seconds, or None when ffprobe cannot tell."""
        cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
        try:
            value = float(self.run_command(cmd).stdout.strip().split("\n")[0])
        except Exception:
            return None
        return value if math.isfinite(value) and value > 0 else None

    @staticmethod
    def _sidechain(main: str, key: str, out: str, attack: Any, release: Any, music_seconds: float | None) -> str:
        """Duck ``main`` by ``key`` without losing the end of ``main``.

        sidechaincompress stops as soon as either input ends and drops samples
        it has queued but not yet matched with the other input. On threaded
        ffmpeg builds (7+) one input often arrives well ahead of the other, so
        the music bed was cut short at random (about 1 run in 30 on CI). Both
        inputs are padded with silence so neither ends, and the output is
        trimmed to the music's real length; that trim is what ends the stream.
        Without a known length only the key is padded, the previous behaviour.
        """
        compress = (f"sidechaincompress=threshold=0.02:ratio=9:attack={attack}:release={release}:"
                    "level_sc=1:mix=0.9")
        if music_seconds:
            return (f"{main}apad[sc_main];{key}apad[sc_key];"
                    f"[sc_main][sc_key]{compress},atrim=duration={music_seconds:.6f}{out}")
        return f"{key}apad[sc_key];{main}[sc_key]{compress}{out}"

    def _track_filters(self, track: dict[str, Any]) -> list[str]:
        """Build per-track filters on the source timeline before scheduling it.

        ``afade=t=out`` defaults to ``st=0``. Applying it after ``adelay``
        therefore fades the delay silence instead of the source audio, leaving
        a delayed track silent by the time it starts. Fade source samples first
        and add the timeline delay last so both fades follow the track itself.
        """
        filters = []
        volume = track.get("volume", 1.0)
        delay_ms = int(track.get("start_seconds", 0) * 1000)
        fade_in = track.get("fade_in_seconds", 0)
        fade_out = track.get("fade_out_seconds", 0)

        if volume != 1.0:
            filters.append(f"volume={volume}")
        if fade_in > 0:
            filters.append(f"afade=t=in:d={fade_in}")
        if fade_out > 0:
            duration_cmd = [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "csv=p=0",
                track["path"],
            ]
            probed = self.run_command(duration_cmd).stdout.strip().split("\n")[0]
            try:
                duration = float(probed)
            except ValueError:
                duration = math.nan
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError(
                    f"Audio duration is missing or invalid for {track['path']} "
                    f"(ffprobe reported {probed!r}); regenerate or repair the "
                    "track before applying fade_out_seconds."
                )
            fade_start = max(0.0, duration - float(fade_out))
            filters.append(f"afade=t=out:st={fade_start}:d={fade_out}")
        if delay_ms > 0:
            filters.append(f"adelay={delay_ms}:all=1")

        return filters

    def _speech_intervals(self, track: dict[str, Any]) -> list[tuple[float, float]]:
        """Find where a speech track is audible, in seconds on the mix timeline."""
        # Analyze without the delay, so a late track does not decode its silence.
        chain = ",".join([
            *self._track_filters({**track, "start_seconds": 0}),
            "aresample=16000,asetnsamples=n=320:p=0",  # 20 ms windows
            "astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=RMS_level",
            "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
        ])
        output = self.run_command([
            "ffmpeg", "-v", "error", "-i", track["path"],
            "-map", "0:a:0", "-af", chain, "-f", "null", "-",
        ]).stdout
        levels = [
            max(float(level), -120.0)
            for level in re.findall(r"RMS_level=(-?(?:inf|[\d.]+))", output)
        ]
        if not levels:
            return []
        # The loudest level held for 0.1 s: a click is loud but too short.
        held = [min(levels[i:i + 5]) for i in range(max(1, len(levels) - 4))]
        voice = max(held)
        if voice <= -60:
            return []
        # Quiet lines count as speech down to 35 dB below that level, or down
        # to just above the background noise when there is more of it.
        noise = sorted(levels)[len(levels) // 10]
        threshold = max(voice - 35, min(noise + 6, voice - 26))

        offset = max(0, int(track.get("start_seconds", 0) * 1000)) / 1000
        intervals = []
        start = None
        for i, level in enumerate([*levels, -120.0]):
            if level > threshold and start is None:
                start = i
            elif level <= threshold and start is not None:
                intervals.append((offset + start * 0.02, offset + i * 0.02))
                start = None
        return intervals

    @staticmethod
    def _duck_filters(
        intervals: list[tuple[float, float]], level: float, attack: float, release: float
    ) -> list[str]:
        """Build filters that hold music at ``level`` during the speech intervals.

        The music reaches ``level`` as the speech starts and begins to recover
        when it ends. Intervals too close together for a full recovery, or less
        than 0.25 s apart, are joined so the music does not pump between words.
        """
        attack, release = max(attack, 0.001), max(release, 0.001)
        joined: list[list[float]] = []
        for start, end in sorted(intervals):
            if joined and start - joined[-1][1] <= max(attack + release, 0.25):
                joined[-1][1] = max(joined[-1][1], end)
            else:
                joined.append([start, end])
        if not joined:
            return []
        # The volume is updated once per audio frame, so short frames keep the
        # ramps smooth. FFmpeg rejects very long expressions, so each filter
        # holds up to 50 dips and only runs over its own stretch of the mix.
        filters = [_NUMBER_SAMPLES, "asetnsamples=n=64:p=0"]
        for i in range(0, len(joined), 50):
            group = joined[i:i + 50]
            dips = "+".join(
                f"clip(min((t-{start - attack:.3f})/{attack:.3f},({end + release:.3f}-t)/{release:.3f}),0,1)"
                for start, end in group
            )
            filters.append(
                f"volume='1-{1 - level:.4f}*({dips})':eval=frame:"
                f"enable='between(t,{group[0][0] - attack:.3f},{group[-1][1] + release:.3f})'"
            )
        return filters

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        operation = inputs["operation"]
        start = time.time()

        try:
            if operation == "mix":
                result = self._mix(inputs)
            elif operation == "duck":
                result = self._duck(inputs)
            elif operation == "extract":
                result = self._extract(inputs)
            elif operation == "full_mix":
                result = self._full_mix(inputs)
            elif operation == "segmented_music":
                result = self._segmented_music(inputs)
            else:
                return ToolResult(success=False, error=f"Unknown operation: {operation}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))

        result.duration_seconds = round(time.time() - start, 2)
        return result

    def _mix(self, inputs: dict[str, Any]) -> ToolResult:
        """Mix multiple audio tracks into one output."""
        tracks = inputs.get("tracks", [])
        if not tracks:
            return ToolResult(success=False, error="No tracks provided")

        output_path = Path(inputs.get("output_path", "mixed_audio.wav"))
        normalize = inputs.get("normalize", True)

        # Validate all inputs exist
        for t in tracks:
            if not Path(t["path"]).exists():
                return ToolResult(success=False, error=f"Track not found: {t['path']}")

        # Build FFmpeg complex filter for mixing
        filter_parts = []
        input_args = []

        for i, track in enumerate(tracks):
            input_args.extend(["-i", track["path"]])
            filters = self._track_filters(track)

            if filters:
                filter_chain = ",".join(filters)
                filter_parts.append(f"[{i}:a]{filter_chain}[a{i}]")
            else:
                filter_parts.append(f"[{i}:a]acopy[a{i}]")

        # Amix all processed streams. normalize=0: amix's default normalize=1
        # scales every input by 1/N (re-scaling again as inputs end), which
        # silently overrides the per-track `volume` the caller set.
        mix_inputs = "".join(f"[a{i}]" for i in range(len(tracks)))
        filter_parts.append(
            f"{mix_inputs}amix=inputs={len(tracks)}:duration=longest:dropout_transition=2:normalize=0[mixed]"
        )

        if normalize:
            filter_parts.append(self._loudnorm_filter(inputs, "mixed", "out"))
        else:
            filter_parts.append(self._limiter_filter("mixed", "out"))

        filter_complex = ";".join(filter_parts)

        cmd = ["ffmpeg", "-y"]
        cmd.extend(input_args)
        cmd.extend(["-filter_complex", filter_complex])
        cmd.extend(["-map", "[out]", str(output_path)])

        self.run_command(cmd)

        return ToolResult(
            success=True,
            data={
                "operation": "mix",
                "track_count": len(tracks),
                "output": str(output_path),
                "normalized": normalize,
            },
            artifacts=[str(output_path)],
        )

    def _duck(self, inputs: dict[str, Any]) -> ToolResult:
        """Apply ducking: lower music volume when speech is present.

        Accepts two input formats:

        Simple format (preferred for agents):
            {
                "operation": "duck",
                "primary_audio": "speech.mp3",
                "secondary_audio": "music.mp3",
                "duck_level": -12,
                "output_path": "out.wav"
            }

        Advanced format (tracks array):
            {
                "operation": "duck",
                "tracks": [
                    {"path": "speech.mp3", "role": "primary"},  # or "speech"
                    {"path": "music.mp3", "role": "secondary"}  # or "music"
                ],
                "output_path": "out.wav"
            }
        """
        ducking = inputs.get("ducking", {})
        output_path = Path(inputs.get("output_path", "ducked_audio.wav"))

        # --- Resolve speech/music paths from either input format ---
        speech_path = None
        music_path = None

        # Simple format: primary_audio / secondary_audio
        if "primary_audio" in inputs or "secondary_audio" in inputs:
            speech_path = inputs.get("primary_audio")
            music_path = inputs.get("secondary_audio")
            # If duck_level (dB) is provided, convert to linear ratio for
            # music_volume_during_speech.  e.g. -12 dB -> 10^(-12/20) ~ 0.25
            if "duck_level" in inputs and "ducking" not in inputs:
                import math
                db = inputs["duck_level"]
                ducking = dict(ducking)  # copy so we don't mutate caller
                ducking.setdefault(
                    "music_volume_during_speech",
                    round(math.pow(10, db / 20), 4),
                )

        # Advanced format: tracks array with role field
        tracks = inputs.get("tracks", [])
        if tracks and speech_path is None and music_path is None:
            # Support both naming conventions: speech/music and primary/secondary
            speech_tracks = [
                t for t in tracks if t.get("role") in ("speech", "primary")
            ]
            music_tracks = [
                t for t in tracks if t.get("role") in ("music", "secondary")
            ]
            if speech_tracks:
                speech_path = speech_tracks[0]["path"]
            if music_tracks:
                music_path = music_tracks[0]["path"]

        if not speech_path or not music_path:
            return ToolResult(
                success=False,
                error=(
                    "Ducking requires a primary (speech) and secondary (music) track. "
                    "Provide either primary_audio/secondary_audio params, or a tracks "
                    "array with role='speech'/'primary' and role='music'/'secondary'."
                ),
            )

        # Use FFmpeg sidechaincompress for ducking
        music_vol = ducking.get("music_volume_during_speech", 0.15)
        # FFmpeg sidechaincompress accepts milliseconds, like this API.
        attack = ducking.get("attack_ms", 200)
        release = ducking.get("release_ms", 500)

        # Sidechain compress: use speech as the key signal to duck music.
        filter_complex = (
            self._sidechain("[1:a]", "[0:a]", "[ducked]", attack, release,
                            self._probe_seconds(music_path)) + ";"
            f"[ducked]volume={music_vol * 3}[music_out];"  # compensate sidechain level
            # normalize=0: the default normalize=1 halves both inputs, so the
            # speech came out 6 dB down. No loudnorm follows, so guard clipping.
            f"[0:a][music_out]amix=inputs=2:duration=longest:normalize=0[mixed];"
            + self._limiter_filter("mixed", "out")
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", speech_path,
            "-i", music_path,
            "-filter_complex", filter_complex,
            "-map", "[out]",
            str(output_path),
        ]

        self.run_command(cmd)

        return ToolResult(
            success=True,
            data={
                "operation": "duck",
                "speech_track": speech_path,
                "music_track": music_path,
                "output": str(output_path),
            },
            artifacts=[str(output_path)],
        )

    def _extract(self, inputs: dict[str, Any]) -> ToolResult:
        """Extract audio from a video file."""
        input_path = Path(inputs["input_path"])
        if not input_path.exists():
            return ToolResult(success=False, error=f"Input not found: {input_path}")

        output_path = Path(
            inputs.get("output_path", str(input_path.with_suffix(".wav")))
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_path),
            "-vn",
            str(output_path),
        ]

        self.run_command(cmd)

        return ToolResult(
            success=True,
            data={
                "operation": "extract",
                "input": str(input_path),
                "output": str(output_path),
            },
            artifacts=[str(output_path)],
        )

    def _full_mix(self, inputs: dict[str, Any]) -> ToolResult:
        """One-call mix: layer narration tracks, add music with ducking, normalize.

        This is the preferred operation for the compose-director skill.
        It combines mix + duck + normalize in a single FFmpeg filter graph.

        Input format:
            {
                "operation": "full_mix",
                "tracks": [
                    {"path": "narration_s1.mp3", "role": "speech", "start_seconds": 0},
                    {"path": "narration_s2.mp3", "role": "speech", "start_seconds": 10.5},
                    {"path": "music.mp3", "role": "music", "volume": 0.3}
                ],
                "ducking": {
                    "enabled": true,
                    "music_volume_during_speech": 0.15,
                    "attack_ms": 200,
                    "release_ms": 500
                },
                "normalize": true,
                "output_path": "mixed_audio.wav"
            }
        """
        tracks = inputs.get("tracks", [])
        if not tracks:
            return ToolResult(success=False, error="No tracks provided for full_mix")

        output_path = Path(inputs.get("output_path", "full_mix_output.wav"))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        normalize = inputs.get("normalize", True)
        ducking = inputs.get("ducking", {"enabled": True})
        target_duration = inputs.get("target_duration")
        target: float | None = None
        if target_duration is not None:
            try:
                target = float(target_duration)
            except (TypeError, ValueError):
                return ToolResult(success=False, error="target_duration must be a positive number")
            if target <= 0:
                return ToolResult(success=False, error="target_duration must be greater than zero")

        speech_tracks = [t for t in tracks if t.get("role") in ("speech", "primary")]
        music_tracks = [t for t in tracks if t.get("role") in ("music", "secondary")]
        sfx_tracks = [t for t in tracks if t.get("role") == "sfx"]
        all_tracks = speech_tracks + music_tracks + sfx_tracks

        if not all_tracks:
            return ToolResult(success=False, error="No valid tracks (need speech/music/sfx roles)")

        # Validate all files exist
        for t in all_tracks:
            if not Path(t["path"]).exists():
                return ToolResult(success=False, error=f"Track not found: {t['path']}")

        # Duck with a volume envelope computed from where the speech is. A
        # sidechain compressor would make the depth follow the voice's level.
        duck_enabled = ducking.get("enabled", True) if isinstance(ducking, dict) else bool(ducking)
        duck_filters: list[str] = []
        if duck_enabled and speech_tracks and music_tracks:
            duck_params = ducking if isinstance(ducking, dict) else {}
            duck_filters = self._duck_filters(
                [interval for t in speech_tracks for interval in self._speech_intervals(t)],
                level=duck_params.get("music_volume_during_speech", 0.15),
                attack=duck_params.get("attack_ms", 200) / 1000,
                release=duck_params.get("release_ms", 500) / 1000,
            )

        # Build FFmpeg inputs and filter graph
        input_args = []
        filter_parts = []

        for i, track in enumerate(all_tracks):
            input_args.extend(["-i", track["path"]])
            filters = self._track_filters(track)
            if track in music_tracks:
                filters.extend(duck_filters)

            if filters:
                filter_chain = ",".join(filters)
                filter_parts.append(f"[{i}:a]{filter_chain}[a{i}]")
            else:
                filter_parts.append(f"[{i}:a]acopy[a{i}]")

        # normalize=0: amix's default normalize=1 divides every input by the
        # input count, so N narration segments came out 20*log10(N) dB quiet and
        # the music buried the voice. Each track stays at the level the caller set.
        all_labels = "".join(f"[a{i}]" for i in range(len(all_tracks)))
        filter_parts.append(
            f"{all_labels}amix=inputs={len(all_tracks)}:duration=longest:dropout_transition=2:normalize=0[premix]"
        )

        # If the caller knows the video duration, make that the authoritative
        # mix length before loudness normalization: apad extends short audio
        # and atrim caps long audio. A first track with no samples leaves the
        # premix without usable timestamps, so number its samples first.
        premix_label = "premix"
        if target is not None:
            filter_parts.append(
                f"[premix]{_NUMBER_SAMPLES},apad,atrim=duration={target},"
                "asetpts=PTS-STARTPTS[premix_duration]"
            )
            premix_label = "premix_duration"

        # Normalize
        if normalize:
            filter_parts.append(self._loudnorm_filter(inputs, premix_label, "out"))
        else:
            filter_parts.append(self._limiter_filter(premix_label, "out"))

        filter_complex = ";".join(p for p in filter_parts if p)

        cmd = ["ffmpeg", "-y"]
        cmd.extend(input_args)
        cmd.extend(["-filter_complex", filter_complex])
        cmd.extend(["-map", "[out]"])
        if target is not None:
            cmd.extend(["-t", str(target)])
        cmd.append(str(output_path))

        self.run_command(cmd)

        return ToolResult(
            success=True,
            data={
                "operation": "full_mix",
                "speech_tracks": len(speech_tracks),
                "music_tracks": len(music_tracks),
                "sfx_tracks": len(sfx_tracks),
                "ducking_enabled": duck_enabled,
                "normalized": normalize,
                "target_duration": target_duration,
                "output": str(output_path),
            },
            artifacts=[str(output_path)],
        )

    def _segmented_music(self, inputs: dict[str, Any]) -> ToolResult:
        """Mix background music into a video only during specified time segments.

        Uses FFmpeg volume expressions with smooth fades at segment boundaries.
        Music is silent outside the specified segments.

        Input format:
            {
                "operation": "segmented_music",
                "video_path": "assembled.mp4",
                "music_path": "bg_music.mp3",
                "music_volume": 0.20,
                "segments": [
                    {"start": 0, "end": 17.0},
                    {"start": 167.0, "end": 175.0}
                ],
                "fade_duration": 0.5,
                "output_path": "final_with_music.mp4"
            }
        """
        video_path = inputs.get("video_path")
        music_path = inputs.get("music_path")
        output_path = Path(inputs.get("output_path", "segmented_music_output.mp4"))
        segments = inputs.get("segments", [])
        music_volume = inputs.get("music_volume", 0.20)
        fade_dur = inputs.get("fade_duration", 0.5)

        if not video_path or not Path(video_path).exists():
            return ToolResult(success=False, error=f"Video not found: {video_path}")
        if not music_path or not Path(music_path).exists():
            return ToolResult(success=False, error=f"Music not found: {music_path}")
        if not segments:
            return ToolResult(success=False, error="No segments specified")

        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Get video duration
        dur_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "csv=p=0",
            video_path,
        ]
        total_dur = float(self.run_command(dur_cmd).stdout.strip().split("\n")[0])

        # Build volume expression for each segment with smooth fades
        parts = []
        for seg in sorted(segments, key=lambda s: s["start"]):
            s = seg["start"]
            e = seg["end"]
            # Short cues still need disjoint fade-in/fade-out intervals.
            # Otherwise the fade-in branch can keep playing after `e`.
            segment_fade = min(fade_dur, (e - s) / 2)
            fade_in_end = s + segment_fade
            fade_out_start = e - segment_fade
            parts.append(
                f"if(lt(t,{s}),0,"
                f"if(lt(t,{fade_in_end}),{music_volume}*(t-{s})/{segment_fade},"
                f"if(lt(t,{fade_out_start}),{music_volume},"
                f"if(lt(t,{e}),{music_volume}*({e}-t)/{segment_fade},"
                f"0))))"
            )

        vol_expr = "+".join(f"({p})" for p in parts) if len(parts) > 1 else parts[0]

        filter_complex = (
            f"[1:a]atrim=0:{total_dur},asetpts=PTS-STARTPTS,"
            f"volume='{vol_expr}':eval=frame[music_shaped];"
            f"[0:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[speech];"
            f"[music_shaped]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[music_fmt];"
            # normalize=0: amix's default normalize=1 divides every input by the
            # input count (here x0.5 / -6 dB), which would permanently attenuate
            # the narration across the whole timeline — including stretches where
            # the music volume expression is 0. The music is already scaled by the
            # `volume` expression, so speech must pass at unity. Unlike _mix/
            # _full_mix, this path has no loudnorm stage to mask the halving.
            f"[speech][music_fmt]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-stream_loop", "-1",
            "-i", music_path,
            "-filter_complex", filter_complex,
            "-map", "0:v",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            str(output_path),
        ]

        self.run_command(cmd)

        if not output_path.exists():
            return ToolResult(success=False, error="No output produced")

        return ToolResult(
            success=True,
            data={
                "operation": "segmented_music",
                "video": video_path,
                "music": music_path,
                "segments": segments,
                "music_volume": music_volume,
                "fade_duration": fade_dur,
                "output": str(output_path),
            },
            artifacts=[str(output_path)],
        )
