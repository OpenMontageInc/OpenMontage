"""Customer-uploaded talking-head to reel editor, inspired by Ghost Editor.

This runs locally on the VPS: Whisper transcribes, the chosen LLM selects spoken
beats, then FFmpeg cuts, reframes, captions, finds licensed stock B-roll, and
styles the reel. It is a VPS implementation inspired by upstream style recipes.
"""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import tempfile
from pathlib import Path

from .. import deepseek_client
from .. import storage as vd_storage
from . import util as vd_util


# Presets combine distinct grade/graphic treatments with caption typography and
# placement. Only fixed filter strings from this table reach FFmpeg.
STYLE_RECIPES = {
    "clean_os": {"filter": "eq=contrast=1.03:saturation=0.94:brightness=0.02,vignette=PI/5", "font": "Arial", "size": 58, "primary": "&H00FFFFFF", "outline": "&H00151B25", "back": "&HA0000000", "align": 2, "margin": 230, "box": 1},
    "seoul_list": {"filter": "eq=contrast=1.04:saturation=1.12,drawbox=x=0:y=0:w=iw:h=ih*0.07:color=white@0.22:t=fill", "font": "Arial", "size": 54, "primary": "&H001B1B1B", "outline": "&H00FFFFFF", "back": "&HE0FFFFFF", "align": 2, "margin": 230, "box": 3},
    "result": {"filter": "eq=contrast=1.04:saturation=0.90:brightness=0.01,vignette=PI/4", "font": "Arial", "size": 58, "primary": "&H00FFF1D7", "outline": "&H003B271B", "back": "&HA02A1A12", "align": 2, "margin": 235, "box": 1},
    "stan": {"filter": "eq=contrast=1.08:saturation=1.05,unsharp=5:5:0.45:3:3:0", "font": "Arial", "size": 58, "primary": "&H00FFFFFF", "outline": "&H000A0A0A", "back": "&HA0000000", "align": 2, "margin": 210, "box": 1},
    "animated_explainer": {"filter": "eq=contrast=1.08:saturation=1.32:brightness=0.02,drawbox=x=iw*0.025:y=ih*0.025:w=iw*0.95:h=ih*0.95:color=cyan@0.45:t=3", "font": "Arial", "size": 60, "primary": "&H00FFFFFF", "outline": "&H00410D75", "back": "&HA02A0E4B", "align": 2, "margin": 235, "box": 1},
    "pov": {"filter": "eq=contrast=1.08:saturation=1.16,vignette=PI/3", "font": "Arial", "size": 62, "primary": "&H0000F5FF", "outline": "&H00111520", "back": "&HA0000000", "align": 2, "margin": 205, "box": 1},
    "face_result": {"filter": "eq=contrast=1.02:saturation=0.88:brightness=0.015,vignette=PI/5", "font": "Arial", "size": 56, "primary": "&H00FFF5E6", "outline": "&H00442E24", "back": "&HA02F2019", "align": 2, "margin": 340, "box": 1},
    "kinetic_doc": {"filter": "hue=s=0,eq=contrast=1.28,drawbox=x=0:y=ih*0.12:w=iw*0.035:h=ih*0.76:color=red@0.9:t=fill", "font": "Arial", "size": 60, "primary": "&H00FFFFFF", "outline": "&H00101010", "back": "&HA0000000", "align": 2, "margin": 225, "box": 1},
    "whiteboard": {"filter": "eq=brightness=0.07:contrast=1.04:saturation=0.55,drawbox=x=iw*0.045:y=ih*0.045:w=iw*0.91:h=ih*0.91:color=white@0.4:t=5", "font": "Arial", "size": 54, "primary": "&H00181818", "outline": "&H00FFFFFF", "back": "&HE0FFFFFF", "align": 2, "margin": 235, "box": 3},
    "step_deck": {"filter": "eq=contrast=1.18:saturation=1.05,drawbox=x=0:y=ih*0.78:w=iw:h=ih*0.22:color=black@0.46:t=fill", "font": "Arial", "size": 64, "primary": "&H00FFFFFF", "outline": "&H00111111", "back": "&HA0000000", "align": 2, "margin": 265, "box": 1},
    "product_page": {"filter": "eq=contrast=1.03:saturation=0.82,drawbox=x=iw*0.035:y=ih*0.035:w=iw*0.93:h=ih*0.93:color=white@0.72:t=3", "font": "Arial", "size": 54, "primary": "&H00FFFFFF", "outline": "&H00131A22", "back": "&HA0202933", "align": 2, "margin": 250, "box": 1},
    "tactile_paper": {"filter": "eq=contrast=1.02:saturation=0.70:brightness=0.025,vignette=PI/4,noise=alls=2:allf=t", "font": "Arial", "size": 58, "primary": "&H00281E14", "outline": "&H00F3E7CE", "back": "&E0E9D8B9", "align": 2, "margin": 245, "box": 3},
    "caption_news": {"filter": "eq=contrast=1.16:saturation=1.12,drawbox=x=0:y=ih*0.79:w=iw:h=ih*0.21:color=yellow@0.78:t=fill", "font": "Arial", "size": 62, "primary": "&H00141414", "outline": "&H00FFFF00", "back": "&E000FFFF", "align": 2, "margin": 270, "box": 3},
    "news_package": {"filter": "eq=contrast=1.10:saturation=1.15,drawbox=x=0:y=ih*0.84:w=iw:h=ih*0.16:color=0x153B69@0.88:t=fill,drawbox=x=0:y=ih*0.84:w=iw*0.04:h=ih*0.16:color=red@0.95:t=fill", "font": "Arial", "size": 54, "primary": "&H00FFFFFF", "outline": "&H00233855", "back": "&A0153B69", "align": 2, "margin": 250, "box": 1},
    "telestrator": {"filter": "eq=contrast=1.08:saturation=1.12,drawbox=x=iw*0.18:y=ih*0.31:w=iw*0.64:h=ih*0.31:color=red@0.9:t=5", "font": "Arial", "size": 56, "primary": "&H00FFFFFF", "outline": "&H00101010", "back": "&HA0000000", "align": 2, "margin": 220, "box": 1},
    "halftone_dossier": {"filter": "hue=s=0,eq=contrast=1.24,noise=alls=4:allf=t+u,vignette=PI/4", "font": "Arial", "size": 58, "primary": "&H00FFFFFF", "outline": "&H00101010", "back": "&A0000000", "align": 2, "margin": 230, "box": 1},
    "swiss_grid": {"filter": "eq=contrast=1.04:saturation=0.82,drawbox=x=iw*0.09:y=0:w=4:h=ih:color=red@0.9:t=fill,drawbox=x=0:y=ih*0.91:w=iw:h=4:color=red@0.9:t=fill", "font": "Arial", "size": 58, "primary": "&H00191919", "outline": "&H00FFFFFF", "back": "&E0FFFFFF", "align": 2, "margin": 245, "box": 3},
    "data_story": {"filter": "eq=contrast=1.07:saturation=0.92,drawbox=x=iw*0.25:y=0:w=2:h=ih:color=cyan@0.28:t=fill,drawbox=x=iw*0.5:y=0:w=2:h=ih:color=cyan@0.28:t=fill,drawbox=x=iw*0.75:y=0:w=2:h=ih:color=cyan@0.28:t=fill,drawbox=x=0:y=ih*0.25:w=iw:h=2:color=cyan@0.28:t=fill,drawbox=x=0:y=ih*0.5:w=iw:h=2:color=cyan@0.28:t=fill,drawbox=x=0:y=ih*0.75:w=iw:h=2:color=cyan@0.28:t=fill", "font": "Arial", "size": 54, "primary": "&H00FFFFFF", "outline": "&H00142D39", "back": "&A0264050", "align": 2, "margin": 230, "box": 1},
    "hologram_hud": {"filter": "hue=h=180:s=1.18,eq=contrast=1.12,drawbox=x=iw*0.08:y=ih*0.08:w=iw*0.84:h=ih*0.84:color=cyan@0.82:t=3,drawbox=x=iw*0.44:y=ih*0.44:w=iw*0.12:h=ih*0.12:color=cyan@0.72:t=2", "font": "Arial", "size": 54, "primary": "&H00DFFFFF", "outline": "&H00052B36", "back": "&A0145360", "align": 2, "margin": 230, "box": 1},
}

