"""Run the upstream Animate renderer for Video Director's Procedural Art format.

The upstream repo is installed separately under ``vendor/animate``. Its style
kits and build/export tools remain upstream-owned; this adapter only converts a
Video Director storyboard into the piece format Animate already understands.
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import deepseek_client
from . import util

ANIMATE_STYLE_NAMES = {
    "cut_paper": "cut-paper",
    "crosshatch": "crosshatch",
    "riso": "riso",
    "sketchbook": "sketchbook",
    "math": "math",
    "pixel": "pixel",
    "isometric": "isometric",
}


def _skill_root() -> Path:
    configured = os.getenv("VIDEO_DIRECTOR_ANIMATE_SKILL_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    repo_root = Path(__file__).resolve().parents[3]
    return repo_root / "vendor" / "animate" / "plugins" / "animate" / "skills" / "animate"


async def _generate_scenes_js(
    brief: str,
    scenes: list[dict],
    style: str,
    language: str,
    model: str,
    api_key: str,
    skill_root: Path,
) -> str:
    style_name = ANIMATE_STYLE_NAMES[style]
    style_dir = skill_root / "styles" / style_name
    style_guide = (style_dir / "STYLE.md").read_text(encoding="utf-8")
    kit = (style_dir / "kit.js").read_text(encoding="utf-8")
    kit_api = "\n".join(line for line in kit.splitlines() if line.lstrip().startswith(("function ", "const PAL", "const STYLE")))
    scene_data = json.dumps(scenes, ensure_ascii=False)
    system = (
        "You write source code for the upstream cth9191/animate renderer. Return only valid JavaScript "
        "for src/scenes.js. Define exactly one zero-argument function scene01(), scene02(), etc. "
        "Use the upstream kit API and style guide below; do not create a separate canvas or HTML shell. "
        "Each scene must depict its storyboard action with a visible subject, setting, foreground props, "
        "and purposeful movement keyed to TT/B/popS/ev. Keep all important content inside x=60..940, "
        "y=250..1500 in the 1080x1920 world. Draw the style's actual material/texture, not a generic "
        "gradient, title card, list, or floating text. Put only the short supplied dialogue on a caption "
        "strip/tag. Use deterministic seeded RNG; never Math.random, wall-clock time, imports, URLs, or "
        "external assets. Keep the implementation concise enough to compile. Text language: " + language + ".\n\n"
        "UPSTREAM STYLE GUIDE (follow its frame checklist and do/don't rules):\n" + style_guide[:12000] +
        "\n\nSTYLE KIT API SIGNATURES:\n" + kit_api[:5000]
    )
    user = (
        f"BRIEF: {brief}\nSTYLE: {style_name}\nSCENES (one function per item, in this order):\n{scene_data}\n\n"
        "Write real scene drawings and actions for this brief. For each scene change the setting, props, "
        "character pose/action, and caption to match that scene."
    )
    response = await deepseek_client.call_deepseek(
        api_key=api_key,
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        tools=None,
    )
    message = response["choices"][0]["message"]
    code = str(message.get("content") or message.get("text") or "").strip()
    if message.get("tool_calls"):
        code = message["tool_calls"][0].get("function", {}).get("arguments", "") or code
    code = re.sub(r"^```(?:javascript|js)?\s*|\s*```$", "", code, flags=re.IGNORECASE).strip()
    expected = [f"scene{i:02d}" for i in range(1, len(scenes) + 1)]
    missing = [name for name in expected if not re.search(rf"\bfunction\s+{name}\s*\(", code)]
    if missing:
        raise RuntimeError("Animate không nhận được đủ scene code từ model: " + ", ".join(missing))
    if re.search(r"https?://|data:[a-z]+/|\b(?:fetch|XMLHttpRequest)\s*\(", code, re.IGNORECASE):
        raise RuntimeError("Scene code có tải tài nguyên ngoài; upstream Animate yêu cầu scene tự chứa.")
    return code


def _head_for_story(head_template: str, scenes: list[dict], duration_s: int, title: str) -> str:
    fps = 24
    spans = []
    cursor = 0.0
    total_scene_time = sum(max(float(scene.get("duration", 0.5)), 0.5) for scene in scenes)
    for index, scene in enumerate(scenes, 1):
        span = duration_s * max(float(scene.get("duration", 0.5)), 0.5) / total_scene_time
        end = duration_s if index == len(scenes) else cursor + span
        spans.append((index, cursor, end, str(scene.get("dialogue") or scene.get("action") or f"Scene {index}")[:90]))
        cursor = end
    dynamic = [
        "// Video Director generated timeline; scene drawings are in src/scenes.js.",
        "const ERA_LIST = [" + ", ".join(f"[{start:.4f}, {end:.4f}, () => scene{i:02d}()]" for i, start, end, _ in spans) + "];",
        "const SHOTS = [" + ", ".join(f"['scene-{i:02d}', {i-1}, {start:.4f}, {end:.4f}, {json.dumps(label, ensure_ascii=False)}]" for i, start, end, label in spans) + "];",
        "const TIMELINE = {",
        "  width: W, height: H, fps: FPS, bpm: BPM, duration: DURATION, frames: NFRAMES, loop: LOOP_T, safe: SAFE,",
        "  format: 'beat-cut', shots: SHOTS.map(([key, era, t0, t1, title], i) => ({ id: i + 1, key, era, t0, t1, title })),",
        "  cuts: SHOTS.slice(1).map(s => s[2]), morphs: [], cues: {},",
        "  acts: SHOTS.map(([key, era, t0, t1, title], i) => ({ name: title, role: 'build', t0, t1 })),",
        "  board: SHOTS.map(([key, era, t0, t1, title]) => ({ t: (t0 + t1) / 2, title, sound: '', next: '' })), narration: [],",
        "};",
        "window.TIMELINE = TIMELINE;",
    ]
    out = re.sub(r"<title>.*?</title>", f"<title>{html.escape(title[:120])}</title>", head_template, count=1, flags=re.IGNORECASE | re.DOTALL)
    out = re.sub(r"const DURATION = [^;]+;", f"const DURATION = {duration_s:.4f};", out, count=1)
    out = re.sub(r"const NFRAMES = [^;]+;", "const NFRAMES = Math.round(DURATION * FPS);", out, count=1)
    out = re.sub(r"const LOOP_T = [^;]+;", "const LOOP_T = NFRAMES / FPS;", out, count=1)
    start = out.find("// eras:")
    end_marker = "window.TIMELINE = TIMELINE;"
    end = out.find(end_marker, start)
    if start < 0 or end < 0:
        raise RuntimeError("Animate upstream head template không đúng cấu trúc dự kiến.")
    return out[:start] + "\n".join(dynamic) + out[end + len(end_marker):]


def _run_upstream_export(skill_root: Path, piece_dir: Path, duration_s: int) -> Path:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Thiếu Node.js để chạy upstream Animate renderer.")
    for tool in ("build.mjs", "export.mjs"):
        if not (skill_root / "tools" / tool).is_file():
            raise RuntimeError(f"Thiếu upstream Animate tool: {tool}")
    timeout = max(240, min(duration_s * 90, 1800))
    build = subprocess.run(
        [node, str(skill_root / "tools" / "build.mjs"), str(piece_dir)],
        capture_output=True, text=True, timeout=180,
    )
    if build.returncode:
        raise RuntimeError("Animate build lỗi: " + (build.stderr or build.stdout)[-1200:])
    export = subprocess.run(
        [node, str(skill_root / "tools" / "export.mjs"), str(piece_dir), "--no-audio", "--workers", "2"],
        capture_output=True, text=True, timeout=timeout,
    )
    if export.returncode:
        raise RuntimeError("Animate export lỗi: " + (export.stderr or export.stdout)[-1200:])
    video = piece_dir / "renders" / "final.mp4"
    if not video.is_file():
        raise RuntimeError("Animate export kết thúc nhưng không có renders/final.mp4.")
    return video


async def render_procedural_upstream(
    *, job_id: str, brief: str, scenes: list[dict], style: str, language: str,
    model: str, api_key: str, duration_s: int, output_path: Path,
) -> None:
    """Generate Animate source from the brief and export using its own style kit."""
    style_name = ANIMATE_STYLE_NAMES.get(style)
    if not style_name:
        raise RuntimeError(f"Style Procedural không có trong Animate upstream: {style}")
    skill_root = _skill_root()
    style_dir = skill_root / "styles" / style_name
    head_template_path = skill_root / "styles" / "cut-paper" / "demo" / "src" / "head.html"
    if not (style_dir / "STYLE.md").is_file() or not (style_dir / "kit.js").is_file() or not head_template_path.is_file():
        raise RuntimeError(
            f"Chưa cài upstream Animate style '{style_name}' tại {skill_root}. "
            "Cần cài đúng repo cth9191/animate và thử lại."
        )
    scene_code = await _generate_scenes_js(brief, scenes, style, language, model, api_key, skill_root)
    safe_name = re.sub(r"[^a-z0-9-]+", "-", f"vd-{job_id.lower()}").strip("-")[:64]
    with tempfile.TemporaryDirectory(prefix=f"{safe_name}-") as temp:
        piece_dir = Path(temp) / safe_name
        (piece_dir / "src").mkdir(parents=True)
        (piece_dir / "renders").mkdir()
        title = brief.strip().replace("\n", " ")[:120] or "Video Director"
        meta = {
            "name": safe_name,
            "title": title,
            "format": {"width": 1080, "height": 1920, "fps": 24, "bpm": 120, "duration": duration_s, "frames": duration_s * 24},
            "storyFormat": "Video Director scene sequence (hard cuts)",
            "style": style_name,
            "review": {"safe": {"top": 240, "bottom": 420, "right": 140}, "refs": {}},
        }
        (piece_dir / "piece.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        head = _head_for_story(head_template_path.read_text(encoding="utf-8"), scenes, duration_s, title)
        (piece_dir / "src" / "head.html").write_text(head, encoding="utf-8")
        (piece_dir / "src" / "scenes.js").write_text(scene_code, encoding="utf-8")
        palette = ["#26315f", "#a9d9c6", "#d47a48", "#243d3a", "#754e83", "#d4bc73", "#536a99", "#7d453e"]
        bridges = "const ERA_BG = " + json.dumps([palette[i % len(palette)] for i in range(len(scenes))]) + ";\nfunction pieceCam() { return null; }\nconst BRIDGES = [];\n"
        (piece_dir / "src" / "bridges.js").write_text(bridges, encoding="utf-8")
        (piece_dir / "src" / "score.js").write_text("const T = TIMELINE; const cu = T.cues;\n", encoding="utf-8")
        rendered = await asyncio.to_thread(_run_upstream_export, skill_root, piece_dir, duration_s)
        frames_dir = piece_dir / "renders" / "frames"
        frame_files = sorted(frames_dir.glob("f*.png"))
        if frame_files:
            util.validate_frames(frame_files)
        util.validate_video_output(rendered, duration_s)
        output_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        shutil.copy2(rendered, output_path)
