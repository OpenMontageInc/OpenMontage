"""Stickman explainer pipeline.

For the AI group, the selected provider writes a style-aware storyboard from
the brief. The fixed preset renderer draws it; the model never authors canvas
code. Playwright captures frames and FFmpeg builds the MP4.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import tempfile
import time
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from .. import deepseek_client
from .. import openrouter_image_client
from .. import storage as vd_storage
from . import util
from . import no_ai_templates
from . import sfx as vd_sfx

# Frame rate of the produced MP4.
FRAME_RATE = 10
# Per-frame screenshot interval while the animation plays.
# Canvas dimensions (matches the spec: 1280x720 output).
TOTAL_W, TOTAL_H = 1280, 720

_STYLE_DIRECTIONS = {
    "classic_bw": "High-contrast white hand-drawn stick figures on a deep charcoal/chalkboard background, thin clean strokes, very limited gray accents.",
    "modern_pop": "A2 Modern Pop (A2.1 Minimal Tech): one consistent protagonist with a red knit beanie, white face, yellow T-shirt, thin dark stick arms and legs, simple dark facial features; bright white studio, very faint perspective floor grid, restrained cyan glass-like floating UI accents. Keep these character colors and proportions identical in every scene. No colored heads or bodies, no random extra cast, no yellow floor, no title cards, no headings, no scene-number badges, no text drawn into the scene. Scene dialogue is handled only by the separate subtitle/audio post-process.",
    "prehistoric_cave": "Warm ochre, rust and charcoal cave-wall palette, rough pigment, simple cave symbols and primitive silhouettes.",
    "cozy_storytelling": "Warm cream, amber and muted teal everyday settings, expressive rounded stick characters, cozy detailed props and gentle motion.",
    "historical_cartoon": "Storybook historical cartoon: period clothing and setting details, parchment palette, inked outlines and expressive poses.",
    "minimal_line_art": "Airy light background with thin elegant black hand-drawn lines, very few shapes, generous negative space and precise gesture.",
    "colorful_handdrawn": "Colored-pencil and marker illustration on paper, visible hand-drawn wobble, lively multi-color props and soft paper grain.",
    "retro_tv": "Vintage CRT broadcast frame, restrained retro colors, scanlines and slight analog wobble around a clearly visible white character.",
    "amber_noir": "Cinematic amber key light, deep navy-black shadows, smoky layered background and expressive high-contrast stick figures.",
    "survival_thriller": "Tense survival-thriller framing, cold desaturated shadows, a sharp warm focal light, urgent pose and environmental danger cues.",
    "character_explainer": "A distinctive recurring presenter stick figure demonstrates the idea with expressive supporting characters, diagrams and labeled props.",
}

_STYLE_REFERENCE_URLS = {
    "classic_bw": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/dark-theme-demo.gif",
    "modern_pop": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/style-2a-demo.gif",
    "prehistoric_cave": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/style-3-demo.gif",
    "cozy_storytelling": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/style-4-cozy-cafe.gif",
    "historical_cartoon": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/style-5-japan-hero.gif",
    "minimal_line_art": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/b1-minimal-handdrawn.gif",
    "colorful_handdrawn": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/b2-colorful-sleep.gif",
    "retro_tv": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/b3-tv-night-signal.gif",
    "amber_noir": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/style-6-amber-noir-flow.gif",
    "survival_thriller": "https://raw.githubusercontent.com/kaomei/stickman-video-director/08c4e3cafc91f315650b6a203b034e9b643a97b7/assets/readme/previews/b4-dispatch.gif",
}


@lru_cache(maxsize=10)
def _style_reference_data_url(style: str) -> str | None:
    """Load a pinned upstream preview frame to anchor the image model's style."""
    url = _STYLE_REFERENCE_URLS.get(style)
    if not url:
        return None
    try:
        import httpx
        from PIL import Image

        response = httpx.get(url, timeout=20, follow_redirects=True)
        response.raise_for_status()
        if len(response.content) > 12 * 1024 * 1024:
            return None
        with Image.open(BytesIO(response.content)) as image:
            image.seek(0)
            image = image.convert("RGB")
            image.thumbnail((768, 768), Image.Resampling.LANCZOS)
            encoded = BytesIO()
            image.save(encoded, format="JPEG", quality=80, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(encoded.getvalue()).decode("ascii")
    except Exception:
        return None


# ──────────────────────────────────────────────── planning ──────────────────────

def _parse_storyboard_json(content: str) -> dict:
    """Parse a JSON storyboard even when a provider wraps it in prose/fences."""
    text = (content or "").strip()
    text = re.sub(r"```(?:json)?\s*", "", text, flags=re.IGNORECASE).replace("```", "").strip()
    # Some free models include a short reasoning tag before the JSON.
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise RuntimeError("Model không trả về storyboard JSON hợp lệ; thử lại hoặc chọn model khác.")
        try:
            parsed = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Storyboard JSON từ model bị lỗi định dạng ({exc.msg}).") from exc
    if not isinstance(parsed, dict) or not isinstance(parsed.get("scenes"), list):
        raise RuntimeError("Storyboard từ model thiếu danh sách scenes.")
    return parsed


def _message_content(data: dict) -> str:
    """Normalize chat-completion content, including providers that return blocks."""
    choices = data.get("choices") if isinstance(data, dict) else None
    if not choices or not isinstance(choices[0], dict):
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content") or message.get("text") or ""
    if message.get("tool_calls"):
        content = message["tool_calls"][0].get("function", {}).get("arguments", "") or content
    if isinstance(content, list):
        content = "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content).strip()


async def _plan_storyboard(
    brief: str, language: str, model: str, api_key: str,
    stickman_style: str, duration_s: int,
) -> dict:
    """Create the title and scene plan with the selected AI model."""
    style_direction = _STYLE_DIRECTIONS.get(stickman_style, _STYLE_DIRECTIONS["classic_bw"])
    output_language = "tiếng Việt" if str(language).lower().startswith("vi") else "English"
    system = (
        "Bạn là biên kịch kiêm đạo diễn storyboard cho một video giải thích Stickman. "
        "Chỉ lập nội dung/cảnh; KHÔNG viết mã Canvas, HTML hay mã nguồn."
        f" NGÔN NGỮ ĐẦU RA BẮT BUỘC: {output_language}."
        f" Viết title và TOÀN BỘ giá trị văn bản trong mọi cảnh bằng {output_language}, không chỉ dialogue."
        " Với tiếng Việt, mọi mô tả setting, subject, action, props, movement, dialogue và sfx phải là tiếng Việt tự nhiên;"
        " không chuyển thông điệp sang tiếng Anh và không viết các đoạn mô tả bằng tiếng Anh. Chỉ giữ nguyên tên riêng/nhãn style khi cần."
        " Các khóa JSON giữ nguyên đúng tên tiếng Anh theo schema."
        f" Tổng thời lượng video: đúng {max(1, int(duration_s))} giây."
        f" Style đã chọn: {stickman_style}. Quy tắc hình ảnh của style: {style_direction}"
        f" Tạo từ 3 đến {max(3, min(8, int((duration_s + 5) / 6)))} cảnh, có mở đầu, phát triển và kết thúc; "
        "cảnh phải cụ thể, có thể vẽ được, mỗi cảnh có một hành động chính, đạo cụ gắn với thông điệp "
        "và chuyển động nhìn thấy được."
        " Giữ nhất quán nhân vật, không tự đổi phong cách giữa các cảnh."
        f" dialogue là câu phụ đề/lời đọc ngắn bằng {output_language}, tối đa 60 ký tự; "
        "không yêu cầu renderer vẽ chữ trong khung hình. Mỗi cảnh thêm sfx là một cue ngắn, cụ thể, đồng bộ với hành động "
        "(nếu tiếng Việt, dùng cue như tiếng vút, tiếng bật nhẹ, tiếng va chạm, tiếng chuông)."
        " Trả về đúng một JSON object, không markdown: "
        "{\"title\":\"...\",\"scenes\":[{\"setting\":\"...\",\"subject\":\"...\","
        "\"action\":\"...\",\"props\":[\"...\",\"...\"],\"movement\":\"...\","
        "\"dialogue\":\"...\",\"sfx\":\"...\",\"duration\":number}]}."
    )
    user = f"THÔNG ĐIỆP: {brief}\nSTYLE: {stickman_style}\nTHỜI LƯỢNG: {duration_s} giây"

    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    data = await deepseek_client.call_deepseek(
        api_key=api_key,
        model=model,
        messages=messages,
        tools=[{"type": "function", "function": {"name": "plan_storyboard", "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "scenes": {"type": "array", "items": {"type": "object", "properties": {"setting": {"type": "string"}, "subject": {"type": "string"}, "action": {"type": "string"}, "props": {"type": "array", "items": {"type": "string"}}, "movement": {"type": "string"}, "dialogue": {"type": "string"}, "sfx": {"type": "string"}, "duration": {"type": "number"}}, "required": ["setting", "subject", "action", "props", "movement", "dialogue", "sfx", "duration"], "additionalProperties": False}}}, "required": ["title", "scenes"], "additionalProperties": False}}}],
    )

    content = _message_content(data)
    try:
        plan = _parse_storyboard_json(content)
    except RuntimeError as first_error:
        # OpenRouter's free router may choose a model that ignores JSON-only
        # instructions. Give the selected model one bounded repair attempt;
        # do not switch providers/models or silently replace AI planning with a
        # canned storyboard.
        if not content:
            choice = (data.get("choices") or [{}])[0] if isinstance(data, dict) else {}
            finish_reason = str(choice.get("finish_reason") or "unknown")[:40]
            raise RuntimeError(
                f"Model {model} không trả nội dung storyboard (finish_reason: {finish_reason}). "
                "Hãy chọn model free cụ thể thay cho Free Router rồi thử lại."
            ) from first_error
        repair_messages = [
            {"role": "system", "content": (
                "Chuyển nội dung storyboard dưới đây thành đúng một JSON object hợp lệ, "
                "không markdown, không giải thích. Schema chính xác: "
                "{\"title\":string,\"scenes\":[{\"setting\":string,\"subject\":string,"
                "\"action\":string,\"props\":[string],\"movement\":string,"
                "\"dialogue\":string,\"sfx\":string,\"duration\":number}]}. "
                f"Phải có đúng {max(3, min(8, int((duration_s + 5) / 6)))} cảnh. "
                "Giữ nguyên style và thông điệp; nếu nội dung đầu vào không có cấu trúc, "
                "tự tạo storyboard phù hợp từ thông điệp gốc."
            )},
            {"role": "user", "content": (
                f"Thông điệp gốc: {brief[:2000]}\nStyle: {stickman_style}\n"
                f"Nội dung cần sửa JSON: {content[:6000]}"
            )},
        ]
        # A truncated JSON response needs a larger repair budget than the normal per-request cap.
        deepseek_client.output_token_cap.set(max(deepseek_client.output_token_cap.get(), 4096))
        repaired = await deepseek_client.call_deepseek(
            api_key=api_key, model=model, messages=repair_messages,
        )
        repaired_content = _message_content(repaired)
        try:
            plan = _parse_storyboard_json(repaired_content)
        except RuntimeError as repair_error:
            choice = (repaired.get("choices") or [{}])[0] if isinstance(repaired, dict) else {}
            finish_reason = str(choice.get("finish_reason") or "unknown")[:40]
            raise RuntimeError(
                f"Model {model} không tạo được storyboard JSON sau 2 lượt "
                f"(finish_reason: {finish_reason}). Chọn model free cụ thể rồi thử lại."
            ) from repair_error
    raw = plan["scenes"]
    scenes = []
    for s in raw:
        if not isinstance(s, dict):
            continue
        try:
            d = float(s.get("duration", 0))
        except (TypeError, ValueError):
            d = 1.0
        props = s.get("props", [])
        if not isinstance(props, list):
            props = [str(props)] if props else []
        scenes.append(
            {
                "setting": str(s.get("setting", "")),
                "subject": str(s.get("subject", "")),
                "action": str(s.get("action", "")),
                "props": [str(prop)[:80] for prop in props[:6]],
                "movement": str(s.get("movement", "")),
                "dialogue": str(s.get("dialogue", ""))[:120],
                "sfx": str(s.get("sfx", "") or s.get("action", "soft tick"))[:80],
                "duration": max(d, 0.1),
            }
        )
    if not scenes:
        raise RuntimeError("AI không tạo được cảnh cho Stickman.")
    # The renderer's playback clock uses the requested duration. Normalize the
    # scene timeline to that same total so narration, subtitles, and cuts agree.
    target_duration = max(1.0, float(duration_s))
    total = sum(scene["duration"] for scene in scenes)
    if total <= 0:
        each = target_duration / len(scenes)
        for scene in scenes:
            scene["duration"] = each
    else:
        for scene in scenes:
            scene["duration"] = round(scene["duration"] * target_duration / total, 2)
        scenes[-1]["duration"] = round(target_duration - sum(s["duration"] for s in scenes[:-1]), 2)
    return {"title": str(plan.get("title") or brief[:90]).strip()[:120], "scenes": scenes}


# ──────────────────────────────────────────────── render ────────────────────────

def _capture_frames(html_path: Path, frames_dir: Path, duration_s: int) -> list[Path]:
    """Capture complete frames via the shared deterministic HTML renderer."""
    return util.capture_html_frames(html_path, frames_dir, duration_s, TOTAL_W, TOTAL_H, FRAME_RATE)


# ──────────────────────────────────────────────── runner ────────────────────────

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from tools.audio import tts as vd_tts
from . import karaoke as vd_karaoke

async def run_stickman(
    job_id: str,
    brief: str,
    duration_s: int,
    language: str,
    deepseek_api_key: str,
    deepseek_model: str,
    reference_url: str | None = None,
    wangp_url: str | None = None,
) -> None:
    """Execute the Stickman Explainer workflow and store the final MP4."""
    vd_storage.update_job(job_id, status="running", stage="planning", progress=0.0)
    t0 = time.time()

    # Read style config from job settings
    record = vd_storage.get_job(job_id)
    settings = record.get("settings", {}) if record else {}
    style_config = settings.get("styles", {})
    playbook = str(settings.get("openmontage_playbook", "") or "").strip()
    stickman_style = no_ai_templates.resolve_playbook_style(style_config.get("stickman", "classic_bw"), playbook, "stickman")
    selected_playbook_label = playbook or "default"
    # AI-required pipelines are brief-first: ignore stale/manual storyboard and
    # canvas values from an older browser session so the selected model always
    # creates the scenes and renderer code for this request.
    ai_required = settings.get("openmontage_pipeline") == "animated-explainer"
    autopilot = ai_required and settings.get("autopilot_mode") == "stickman"
    local_template = settings.get("openmontage_pipeline") == "character-animation"
    supplied_canvas = "" if ai_required else settings.get("canvas_code", "")

    # 1. Plan storyboard. If the customer supplied a structured storyboard,
    # use it verbatim (ChatGPT can prepare this JSON in the UI) and only fill
    # the renderer's legacy field names here.
    try:
        saved_plan = settings.get("generated_storyboard") if autopilot else None
        if autopilot and settings.get("autopilot_script_approved") and isinstance(saved_plan, dict):
            supplied = saved_plan
        else:
            supplied = None if ai_required else settings.get("storyboard")
        if supplied and isinstance(supplied.get("scenes"), list):
            scenes = []
            for scene in supplied["scenes"]:
                scenes.append({
                    "setting": str(scene.get("setting", "")),
                    "subject": str(scene.get("subject", "")),
                    "action": str(scene.get("action", "")),
                    "props": scene.get("props") if isinstance(scene.get("props"), list) else [],
                    "movement": str(scene.get("movement", "")),
                    "dialogue": str(scene.get("text", scene.get("dialogue", ""))),
                    "sfx": str(scene.get("sfx", "") or scene.get("action", "soft tick"))[:80],
                    "duration": float(scene.get("duration", 1)),
                })
        else:
            if local_template:
                scenes = no_ai_templates.default_storyboard(brief, duration_s, language)
            else:
                plan = await _plan_storyboard(
                    brief, language, deepseek_model, deepseek_api_key,
                    stickman_style, duration_s,
                )
                scenes = plan["scenes"]
                # Keep the generated creative plan with the durable job record,
                # but never persist the API key. This also makes reload/history
                # show what the model actually planned for this render.
                settings["generated_storyboard"] = plan
                vd_storage.update_job(job_id, settings=json.dumps(settings, ensure_ascii=False))
        if autopilot and not settings.get("autopilot_script_approved"):
            settings["generated_storyboard"] = {"title": str(settings.get("generated_storyboard", {}).get("title") or brief[:120]), "scenes": scenes}
            vd_storage.update_job(
                job_id, status="awaiting_script_approval", stage="awaiting_script_approval",
                progress=0.15, message="Kịch bản đã sẵn sàng. Duyệt kịch bản để tạo hình và preview.",
                settings=json.dumps(settings, ensure_ascii=False),
            )
            return
        vd_storage.update_job(job_id, stage="preparing-renderer", progress=0.25)
    except Exception as exc:
        vd_storage.update_job(job_id, status="failed", stage=None, error=f"AI lập storyboard thất bại: {exc}")
        return

    # 2. Autopilot visual production: make a reusable character reference first,
    # then generate every storyboard scene against that same reference. Do not
    # silently fall back to the API-free Canvas renderer for AI-required jobs;
    # that produced videos which did not match the selected GitHub style.
    frame_dir = None
    assets_dir = None
    try:
        image_model = str(settings.get("openrouter_image_model") or "").strip()
        if supplied_canvas:
            html_content = supplied_canvas
        elif ai_required:
            if not image_model:
                raise RuntimeError("Autopilot cần chọn model tạo ảnh OpenRouter; không thể dùng Canvas thay thế.")
            if not deepseek_model.startswith("openrouter:"):
                raise RuntimeError("Đổi nhà cung cấp AI sang OpenRouter để dùng model ảnh đã chọn.")
            record = vd_storage.get_job(job_id)
            owner_dir = vd_storage.output_path_for(str(record["user_id"]), job_id).parent
            assets_dir = Path(settings.get("autopilot_asset_dir") or (owner_dir / f".{job_id}_autopilot_assets"))
            assets_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            settings["autopilot_asset_dir"] = str(assets_dir)
            if autopilot and settings.get("autopilot_preview_approved"):
                image_files = settings.get("autopilot_scene_images") or []
                if len(image_files) != len(scenes) or not all((assets_dir / name).is_file() for name in image_files):
                    raise RuntimeError("Không tìm thấy đủ ảnh cảnh đã duyệt; tạo lại bản preview trước.")
                # Scene foregrounds are transparent PNG cutouts. Keep the MIME
                # type intact when resuming after preview approval, otherwise
                # Chromium may decode them as opaque/invalid JPEG data.
                generated_urls = ["data:image/png;base64," + base64.b64encode((assets_dir / name).read_bytes()).decode("ascii") for name in image_files]
                background_files = settings.get("autopilot_background_images") or []
                if len(background_files) == len(scenes) and all((assets_dir / name).is_file() for name in background_files):
                    background_urls = ["data:image/jpeg;base64," + base64.b64encode((assets_dir / name).read_bytes()).decode("ascii") for name in background_files]
                    html_content = no_ai_templates.layered_image_sequence_html(scenes, background_urls, generated_urls, duration_s)
                else:
                    html_content = no_ai_templates.image_sequence_html(scenes, generated_urls, duration_s)
            else:
                frame_dir = Path(tempfile.mkdtemp(prefix="vd_stickman_images_"))
                style_reference = await asyncio.to_thread(_style_reference_data_url, stickman_style)
                generated_urls: list[str] = []
                image_costs: list[float] = []
                style_direction = _STYLE_DIRECTIONS.get(stickman_style, _STYLE_DIRECTIONS["classic_bw"])
                model_details = await asyncio.to_thread(openrouter_image_client.validate_image_model, image_model)
                supported_inputs = model_details.get("architecture", {}).get("input_modalities", [])
                supported_params = model_details.get("supported_parameters", {})
                reference_cap = supported_params.get("input_references", {})
                reference_cap = int(reference_cap.get("max", 0)) if isinstance(reference_cap, dict) else 0
                if "image" not in supported_inputs or reference_cap < 1:
                    raise RuntimeError("Model ảnh này không nhận ảnh tham chiếu; chọn model hỗ trợ reference để giữ nhân vật đồng nhất giữa các cảnh.")

                vd_storage.update_job(job_id, stage="generating-visuals", progress=0.28,
                                      message="Đang tạo asset nhân vật dùng chung")
                character_path = assets_dir / "character_reference.png"
                if not character_path.is_file():
                    character_prompt = (
                        "Create one clean character reference sheet for a recurring stickman video protagonist on a "
                        "pure white background. "
                        f"Selected OpenMontage playbook: {selected_playbook_label}. Implement its visual system first. Selected legacy character style: {stickman_style}. Style rules: {style_direction} "
                        "Show the same single protagonist in clear front, three-quarter and side poses on a plain "
                        "uncluttered background. Keep the exact head shape, face, clothing, colors and body proportions "
                        "identical across poses. No text, labels, scene background, props, watermark or border."
                    )
                    character_cost, _ = await asyncio.to_thread(
                        openrouter_image_client.generate_scene_image,
                        deepseek_api_key, image_model, character_prompt, character_path,
                        [style_reference] if style_reference else [], True,
                    )
                    if character_cost is not None:
                        settings["autopilot_character_asset_cost_usd"] = character_cost
                        vd_storage.update_job(job_id, settings=json.dumps(settings, ensure_ascii=False))
                character_data = "data:image/png;base64," + base64.b64encode(character_path.read_bytes()).decode("ascii")
                vd_storage.update_job(job_id, stage="generating-visuals", progress=0.28,
                                      message=f"Đã tạo asset nhân vật · đang chuẩn bị {len(scenes)} cảnh")
                scene_files = []
                background_files = []
                image_costs = []
                for cost_field in ("autopilot_character_asset_cost_usd", "autopilot_scene_asset_cost_usd"):
                    try:
                        prior_cost = float(settings.get(cost_field) or 0)
                    except (TypeError, ValueError):
                        prior_cost = 0.0
                    image_costs.append(prior_cost)
                for index, scene in enumerate(scenes):
                    background_path = assets_dir / f"background_{index:03d}.jpg"
                    character_scene_path = assets_dir / f"character_scene_{index:03d}.png"
                    if background_path.is_file() and character_scene_path.is_file():
                        bg_data = "data:image/jpeg;base64," + base64.b64encode(background_path.read_bytes()).decode("ascii")
                        fg_data = "data:image/png;base64," + base64.b64encode(character_scene_path.read_bytes()).decode("ascii")
                        generated_urls.append(fg_data)
                        scene_files.append(character_scene_path.name)
                        background_files.append(background_path.name)
                        continue
                    setting_prompt = (
                        "Create a polished 16:9 background plate for a story-driven stickman video. "
                        f"Selected OpenMontage playbook: {selected_playbook_label}. Implement its visual system first. Selected legacy character style: {stickman_style}. Style rules: {style_direction} "
                        "Draw only the environment and stationary props. Leave clear foreground room for separately "
                        "animated protagonist; do not draw any person, character or human silhouette. "
                        "Use the attached upstream style image as the drawing/palette reference when available. "
                        "Do not add lettering, captions, titles, logos, watermarks, UI or borders. "
                        f"Scene {index + 1}/{len(scenes)}. Setting: {scene.get('setting', '')}. "
                        f"Story action/context: {scene.get('action', '')}. Props: {', '.join(scene.get('props', []) or [])}."
                    )
                    cost, _ = await asyncio.to_thread(
                        openrouter_image_client.generate_scene_image,
                        deepseek_api_key, image_model, setting_prompt, background_path,
                        [style_reference] if style_reference else [],
                    )
                    if cost is not None:
                        settings["autopilot_background_cost_usd"] = float(settings.get("autopilot_background_cost_usd") or 0) + cost
                    character_scene_prompt = (
                        "Create a transparent PNG cutout with ONLY the recurring stickman character(s) and "
                        "characters and any props they actively carry or manipulate in this single scene. "
                        "Empty/transparent pixels everywhere else. "
                        "Use the attached approved character sheet as a strict identity lock: same head, face, "
                        "clothing, colors and proportions. Place the main character large and centered, full body, "
                        "in a readable pose for the action. No scenery, floor, text, labels, border or shadow. "
                        f"Selected OpenMontage playbook: {selected_playbook_label}. Selected style: {stickman_style}. Setting context: {scene.get('setting', '')}. "
                        f"Subject: {scene.get('subject', '')}. Action/pose: {scene.get('action', '')}. "
                        f"Props: {', '.join(scene.get('props', []) or [])}. Movement: {scene.get('movement', '')}."
                    )
                    character_scene_path = assets_dir / f"character_scene_{index:03d}.png"
                    cutout_cost, _ = await asyncio.to_thread(
                        openrouter_image_client.generate_scene_image,
                        deepseek_api_key, image_model, character_scene_prompt,
                        character_scene_path, [character_data], True,
                    )
                    if cutout_cost is not None:
                        settings["autopilot_foreground_cost_usd"] = float(settings.get("autopilot_foreground_cost_usd") or 0) + cutout_cost
                    bg_data = "data:image/jpeg;base64," + base64.b64encode(background_path.read_bytes()).decode("ascii")
                    fg_data = "data:image/png;base64," + base64.b64encode(character_scene_path.read_bytes()).decode("ascii")
                    generated_urls.append(fg_data)
                    scene_files.append(character_scene_path.name)
                    background_files.append(background_path.name)
                    settings["generated_image_model"] = image_model
                    settings["generated_image_count"] = 1 + len(generated_urls) * 2
                    settings["generated_character_asset"] = True
                    settings["autopilot_scene_asset_cost_usd"] = round(float(settings.get("autopilot_background_cost_usd") or 0) + float(settings.get("autopilot_foreground_cost_usd") or 0), 6)
                    settings["generated_image_cost_usd"] = round(
                        float(settings.get("autopilot_character_asset_cost_usd") or 0)
                        + float(settings.get("autopilot_scene_asset_cost_usd") or 0), 6
                    )
                    settings["autopilot_scene_images"] = scene_files
                    settings["autopilot_background_images"] = background_files
                    vd_storage.update_job(job_id, settings=json.dumps(settings, ensure_ascii=False))
                    vd_storage.update_job(job_id, stage="generating-visuals",
                                          progress=0.29 + 0.07 * (index + 1) / len(scenes),
                                          message=f"Đã tạo hình minh hoạ: {index + 1}/{len(scenes)} cảnh")
                html_content = no_ai_templates.layered_image_sequence_html(
                    scenes,
                    ["data:image/jpeg;base64," + base64.b64encode((assets_dir / name).read_bytes()).decode("ascii") for name in background_files],
                    generated_urls, duration_s,
                )
                settings["generated_image_cost_usd"] = round(
                    float(settings.get("autopilot_character_asset_cost_usd") or 0)
                    + float(settings.get("autopilot_scene_asset_cost_usd") or 0), 6
                )
                vd_storage.update_job(job_id, settings=json.dumps(settings, ensure_ascii=False))
        else:
            # AI writes the storyboard, while the selected style renderer owns
            # all visual rules. Letting the model author arbitrary Canvas code
            # caused style drift (wrong character colors, extra cast, text cards).
            # Both manual and AI-planned jobs must go through this same renderer.
            html_content = no_ai_templates.canvas_html(
                brief, scenes, stickman_style, duration_s, "stickman"
            )
        if "<canvas" not in html_content.lower():
            raise RuntimeError("Không tạo được trang Canvas để dựng video")
        vd_storage.update_job(job_id, stage="rendering", progress=0.4)
    except Exception as exc:
        if frame_dir is not None:
            util.delete_tree(frame_dir)
        error_label = "Tạo ảnh thất bại" if settings.get("openrouter_image_model") else "Khởi tạo renderer thất bại"
        vd_storage.update_job(job_id, status="failed", stage=None, error=f"{error_label}: {exc}")
        return

    # 3. Render HTML via Playwright -> PNG frames
    try:
        preview_phase = autopilot and not settings.get("autopilot_preview_approved")
        render_duration_s = min(20, max(1, int(duration_s))) if preview_phase else duration_s
        if frame_dir is None:
            frame_dir = Path(tempfile.mkdtemp(prefix="vd_stickman_"))
        html_path = frame_dir / "stickman.html"
        html_path.write_text(html_content, encoding="utf-8")

        loop = asyncio.get_running_loop()
        frames = await asyncio.to_thread(_capture_frames, html_path, frame_dir, render_duration_s)
        util.validate_frames(frames)
        vd_storage.update_job(job_id, stage="assembling", progress=0.7)
    except Exception as exc:
        if frame_dir is not None:
            util.delete_tree(frame_dir)
            frame_dir = None
        vd_storage.update_job(job_id, status="failed", stage=None, error=f"Render failed: {exc}")
        return

    # 4. Assemble frames -> MP4
    try:
        record = vd_storage.get_job(job_id)
        if record is None:
            raise RuntimeError(f"Không tìm thấy job Video Director: {job_id}")

        # Firebase owners are opaque string UIDs (often hexadecimal). Do not
        # coerce them to int when building the per-user output directory.
        user_id = str(record["user_id"])
        output_path = vd_storage.output_path_for(user_id, job_id)
        if autopilot and assets_dir is None:
            assets_dir = Path(settings.get("autopilot_asset_dir") or (output_path.parent / f".{job_id}_autopilot_assets"))
            assets_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

        # Always stop for a human review before final assembly. For videos
        # shorter than 20 seconds, the preview is the complete short cut.
        preview_phase = autopilot and not settings.get("autopilot_preview_approved")
        render_duration_s = min(20, max(1, int(duration_s))) if preview_phase else duration_s

        tts_enabled = record.get("settings", {}).get("tts_enabled", False)
        tts_voice = record.get("settings", {}).get("tts_voice", "hoai-my")
        karaoke_enabled = record.get("settings", {}).get("karaoke", False)

        # Generate dialogue audio if TTS enabled
        audio_path = None
        if tts_enabled:
            # Build dialogue text from scenes
            dialogues = []
            for scene in scenes:
                d = scene.get("dialogue", "").strip()
                if d:
                    dialogues.append(d)
            if dialogues:
                dialogue_text = " ".join(dialogues)
                cached_audio = assets_dir / "dialogue.mp3" if autopilot and assets_dir else frame_dir / "dialogue.mp3"
                cached_mix = assets_dir / "dialogue_with_sfx.mp3" if autopilot and assets_dir else None
                if autopilot and settings.get("autopilot_preview_approved") and cached_mix and cached_mix.is_file():
                    audio_path = cached_mix
                else:
                    if not (autopilot and settings.get("autopilot_preview_approved") and cached_audio.is_file()):
                        await asyncio.to_thread(vd_tts.generate_tts, dialogue_text, tts_voice, cached_audio)
                    if autopilot and assets_dir:
                        sfx_path = assets_dir / "scene_sfx.wav"
                        sfx_count = await asyncio.to_thread(vd_sfx.make_track, scenes, duration_s, sfx_path)
                        cached_mix = assets_dir / "dialogue_with_sfx.mp3"
                        await asyncio.to_thread(vd_sfx.mix_with_voice, cached_audio, sfx_path, cached_mix, duration_s)
                        settings["autopilot_sfx_count"] = sfx_count
                        vd_storage.update_job(job_id, settings=json.dumps(settings, ensure_ascii=False))
                        audio_path = cached_mix
                    else:
                        audio_path = cached_audio

        # Generate ASS subtitles if karaoke enabled
        subtitle_path = None
        if karaoke_enabled and scenes:
            subtitle_path = frame_dir / "karaoke.ass"
            vd_karaoke.generate_ass_subtitle(scenes, subtitle_path)

        # Assemble preview first, then wait for the user's explicit approval.
        # The next pass reuses the same character/scene images and narration.
        rendered_path = output_path.with_name(f"{job_id}.preview.mp4") if preview_phase else output_path
        if audio_path and subtitle_path:
            # Video + audio + subtitles (karaoke)
            vd_karaoke.ffmpeg_karaoke_mux(
                str(frame_dir / "frame_%04d.png"),
                str(audio_path),
                str(subtitle_path),
                str(rendered_path),
                render_duration_s,
            )
        elif audio_path:
            # Video + audio (no karaoke)
            vd_karaoke.ffmpeg_audio_mux(
                str(frame_dir / "frame_%04d.png"),
                str(audio_path),
                str(rendered_path),
                render_duration_s,
            )
        else:
            # Video only
            util.ffmpeg_assemble(str(frame_dir / "frame_%04d.png"), str(rendered_path), render_duration_s)

        util.validate_video_output(rendered_path, render_duration_s)

        if preview_phase:
            settings["autopilot_preview_ready"] = True
            vd_storage.update_job(
                job_id, status="awaiting_approval", stage="awaiting_preview_approval",
                progress=0.98, output_path=str(rendered_path),
                message="Preview 20 giây đã sẵn sàng. Xem trước rồi duyệt để dựng video đầy đủ.",
                settings=json.dumps(settings, ensure_ascii=False),
            )
            return

        vd_storage.update_job(
            job_id,
            status="done",
            stage="done",
            progress=1.0,
            output_path=str(rendered_path),
            message="Video đã sẵn sàng.",
        )
    except Exception as exc:
        vd_storage.update_job(job_id, status="failed", stage=None, error=f"Assembly failed: {exc}")
    finally:
        if frame_dir is not None:
            util.delete_tree(frame_dir)
