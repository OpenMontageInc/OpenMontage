"""Contracts for Agent Reach, local LLM, and skill scanning extensions."""

from pathlib import Path

from lib.pipeline_loader import load_pipeline
from tools.analysis.agent_reach import AgentReach
from tools.analysis.skill_scanner import SkillScanner
from tools.llm.llm_selector import LLMSelector
from tools.llm.local_llm import LocalLLM
from tools.tool_registry import ToolRegistry
from tools.video.open_animation import OpenAnimation
from tools.video.ponytail_cut import PonytailCut


def test_agent_reach_ranks_normalized_candidates():
    result = AgentReach().execute(
        {
            "candidates": [
                {
                    "title": "Small winning post",
                    "platform": "tiktok",
                    "views": 10000,
                    "likes": 1800,
                    "comments": 200,
                    "shares": 300,
                    "audience_size": 5000,
                    "age_days": 3,
                },
                {
                    "title": "Large lower-engagement post",
                    "platform": "youtube",
                    "views": 100000,
                    "likes": 1000,
                    "comments": 100,
                    "shares": 100,
                    "audience_size": 100000,
                    "age_days": 30,
                },
            ]
        }
    )

    assert result.success
    ranked = result.data["ranked"]
    assert ranked[0]["title"] == "Small winning post"
    assert ranked[0]["engagement_rate"] > ranked[1]["engagement_rate"]
    assert all("reach_score" in candidate for candidate in ranked)


def test_agent_reach_search_discovers_and_ranks_public_youtube(monkeypatch):
    monkeypatch.setattr(
        AgentReach,
        "_discover_youtube",
        staticmethod(
            lambda query, limit: [
                {
                    "title": f"{query} example",
                    "platform": "youtube",
                    "views": 12000,
                    "likes": 900,
                    "comments": 30,
                    "age_days": 4,
                }
            ]
        ),
    )

    result = AgentReach().execute(
        {"operation": "search", "query": "film lighting", "limit": 4}
    )

    assert result.success
    assert result.data["platform"] == "youtube"
    assert result.data["query"] == "film lighting"
    assert result.data["ranked"][0]["title"] == "film lighting example"


def test_agent_reach_search_rejects_empty_query():
    result = AgentReach().execute({"operation": "search", "query": "  "})

    assert not result.success
    assert "requires a query" in result.error


def test_local_llm_contract_is_registered():
    registry = ToolRegistry()
    registry.discover()
    tool = registry.get("local_llm")

    assert tool is not None
    assert tool.provider == "local"
    assert "ollama" in tool.input_schema["properties"]["provider"]["enum"]
    assert "lmstudio" in tool.input_schema["properties"]["provider"]["enum"]
    assert registry.get("llm_selector") is not None


def test_local_llm_chat_discovers_and_selects_first_model(monkeypatch):
    calls = []

    def mock_request(url, *, payload=None, timeout=120):
        calls.append((url, payload))
        if payload is None:
            return {"models": [{"name": "qwen2.5:7b"}]}, None
        return {
            "message": {"content": "A useful answer"},
            "prompt_eval_count": 5,
            "eval_count": 3,
        }, None

    monkeypatch.setattr(LocalLLM, "_request", staticmethod(mock_request))
    result = LocalLLM().execute(
        {
            "operation": "chat",
            "provider": "ollama",
            "prompt": "Help classify this script",
        }
    )

    assert result.success
    assert result.data["model"] == "qwen2.5:7b"
    assert result.data["text"] == "A useful answer"
    assert len(calls) == 2
    assert calls[1][1]["model"] == "qwen2.5:7b"


def test_lm_studio_uses_openai_compatible_routes(monkeypatch):
    calls = []

    def mock_request(url, *, payload=None, timeout=120):
        calls.append((url, payload))
        if payload is None:
            return {"data": [{"id": "qwen-local"}]}, None
        return {
            "choices": [{"message": {"content": "Local answer"}}],
            "usage": {"total_tokens": 4},
        }, None

    monkeypatch.setattr(LocalLLM, "_request", staticmethod(mock_request))
    result = LocalLLM().execute(
        {
            "operation": "chat",
            "provider": "lmstudio",
            "prompt": "Summarize",
        }
    )

    assert result.success
    assert result.data["text"] == "Local answer"
    assert result.data["model"] == "qwen-local"
    assert calls[0][0] == "http://localhost:1234/v1/models"
    assert calls[1][0] == "http://localhost:1234/v1/chat/completions"


