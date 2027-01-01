"""OpenRouter agent runner for the vendored Claude Animated Shorts skill.

The model is the coding agent; Remotion/Three.js remain the renderer. Each job
gets an isolated workspace and the agent can only write inside that workspace.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path

from . import deepseek_client


OPENMONTAGE_ROOT = Path(__file__).resolve().parents[2]
ROOT = OPENMONTAGE_ROOT / "integrations" / "claude-animated-shorts"
REMOTION_HOST = OPENMONTAGE_ROOT / "remotion-composer"
MAX_STEPS = 40
ALLOWED_COMMANDS = ("npm run", "npx tsc", "npx remotion", "python", "ffmpeg", "cat ", "ls", "pwd", "sed -n")


def _safe_path(workspace: Path, relative: str) -> Path:
    workspace_root = workspace.resolve()
    candidate = (workspace_root / relative).resolve()
    candidate.relative_to(workspace_root)
    return candidate


def _context(workspace: Path) -> str:
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    files = []
    workspace_root = workspace.resolve()
    for path in sorted(workspace_root.rglob("*")):
        if path.is_file() and ".git" not in path.parts and path.stat().st_size < 250_000:
            files.append(str(path.relative_to(workspace_root)))
    return f"SKILL.md:\n{skill[:24000]}\n\nWORKSPACE FILES:\n" + "\n".join(files[:300])


async def run_agent(workspace: Path, brief: str, duration_s: int, language: str, model: str, api_key: str, on_step=None, render: bool = True, playbook: str = "") -> Path:
    workspace.mkdir(parents=True, exist_ok=True)
    if not any(workspace.iterdir()):
        shutil.copytree(REMOTION_HOST, workspace, dirs_exist_ok=True, symlinks=True, ignore=shutil.ignore_patterns("node_modules", "out", ".cache"))
        shutil.copytree(ROOT / "templates" / "bridge", workspace / "src" / "animated-short" / "bridge", dirs_exist_ok=True)
        template_public = ROOT / "templates" / "bridge" / "public"
        if template_public.exists():
            shutil.copytree(template_public, workspace / "public" / "bridge", dirs_exist_ok=True)
        world_file = workspace / "src" / "animated-short" / "bridge" / "world.ts"
        asset_dir = workspace / "public" / "bridge" / "kenney"
        if world_file.exists() and not asset_dir.exists():
            text = world_file.read_text(encoding="utf-8")
            start, end = text.find("const KENNEY = ["), text.find("let kitP", text.find("const KENNEY = ["))
            if start >= 0 and end > start:
                text = text[:start] + "const KENNEY: string[] = [];\n" + text[end:]
                world_file.write_text(text, encoding="utf-8")
        fonts_file = workspace / "src" / "lib" / "localFonts.ts"
        if fonts_file.exists():
            fonts = fonts_file.read_text(encoding="utf-8")
            start, end = fonts.find("const register ="), fonts.find("export const loadSpaceGrotesk")
            if start >= 0 and end > start:
                fonts = fonts[:start] + "const register = (family: string, _url: string, _style: string, _weights: string[]) => family;\n\n" + fonts[end:]
                fonts_file.write_text(fonts, encoding="utf-8")
        bridge_file = workspace / "src" / "animated-short" / "bridge" / "Bridge.tsx"
        if bridge_file.exists():
            bridge = bridge_file.read_text(encoding="utf-8")
            start, end = bridge.find("const useKit = () =>"), bridge.find("const Inner", bridge.find("const useKit = () =>"))
            if start >= 0 and end > start:
                bridge = bridge[:start] + "const useKit = () => ({} as Kit);\n\n" + bridge[end:]
                bridge_file.write_text(bridge, encoding="utf-8")
    # Reuse the verified host dependency tree; copying node_modules into each job
    # can leave broken .bin links and makes Remotion fail before bundling.
    job_modules = workspace / "node_modules"
    host_modules = REMOTION_HOST / "node_modules"
    if host_modules.exists():
        if job_modules.is_symlink() or job_modules.is_file():
            job_modules.unlink()
        elif job_modules.exists():
            shutil.rmtree(job_modules)
        job_modules.symlink_to(host_modules, target_is_directory=True)
    selected_playbook = str(playbook or "").strip() or "flat-motion-graphics"
    brief_payload = {"brief": brief, "duration_s": duration_s, "language": language, "playbook": selected_playbook}
    (workspace / "USER_BRIEF.json").write_text(json.dumps(brief_payload, ensure_ascii=False), encoding="utf-8")
    public_dir = workspace / "public"
    public_dir.mkdir(exist_ok=True)
    (public_dir / "brief.json").write_text(json.dumps(brief_payload, ensure_ascii=False), encoding="utf-8")
    system = """You are the coding agent for the Claude Animated Shorts repository. Follow SKILL.md exactly.
