"""Format: 3D / WebGL (Three.js + GLSL, không cần GPU/Pod).

Pipeline:
1. Gọi DeepSeek viết Three.js / GLSL scene từ brief.
2. Playwright render headless WebGL -> PNG frames.
3. ffmpeg ghép frames -> MP4.
4. Lưu output, cập nhật job = done.
"""

from __future__ import annotations

import asyncio
import json
import re
import tempfile
import time
from pathlib import Path

from .. import deepseek_client
from .. import storage as vd_storage
from . import util

FRAME_RATE = 10
TOTAL_W, TOTAL_H = 1280, 720

_STYLE_DIRECTIONS = {
    "cyberpunk_neon": "A cinematic rainy cyberpunk street: deep navy perspective alley, legible neon signs tied to the brief, wet reflective ground, animated rain and a clear foreground subject. Use bright cyan/magenta emissive edges and layered depth; never output only an abstract glow or empty black screen.",
    "matrix_code": "A recognizable green digital rain field with glyph columns, depth falloff and one large visual metaphor for the brief in the center. Keep green phosphor on near-black, with occasional white-green highlights and moving columns; do not make it a plain text card.",
    "audio_spectrum": "A dimensional audio-reactive sculpture: central 3D-like orb/rings, radial bars, depth shading and pulsing waveforms. Use a coherent palette and make the sculpture's movement visualize the brief; do not show an empty black canvas or a static spectrum wallpaper.",
}


# ──────────────────────────────────────────────── planning ──────────────────────

