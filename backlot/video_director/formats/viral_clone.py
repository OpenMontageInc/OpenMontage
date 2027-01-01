"""Format: Viral Clone (Hypit-inspired).

Pipeline:
1. Gọi DeepSeek phân tích reference_url: fetch page metadata -> rút ra structure
   (số shots, timing pattern, caption style, năng lượng).
2. DeepSeek viết SVML workflow (list of clips) với content của bạn thay vào.
3. Với mỗi clip trong workflow:
   - Nếu cần video thật -> gọi cinematic handler.
   - Nếu là graphics / text -> gọi procedural handler.
4. Render captions bằng ffmpeg drawtext.
5. Ghép tất cả -> MP4.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import re
import subprocess
import tempfile
import urllib.parse
from pathlib import Path

import httpx

from .. import deepseek_client
from .. import storage as vd_storage
from . import util
from .cinematic import generate_clip

# Thông tin mặc định khi không fetch được reference_url.
DEFAULT_WORKFLOW = {
    "theme": "viral_clone",
    "caption_style": "text_bold_white",
    "shots": [],
}


# ──────────────────────────────────────────────── reference analysis ────────────

async def _fetch_reference_metadata(url: str) -> dict:
    """Fetch page HTML and extract Open Graph metadata (title, description, image)."""
    metadata = {"title": "", "description": "", "image": "", "url": url}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, follow_redirects=True)
            if resp.status_code != 200:
                return metadata
            html = resp.text
        # Open Graph tags.
        for tag in ["title", "description", "image", "url"]:
            m = re.search(rf'<meta[^>]+property=["\']{{1,2}}og:{tag}[/''"]', html, re.IGNORECASE)
            if m:
                q = re.search(r'content=["\'](.+?)["\']', m.group(0), re.IGNORECASE)
                if q:
                    metadata[tag] = q.group(1)
        # <title>.
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
        if m and not metadata["title"]:
            metadata["title"] = re.sub(r"<[^>]+>", "", m.group(1)).strip()[:200]
    except Exception:
        pass
    return metadata


async def _plan_workflows(
    brief: str,
    reference_url: str | None,
    language: str,
    model: str,
    api_key: str,
    reference_meta: dict,
) -> dict:
    """Ask DeepSeek to produce a workflow (list of clips) for the reference."""
    system = (
        "Bạn là nhà sản xuất video viral (Hypit style). Nhiệm vụ: từ một brief và "
        "thông tin reference metadata, viết một workflow (danh sách clip) để tạo video "
        "như một video viral. Yêu cầu:"
        f" - Ngôn ngữ đầu ra: {language}."
        " - Mỗi clip gồm: id, type (video | procedural | text), "
        "prompt (cho video/procedural), duration_s, caption (chuẩn text, <= 60 ký tự)."
        " - Số clip 3-10."
        " - Trả về CHÍNH XÁC 1 object JSON: {\"theme\": ..., \"caption_style\": ..., "
        "\"shots\": [...]} không markdown, không giải thích."
    )
    meta_str = json.dumps(reference_meta, ensure_ascii=False)
    user = (
        f"BRIEF: {brief}\n\n"
        f"REFERENCES METADATA: {meta_str}\n\n"
        f"NGHĨA: Tạo workflow video viral."
    )

    data = await deepseek_client.call_deepseek(
        api_key=api_key,
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_object"},
    )
    message = data["choices"][0]["message"]
    content = message.get("content") or message.get("text") or ""
    data = json.loads(content)
    return data


# ──────────────────────────────────────────────── main ──────────────────────────

async def run_viral_clone(
    job_id: str,
    brief: str,
    duration_s: int,
    language: str,
    deepseek_api_key: str,
    deepseek_model: str,
    reference_url: str | None = None,
    wangp_url: str | None = None,
):
    """Viral Clone pipeline: analyze reference -> plan workflow -> run sub-formats -> MP4."""
    job = vd_storage.get_job(job_id)
    if job is None:
        raise RuntimeError(f"Không tìm thấy job {job_id}")
    job["status"] = "running"
    job["stage"] = "planning"
    job["progress"] = 0.1
    vd_storage.update_job(job_id, status="running", stage="planning", progress=0.1)

    try:
        # 1) fetch reference metadata (if provided).
        reference_meta = {"title": "", "description": "", "image": "", "url": ""}
        if reference_url:
            parsed = urllib.parse.urlparse(reference_url)
            if parsed.scheme in ("http", "https"):
                reference_meta = await _fetch_reference_metadata(reference_url)

        # 2) plan workflow.
        workflow = await _plan_workflows(
            brief, reference_url, language, deepseek_model, deepseek_api_key, reference_meta
        )
        shots = workflow.get("shots", [])
        if not shots:
            shots = DEFAULT_WORKFLOW["shots"]

        # 3) render each clip with sub-formats.
        out_dir = vd_storage.output_path_for(job["user_id"], job_id).parent
        out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        out_dir.chmod(0o700)
        segments = []
        total_clips = len(shots)
        for i, shot in enumerate(shots):
            clip_type = shot.get("type", "video")
            job["stage"] = f"render_clip_{i+1}/{total_clips}"
            job["progress"] = 0.4 + (i / total_clips) * 0.4
            vd_storage.update_job(
                job_id, stage=f"render_clip_{i+1}/{total_clips}", progress=job["progress"]
            )

            if clip_type == "procedural":
                # Placeholder: procedural handler (Canvas animation).
                tmp = f"/tmp/viral_clone_procedural_{job_id}_{i}.html"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write("<html><body><h1>placeholder procedural</h1></body></html>")
                segments.append(tmp)
            elif clip_type == "text":
                # Render caption with ffmpeg drawtext.
                tmp = f"/tmp/viral_clone_text_{job_id}_{i}.mp4"
                cmd = [
                    "ffmpeg", "-y", "-f", "lavfi", "-i",
                    "color=c=black:s=1280x720:r=10",
                    "-t", str(shot.get("duration_s", 3)), "-vf",
                    "drawtext=text='Nguồn: Bao Studio':fontcolor=white:fontsize=48:x=(w-text_w)/2:y=(h-text_h)/2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(tmp),
                ]
                subprocess.run(cmd, check=True, capture_output=True)
                segments.append(tmp)
            else:
                # Default: cinematic (WanGP). Requires wangp_url.
                if not wangp_url:
                    raise RuntimeError(
                        "Default cinematic clip requires wangp_url (WanGP endpoint)"
                    )
                clip_path = await generate_clip(
                    wangp_url, shot.get("prompt", ""), shot.get("duration_s", 3), job_id
                )
                segments.append(clip_path)

        # 4) concatenate all segments.
        job["stage"] = "assembling"
        job["progress"] = 0.8
        vd_storage.update_job(job_id, stage="assembling", progress=0.8)

        if len(segments) == 1:
            import shutil
            shutil.copy2(segments[0], vd_storage.output_path_for(job["user_id"], job_id))
        else:
            concat_list = out_dir / f"{job_id}_concat.txt"
            with open(concat_list, "w", encoding="utf-8") as f:
                for seg in segments:
                    f.write(f"file '{seg}'\n")
            cmd = [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", str(concat_list),
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-preset", "fast", "-movflags", "+faststart",
                str(vd_storage.output_path_for(job["user_id"], job_id)),
            ]
            proc = os.system(" ".join(cmd))
            if proc != 0:
                raise RuntimeError("ffmpeg concat failed")

        job["output_path"] = str(vd_storage.output_path_for(job["user_id"], job_id))
        job["status"] = "done"
        job["stage"] = None
        job["progress"] = 1.0
        vd_storage.update_job(
            job_id, output_path=job["output_path"], status="done", stage=None, progress=1.0
        )
    except Exception as exc:
        vd_storage.update_job(job_id, status="failed", stage=None, error=str(exc))
        raise