STYLE_BROLL_MODES = {
    "clean_os": "panel", "seoul_list": "cutaway", "result": "cutaway",
    "stan": "cutaway", "animated_explainer": "panel", "pov": "cutaway",
    "face_result": "pip", "kinetic_doc": "cutaway", "whiteboard": "panel",
    "step_deck": "panel", "product_page": "panel", "tactile_paper": "panel",
    "caption_news": "cutaway", "news_package": "cutaway", "telestrator": "pip",
    "halftone_dossier": "cutaway", "swiss_grid": "panel", "data_story": "panel",
    "hologram_hud": "pip",
}
STYLE_BROLL_SECONDS = {"seoul_list": 1.4, "kinetic_doc": 2.0, "caption_news": 2.2, "news_package": 2.2}

MAX_SOURCE_BYTES = 500 * 1024 * 1024
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}


def _source_for_job(record: dict) -> Path:
    """Resolve only a file under this customer's private upload directory."""
    source_rel = str(record.get("settings", {}).get("source_video_path", ""))
    if not source_rel or Path(source_rel).is_absolute():
        raise RuntimeError("Video nguồn chưa được tải lên.")
    root = Path(__file__).resolve().parents[3]
    upload_root = (root / ".backlot" / "uploads" / str(record["user_id"])).resolve()
    source = (root / source_rel).resolve()
    try:
        source.relative_to(upload_root)
    except ValueError as exc:
        raise RuntimeError("Đường dẫn video nguồn không thuộc tài khoản này.") from exc
    if source.suffix.lower() not in VIDEO_EXTENSIONS or not source.is_file():
        raise RuntimeError("Không tìm thấy file video gốc hợp lệ.")
    if source.stat().st_size > MAX_SOURCE_BYTES:
        raise RuntimeError("Video gốc vượt quá giới hạn 500 MB.")
    return source