def test_local_llm_rejects_non_loopback_server():
    result = LocalLLM().execute(
        {
            "operation": "health",
            "provider": "ollama",
            "base_url": "http://example.com:11434",
        }
    )

    assert not result.success
    assert "loopback host" in result.error


def test_local_llm_rejects_malformed_local_url():
    result = LocalLLM().execute(
        {
            "operation": "health",
            "provider": "ollama",
            "base_url": "http://localhost:not-a-port",
        }
    )

    assert not result.success
    assert "loopback host" in result.error


def test_llm_selector_routes_explicit_provider(monkeypatch):
    calls = []

    def mock_execute(self, inputs):
        calls.append(inputs)
        from tools.base_tool import ToolResult

        return ToolResult(
            success=True, data={"provider": inputs["provider"], "model": "qwen2.5:7b"}
        )

    monkeypatch.setattr(LocalLLM, "execute", mock_execute)
    result = LLMSelector().execute(
        {
            "operation": "chat",
            "provider": "ollama",
            "model": "qwen2.5:7b",
            "prompt": "Classify",
        }
    )

    assert result.success
    assert result.data["selected_provider"] == "ollama"
    assert result.data["selected_model"] == "qwen2.5:7b"
    assert calls[0]["operation"] == "chat"


def test_llm_selector_auto_uses_environment_provider(monkeypatch):
    calls = []

    def mock_execute(self, inputs):
        calls.append(inputs)
        from tools.base_tool import ToolResult

        return ToolResult(
            success=True, data={"provider": inputs["provider"], "models": ["model-x"]}
        )

    monkeypatch.setenv("OPENMONTAGE_LLM_PROVIDER", "lmstudio")
    monkeypatch.setattr(LocalLLM, "execute", mock_execute)
    result = LLMSelector().execute({"operation": "models"})

    assert result.success
    assert result.data["selected_provider"] == "lmstudio"
    assert calls[0]["provider"] == "lmstudio"


def test_local_llm_health_status_uses_configured_server(monkeypatch):
    monkeypatch.setenv("OPENMONTAGE_LLM_PROVIDER", "ollama")
    monkeypatch.setattr(
        LocalLLM,
        "_request",
        staticmethod(lambda *args, **kwargs: ({"models": []}, None)),
    )
    assert LocalLLM().get_status().value == "available"


def test_llm_selector_is_wired_into_research_and_script_stages():
    for pipeline_name, stage_name in (
        ("animated-explainer", "research"),
        ("animation", "research"),
        ("character-animation", "research"),
        ("cinematic", "research"),
        ("clip-factory", "script"),
    ):
        pipeline = load_pipeline(pipeline_name)
        stage = next(item for item in pipeline["stages"] if item["name"] == stage_name)
        assert "llm_selector" in stage["optional_tools"]
        assert "llm_selector" in stage["tools_available"]


def test_skill_scanner_reports_missing_reference(tmp_path: Path):
    (tmp_path / "AGENT_GUIDE.md").write_text(
        "Read `.agents/skills/missing/SKILL.md` before work.",
        encoding="utf-8",
    )

    result = SkillScanner().execute({"root": str(tmp_path)})

    assert result.success
    assert result.data["summary"]["issue_count"] >= 1
    assert any(
        issue["code"] == "broken_skill_reference" for issue in result.data["issues"]
    )


def test_skill_scanner_checks_tool_references_and_broken_symlinks(tmp_path: Path):
    skill_dir = tmp_path / ".agents" / "skills" / "present"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Present\n", encoding="utf-8")
    claude_skills = tmp_path / ".claude" / "skills"
    claude_skills.mkdir(parents=True)
    (claude_skills / "present").symlink_to(skill_dir)
    (claude_skills / "broken").symlink_to(tmp_path / "does-not-exist")
    (claude_skills / "circular").symlink_to(claude_skills / "circular")
    (tmp_path / "AGENT_GUIDE.md").write_text(
        "Read `.agents/skills/present/SKILL.md`.",
        encoding="utf-8",
    )
    tools_dir = tmp_path / "tools"
    tools_dir.mkdir()
    (tools_dir / "example.py").write_text(
        "class Example:\n    agent_skills = ['missing']\n",
        encoding="utf-8",
    )

    result = SkillScanner().execute({"root": str(tmp_path)})
    codes = {issue["code"] for issue in result.data["issues"]}

    assert result.success
    assert "broken_skill_symlink" in codes
    assert "invalid_skill_symlink" in codes
    assert "missing_tool_agent_skill" in codes
    assert result.data["summary"]["tool_skill_reference_count"] == 1


