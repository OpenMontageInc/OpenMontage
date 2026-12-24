"""Animate 3D Shorts format using the vendored Claude skill and OpenRouter agent."""
from __future__ import annotations

import asyncio
import json
import shutil
import traceback
from pathlib import Path

from .. import animate_agent
from .. import storage as vd_storage


async def run_animate_shorts(job_id, brief, duration_s, language, api_key, model, reference_url=None, wangp_url=None):
    record = vd_storage.get_job(job_id)
    if not record:
        raise RuntimeError("Không tìm thấy job Animate 3D Shorts")
    settings = record.get("settings", {})
    workspace = vd_storage.output_path_for(str(record["user_id"]), job_id).parent / f".{job_id}_animate_workspace"
    vd_storage.update_job(job_id, status="running", stage="agent", progress=0.05, message="OpenRouter agent đang đọc SKILL.md và chuẩn bị workspace")
    try:
        agent_model = model
        trace = []
        async def record_step(step, summary):
            trace.append({"step": step, "summary": summary[-4000:]})
            live_settings = dict(settings)
            live_settings["agent_trace"] = trace[-20:]
            vd_storage.update_job(job_id, stage=f"agent-step-{step}", progress=min(0.85, 0.05 + step * 0.04), settings=json.dumps(live_settings, ensure_ascii=False), message=f"Agent vòng {step}/20\n{summary[-1200:]}")
        render_target = str(settings.get("render_target", "vps") or "vps").lower()
        output = await animate_agent.run_agent(
            workspace, brief, int(duration_s or 60), language, agent_model, api_key,
            on_step=record_step, render=(render_target != "local"),
            playbook=str(settings.get("openmontage_playbook", "") or ""),
        )
        if render_target == "local":
            settings["agent_workspace"] = str(workspace)
            settings["agent_model"] = agent_model.removeprefix("openrouter:")
            settings["agent_language"] = language
            vd_storage.update_job(
                job_id,
                settings=json.dumps(settings, ensure_ascii=False),
                status="waiting_local",
                stage="waiting-local-render",
                progress=0.9,
                message="Đã chuẩn bị workspace; đang chờ Local Render Agent trên laptop.",
            )
            return
        vd_storage.update_job(job_id, stage="copying-output", progress=0.95, message="Agent đã render MP4; đang lưu kết quả")
        final_path = vd_storage.output_path_for(str(record["user_id"]), job_id)
        if output.resolve() != final_path.resolve():
            shutil.copy2(output, final_path)
        settings["agent_workspace"] = str(workspace)
        settings["agent_model"] = agent_model.removeprefix("openrouter:")
        settings["agent_language"] = language
        vd_storage.update_job(job_id, settings=json.dumps(settings, ensure_ascii=False), status="completed", stage="completed", progress=1.0, output_path=str(final_path), message="Đã render Animate 3D Shorts")
    except Exception as exc:
        vd_storage.update_job(job_id, status="failed", stage=None, error=f"Animate 3D Shorts thất bại: {exc}\n{traceback.format_exc(limit=8)}")