def _probe_media(source: Path) -> tuple[float, bool]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-show_entries", "stream=codec_type", "-of", "json", str(source)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        raise RuntimeError("Không đọc được thông tin video. Hãy thử file MP4 hoặc MOV khác.")
    data = json.loads(result.stdout or "{}")
    duration = float((data.get("format") or {}).get("duration") or 0)
    has_audio = any(stream.get("codec_type") == "audio" for stream in data.get("streams", []))
    if duration <= 0:
        raise RuntimeError("Video gốc không có thời lượng hợp lệ.")
    return duration, has_audio


def _ass_time(seconds: float) -> str:
    centiseconds = max(0, int(round(seconds * 100)))
    hours, rest = divmod(centiseconds, 360000)
    minutes, rest = divmod(rest, 6000)
    whole, fraction = divmod(rest, 100)
    return f"{hours}:{minutes:02d}:{whole:02d}.{fraction:02d}"


def _ass_safe(text: str) -> str:
    # Prevent transcript content from injecting ASS override tags.
    return text.replace("\\", "").replace("{", "").replace("}", "").replace("\n", " ").strip()


def _write_ass(path: Path, recipe: dict, hook: str, captions: list[tuple[float, float, str]]) -> None:
    header = f"""[Script Info]
Title: Bao Studio Reel
ScriptType: v4.00+
WrapStyle: 2
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,{recipe['font']},{recipe['size']},{recipe['primary']},&H000000FF,{recipe['outline']},{recipe['back']},-1,0,{recipe['box']},4,1,{recipe['align']},65,65,{recipe['margin']},1
Style: Hook,Arial,62,&H00FFFFFF,&H000000FF,&H00131620,&HCC10131A,-1,0,3,4,1,8,72,72,110,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    lines = [header]
    if hook:
        lines.append(f"Dialogue: 1,0:00:00.00,0:00:03.00,Hook,,0,0,0,,{_ass_safe(hook[:96])}\n")
    for start, end, text in captions:
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{_ass_safe(text)}\n")
    path.write_text("".join(lines), encoding="utf-8")


async def _plan_edit(segments: list[dict], brief: str, duration_s: int, style: str, language: str, model: str, api_key: str) -> dict:
    transcript_rows = [
        {"id": index, "start": round(float(item.get("start", 0)), 2), "end": round(float(item.get("end", 0)), 2), "text": str(item.get("text", ""))[:180]}
        for index, item in enumerate(segments[:120]) if str(item.get("text", "")).strip()
    ]
    system = (
        "Bạn là biên tập viên Reel talking-head. Chọn các câu trọn ý từ bản chép lời có timecode, "
        "bỏ câu lặp, khoảng ngừng và lời mở đầu thừa; sắp xếp thành một mạch hook → ý chính → kết. "
        "Chỉ dùng id có trong đầu vào, không bịa lời hoặc timecode. Tổng thời lượng đoạn chọn không vượt "
        f"{duration_s} giây. Chọn từ 1 đến 12 đoạn. Style đang chọn: {style}. "
        "Chọn tối đa 3 chỗ phù hợp để chèn B-roll. Với mỗi chỗ chỉ đề xuất một cụm từ tìm kiếm "
        "ngắn, cụ thể, lấy trực tiếp từ sự việc/vật thể có trong lời thoại; không suy diễn hình ảnh "
        "không được nói tới. Nếu không phù hợp thì trả danh sách rỗng. "
        f"Ngôn ngữ: {language}. Trả đúng JSON: {{\"segment_ids\":[số],\"hook\":\"tiêu đề tối đa 8 từ\",\"broll_queries\":[{{\"segment_id\":số,\"query\":\"từ khóa stock video\"}}]}}."
    )
    user = f"Yêu cầu người dùng: {brief[:800]}\nBản chép lời: {json.dumps(transcript_rows, ensure_ascii=False)}"
    response = await deepseek_client.call_deepseek(
        api_key=api_key,
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_object"},
    )
    message = response["choices"][0]["message"]
    content = message.get("content") or message.get("text") or ""
    if message.get("tool_calls"):
        content = message["tool_calls"][0].get("function", {}).get("arguments", "") or content
    content = content.strip()
    # Handle markdown code fence
    if "```" in content:
        m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
        if m:
            content = m.group(1).strip()
    try:
        return json.loads(content)
    except Exception:
        # Fallback: extract any {...}
        m = re.search(r"(\{.*\})", content, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                pass
        return {}


def _persist_broll_report(job_id: str, report: dict) -> None:
    record = vd_storage.get_job(job_id) or {}
    settings = dict(record.get("settings") or {})
    settings["ghost_broll"] = report
    vd_storage.update_job(job_id, settings=json.dumps(settings, ensure_ascii=False))


def _allowed_broll_sources() -> list[str]:
    """Only use no-key/free archive sources for automatic, zero-cost B-roll."""
    from tools.video.stock_sources import available_sources

    allowed = {"pond5_pd", "nara", "wikimedia", "archive_org"}
    return [source.name for source in available_sources() if source.name in allowed]


def _fallback_broll_query(text: str) -> str:
    stop_words = {
        "about", "after", "also", "and", "are", "because", "been", "before", "being", "but", "can", "could",
        "các", "cho", "của", "đang", "được", "để", "đó", "đến", "đây", "hay", "khi", "không", "là", "làm",
        "lên", "một", "này", "những", "như", "ra", "rằng", "sau", "sẽ", "thì", "trong", "từ", "và", "vào",
        "với", "was", "were", "when", "where", "which", "while", "will", "with", "would",
    }
    tokens = re.findall(r"[\w-]+", str(text).lower(), flags=re.UNICODE)
    selected = []
    for token in tokens:
        if len(token) < 3 or token in stop_words or token in selected:
            continue
        selected.append(token)
        if len(selected) == 6:
            break
    return " ".join(selected)


async def _search_broll(work: Path, planned: list[dict], selected_ids: set[int]) -> dict:
    queries = []
    for item in planned if isinstance(planned, list) else []:
        if not isinstance(item, dict):
            continue
        segment_id = item.get("segment_id")
        query = re.sub(r"[^\w\s-]", " ", str(item.get("query", "")), flags=re.UNICODE).strip()
        query = " ".join(query.split()[:6])[:80]
        if isinstance(segment_id, int) and segment_id in selected_ids and query:
            queries.append({"query": query, "slot_id": f"segment_{segment_id}", "kind": "video"})
        if len(queries) >= 3:
            break
    if not queries:
        return {"status": "no_relevant_queries", "clips": [], "message": "Không có đoạn thoại phù hợp để tìm B-roll."}

    try:
        from tools.tool_registry import registry

        registry.ensure_discovered("tools")
        tool = registry.get("direct_clip_search")
        sources = _allowed_broll_sources()
        if tool is None or not sources:
            return {"status": "unavailable", "clips": [], "message": "Chưa có nguồn B-roll miễn phí phù hợp."}
        result = await asyncio.to_thread(tool.execute, {
            "output_dir": str(work / "broll"),
            "queries": queries,
            "sources": sources,
            "clips_per_query": 1,
            "extract_thumbnails": False,
            "timeout_seconds": 75,
            "filters": {
                "min_duration": 3,
                "max_duration": 30,
                "orientation": "landscape",
                "min_width": 480,
                "commercial_safe_license_only": True,
            },
        })
        data = result.data if result and result.data else {}
        clips = [clip for clip in data.get("clips", []) if clip.get("path") and Path(clip["path"]).is_file()]
        # Defensive second check: the edit job itself fails closed on unclear terms.
        from tools.video.direct_clip_search import _commercial_safe_license
        clips = [clip for clip in clips if _commercial_safe_license(clip.get("license", ""), clip.get("source", ""))]
        return {
            "status": "found" if clips else ("not_found" if result and result.success else "search_failed"),
            "clips": clips[:3],
            "sources": data.get("resolved_sources", sources),
            "skipped_unclear_license": data.get("clips_skipped_unclear_license", 0),
            "message": "" if clips else (result.error if result else "Không tìm thấy clip phù hợp."),
        }
    except Exception as exc:
        return {"status": "search_failed", "clips": [], "message": f"Tìm B-roll gặp lỗi: {type(exc).__name__}"}


async def run_ghost_editor(
    job_id: str,
    brief: str,
    duration_s: int,
    language: str,
    deepseek_api_key: str,
    deepseek_model: str,
    reference_url: str | None = None,
    wangp_url: str | None = None,
) -> None:
    record = vd_storage.get_job(job_id)
    if not record:
        raise RuntimeError("Không tìm thấy job Video Director.")
    settings = record.get("settings", {})
    pipeline = str(settings.get("openmontage_pipeline", "") or "").strip()
    style = str(settings.get("ghost_style", "clean_os"))
    # AI montage pipelines use their OpenMontage playbook as the source of
    # truth. Ghost Editor presets remain available only for footage-led flows.
    # This bridge keeps the existing FFmpeg renderer while applying the chosen
    # playbook's closest concrete caption/grade recipe.
    playbook_to_style = {
        "clean-professional": "clean_os",
        "flat-motion-graphics": "caption_news",
        "minimalist-diagram": "whiteboard",
        "premium-minimalist": "swiss_grid",
        "custom": "kinetic_doc",
    }
    if pipeline in {"topic-broll", "documentary-montage"}:
        style = playbook_to_style.get(str(settings.get("openmontage_playbook", "") or "").strip(), style)
    recipe = STYLE_RECIPES.get(style)
    if recipe is None:
        raise RuntimeError("Preset dựng video không hợp lệ.")
    vd_storage.update_job(job_id, status="running", stage="reading-video", progress=0.04)
    source = _source_for_job(record)
    source_duration, has_audio = await asyncio.to_thread(_probe_media, source)
    try:
        requested_duration = max(5, min(int(duration_s or 60), 600))
    except (TypeError, ValueError):
        requested_duration = 60

    work = Path(tempfile.mkdtemp(prefix=f"vd_ghost_{job_id[:10]}_"))
    output = vd_storage.output_path_for(record["user_id"], job_id)
    try:
        selected_segments: list[dict] = []
        selected_ids: list[int] = []
        broll_plan: list[dict] = []
        hook = brief.strip()[:96]
        cuts: list[tuple[float, float, str, int | None]] = []
        if has_audio:
            vd_storage.update_job(job_id, stage="transcribing", progress=0.10)
            from tools.analysis.transcriber import Transcriber

            transcription = await asyncio.to_thread(
                Transcriber().execute,
                {"input_path": str(source), "model_size": "small", "language": language, "diarize": False, "output_dir": str(work)},
            )
            if not transcription.success:
                raise RuntimeError(transcription.error or "Không chép được lời thoại trong video.")
            segments = (transcription.data or {}).get("segments", [])
            if segments:
                if not deepseek_api_key:
                    raise RuntimeError("Cần API key OpenAI hoặc DeepSeek để chọn đoạn hay nhất từ lời thoại.")
                vd_storage.update_job(job_id, stage="planning-highlights", progress=0.30)
                plan = await _plan_edit(segments, brief, requested_duration, style, language, deepseek_model, deepseek_api_key)
                ids = plan.get("segment_ids") if isinstance(plan, dict) else None
                # Fallback: if LLM failed to return valid segment_ids, select segments automatically
                if not isinstance(ids, list) or not ids:
                    ids = list(range(min(len(segments), 10)))
                unique_ids = []
                for item in ids:
                    if isinstance(item, int) and 0 <= item < min(len(segments), 120) and item not in unique_ids:
                        unique_ids.append(item)
                if not unique_ids and segments:
                    unique_ids = [0]
                if not unique_ids:
                    raise RuntimeError("Không chọn được đoạn lời thoại để dựng thành Reel.")
                hook = str(plan.get("hook") or brief or "").strip()[:96]
                broll_plan = plan.get("broll_queries", []) if isinstance(plan.get("broll_queries", []), list) else []
                selected_ids = unique_ids
                selected_segments = [segments[index] for index in unique_ids]
                elapsed = 0.0
                for segment_id, segment in zip(unique_ids, selected_segments):
                    start = max(0.0, float(segment.get("start", 0)) - 0.12)
                    end = min(source_duration, float(segment.get("end", start)) + 0.18)
                    span = max(0.25, end - start)
                    if elapsed + span > requested_duration:
                        span = requested_duration - elapsed
                        end = start + span
                    if span <= 0:
                        break
                    cuts.append((start, end, str(segment.get("text", "")).strip(), segment_id))
                    elapsed += span
                    if elapsed >= requested_duration:
                        break
                if not broll_plan:
                    # Keep B-roll automatic if the planner omits its optional queries.
                    broll_plan = [
                        {"segment_id": segment_id, "query": _fallback_broll_query(str(segment.get("text", "")))}
                        for segment_id, segment in zip(unique_ids, selected_segments)
                        if _fallback_broll_query(str(segment.get("text", "")))
                    ][:3]

        # Silent footage (or speech not detected): preserve it and apply the
        # chosen reel composition, rather than failing with a blank output.
        if not cuts:
            cuts = [(0.0, min(source_duration, float(requested_duration)), "", 0 if brief.strip() else None)]
            if brief.strip():
                selected_ids = [0]
                broll_plan = [{"segment_id": 0, "query": _fallback_broll_query(brief)}]
            hook = hook or "Video của bạn"

        captions: list[tuple[float, float, str]] = []
        timeline = 0.0
        if selected_segments:
            for cut, segment in zip(cuts, selected_segments):
                start, end, text, _segment_id = cut
                segment_start = float(segment.get("start", start))
                segment_end = float(segment.get("end", end))
                cap_start = timeline + max(0.0, segment_start - start)
                cap_end = min(timeline + (end - start), timeline + max(0.3, segment_end - start))
                if text and cap_end > cap_start:
                    captions.append((cap_start, cap_end, text))
                timeline += end - start

        vd_storage.update_job(job_id, stage="finding-broll", progress=0.48)
        broll_report = await _search_broll(work, broll_plan, set(selected_ids))
        broll_clips = broll_report.get("clips", [])
        _persist_broll_report(job_id, {
            "status": broll_report.get("status"),
            "message": broll_report.get("message", ""),
            "skipped_unclear_license": broll_report.get("skipped_unclear_license", 0),
            "clips": [{key: clip.get(key, "") for key in ("source", "source_url", "creator", "license", "query", "slot_id")} for clip in broll_clips],
        })
        vd_storage.update_job(job_id, stage="composing-reel", progress=0.55)
        ass_path = work / "captions.ass"
        _write_ass(ass_path, recipe, hook, captions)
        # Each spoken beat is trimmed independently then joined into a single
        # continuous reel. Audio is cut on the exact same boundaries as video.
        graph = []
        concat_inputs = []
        if len(cuts) > 1:
            video_labels = "".join(f"[vsrc{index}]" for index in range(len(cuts)))
            graph.append(f"[0:v]split={len(cuts)}{video_labels}")
            if has_audio:
                audio_labels = "".join(f"[asrc{index}]" for index in range(len(cuts)))
                graph.append(f"[0:a]asplit={len(cuts)}{audio_labels}")
        for index, (start, end, _text, _segment_id) in enumerate(cuts):
            video_source = f"[vsrc{index}]" if len(cuts) > 1 else "[0:v]"
            audio_source = f"[asrc{index}]" if len(cuts) > 1 else "[0:a]"
            graph.append(f"{video_source}trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[v{index}]")
            concat_inputs.append(f"[v{index}]")
            if has_audio:
                graph.append(f"{audio_source}atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[a{index}]")
                concat_inputs.append(f"[a{index}]")
        concat_outputs = "[joinedv][joineda]" if has_audio else "[joinedv]"
        graph.append("".join(concat_inputs) + f"concat=n={len(cuts)}:v=1:a={1 if has_audio else 0}{concat_outputs}")
        timeline_offsets: dict[int, float] = {}
        timeline_cursor = 0.0
        for start, end, _text, segment_id in cuts:
            if segment_id is not None:
                timeline_offsets[segment_id] = timeline_cursor
            timeline_cursor += end - start

        graph.append("[joinedv]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30[canvasv]")
        ffmpeg_inputs = ["-i", str(source)]
        overlay_label = "canvasv"
        for index, clip in enumerate(broll_clips[:3]):
            try:
                segment_id = int(str(clip.get("slot_id", "")).removeprefix("segment_"))
                timeline_start = timeline_offsets[segment_id]
                matching_cut = next(cut for cut in cuts if cut[3] == segment_id)
            except (ValueError, KeyError, StopIteration):
                continue
            cut_duration = matching_cut[1] - matching_cut[0]
            overlay_duration = min(STYLE_BROLL_SECONDS.get(style, 3.2), cut_duration * 0.7)
            if overlay_duration < 1.3:
                continue
            overlay_start = timeline_start + max(0.0, (cut_duration - overlay_duration) / 2)
            input_index = len(ffmpeg_inputs) // 2
            ffmpeg_inputs.extend(["-i", str(clip["path"])])
            graph.append(f"[{input_index}:v]trim=start=0:duration={overlay_duration:.3f},setpts=PTS-STARTPTS+{overlay_start:.3f}/TB,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30[br{index}]")
            mode = STYLE_BROLL_MODES.get(style, "cutaway")
            next_label = f"broll_mix{index}"
            enable = f"between(t,{overlay_start:.3f},{overlay_start + overlay_duration:.3f})"
            if mode == "cutaway":
                graph.append(f"[{overlay_label}][br{index}]overlay=0:0:eof_action=pass:enable='{enable}'[{next_label}]")
            else:
                width, height = (360, 640) if mode == "pip" else (760, 1000)
                border = "0x00E5FF" if style in {"hologram_hud", "data_story"} else ("0xF4C95D" if style in {"tactile_paper", "seoul_list", "whiteboard"} else "0xF8FAFC")
                box_w, box_h = width + 18, height + 18
                x_expr = "W-w-56" if mode == "pip" else "(W-w)/2"
                y_expr = "H-h-220" if mode == "pip" else "(H-h)/2"
                graph.append(f"[br{index}]scale={width}:{height}:force_original_aspect_ratio=decrease,pad={box_w}:{box_h}:(ow-iw)/2:(oh-ih)/2:color={border}[brcard{index}]")
                graph.append(f"[{overlay_label}][brcard{index}]overlay={x_expr}:{y_expr}:eof_action=pass:enable='{enable}'[{next_label}]")
            overlay_label = next_label

        filter_path = str(ass_path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        graph.append(f"[{overlay_label}]{recipe['filter']},ass={filter_path},fps=30[vout]")
        command = ["ffmpeg", "-hide_banner", "-y", *ffmpeg_inputs, "-filter_complex", ";".join(graph), "-map", "[vout]"]
        if has_audio:
            command += ["-map", "[joineda]", "-c:a", "aac", "-b:a", "128k"]
        command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)]
        vd_storage.update_job(job_id, stage="rendering-reel", progress=0.62)
        rendered = await asyncio.to_thread(subprocess.run, command, capture_output=True, text=True, check=False)
        if rendered.returncode:
            output.unlink(missing_ok=True)
            raise RuntimeError(f"Không xuất được reel MP4: {rendered.stderr[-1400:]}")
        if not output.is_file() or not output.stat().st_size:
            raise RuntimeError("Máy dựng chưa tạo được video đầu ra.")
        expected_duration = sum(max(0.0, end - start) for start, end, _text, _segment_id in cuts)
        vd_util.validate_video_output(output, expected_duration)
        vd_storage.update_job(job_id, status="done", stage="done", progress=1.0, output_path=str(output))
    finally:
        import shutil
        shutil.rmtree(work, ignore_errors=True)