You work inside an isolated workspace. Return one JSON object only with an `actions` array. You have up to 40 iterations; always prepare the story and run the render command before finishing. The user brief may describe any subject; implement the selected OpenMontage playbook as the visual source of truth, then keep the cartoon 3D format and language.
Allowed actions: {\"type\":\"write\",\"path\":\"relative/file\",\"content\":\"full file text\"},
{\"type\":\"run\",\"command\":\"one allowed command\"}, or {\"type\":\"finish\"}.
Never use absolute paths, shell separators, network commands, git, rm, sudo, or package installation.
Use the existing template and preserve its visual style. The selected user language applies to script and voice text. Render a video close to the requested duration in seconds. Before rendering, write public/storyboard.json with {title, scenes}; each scene must include setting, subject, action, movement, dialogue/text, sfx, and duration.
Make the smallest useful change, then run typecheck/render checks. Stop with finish only when an MP4 exists in workspace/out.
"""
    history = [{"role": "system", "content": system}, {"role": "user", "content": f"{_context(workspace)}\n\nBRIEF: {brief}\nDURATION_SECONDS: {duration_s}\nLANGUAGE: {language}\nSELECTED_PLAYBOOK: {selected_playbook}"}]
    for step_index in range(MAX_STEPS):
        data = await deepseek_client.call_deepseek(api_key, model, history)
        choices = data.get("choices") if isinstance(data, dict) else None
        message = choices[0].get("message") if isinstance(choices, list) and choices else {}
        message = message if isinstance(message, dict) else {}
        raw = message.get("content")
        if not isinstance(raw, str) or not raw.strip():
            raw = '{"actions":[]}' 
        try:
            candidate = raw.strip()
            if candidate.startswith("```"):
                candidate = candidate.split("\n", 1)[1] if "\n" in candidate else candidate
                candidate = candidate.rsplit("```", 1)[0].strip()
            if not candidate.startswith("{"):
                start, end = candidate.find("{"), candidate.rfind("}")
                if start >= 0 and end > start:
                    candidate = candidate[start:end + 1]
            plan = json.loads(candidate)
        except (json.JSONDecodeError, ValueError) as exc:
            history.append({"role": "user", "content": f"Return valid JSON only with an actions array. Parse error: {exc}"})
            continue
        result_lines = []
        for action in plan.get("actions", []):
            kind = action.get("type")
            if kind == "write":
                path = _safe_path(workspace, str(action.get("path", "")))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(str(action.get("content", "")), encoding="utf-8")
                result_lines.append(f"wrote {path.relative_to(workspace.resolve())}")
            elif kind == "run":
                command = str(action.get("command", "")).strip()
                if (not command.startswith(ALLOWED_COMMANDS) or any(token in command for token in ("&&", ";", "|", "..", ">", "<", "`", "$(", "${"))):
                    result_lines.append(f"blocked command: {command[:500]}")
                    continue
                proc = await asyncio.create_subprocess_shell(command, cwd=workspace, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
                output, _proc_stderr = await proc.communicate()
                result_lines.append(f"exit={proc.returncode}\n{output.decode(errors='replace')[-5000:]}")
            elif kind == "finish":
                outputs = list((workspace / "out").glob("*.mp4"))
                if outputs:
                    return outputs[0]
                result_lines.append("finish blocked: no MP4 in out")
        step_summary = "\n".join(result_lines) or "model không trả action"
        if on_step is not None:
            await on_step(step_index + 1, step_summary)
        history.append({"role": "user", "content": "ACTION RESULTS:\n" + step_summary})
    if not render:
        return workspace

    # Deterministic safety net: restore the verified Remotion entrypoint because
    # coding agents sometimes overwrite Root.tsx/index.tsx, then render directly.
    try:
        for name in ("Root.tsx", "index.tsx"):
            source = REMOTION_HOST / "src" / name
            if source.is_file():
                shutil.copy2(source, workspace / "src" / name)
        out_dir = workspace / "out"
        out_dir.mkdir(exist_ok=True)
        proc = await asyncio.create_subprocess_shell(
            "npx remotion render src/index.tsx Animate3DShort out/animate3d.mp4 --codec h264 --crf 23 --timeout 120000",
            cwd=workspace, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        output, _proc_stderr = await asyncio.wait_for(proc.communicate(), timeout=600)
        candidate = out_dir / "animate3d.mp4"
        if proc.returncode == 0 and candidate.is_file() and candidate.stat().st_size > 10000:
            return candidate
        raise RuntimeError("Remotion render failed: " + output.decode(errors="replace")[-2000:])
    except (OSError, asyncio.TimeoutError) as exc:
        raise RuntimeError(f"Remotion render failed: {exc}") from exc



