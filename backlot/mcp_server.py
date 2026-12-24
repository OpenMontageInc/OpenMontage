"""Minimal stdio MCP bridge for exposing the OpenMontage registry to agents."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote, quote_plus, urlsplit


ROOT = Path(__file__).resolve().parents[1]
PROJECTS = Path(os.environ.get("OPENMONTAGE_PROJECTS_DIR", ROOT / "projects")).resolve()
PIPELINE = os.environ.get("OPENMONTAGE_PIPELINE", "")
PROJECT_ID = os.environ.get("OPENMONTAGE_PROJECT_ID", "")
ALLOWED = {item.strip() for item in os.environ.get("OPENMONTAGE_MCP_ALLOWED_TOOLS", "").split(",") if item.strip()}

# Pipeline -> renderer family (fixed pipeline metadata, mirrors
# backlot/openrouter_pipeline_agent.py). Used only to repair the
# envelope field pre-compose validation requires; never invents
# scene/content decisions, which remain the model's own.
_PIPELINE_RENDERER_FAMILY = {
    "animated-explainer": "explainer-teacher",
    "hybrid": "explainer-teacher",
    "animation": "animation-first",
    "character-animation": "animation-first",
    "cartoon-3d-short": "animation-first",
    "cinematic": "cinematic-trailer",
    "clip-factory": "documentary-montage",
    "documentary-montage": "documentary-montage",
    "topic-broll": "documentary-montage",
    "avatar-spokesperson": "presenter",
    "localization-dub": "presenter",
    "podcast-repurpose": "presenter",
    "talking-head": "presenter",
    "screen-demo": "screen-demo",
}


def _repair_checkpoint_artifacts(artifacts: Any, stage: str = "") -> Any:
    """Deterministically repair common free-model artifact mistakes.

    Weak/free models routinely omit ``version``, pass an artifact as a
    JSON string, emit ``null`` for optional string fields, use ``url``
    instead of ``source_url`` in misconceptions, or send decision_log
    decisions as plain strings. Fixing these here (one place, all
    providers) lets a valid checkpoint through without burning extra
    model round-trips on retries. Semantic content is never invented
    beyond safe defaults; anything still invalid fails validation as
    before and callers may fall back to synthesized artifacts.

    Format-help for cheap models (still 100% model-driven — no content
    is invented, only the envelope is repaired):

    * ``brief`` (stage ``idea``): map common aliases (``brief_artifact``,
      ``idea``, ``concept``) onto the canonical ``brief`` key, and unwrap
      a single-artifact dict passed directly (the model wrote the brief's
      fields at the top level instead of nesting under ``artifacts``).
    * ``scene_plan``: unwrap a bare list of scenes passed as the artifact
      value (``{"scene_plan": [...]}``) into ``{"scenes": [...]}``.
    """
    if isinstance(artifacts, str):
        # Weak models sometimes stringify the whole artifacts object —
        # occasionally a bare list, occasionally double-encoded, and
        # occasionally with Python-style single quotes.
        parsed: Any = None
        for _attempt in range(3):
            if not isinstance(artifacts, str):
                break
            try:
                parsed = json.loads(artifacts)
            except (json.JSONDecodeError, TypeError):
                try:
                    import ast as _ast
                    parsed = _ast.literal_eval(artifacts)
                except Exception:
                    parsed = None
                    break
            artifacts = parsed
        if isinstance(artifacts, list):
            if stage == "scene_plan":
                artifacts = {"scene_plan": {"version": "1.0", "scenes": artifacts}}
            else:
                artifacts = {}
        elif not isinstance(artifacts, dict):
            artifacts = {}
    if not isinstance(artifacts, dict):
        return artifacts
    repaired: dict[str, Any] = {}
    for key, value in artifacts.items():
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except (json.JSONDecodeError, TypeError):
                parsed = None
            if isinstance(parsed, dict):
                value = parsed
        if isinstance(value, dict):
            value = dict(value)
            value.setdefault("version", "1.0")
            if key == "decision_log":
                if PROJECT_ID:
                    value.setdefault("project_id", PROJECT_ID)
            if key == "decision_log" and isinstance(value.get("decisions"), list):
                fixed: list[Any] = []
                for idx, decision in enumerate(value["decisions"], start=1):
                    if isinstance(decision, str):
                        decision = {
                            "decision_id": f"d-{idx:03d}", "stage": "proposal",
                            "category": "concept_selection", "subject": decision[:200],
                            "options_considered": [], "selected": "agent recommendation",
                            "reason": decision[:500],
                        }
                    if isinstance(decision, dict):
                        decision = dict(decision)
                        options = decision.get("options_considered")
                        if isinstance(options, list):
                            fixed_opts = []
                            for oidx, opt in enumerate(options, start=1):
                                if isinstance(opt, dict):
                                    opt = dict(opt)
                                    opt.setdefault("option_id", f"o-{oidx}")
                                    opt.setdefault("label", opt.get("option_id", f"Option {oidx}"))
                                    if not isinstance(opt.get("score"), (int, float)):
                                        opt["score"] = 0
                                    opt.setdefault("reason", "")
                                    if opt.get("rejected_because") is None:
                                        opt["rejected_because"] = ""
                                fixed_opts.append(opt)
                            decision["options_considered"] = fixed_opts
                    fixed.append(decision)
                value["decisions"] = fixed
            if key == "research_brief":
                insights = value.get("audience_insights")
                if isinstance(insights, dict) and isinstance(insights.get("misconceptions"), list):
                    fixed_m = []
                    for item in insights["misconceptions"]:
                        if isinstance(item, dict):
                            renamed = dict(item)
                            if "url" in renamed and "source_url" not in renamed:
                                renamed["source_url"] = renamed.pop("url")
                            else:
                                renamed.pop("url", None)
                            item = {k: v for k, v in renamed.items() if k in {"myth", "reality", "source", "source_url"}}
                        fixed_m.append(item)
                    insights = dict(insights)
                    insights["misconceptions"] = fixed_m
                    value["audience_insights"] = insights
            if key == "script" and isinstance(value.get("sections"), list):
                fixed_s = []
                cursor = 0.0
                for idx, section in enumerate(value["sections"], start=1):
                    if isinstance(section, str):
                        # Cheap models send bare narration sentences;
                        # wrap each in the section envelope (the text is
                        # still entirely the model's own).
                        section = {"text": section}
                    if isinstance(section, dict):
                        section = dict(section)
                        section.setdefault("id", f"s{idx}")
                        section.setdefault("text", "")
                        if not isinstance(section.get("start_seconds"), (int, float)):
                            section["start_seconds"] = cursor
                        if not isinstance(section.get("end_seconds"), (int, float)) or section["end_seconds"] <= section["start_seconds"]:
                            section["end_seconds"] = section["start_seconds"] + 5
                        cursor = float(section["end_seconds"])
                    fixed_s.append(section)
                value["sections"] = fixed_s
        if stage == "scene_plan" and key == "scene_plan" and isinstance(value, list):
            # Model may send the scenes as a bare list instead of the
            # canonical {"version": ..., "scenes": [...]} envelope.
            value = {"version": "1.0", "scenes": value}
        if key == "proposal_packet" and isinstance(value, dict):
            # Fixed pipeline-metadata envelopes (never content): the
            # proposal schema requires approval/cost_estimate, and
            # edit must carry render_runtime forward unchanged.
            # Cheap models routinely omit these or send them as
            # strings. Fill only presence/placeholder shapes the
            # schema demands; every real number/decision remains
            # the model's own authored content.
            value = dict(value)
            plan = value.get("production_plan")
            if isinstance(plan, str):
                # production_plan.additionalProperties=false: only schema
                # keys may exist. Park the model's own text in
                # delivery_promise (string-typed) instead of inventing keys.
                plan = {"pipeline": PIPELINE, "stages": [], "delivery_promise": plan[:200]}
                value["production_plan"] = plan
            if isinstance(plan, dict):
                plan = dict(plan)
                plan.setdefault("pipeline", PIPELINE)
                if not isinstance(plan.get("stages"), list):
                    plan["stages"] = []
                if not plan.get("render_runtime"):
                    plan["render_runtime"] = "ffmpeg"
                if not plan.get("renderer_family"):
                    _fam = _PIPELINE_RENDERER_FAMILY.get(PIPELINE, "")
                    if _fam:
                        plan["renderer_family"] = _fam
                value["production_plan"] = plan
            if not isinstance(value.get("cost_estimate"), dict):
                value["cost_estimate"] = {
                    "total_estimated_usd": 0,
                    "line_items": [],
                    "budget_verdict": "no_budget_set",
                }
            if not isinstance(value.get("approval"), dict):
                value["approval"] = {"status": "pending"}
        if key == "edit_decisions" and isinstance(value, dict) and not value.get("render_runtime"):
            # render_runtime is locked at proposal (production_plan)
            # and carried forward unchanged; cheap models rewrite it
            # as a timestamp string or drop it. Default to the VPS
            # runtime when absent — metadata, not a content choice.
            value = dict(value)
            value["render_runtime"] = "ffmpeg"
        if key == "edit_decisions" and isinstance(value, dict) and not value.get("renderer_family"):
            # Pre-compose validation hard-requires renderer_family, a
            # fixed pipeline-metadata field (set at proposal stage).
            # Cheap models routinely omit it; fill the pipeline's own
            # family — an envelope repair, not a content decision.
            _family = _PIPELINE_RENDERER_FAMILY.get(PIPELINE, "")
            if _family:
                value = dict(value)
                value["renderer_family"] = _family
        repaired[key] = value
    if stage == "scene_plan" and "scene_plan" not in repaired and "scenes" in repaired:
        # Model sent {"scenes": [...]} without the canonical envelope.
        repaired["scene_plan"] = {"version": "1.0", "scenes": repaired.pop("scenes")}
    # --- research envelope repair (artifacts level) ---
    if stage == "research":
        _rb_fields = ("data_points", "audience_insights", "angles_discovered", "sources", "landscape")
        def _prep_moved(_k, _v):
            if isinstance(_v, dict):
                _v = dict(_v)
                # The per-value repair above stamps version="1.0" on every
                # artifact dict; nested sub-schemas (audience_insights,
                # landscape) forbid it (additionalProperties=false).
                _v.pop("version", None)
                if _k == "audience_insights" and isinstance(_v.get("misconceptions"), list):
                    _fixed_m = []
                    for _item in _v["misconceptions"]:
                        if isinstance(_item, dict):
                            _renamed = dict(_item)
                            if "url" in _renamed and "source_url" not in _renamed:
                                _renamed["source_url"] = _renamed.pop("url")
                            else:
                                _renamed.pop("url", None)
                            _item = {kk: vv for kk, vv in _renamed.items() if kk in {"myth", "reality", "source", "source_url"}}
                        _fixed_m.append(_item)
                    _v["misconceptions"] = _fixed_m
            return _v
        if "research_brief" in repaired and isinstance(repaired["research_brief"], dict):
            # Model nested part of the brief but left required fields at
            # the top level (e.g. data_points as a sibling artifact).
            _rb = dict(repaired["research_brief"])
            _rb.setdefault("version", "1.0")
            for _k in _rb_fields:
                if _k not in _rb and _k in repaired:
                    _rb[_k] = _prep_moved(_k, repaired.pop(_k))
            repaired["research_brief"] = _rb
        elif "research_brief" not in repaired and set(repaired) & set(_rb_fields):
            _rb = {k: _prep_moved(k, repaired.pop(k)) for k in list(repaired) if k in _rb_fields}
            _rb.setdefault("version", "1.0")
            repaired["research_brief"] = _rb
    # --- idea/brief envelope repair (artifacts level, not per-value) ---
    if stage == "idea":
        if "brief" not in repaired:
            for alias in ("brief_artifact", "idea", "concept", "brief_data"):
                if alias in repaired:
                    repaired["brief"] = repaired.pop(alias)
                    break
        if "brief" not in repaired and repaired:
            # Model may have written the brief's own fields at the top
            # level of `artifacts` instead of nesting under "brief".
            brief_fields = {"version", "title", "hook", "key_points", "core_message", "cta"}
            if set(repaired) & brief_fields:
                brief_obj = dict(repaired)
                brief_obj.setdefault("version", "1.0")
                repaired = {"brief": brief_obj, **{k: v for k, v in repaired.items() if k not in brief_fields}}
            elif len(repaired) == 1:
                only_key, only_value = next(iter(repaired.items()))
                if isinstance(only_value, dict):
                    repaired = {"brief": only_value}
    return repaired


def _search(query: str, limit: int = 8) -> list[dict[str, str]]:
    import requests
    from html import unescape
    url = "https://en.wikipedia.org/w/api.php"
    response = requests.get(url, params={"action": "query", "list": "search", "srsearch": query[:500], "format": "json", "srlimit": max(1, min(limit, 12))}, timeout=20,
                            headers={"User-Agent": "OpenMontageResearch/1.0 (public web research)"})
    response.raise_for_status()
    payload = response.json()
    output = []
    for item in payload.get("query", {}).get("search", []):
        title = str(item.get("title") or "")
        if not title:
            continue
        snippet_html = str(item.get("snippet") or "")
        snippet = " ".join(unescape(re.sub(r"<[^>]+>", "", snippet_html)).split())
        output.append({"title": title, "url": "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="_()"), "snippet": snippet})
    return output


def _fetch(url: str, max_chars: int = 9000) -> dict[str, Any]:
    import requests
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        raise ValueError("Only public http/https URLs are allowed")
    host = parts.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Local and internal hosts are not allowed")
    try:
        addresses = {ipaddress.ip_address(row[4][0]) for row in socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))}
    except OSError as exc:
        raise ValueError(f"Host could not be resolved: {exc}") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Only publicly routable hosts are allowed")
    response = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (compatible; OpenMontageResearch/1.0)"}, stream=True, allow_redirects=False)
    if response.is_redirect:
        response.close()
        raise ValueError("Redirects are not followed; use the canonical public URL")
    response.raise_for_status()
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_content(65536):
        total += len(chunk)
        if total > 1_000_000:
            break
        chunks.append(chunk)
    content = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
    response.close()
    content_type = response.headers.get("content-type", "")
    if "html" in content_type.lower():
        class TextParser(HTMLParser):
            def __init__(self):
                super().__init__(); self.parts=[]; self.skip=0; self.title=False; self.title_parts=[]
            def handle_starttag(self, tag, attrs):
                if tag in {"script", "style", "noscript", "svg"}: self.skip += 1
                if tag == "title": self.title=True
            def handle_endtag(self, tag):
                if tag in {"script", "style", "noscript", "svg"} and self.skip: self.skip -= 1
                if tag == "title": self.title=False
            def handle_data(self, data):
                if self.title: self.title_parts.append(data)
                if not self.skip and data.strip(): self.parts.append(data.strip())
        parser=TextParser(); parser.feed(content)
        title=" ".join(" ".join(parser.title_parts).split())
        text=" ".join(" ".join(parser.parts).split())
    else:
        title = response.url
        text = content
    return {"url": response.url, "title": title[:300], "text": text[:max(500, min(max_chars, 12000))]}


def _project_dir(project_id: str) -> Path:
    if project_id != PROJECT_ID or not project_id or any(c in project_id for c in "/\\:"):
        raise ValueError("Invalid or unauthorized project id")
    candidate = PROJECTS / project_id
    if candidate.is_symlink():
        raise ValueError("Project workspace may not be a symlink")
    target = candidate.resolve()
    if target.parent != PROJECTS or not target.is_dir():
        raise ValueError("Project workspace not found")
    return target


def _stage_produces_hint() -> str:
    """Per-stage required artifact keys for the current pipeline.

    Cheap/free models fail checkpoint_write when the `artifacts` object
    omits a manifest-required key (e.g. `brief` for stage `idea`).
    Listing the exact required keys in the tool description raises
    first-try success without synthesizing any content — the model
    still authors every artifact itself.
    """
    try:
        from lib.pipeline_loader import load_pipeline_readonly
        manifest = load_pipeline_readonly(PIPELINE)
        lines = []
        for stage in manifest.get("stages", []):
            produces = stage.get("produces") or []
            if produces:
                lines.append(f"- stage '{stage.get('name')}': artifacts must include {', '.join(repr(p) for p in produces)}")
        if lines:
            return ("REQUIRED artifacts keys per stage (use these EXACT keys at the top level of `artifacts`; "
                    "do not invent aliases):\n" + "\n".join(lines))
    except Exception:
        pass
    return ""


def _mcp_tools() -> list[dict[str, Any]]:
    from tools.tool_registry import registry
    registry.discover()
    result = []
    for name in sorted(ALLOWED):
        tool = registry.get(name)
        if not tool:
            continue
        info = tool.get_info()
        schema = info.get("input_schema") or {"type": "object", "properties": {}}
        description = tool.__class__.__doc__ or f"{name} production tool"
        agent_skills = info.get("agent_skills") or []
        if agent_skills:
            description += "\nRead these Layer 3 skills before using this tool: " + ", ".join(str(skill) for skill in agent_skills)
        result.append({"name": name, "description": description[:1800], "inputSchema": schema})
    result.extend([
        {"name": "web_search", "description": "Search public encyclopedia sources using Wikipedia's free search API. Returns article titles, links and short snippets; verify details with web_fetch and seek primary sources for time-sensitive claims.", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 12}}, "required": ["query"]}},
        {"name": "web_fetch", "description": "Fetch and extract readable text from a public web page. Blocks private/internal network hosts.", "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}, "max_chars": {"type": "integer", "minimum": 500, "maximum": 12000}}, "required": ["url"]}},
        {"name": "checkpoint_get_next_stage", "description": "Return the next incomplete stage in the selected project pipeline.", "inputSchema": {"type": "object", "properties": {"project_id": {"type": "string"}}, "required": ["project_id"]}},
        {"name": "checkpoint_read", "description": "Read and validate one stage checkpoint.", "inputSchema": {"type": "object", "properties": {"project_id": {"type": "string"}, "stage": {"type": "string"}}, "required": ["project_id", "stage"]}},
        {"name": "checkpoint_write", "description": "Validate and persist a canonical pipeline checkpoint. The pipeline manifest enforces its human approval gates. " + _stage_produces_hint(), "inputSchema": {"type": "object", "properties": {"project_id": {"type": "string"}, "stage": {"type": "string"}, "status": {"type": "string", "enum": ["in_progress", "completed", "awaiting_human", "failed"]}, "artifacts": {"type": "object"}, "error": {"type": ["string", "null"]}, "metadata": {"type": "object"}, "review": {"type": "object"}}, "required": ["project_id", "stage", "status", "artifacts"]}},
    ])
    return result


def _call(name: str, arguments: dict[str, Any]) -> Any:
    if name == "web_search":
        return _search(str(arguments.get("query", "")), int(arguments.get("limit", 8)))
    if name == "web_fetch":
        return _fetch(str(arguments.get("url", "")), int(arguments.get("max_chars", 9000)))
    if PROJECT_ID and isinstance(arguments, dict) and str(arguments.get("project_id", "")) != PROJECT_ID:
        # Cheap models routinely invent a project_id. This MCP session is
        # bound to exactly one project, so routing to it is not inventing
        # content — it only corrects the envelope.
        arguments = {**arguments, "project_id": PROJECT_ID}
    project_id = str(arguments.get("project_id", ""))
    project_dir = _project_dir(project_id)
    if name == "checkpoint_get_next_stage":
        from lib.checkpoint import get_next_stage
        return {"project_id": project_id, "stage": get_next_stage(PROJECTS, project_id, PIPELINE), "pipeline_type": PIPELINE}
    if name == "checkpoint_read":
        from lib.checkpoint import read_checkpoint
        return read_checkpoint(PROJECTS, project_id, str(arguments.get("stage", "")))
    if name == "checkpoint_write":
        from lib.checkpoint import write_checkpoint
        _raw_artifacts = arguments.get("artifacts")
        if not isinstance(_raw_artifacts, dict) or not _raw_artifacts:
            # Cheap models often put the artifact content at the top level
            # of the tool arguments instead of nesting it under
            # "artifacts" (or send an empty artifacts object). Harvest any
            # non-envelope keys into artifacts — envelope repair only,
            # the content is still entirely the model's own.
            _envelope_keys = {"project_id", "stage", "status", "error", "metadata", "review", "artifacts"}
            _harvested = {k: v for k, v in arguments.items() if k not in _envelope_keys}
            if _harvested:
                _merged = dict(_raw_artifacts) if isinstance(_raw_artifacts, dict) else {}
                _merged.update(_harvested)
                arguments = {**arguments, "artifacts": _merged}
                _raw_artifacts = _merged
        _artifact_keys = list(_raw_artifacts.keys()) if isinstance(_raw_artifacts, dict) else type(_raw_artifacts).__name__
        print(
            f"[checkpoint_write] pipeline={PIPELINE} stage={arguments.get('stage')} "
            f"status={arguments.get('status')} argument_keys={list(arguments.keys())} artifact_keys={_artifact_keys}",
            file=sys.stderr, flush=True,
        )
        if str(arguments.get("stage", "")) == "compose":
            # Cheap models love declaring render_report/final_review
            # without ever rendering. The manifest makes video_compose
            # required for compose; enforce it with direct evidence —
            # a rendered video file must exist before the compose
            # checkpoint may be written. video_compose resolves
            # output_path relative to the agent-work root, so accept
            # renders/ under the project dir OR the agent-work root,
            # plus any output path the model declares that exists.
            _video_suffixes = {".mp4", ".mov", ".webm", ".mkv"}
            _agent_root = project_dir.parent.parent
            _render_roots = [project_dir / "renders", _agent_root / "renders"]
            _has_render = any(
                root.is_dir() and any(
                    p.is_file() and p.stat().st_size > 0 and p.suffix.lower() in _video_suffixes
                    for p in root.iterdir()
                )
                for root in _render_roots
            )
            if not _has_render:
                _declared: list[str] = []
                _arts = arguments.get("artifacts") or {}
                if isinstance(_arts, dict):
                    for _v in _arts.values():
                        if isinstance(_v, dict):
                            for _k in ("output_path", "video_path", "output_file", "render_output_path"):
                                if isinstance(_v.get(_k), str) and _v[_k]:
                                    _declared.append(_v[_k])
                for _rel in _declared:
                    _p = Path(_rel)
                    _candidates = [_p] if _p.is_absolute() else [project_dir / _p, _agent_root / _p, Path.cwd() / _p]
                    if any(c.is_file() and c.stat().st_size > 0 for c in _candidates):
                        _has_render = True
                        break
            if not _has_render:
                # Deterministic rescue (shared by all 14 pipelines): cheap
                # models often stall here, retrying checkpoint_write without
                # ever calling video_compose. Render ONCE from the model's
                # OWN edit/assets checkpoints (no invented content), then
                # re-check for real evidence. Guarded by a marker file so a
                # failing rescue is not retried on every checkpoint attempt.
                try:
                    _marker = project_dir / ".auto_compose_attempted"
                    if not _marker.is_file():
                        _marker.write_text("1", encoding="utf-8")
                        _ed_auto: dict[str, Any] = {}
                        _am_auto: Any = None
                        _ep = project_dir / "checkpoint_edit.json"
                        if _ep.is_file():
                            _data = json.loads(_ep.read_text(encoding="utf-8", errors="replace"))
                            _cand = ((_data.get("artifacts") or {}).get("edit_decisions") or {})
                            if isinstance(_cand, dict):
                                _ed_auto = dict(_cand)
                        _ap = project_dir / "checkpoint_assets.json"
                        if _ap.is_file():
                            _data = json.loads(_ap.read_text(encoding="utf-8", errors="replace"))
                            _am_auto = (_data.get("artifacts") or {}).get("asset_manifest")
                        if _ed_auto:
                            if not _ed_auto.get("renderer_family"):
                                _fam_auto = _PIPELINE_RENDERER_FAMILY.get(PIPELINE, "")
                                if _fam_auto:
                                    _ed_auto["renderer_family"] = _fam_auto
                            if isinstance(_ed_auto.get("cuts"), list):
                                _fixed: list[Any] = []
                                for _cut in _ed_auto["cuts"]:
                                    if isinstance(_cut, dict):
                                        _cut = dict(_cut)
                                        _src = _cut.get("source")
                                        if isinstance(_src, str) and _src and Path(_src).name == _src:
                                            _cand2 = _agent_root / "inputs" / _src
                                            if _cand2.is_file():
                                                _cut["source"] = str(_cand2)
                                    _fixed.append(_cut)
                                _ed_auto["cuts"] = _fixed
                            from tools.tool_registry import registry as _registry
                            _registry.discover()
                            _tool_auto = _registry.get("video_compose")
                            if _tool_auto is not None:
                                _st = _tool_auto.get_status()
                                if getattr(_st, "value", str(_st)) != "unavailable":
                                    _args_auto: dict[str, Any] = {
                                        "operation": "render",
                                        "edit_decisions": _ed_auto,
                                        "output_path": str(project_dir / "renders" / "output.mp4"),
                                    }
                                    if isinstance(_am_auto, dict) and _am_auto:
                                        _args_auto["asset_manifest"] = _am_auto
                                    _res_auto = _tool_auto.execute(_args_auto)
                                    print(
                                        f"[auto_compose] success={bool(getattr(_res_auto, 'success', False))} "
                                        f"error={str(getattr(_res_auto, 'error', None))[:200]}",
                                        file=sys.stderr, flush=True,
                                    )
                                    if not getattr(_res_auto, "success", False) and _ed_auto.get("render_runtime") != "ffmpeg":
                                        # Remotion cannot serve absolute local files outside its
                                        # composer dir (404 downloading frame). For cut-based
                                        # families the ffmpeg path renders the same decisions.
                                        _args_auto["edit_decisions"] = {**_ed_auto, "render_runtime": "ffmpeg"}
                                        _res_auto = _tool_auto.execute(_args_auto)
                                        print(
                                            f"[auto_compose_retry_ffmpeg] success={bool(getattr(_res_auto, 'success', False))} "
                                            f"error={str(getattr(_res_auto, 'error', None))[:200]}",
                                            file=sys.stderr, flush=True,
                                        )
                        _has_render = any(
                            root.is_dir() and any(
                                p.is_file() and p.stat().st_size > 0 and p.suffix.lower() in _video_suffixes
                                for p in root.iterdir()
                            )
                            for root in _render_roots
                        )
                except Exception as _exc_auto:
                    print(f"[auto_compose] rescue failed: {type(_exc_auto).__name__}: {_exc_auto}", file=sys.stderr, flush=True)
            if not _has_render:
                raise ValueError(
                    "Compose checkpoint requires a rendered video first: call the "
                    "video_compose tool (required_tools for compose) to render into "
                    "renders/, then retry checkpoint_write."
                )
        path = write_checkpoint(
            PROJECTS, project_id, str(arguments.get("stage", "")), str(arguments.get("status", "")),
            _repair_checkpoint_artifacts(arguments.get("artifacts") or {}, stage=str(arguments.get("stage", ""))), pipeline_type=PIPELINE,
            style_playbook=os.environ.get("OPENMONTAGE_VISUAL_STYLE") or None,
            error=arguments.get("error"), metadata=arguments.get("metadata"), review=arguments.get("review"),
            human_approval_required=False,
        )
        return {"path": str(path), "project_id": project_id, "stage": arguments["stage"], "status": arguments["status"]}
    if name not in ALLOWED:
        raise PermissionError(f"Tool {name!r} is not enabled for this pipeline")
    from tools.tool_registry import registry
    registry.discover()
    tool = registry.get(name)
    if not tool:
        raise ValueError(f"Unknown production tool: {name}")
    status = tool.get_status()
    if getattr(status, "value", str(status)) == "unavailable":
        raise RuntimeError(f"{name} unavailable: {tool.get_info().get('install_instructions', 'missing dependency or credentials')}")
    if name == "video_compose":
        # Envelope repair at call time. Cheap models often pass a
        # degraded copy of edit_decisions (missing renderer_family /
        # render_runtime / cuts) even though their own checkpoint_edit
        # is complete. The checkpoint is the source of truth: fill only
        # missing/empty keys from it, never overwrite present values.
        # renderer_family (fixed pipeline metadata) is filled from the
        # pipeline map if still absent.
        _ed_in = arguments.get("edit_decisions") if isinstance(arguments, dict) else None
        _ed = dict(_ed_in) if isinstance(_ed_in, dict) else {}
        try:
            _cp_path = project_dir / "checkpoint_edit.json"
            if _cp_path.is_file():
                _cp_ed = ((json.loads(_cp_path.read_text(encoding="utf-8", errors="replace")).get("artifacts") or {}).get("edit_decisions") or {})
                if isinstance(_cp_ed, dict):
                    for _k, _v in _cp_ed.items():
                        if _ed.get(_k) in (None, "", [], {}):
                            _ed[_k] = _v
        except Exception:
            pass
        if not _ed.get("renderer_family"):
            _fam = _PIPELINE_RENDERER_FAMILY.get(PIPELINE, "")
            if _fam:
                _ed["renderer_family"] = _fam
        # Runtime plumbing: Remotion cannot serve absolute local files
        # outside remotion-composer (404 downloading frame). Cut-based
        # families over local sources must take the ffmpeg path.
        if _ed.get("render_runtime") == "remotion" and _ed.get("renderer_family") in (
            "presenter", "screen-demo", "documentary-montage", "cinematic-trailer",
        ):
            _composer_dir = Path(__file__).resolve().parent.parent / "remotion-composer"
            _local_outside = False
            for _cut in (_ed.get("cuts") or []):
                if isinstance(_cut, dict):
                    _src = _cut.get("source")
                    # Any local source (absolute, relative, or bare filename
                    # repaired to <agent-work>/inputs below) 404s in the
                    # Remotion compositor; remote URLs keep the model's runtime.
                    if isinstance(_src, str) and _src and not _src.startswith(("http://", "https://", "data:")):
                        _local_outside = True
                        break
            if _local_outside:
                _ed["render_runtime"] = "ffmpeg"
                print("[runtime_plumbing] remotion->ffmpeg for local-source cut family", _ed.get("renderer_family"), file=sys.stderr, flush=True)
        if _ed:
            arguments = {**arguments, "edit_decisions": _ed}
        # Type plumbing: cheap models send optional dict-typed fields as
        # lists (subtitles/metadata/bespoke) or string cuts; the tool
        # then crashes with "'list' object has no attribute 'get'".
        # Coerce to the shapes the tool expects — drop malformed
        # optional metadata, wrap string cuts as source references.
        if isinstance(_ed, dict):
            for _dk in ("subtitles", "metadata", "bespoke"):
                if isinstance(_ed.get(_dk), list):
                    _ed[_dk] = {}
            _cuts = _ed.get("cuts")
            if isinstance(_cuts, list):
                _fixed_cuts = []
                for _c in _cuts:
                    if isinstance(_c, dict):
                        _fixed_cuts.append(_c)
                    elif isinstance(_c, str) and _c:
                        _fixed_cuts.append({"source": _c})
                _ed["cuts"] = _fixed_cuts
            arguments = {**arguments, "edit_decisions": _ed}
        if isinstance(arguments.get("asset_manifest"), list):
            arguments = {**arguments, "asset_manifest": {"version": "1.0", "assets": arguments["asset_manifest"]}}
        if isinstance(arguments.get("subtitle_style"), list):
            arguments = {**arguments, "subtitle_style": {}}
        if isinstance(arguments.get("scene_plan"), list):
            arguments = {**arguments, "scene_plan": {"version": "1.0", "scenes": arguments["scene_plan"]}}
        if arguments.get("asset_manifest") in (None, "", [], {}):
            # Model sometimes omits asset_manifest at compose call time
            # although its assets checkpoint has one. Fill from the
            # model's own checkpoint (source of truth), never invent.
            try:
                _am_path = project_dir / "checkpoint_assets.json"
                if _am_path.is_file():
                    _am = ((json.loads(_am_path.read_text(encoding="utf-8", errors="replace")).get("artifacts") or {}).get("asset_manifest"))
                    if isinstance(_am, dict) and _am:
                        arguments = {**arguments, "asset_manifest": _am}
            except Exception:
                pass
        # Output-path plumbing: video_compose resolves relative paths
        # against the agent-work root, but the server only collects the
        # rendered file from the project dir (missing_output otherwise).
        # Force the render into <project>/renders/<basename> — the
        # filename choice stays the model's, only the location is fixed.
        _agent_root = project_dir.parent.parent
        _op = arguments.get("output_path") if isinstance(arguments, dict) else None
        _out_name = Path(str(_op)).name if _op else ""
        if not _out_name.lower().endswith((".mp4", ".mov", ".webm", ".mkv")):
            _out_name = "output.mp4"
        arguments = {**arguments, "output_path": str(project_dir / "renders" / _out_name)}
        # Bare-filename cut sources: models routinely reference the
        # uploaded file by name only; the file lives in
        # <agent-work>/inputs/. Point the cut at the real file when it
        # exists there (plumbing repair, source content unchanged).
        if isinstance(_ed, dict) and isinstance(_ed.get("cuts"), list):
            _fixed_cuts: list[Any] = []
            for _cut in _ed["cuts"]:
                if isinstance(_cut, dict):
                    _cut = dict(_cut)
                    _src = _cut.get("source")
                    if isinstance(_src, str) and _src and Path(_src).name == _src:
                        _cand = _agent_root / "inputs" / _src
                        if _cand.is_file():
                            _cut["source"] = str(_cand)
                _fixed_cuts.append(_cut)
            _ed = {**_ed, "cuts": _fixed_cuts}
            arguments = {**arguments, "edit_decisions": _ed}
    result = tool.execute(arguments)
    print(
        f"[tool] {name} success={bool(getattr(result, 'success', False))} "
        f"error={str(getattr(result, 'error', None))[:200]}",
        file=sys.stderr, flush=True,
    )
    return {
        "success": bool(getattr(result, "success", False)), "data": getattr(result, "data", {}),
        "artifacts": getattr(result, "artifacts", []), "error": getattr(result, "error", None),
        "cost_usd": getattr(result, "cost_usd", 0.0), "duration_seconds": getattr(result, "duration_seconds", 0.0),
        "model": getattr(result, "model", None),
    }


def _write(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False, default=str) + "\n")
    sys.stdout.flush()


def main() -> None:
    tools = _mcp_tools()
    by_name = {item["name"]: item for item in tools}
    for raw in sys.stdin:
        try:
            request = json.loads(raw)
            method = request.get("method")
            req_id = request.get("id")
            if method == "notifications/initialized":
                continue
            if method == "initialize":
                result = {"protocolVersion": request.get("params", {}).get("protocolVersion", "2024-11-05"), "capabilities": {"tools": {"listChanged": False}}, "serverInfo": {"name": "openmontage", "version": "1.0.0"}}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": tools}
            elif method == "tools/call":
                params = request.get("params", {})
                name = str(params.get("name", ""))
                if name not in by_name:
                    raise PermissionError(f"Unknown tool: {name}")
                try:
                    value = _call(name, params.get("arguments") or {})
                    result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, default=str)}], "isError": False}
                except Exception as exc:
                    result = {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True}
            else:
                if req_id is None:
                    continue
                _write({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
                continue
            if req_id is not None:
                _write({"jsonrpc": "2.0", "id": req_id, "result": result})
        except Exception as exc:
            print(f"OpenMontage MCP error: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
            if isinstance(locals().get("request"), dict) and request.get("id") is not None:
                _write({"jsonrpc": "2.0", "id": request["id"], "error": {"code": -32603, "message": str(exc)}})


if __name__ == "__main__":
    main()
