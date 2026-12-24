"""Procedural Art format rendered with the upstream Animate style kits."""

from __future__ import annotations

import json
from pathlib import Path

from .. import deepseek_client
from .. import storage as vd_storage
from . import animate_adapter
from . import util
from . import no_ai_templates

# Available procedural art styles. Users pick one via FormatCard.
STYLE_CHOICES = [
    "cut_paper",
    "crosshatch",
    "riso",
    "sketchbook",
    "math",
    "pixel",
    "isometric",
]
# ──────────────────────────────────────────────── planning ──────────────────────

async def _plan_storyboard(brief: str, language: str, model: str, api_key: str) -> list[dict]:
    """Return a list of {action, dialogue, duration} scenes from the brief (JSON)."""
    system = (
        "Bạn là nhà biên chọn kịch bản (storyboard) cho video giải thích bằng hình vẽ "
        "procedural art (các phong cách: cut_paper, crosshatch, riso, sketchbook, math, "
        "pixel, isometric). Bắt đầu từ thông điệp/brief ngắn, chia thành các kịch bản "
        "liền mạch. Yêu cầu:"
        f" - Ngôn ngữ đầu ra: {language}."
        " - 4-10 scene, mỗi scene gồm setting, subject, action (mô tả vẽ nhìn thấy được), "
        "props (ít nhất 2 vật thể cụ thể), movement (chuyển động), dialogue "
        "(câu chữ màn hình, <= 60 ký tự), duration (giây, số)."
        " - Tổng duration >= 3 giây."
        " - Trả về CHÍNH XÁC 1 object JSON: {\"scenes\": [...]} không markdown, không giải thích."
    )
    user = f"THÔNG ĐIỆP / BRIEF: {brief}"

    data = await deepseek_client.call_deepseek(
        api_key=api_key,
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_object"},
    )

    message = data["choices"][0]["message"]
    content = message.get("content") or message.get("text") or ""
    if message.get("tool_calls"):
        content = message["tool_calls"][0].get("function", {}).get("arguments", "") or content
    data = json.loads(content)
    raw = data.get("scenes", [])
    scenes = []
    total = 0.0
    for s in raw:
        try:
            d = float(s.get("duration", 0))
        except (TypeError, ValueError):
            d = 2.0
        scenes.append(
            {
                "setting": str(s.get("setting", "")),
                "subject": str(s.get("subject", "")),
                "action": str(s.get("action", "")),
                "props": s.get("props", []) if isinstance(s.get("props", []), list) else [],
                "movement": str(s.get("movement", "")),
                "dialogue": str(s.get("dialogue", "")),
                "duration": max(d, 0.5),
            }
        )
        total += scenes[-1]["duration"]
    if not scenes:
        raise RuntimeError("AI không tạo được cảnh cho Procedural Art.")
    if total < 3:
        scenes[0]["duration"] += 3 - total
    return scenes


# ──────────────────────────────────────────────── main ──────────────────────────

async def run_procedural(
    job_id: str,
    brief: str,
    duration_s: int,
    language: str,
    deepseek_api_key: str,
    deepseek_model: str,
    reference_url: str | None = None,
    wangp_url: str | None = None,
):
    """Procedural Art pipeline (canvas) — the format is selected by the user."""
    job = vd_storage.get_job(job_id)
    if job is None:
        raise RuntimeError(f"Không tìm thấy job {job_id}")
    job["status"] = "running"
    job["stage"] = "planning"
    job["progress"] = 0.1
    vd_storage.update_job(job_id, status="running", stage="planning", progress=0.1)

    try:
        # 1) plan storyboard
        job["stage"] = "planning"
        job["progress"] = 0.2
        vd_storage.update_job(job_id, stage="planning", progress=0.2)
        style_config = job.get("settings", {}).get("styles", {}) if job else {}
        playbook = str(job.get("settings", {}).get("openmontage_playbook", "") or "").strip()
        style = no_ai_templates.resolve_playbook_style(style_config.get("procedural", "cut_paper"), playbook, "procedural")
        local_template = job.get("settings", {}).get("openmontage_pipeline") == "animation"
        scenes = (no_ai_templates.default_storyboard(brief, duration_s, language) if local_template
                  else await _plan_storyboard(brief, language, deepseek_model, deepseek_api_key))
        if not scenes:
            raise RuntimeError("Không tạo được storyboard.")

        # 2) Render the selected playbook directly. The renderer is only the exporter;
        # it must not replace the user-selected OpenMontage visual system.
        job["stage"] = "coding"
        job["progress"] = 0.4
        vd_storage.update_job(job_id, stage="coding", progress=0.4)
        out_path = vd_storage.output_path_for(job["user_id"], job_id)
        # Animate owns both scene composition and export. Its selected style kit
        # is loaded by its own build.mjs from piece.json, not approximated in HTML.
        job["stage"] = "rendering"
        job["progress"] = 0.6
        vd_storage.update_job(job_id, stage="rendering", progress=0.6)
        if local_template:
            import asyncio
            import tempfile
            from .stickman import FRAME_RATE, TOTAL_W, TOTAL_H
            frames_dir = Path(tempfile.mkdtemp(prefix="vd_procedural_"))
            try:
                html_path = frames_dir / "procedural.html"
                html_path.write_text(no_ai_templates.canvas_html(brief, scenes, style, duration_s, "procedural"), encoding="utf-8")
                await asyncio.to_thread(util.capture_html_frames, html_path, frames_dir, duration_s, TOTAL_W, TOTAL_H, FRAME_RATE)
                util.ffmpeg_assemble(str(frames_dir / "frame_%04d.png"), str(out_path), duration_s)
            finally:
                util.delete_tree(frames_dir)
        else:
            await animate_adapter.render_procedural_upstream(
            job_id=job_id,
            brief=brief,
            scenes=scenes,
            style=style,
            language=language,
            model=deepseek_model,
            api_key=deepseek_api_key,
            duration_s=duration_s,
            output_path=out_path,
            )
        job["stage"] = "verifying"
        job["progress"] = 0.95
        vd_storage.update_job(job_id, stage="verifying", progress=0.95)
        util.validate_video_output(out_path, duration_s)

        # 6) mark done
        job["output_path"] = str(out_path)
        job["status"] = "done"
        job["stage"] = None
        job["progress"] = 1.0
        vd_storage.update_job(
            job_id, output_path=str(out_path), status="done", stage=None, progress=1.0
        )
    except Exception as exc:
        vd_storage.update_job(job_id, status="failed", stage=None, error=str(exc))
        raise
