"""Transcription tool wrapping faster-whisper / WhisperX.

Provides speech-to-text with word-level timestamps and optional speaker
diarization. Falls back gracefully when GPU or diarization dependencies
are not available.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ResumeSupport,
    ToolResult,
    ToolStability,
    ToolStatus,
    ToolTier,
)


class Transcriber(BaseTool):
    name = "transcriber"
    version = "0.1.0"
    tier = ToolTier.CORE
    capability = "analysis"
    provider = "whisperx"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = ["python:faster_whisper"]
    install_instructions = (
        "pip install faster-whisper  # CPU mode\n"
        "pip install faster-whisper[gpu]  # GPU mode (requires CUDA)\n"
        "pip install whisperx  # For diarization support"
    )
    agent_skills = ["speech-to-text"]

    capabilities = [
        "transcribe",
        "word_timestamps",
        "diarization",
        "language_detection",
    ]

    input_schema = {
        "type": "object",
        "required": ["input_path"],
        "properties": {
            "input_path": {"type": "string", "description": "Path to audio or video file"},
            "model_size": {
                "type": "string",
                "enum": ["tiny", "base", "small", "medium", "large-v2", "large-v3"],
                "default": "base",
            },
            "language": {"type": "string", "description": "ISO 639-1 language code, or null for auto-detect"},
            "diarize": {"type": "boolean", "default": False},
            "verbatim": {
                "type": "boolean",
                "default": False,
                "description": "Keep fillers, repeats and false starts (um, uh, 'we, we') instead of "
                "smoothing them away; transcribes pause-to-pause. Use when the transcript drives "
                "mis-speak cuts. Word times inside pauses are approximate: place cuts from audio levels.",
            },
            "output_dir": {"type": "string", "description": "Directory for output files"},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "segments": {"type": "array"},
            "word_timestamps": {"type": "array"},
            "language": {"type": "string"},
            "duration_seconds": {"type": "number"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=2,
        ram_mb=2048,
        vram_mb=0,  # CPU by default; GPU optional
        disk_mb=500,
        network_required=False,
    )

    retry_policy = RetryPolicy(max_retries=1, retryable_errors=["MemoryError"])
    resume_support = ResumeSupport.FROM_START
    idempotency_key_fields = ["input_path", "model_size", "language", "verbatim"]
    side_effects = ["writes transcript JSON to output_dir"]
    fallback = None
    user_visible_verification = [
        "Check transcript text against source audio",
        "Verify word timestamps align with speech",
    ]

    def get_status(self) -> ToolStatus:
        try:
            import faster_whisper  # noqa: F401
            return ToolStatus.AVAILABLE
        except ImportError:
            return ToolStatus.UNAVAILABLE

    def _has_diarization(self) -> bool:
        try:
            import whisperx  # noqa: F401
            return True
        except ImportError:
            return False

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        """Rough estimate: ~0.5x real-time on CPU for 'base' model."""
        return 60.0  # conservative default

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        input_path = Path(inputs["input_path"])
        model_size = inputs.get("model_size", "base")
        language = inputs.get("language")
        diarize = inputs.get("diarize", False)
        verbatim = inputs.get("verbatim", False)
        output_dir = Path(inputs.get("output_dir", input_path.parent))

        if not input_path.exists():
            return ToolResult(success=False, error=f"Input file not found: {input_path}")

        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            from faster_whisper import WhisperModel
        except ImportError:
            return ToolResult(
                success=False,
                error="faster-whisper is not installed. Run: pip install faster-whisper",
            )

        start = time.time()

        # faster-whisper executes through CTranslate2, so that runtime—not
        # PyTorch—is authoritative for CUDA availability and compute types.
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
            # Probing is advisory. CPU remains a safe deterministic baseline.
            pass

        def _transcribe_on(selected_device: str, selected_compute_type: str):
            model = WhisperModel(
                model_size,
                device=selected_device,
                compute_type=selected_compute_type,
            )
            if verbatim:
                # Whisper drops disfluencies unless the prompt shows them, it
                # stops conditioning on its own cleaned-up earlier text, and it
                # hears a few seconds at a time: on a whole file it still
                # swallows short isolated "um"s, so transcribe pause-to-pause.
                from faster_whisper.audio import decode_audio

                audio = decode_audio(str(input_path), sampling_rate=16000)
                runs = [
                    (audio[int(s * 16000):int(e * 16000)], s)
                    for s, e in self._verbatim_chunks(input_path, audio)
                ]
                options = {
                    "vad_filter": False,
                    "initial_prompt": "Um, uh, so, I mean, like, you know. We, we were, uh, going to.",
                    "condition_on_previous_text": False,
                }
            else:
                runs = [(str(input_path), 0.0)]
                options = {"vad_filter": True}

            parsed_segments = []
            parsed_words = []
            transcription_info = None
            for source, offset in runs:
                segments_iter, info = model.transcribe(
                    source,
                    language=language,
                    word_timestamps=True,
                    **options,
                )
                transcription_info = transcription_info or info
                # faster-whisper evaluates lazily. Draining the iterator here keeps
                # missing CUDA runtime libraries inside the fallback boundary.
                for seg in segments_iter:
                    seg_data = {
                        "id": len(parsed_segments),
                        "start": round(seg.start + offset, 3),
                        "end": round(seg.end + offset, 3),
                        "text": seg.text.strip(),
                    }

                    if seg.words:
                        words = []
                        for word in seg.words:
                            word_entry = {
                                "word": word.word,
                                "start": round(word.start + offset, 3),
                                "end": round(word.end + offset, 3),
                                "probability": round(word.probability, 3),
                            }
                            words.append(word_entry)
                            parsed_words.append(word_entry)
                        seg_data["words"] = words

                    parsed_segments.append(seg_data)

            duration = len(audio) / 16000 if verbatim else transcription_info.duration
            return parsed_segments, parsed_words, transcription_info, duration

        gpu_fallback_reason = None
        try:
            segments, word_timestamps, info, duration = _transcribe_on(device, compute_type)
        except Exception as exc:
            if device == "cpu":
                raise
            gpu_fallback_reason = f"{type(exc).__name__}: {exc}"
            device = "cpu"
            compute_type = "int8"
            segments, word_timestamps, info, duration = _transcribe_on(device, compute_type)

        detected_language = language or info.language

        # Optional diarization pass
        if diarize and self._has_diarization():
            segments = self._apply_diarization(
                str(input_path), segments, detected_language
            )

        elapsed = time.time() - start

        result_data = {
            "segments": segments,
            "word_timestamps": word_timestamps,
            "language": detected_language,
            "duration_seconds": round(duration, 3),
            "model_size": model_size,
            "device": device,
            "compute_type": compute_type,
            "gpu_fallback_reason": gpu_fallback_reason,
        }

        # Write transcript JSON
        output_path = output_dir / f"{input_path.stem}_transcript.json"
        output_path.write_text(json.dumps(result_data, indent=2), encoding="utf-8")

        return ToolResult(
            success=True,
            data=result_data,
            artifacts=[str(output_path)],
            duration_seconds=round(elapsed, 2),
        )

    @staticmethod
    def _verbatim_chunks(
        input_path: Path, audio: Any, max_seconds: float = 12.0
    ) -> list[tuple[float, float]]:
        """Split at pauses into chunks of at most ``max_seconds``.

        Pauses come from silence_cutter's detector, with the threshold set
        10 dB under the loud end of the speech so it follows the recording
        level instead of a fixed -35 dB that marks quiet speech as silence.
        silencedetect compares peaks, so the margin is smaller than an RMS
        gap between speech and room tone would suggest.
        """
        import numpy as np

        from tools.video.silence_cutter import SilenceCutter

        frames = audio[: len(audio) // 1600 * 1600].reshape(-1, 1600)
        levels = 20 * np.log10(np.sqrt((frames**2).mean(axis=1)) + 1e-9)
        threshold = float(np.percentile(levels, 90)) - 10
        pauses = SilenceCutter()._detect_silence(input_path, round(threshold, 1), 0.3)
        total = len(audio) / 16000

        bounds = [0.0]
        previous = None
        for mid in [(p["start"] + p["end"]) / 2 for p in pauses] + [total]:
            if mid - bounds[-1] > max_seconds and previous and previous > bounds[-1]:
                bounds.append(previous)
            previous = mid
        bounds.append(total)
        # Without VAD, Whisper invents words ("Thank you.") in pure room tone.
        return [
            (start, end)
            for start, end in zip(bounds, bounds[1:])
            if levels[int(start * 10):max(int(end * 10), int(start * 10) + 1)].max() > threshold
        ]

    def _apply_diarization(
        self,
        audio_path: str,
        segments: list[dict],
        language: str,
    ) -> list[dict]:
        """Apply WhisperX diarization to assign speaker labels."""
        try:
            import whisperx

            # Load audio for alignment
            audio = whisperx.load_audio(audio_path)

            # Align segments with word timestamps
            align_model, align_metadata = whisperx.load_align_model(
                language_code=language, device="cpu"
            )
            aligned = whisperx.align(
                segments, align_model, align_metadata, audio, device="cpu"
            )

            # Diarize
            import os
            hf_token = os.environ.get("HF_TOKEN")
            if not hf_token:
                # Can't diarize without HuggingFace token for pyannote
                return segments

            diarize_model = whisperx.DiarizationPipeline(
                use_auth_token=hf_token, device="cpu"
            )
            diarize_segments = diarize_model(audio)
            result = whisperx.assign_word_speakers(diarize_segments, aligned)

            return result.get("segments", segments)
        except Exception:
            # Diarization is best-effort; return original segments on failure
            return segments