def test_repository_skill_references_are_resolved():
    result = SkillScanner().execute({})

    assert result.success
    assert result.data["summary"]["error_count"] == 0


def test_ponytail_cut_delegates_validated_clip_definitions(monkeypatch, tmp_path: Path):
    source = tmp_path / "source.mp4"
    source.touch()
    calls = []

    class FakeTrimmer:
        def execute(self, inputs):
            calls.append(inputs)
            from tools.base_tool import ToolResult

            return ToolResult(success=True, artifacts=[inputs["output_path"]])

    monkeypatch.setattr("tools.video.video_trimmer.VideoTrimmer", FakeTrimmer)
    result = PonytailCut().execute(
        {
            "source_path": str(source),
            "output_dir": str(tmp_path / "cuts"),
            "clips": [
                {
                    "clip_id": "hook-1",
                    "start_seconds": 1.25,
                    "end_seconds": 5.5,
                    "hook": "Opening line",
                }
            ],
        }
    )

    assert result.success
    assert result.data["completed"] == 1
    assert calls[0]["operation"] == "cut"
    assert calls[0]["start_seconds"] == 1.25
    assert calls[0]["end_seconds"] == 5.5


def test_ponytail_cut_rejects_duplicate_ids_before_rendering(tmp_path: Path):
    source = tmp_path / "source.mp4"
    source.touch()
    result = PonytailCut().execute(
        {
            "source_path": str(source),
            "output_dir": str(tmp_path / "cuts"),
            "clips": [
                {"clip_id": "same", "start_seconds": 0, "end_seconds": 2},
                {"clip_id": "same", "start_seconds": 3, "end_seconds": 5},
            ],
        }
    )

    assert not result.success
    assert "Duplicate clip_id" in result.error


def test_open_animation_requires_approved_matching_runtime(monkeypatch):
    calls = []

    class FakeVideoCompose:
        def execute(self, inputs):
            calls.append(inputs)
            from tools.base_tool import ToolResult

            return ToolResult(success=True, data={"rendered": True})

    monkeypatch.setattr("tools.video.video_compose.VideoCompose", FakeVideoCompose)
    mismatch = OpenAnimation().execute(
        {
            "operation": "render_composition",
            "edit_decisions": {"render_runtime": "remotion"},
            "proposal_packet": {"production_plan": {"render_runtime": "hyperframes"}},
        }
    )
    assert not mismatch.success
    assert not calls

    result = OpenAnimation().execute(
        {
            "operation": "render_composition",
            "edit_decisions": {"render_runtime": "remotion"},
            "proposal_packet": {"production_plan": {"render_runtime": "remotion"}},
        }
    )
    assert result.success
    assert calls[0]["operation"] == "render"
    assert result.data["selected_runtime"] == "remotion"


def test_open_animation_disables_unsafe_manim_execution(monkeypatch):
    calls = []

    class FakeMathAnimate:
        def execute(self, inputs):
            calls.append(inputs)
            from tools.base_tool import ToolResult

            return ToolResult(success=True, data={})

    monkeypatch.setattr("tools.graphics.math_animate.MathAnimate", FakeMathAnimate)
    result = OpenAnimation().execute(
        {
            "operation": "render_math",
            "scene_code": "class Demo: pass",
            "allow_unsafe_code": True,
        }
    )

    assert result.success
    assert calls[0]["allow_unsafe_code"] is False


def test_extension_tools_are_discovered():
    registry = ToolRegistry()
    registry.discover()

    assert registry.get("agent_reach") is not None
    assert registry.get("skill_scanner") is not None
    assert registry.get("local_llm") is not None
    assert registry.get("ponytail_cut") is not None
    assert registry.get("open_animation") is not None
