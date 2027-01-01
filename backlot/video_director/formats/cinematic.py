"""Format: Cinematic (WanGP generate video thật, CẦN GPU/POD).

Pipeline:
1. Gọi DeepSeek plan shots (N shots, mỗi shot: prompt, duration_s, camera_angle).
2. Với mỗi shot: POST {wangp_url}/v1/generate với prompt.
3. Poll job status cho đến done.
4. Download clip.
5. ffmpeg concat tất cả clips -> MP4.
6. Lưu output, cập nhật job = done.
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import time
from pathlib import Path

import httpx

from .. import deepseek_client
from .. import storage as vd_storage
from . import util

# Geo-blocking reject server for video/mp4.
WAIT_TO = 0.5
DURATION_INTERVAL = 1.0
FILE_TIMEOUT = 60
FILE_HISTORY_MAX = 1000
# Volume dir for partial downloads.
VOLUME_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state", "volume")


# ──────────────────────────────────────────────── planning ──────────────────────

async def _plan_shots(brief: str, duration_s: int, language: str, model: str, api_key: str) -> list[dict]:
    """Return a list of {prompt, duration_s, camera_angle} shots from the brief (JSON)."""
    system = (
        "Bạn là nhà biên phim (film director). Từ một thông điệp/brief, chia thành các "
        "shots (cận cảnh) để tạo video Cinetic. Yêu cầu:"
        f" - Ngôn ngữ đầu ra: {language}."
        " - Mỗi shot gồm: prompt (mô tả cảnh, tiếng Việt, rõ ràng), duration_s (giây, "
        "tổng <= duration_s của video), camera_angle (góc quay: close-up, medium, wide, "
        "low-angle, crane shot, drone shot, tracking, pan, zoom)."
        " - 3-8 shots, tổng duration <= duration_s."
        " - Trả về CHÍNH XÁC 1 object JSON: {\"shots\": [...]} không markdown, không giải thích."
    )
    user = (
        f"THÔNG ĐIỆP / BRIEF: {brief}\n\n"
        f"VIDEO THAM DAO: {duration_s}s\n"
        f"NGÔN NGỤ: {language}"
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
    raw = data.get("shots", [])
    shots = []
    for s in raw:
        try:
            d = float(s.get("duration_s", 0))
        except (TypeError, ValueError):
            d = 5.0
        shots.append(
            {
                "prompt": str(s.get("prompt", "")),
                "duration_s": max(d, 2.0),
                "camera_angle": str(s.get("camera_angle", "medium")),
            }
        )
    if not shots:
        raise RuntimeError("DeepSeek không trả về shots nào.")
    return shots


# ──────────────────────────────────────────────── WanGP generate ────────────────

async def generate_clip(wangp_url: str | None, prompt: str, duration_s: int, job_id: str) -> str:
    """POST a shot to WanGP /v1/generate, wait for done, return the local clip path."""
    if not wangp_url:
        raise RuntimeError("Cinematic requires wangp_url (WanGP endpoint)")

    payload = {
        "prompt": prompt,
        "num_frames": int(duration_s * 24),
        "model": "wan2.1-t2v-14b",
    }
    async with httpx.AsyncClient(timeout=300) as client:
        gen_resp = await client.post(f"{wangp_url}/v1/generate", json=payload)
        gen_resp.raise_for_status()
        gen_data = gen_resp.json()
    job_id_resp = gen_data.get("job_id") or gen_data.get("id")
    if not job_id_resp:
        raise RuntimeError(f"WanGP không trả về job_id: {gen_data}")

    # Poll job status until done.
    status_url = f"{wangp_url}/v1/job/{job_id_resp}/status"
    poll_interval = 5
    max_polls = int(600 / poll_interval)
    for _ in range(max_polls):
        async with httpx.AsyncClient(timeout=30) as client:
            st_resp = await client.get(status_url)
            if st_resp.status_code == 200:
                st_data = st_resp.json()
                state = st_data.get("status", "")
                if state in ("done", "completed", "success"):
                    local = st_data.get("local_path") or st_data.get("output_path")
                    if local:
                        return local
                    # Fallback: download via /v1/job/{id}/download
                    dl_url = f"{wangp_url}/v1/job/{job_id_resp}/download"
                    async with httpx.AsyncClient(timeout=120) as client:
                        dl_resp = await client.get(dl_url)
                        dl_resp.raise_for_status()
                        data = dl_resp.content
                    # Save to per-job temp dir.
                    tmp = f"/tmp/wanmp_{job_id}_{job_id_resp[:8]}.mp4"
                    Path(tmp).parent.mkdir(parents=True, exist_ok=True)
                    with open(tmp, "wb") as f:
                        f.write(data)
                    return tmp
                elif state in ("failed", "error"):
                    raise RuntimeError(f"WanGP job {job_id_resp} failed: {st_data}")
        await asyncio.sleep(poll_interval)

    raise RuntimeError(f"WanGP job {job_id_resp} timeout after {max_polls * poll_interval}s")


# ──────────────────────────────────────────────── main ──────────────────────────

async def run_cinematic(
    job_id: str,
    brief: str,
    duration_s: int,
    language: str,
    deepseek_api_key: str,
    deepseek_model: str,
    reference_url: str | None = None,
    wangp_url: str | None = None,
):
    """Cinematic pipeline: plan shots -> WanGP generate -> concat -> MP4."""
    job = vd_storage.get_job(job_id)
    if job is None:
        raise RuntimeError(f"Không tìm thấy job {job_id}")
    job["status"] = "running"
    job["stage"] = "planning"
    job["progress"] = 0.1
    vd_storage.update_job(job_id, status="running", stage="planning", progress=0.1)

    try:
        shots = await _plan_shots(brief, duration_s, language, deepseek_model, deepseek_api_key)
        total_frames = 0
        for s in shots:
            total_frames += int(s["duration_s"] * 24)

        out_path = vd_storage.output_path_for(job["user_id"], job_id)
        out_dir = out_path.parent
        out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        out_dir.chmod(0o700)

        segments = []
        for i, shot in enumerate(shots):
            job["stage"] = f"generating_shot_{i+1}/{len(shots)}"
            job["progress"] = 0.4 + (i / len(shots)) * 0.4
            vd_storage.update_job(
                job_id, stage=f"generating_shot_{i+1}/{len(shots)}", progress=job["progress"]
            )

            clip_path = await generate_clip(
                wangp_url, shot["prompt"], shot["duration_s"], job_id
            )
            segments.append(clip_path)

        # ffmpeg concat all clips -> single MP4.
        job["stage"] = "assembling"
        job["progress"] = 0.8
        vd_storage.update_job(job_id, stage="assembling", progress=0.8)

        if len(segments) == 1:
            # Single clip: already an MP4.
            import shutil
            shutil.copy2(segments[0], out_path)
        else:
            concat_list = out_dir / f"{job_id}_concat.txt"
            with open(concat_list, "w", encoding="utf-8") as f:
                for seg in segments:
                    f.write(f"file '{seg}'\n")
            cmd = [
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0",
                "-i", str(concat_list),
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-preset", "fast", "-movflags", "+faststart",
                str(out_path),
            ]
            proc = os.system(" ".join(cmd))
            if proc != 0:
                raise RuntimeError("ffmpeg concat failed")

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
