"""dz_voice_narrate — narrate a plan with the registered Algerian Darja voice"""

from __future__ import annotations

from typing import Any

from tools.base_tool import BaseTool, ToolResult, ToolRuntime, ToolStability, ToolTier

from tools.montage_dz._common import brand


class DzVoiceNarrate(BaseTool):
    name = "dz_voice_narrate"
    version = "1.0.0"
    tier = ToolTier.VOICE
    # Not a generic TTS provider: it speaks only through the studio's registered
    # Darja profile, so it must not appear in the `tts` provider catalog where
    # selector logic would try to route arbitrary text through it.
    capability = "dz_narration"
    provider = "montage_dz"
    stability = ToolStability.BETA
    runtime = ToolRuntime.API
    agent_skills = ["montage-dz-darja-ads", "elevenlabs"]

    capabilities = ["text_to_speech", "voice_cloning", "beat_alignment"]
    supports = {
        "algerian_darja": True,
        "voice_profile": True,
        "beat_aligned": True,
        "offline_placeholder_for_preview": True,
    }
    best_for = ["narrating a planned DZ ad", "re-recording one failing beat"]

    input_schema = {
        "type": "object",
        "required": ["plan"],
        "properties": {
            "plan": {"type": "object", "description": "a plan dict from dz_creative_plan"},
            "profile_id": {"type": "string", "default": "dz-narrator-v1"},
            "engine": {
                "type": "string",
                "enum": ["auto", "espeak", "piper"],
                "description": "local engine; the hosted clone is used only when a key AND a profile exist",
            },
            "output_path": {"type": "string"},
            "allow_placeholder": {"type": "boolean", "default": False},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "audio_path": {"type": "string"},
            "status": {"type": "string"},
            "duration": {"type": "number"},
            "timings": {"type": "array"},
        },
    }

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        from montage_dz import voice
        from montage_dz.brand import load_brand

        plan = inputs.get("plan")
        if not isinstance(plan, dict) or not plan.get("beats"):
            return ToolResult(success=False, error="input 'plan' must be a plan dict with beats")

        profile_id = inputs.get("profile_id") or "dz-narrator-v1"
        try:
            profile = voice.load_profile(profile_id)
        except FileNotFoundError:
            profile = None

        if inputs.get("allow_placeholder") and profile is None:
            # Explicit preview request: the library then writes correctly timed
            # silence and reports status "silent_placeholder".
            import os

            os.environ["MONTAGE_DZ_ALLOW_SILENT_VOICE"] = "1"

        engine = inputs.get("engine")
        if engine:
            import os as _os

            _os.environ["MONTAGE_DZ_VOICE_ENGINE"] = str(engine)

        result = voice.narrate(
            plan,
            profile=profile,
            output_path=inputs.get("output_path"),
            align_to_beats=True,
        )
        data = {
            "audio_path": result.audio_path,
            "audio_paths": result.audio_paths,
            "status": result.status,
            "duration": result.duration,
            "voice_id": result.voice_id,
            "model": result.model,
            "timings": result.word_timings,
        }
        ok = result.ok and result.status in {"ok", "silent_placeholder"}
        return ToolResult(
            success=ok,
            data=data,
            artifacts=[result.audio_path] if result.audio_path else list(result.audio_paths),
            error=None if ok else result.error,
        )


TOOL = DzVoiceNarrate