async def _plan_storyboard(brief: str, language: str, model: str, api_key: str) -> list[dict]:
    """Return a list of {action, dialogue, duration} scenes from the brief (JSON)."""
    system = (
        "Bạn là nhà biên chọn kịch bản (storyboard) cho video 3D/WebGL giải thích một "
        "thông điệp. Bắt đầu từ thông điệp/brief ngắn, chia thành các kịch bản "
        "liền mạch. Yêu cầu:"
        f" - Ngôn ngữ đầu ra: {language}."
        " - 4-10 scene, mỗi scene gồm setting, subject, action (mô tả hình ảnh nhìn thấy), "
        "props (ít nhất 2 vật thể cụ thể), movement (chuyển động), dialogue (<= 60 ký tự), duration (giây)."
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
        raise RuntimeError("AI không tạo được cảnh cho WebGL.")
    if total < 3:
        scenes[0]["duration"] += 3 - total
    return scenes


# ──────────────────────────────────────────────── code generation ───────────────

async def _generate_webgl_html(
    brief: str,
    scenes: list[dict],
    style: str,
    language: str,
    model: str,
    api_key: str,
) -> str:
    """Ask DeepSeek to write Three.js / GLSL scene code with a full HTML shell.

    Args:
        style: WebGL style name, e.g. "cyberpunk_neon", "matrix_code", "audio_spectrum".
    """
    style_label = style.replace("_", " ").title()
    style_direction = _STYLE_DIRECTIONS.get(style, _STYLE_DIRECTIONS["cyberpunk_neon"])
    system = (
        "You are implementing a real, self-contained WebGL animation for Video Director. Return one complete HTML document. "
        "Do not assume THREE, Babylon, a CDN, network access, or any library is present. Use WebGL2 or WebGL1 directly "
        "with vertex/fragment shaders; initialize the context, compile/link shaders, size the drawing buffer, and draw a "
        "visible scene on every requestAnimationFrame(timestamp). If initialization fails, throw a visible error instead "
        "of silently returning a black page. Canvas size 1280x720. Use timestamp and the provided scene durations to change "
        "the visual composition over time. Every storyboard scene needs distinct recognizable geometry, camera/depth, "
        "movement, and brief-specific props. Add HTML caption text over the canvas for each scene; keep labels short. "
        "No remote requests, imports, data URIs, external assets, Math.random, or wall-clock animation. Do not return a "
        "generic background or title card. Output no markdown fences.\n\n"
        f"Selected style: {style_label}. Implement this visual direction faithfully: {style_direction}\n"
        f"Language for captions: {language}."
    )
    user = f"THÔNG ĐIỆP / BRIEF: {brief}\n\nCÁC SCENE:\n" + "\n".join(
        f"Scene {i+1}: setting={s.get('setting')} | subject={s.get('subject')} | action={s.get('action')} | "
        f"props={s.get('props')} | movement={s.get('movement')} | dialogue={s.get('dialogue')} | {s.get('duration')}s"
        for i, s in enumerate(scenes)
    )

    resp = await deepseek_client.call_deepseek(
        api_key=api_key,
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        tools=None,
    )
    message = resp["choices"][0]["message"]
    content = message.get("content") or message.get("text") or ""
    if message.get("tool_calls"):
        content = message["tool_calls"][0].get("function", {}).get("arguments", "") or content
    code = content.strip()
    if code.startswith("```"):
        code = re.sub(r"^```[a-zA-Z0-9]*\n?", "", code)
        code = re.sub(r"\n?```\s*$", "", code)
    if "<canvas" not in code.lower() or "<script" not in code.lower() or "webgl" not in code.lower():
        raise RuntimeError("AI không trả về trang có canvas và mã WebGL; dừng để tránh xuất MP4 đen.")
    return code


# ──────────────────────────────────────────────── render ────────────────────────

def _capture_frames(html_path: Path, out_dir: Path, duration_s: int) -> list[Path]:
        util.validate_frames(frames)

# ──────────────────────────────────────────────── main ──────────────────────────

async def run_webgl(
    job_id: str,
    brief: str,
    duration_s: int,
    language: str,
    deepseek_api_key: str,
    deepseek_model: str,
    reference_url: str | None = None,
    wangp_url: str | None = None,
):
    """3D / WebGL pipeline — Three.js scene -> MP4."""
    job = vd_storage.get_job(job_id)
    if job is None:
        raise RuntimeError(f"Không tìm thấy job {job_id}")
    job["status"] = "running"
    job["stage"] = "planning"
    job["progress"] = 0.1
    vd_storage.update_job(job_id, status="running", stage="planning", progress=0.1)

    try:
        job["stage"] = "planning"
        job["progress"] = 0.2
        vd_storage.update_job(job_id, stage="planning", progress=0.2)
        scenes = await _plan_storyboard(brief, language, deepseek_model, deepseek_api_key)
        if not scenes:
            raise RuntimeError("DeepSeek không trả về kịch bản nào.")

        # Read WebGL style from settings (default: cyberpunk_neon)
        style_config = job.get("settings", {}).get("styles", {}) if job else {}
        style = style_config.get("webgl", "cyberpunk_neon")

        job["stage"] = "coding"
        job["progress"] = 0.4
        vd_storage.update_job(job_id, stage="coding", progress=0.4)
        html_code = await _generate_webgl_html(
            brief, scenes, style, language, deepseek_model, deepseek_api_key
        )

        with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8") as f:
            f.write(html_code)
            html_path = Path(f.name)
        out_path = vd_storage.output_path_for(job["user_id"], job_id)
        out_dir = out_path.parent
        out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        out_dir.chmod(0o700)

        job["stage"] = "rendering"
        job["progress"] = 0.6
        vd_storage.update_job(job_id, stage="rendering", progress=0.6)
        frame_dir = out_dir / f"{job_id}_frames"
        frames = await asyncio.to_thread(_capture_frames, html_path, frame_dir, duration_s)
        util.validate_frames(frames)

        job["stage"] = "assembling"
        job["progress"] = 0.8
        vd_storage.update_job(job_id, stage="assembling", progress=0.8)
        util.ffmpeg_assemble(str(frame_dir / "frame_%04d.png"), str(out_path), duration_s)
        util.validate_video_output(out_path, duration_s)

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
    finally:
        try:
            html_path.unlink(missing_ok=True)
            util.delete_tree(frame_dir)
        except Exception:
            pass
