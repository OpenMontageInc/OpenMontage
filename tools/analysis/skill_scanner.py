"""Audit installed agent skills, symlinks, and code/document references."""

from __future__ import annotations

import ast
import re
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolStability,
    ToolTier,
)

_SKILL_REFERENCE = re.compile(r"(?:`|\]\()([^`\s)]+/SKILL\.md)")
_CONFIG_FILES = (
    "AGENT_GUIDE.md",
    "CLAUDE.md",
    "COPILOT.md",
    "CODEX.md",
    "CURSOR.md",
    ".github/copilot-instructions.md",
    ".cursor/rules/openmontage.mdc",
    ".windsurfrules",
)


class SkillScanner(BaseTool):
    name = "skill_scanner"
    version = "0.2.0"
    tier = ToolTier.ANALYZE
    capability = "analysis"
    provider = "openmontage"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC

    dependencies = []
    install_instructions = "No installation required."
    agent_skills = []
    capabilities = [
        "scan_agent_skills",
        "find_orphan_skills",
        "find_broken_skill_references",
        "compare_platform_skill_roots",
        "validate_tool_agent_skills",
        "validate_skill_symlinks",
    ]
    best_for = [
        "auditing Claude, Copilot, Cursor, Codex, and shared agent skill references",
        "finding broken or escaping skill symlinks",
        "checking tools' agent_skills against installed Layer 3 skills",
    ]
    not_good_for = [
        "validating provider APIs inside skill prose",
        "scanning directories outside the workspace",
    ]

    input_schema = {
        "type": "object",
        "properties": {
            "root": {
                "type": "string",
                "description": "Workspace root (defaults to repository root)",
            },
            "include_platform_roots": {
                "type": "array",
                "items": {"type": "string"},
                "default": [".agents/skills", ".claude/skills"],
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "skills": {"type": "array"},
            "issues": {"type": "array"},
            "summary": {"type": "object"},
        },
    }

    resource_profile = ResourceProfile(cpu_cores=1, ram_mb=256, disk_mb=20)
    idempotency_key_fields = ["root", "include_platform_roots"]
    side_effects = []
    fallback_tools = []
    user_visible_verification = [
        "Review broken references and symlinks before changing them",
        "Confirm skill-root mismatches are not intentional platform-specific installs",
    ]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        root = Path(
            inputs.get("root", str(Path(__file__).resolve().parents[2]))
        ).resolve()
        if not root.is_dir():
            return ToolResult(
                success=False, error=f"Workspace root is not a directory: {root}"
            )
        roots = inputs.get(
            "include_platform_roots",
            [".agents/skills", ".claude/skills"],
        )
        if not isinstance(roots, list) or not roots:
            return ToolResult(
                success=False, error="include_platform_roots must be a non-empty list."
            )

        normalized_roots: list[tuple[str, Path]] = []
        issues: list[dict[str, str]] = []
        for root_name in roots:
            relative = Path(str(root_name))
            if relative.is_absolute():
                return ToolResult(
                    success=False, error="Skill roots must be workspace-relative."
                )
            try:
                skill_root = (root / relative).resolve()
            except (OSError, RuntimeError) as exc:
                issues.append(
                    {
                        "severity": "error",
                        "code": "invalid_platform_root",
                        "path": str(root_name),
                        "message": f"Could not resolve skill root: {exc}",
                    }
                )
                continue
            if not skill_root.is_relative_to(root):
                return ToolResult(
                    success=False,
                    error=f"Skill root escapes the workspace: {root_name}",
                )
            normalized_roots.append((str(root_name), skill_root))

        skills: dict[str, dict[str, Any]] = {}
        platform_names: dict[str, set[str]] = {}
        skill_file_hashes: dict[tuple[str, str], str] = {}

        for root_name, skill_root in normalized_roots:
            platform_names[root_name] = set()
            if not skill_root.exists():
                severity = "error" if (root / root_name).is_symlink() else "warning"
                issues.append(
                    {
                        "severity": severity,
                        "code": "broken_platform_root"
                        if severity == "error"
                        else "missing_platform_root",
                        "path": root_name,
                        "message": (
                            "Configured skill root does not resolve to a directory."
                        ),
                    }
                )
                continue
            if not skill_root.is_dir():
                issues.append(
                    {
                        "severity": "error",
                        "code": "invalid_platform_root",
                        "path": root_name,
                        "message": "Configured skill root is not a directory.",
                    }
                )
                continue

            for entry in sorted((root / root_name).iterdir()):
                try:
                    target = entry.resolve(strict=True)
                except FileNotFoundError:
                    target = None
                except (OSError, RuntimeError) as exc:
                    issues.append(
                        {
                            "severity": "error",
                            "code": "invalid_skill_symlink",
                            "path": str(entry.relative_to(root)),
                            "message": f"Could not resolve skill path: {exc}",
                        }
                    )
                    continue
                if entry.is_symlink() and target is None:
                    issues.append(
                        {
                            "severity": "error",
                            "code": "broken_skill_symlink",
                            "path": str(entry.relative_to(root)),
                            "message": "Skill symlink target does not exist.",
                        }
                    )
                    continue
                if (
                    entry.is_symlink()
                    and target is not None
                    and not target.is_relative_to(root)
                ):
                    issues.append(
                        {
                            "severity": "warning",
                            "code": "symlink_outside_workspace",
                            "path": str(entry.relative_to(root)),
                            "message": (
                                "Skill symlink points outside the workspace; "
                                "target was not scanned."
                            ),
                        }
                    )
                    continue
                skill_file = entry / "SKILL.md"
                if not skill_file.is_file():
                    continue
                name = entry.name.replace("_", "-")
                platform_names[root_name].add(name)
                relative_file = str(skill_file.relative_to(root))
                record = skills.setdefault(
                    name,
                    {"name": name, "roots": [], "files": [], "symlinks": []},
                )
                record["roots"].append(root_name)
                record["files"].append(relative_file)
                if entry.is_symlink():
                    record["symlinks"].append(relative_file)
                skill_file_hashes[(root_name, name)] = self._content_hash(skill_file)

        self._compare_skill_roots(platform_names, issues)
        self._compare_duplicate_skills(skill_file_hashes, issues)

        references: dict[str, int] = {}
        reference_sources = self._reference_sources(root)
        for markdown_file in reference_sources:
            text = markdown_file.read_text(encoding="utf-8", errors="replace")
            for match in _SKILL_REFERENCE.finditer(text):
                reference = match.group(1)
                while reference.startswith("./"):
                    reference = reference[2:]
                if not (root / reference).exists():
                    issues.append(
                        {
                            "severity": "error",
                            "code": "broken_skill_reference",
                            "path": str(markdown_file.relative_to(root)),
                            "message": f"Reference does not resolve: {reference}",
                        }
                    )

        tool_skill_references, ast_issues = self._tool_skill_references(root)
        issues.extend(ast_issues)
        installed_names = set(skills)
        for tool_path, skill_name in tool_skill_references:
            references[skill_name] = references.get(skill_name, 0) + 1
            if not (root / ".agents" / "skills" / skill_name / "SKILL.md").is_file():
                issues.append(
                    {
                        "severity": "error",
                        "code": "missing_tool_agent_skill",
                        "path": tool_path,
                        "message": (
                            f"Tool declares agent_skills entry {skill_name!r}, but "
                            ".agents/skills/<name>/SKILL.md is not installed."
                        ),
                    }
                )

        for source in reference_sources:
            text = source.read_text(encoding="utf-8", errors="replace")
            for skill_name in installed_names:
                if re.search(rf"(?<![\w-]){re.escape(skill_name)}(?![\w-])", text):
                    references[skill_name] = references.get(skill_name, 0) + 1

        for name, record in skills.items():
            if references.get(name, 0) == 0:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "orphan_skill",
                        "path": record["files"][0],
                        "message": (
                            "Installed skill has no detected tool or "
                            "agent-instruction reference."
                        ),
                    }
                )

        return ToolResult(
            success=True,
            data={
                "skills": sorted(skills.values(), key=lambda item: item["name"]),
                "issues": issues,
                "summary": {
                    "skill_count": len(skills),
                    "issue_count": len(issues),
                    "error_count": sum(
                        issue["severity"] == "error" for issue in issues
                    ),
                    "warning_count": sum(
                        issue["severity"] == "warning" for issue in issues
                    ),
                    "tool_skill_reference_count": len(tool_skill_references),
                },
            },
            duration_seconds=round(time.time() - started, 4),
        )

    @staticmethod
    def _content_hash(path: Path) -> str:
        import hashlib

        return hashlib.sha256(path.read_bytes()).hexdigest()

    @staticmethod
    def _compare_skill_roots(
        platform_names: dict[str, set[str]],
        issues: list[dict[str, str]],
    ) -> None:
        roots = [
            (root, {name.replace("_", "-") for name in names})
            for root, names in platform_names.items()
        ]
        for index, (left_root, left_names) in enumerate(roots):
            for right_root, right_names in roots[index + 1 :]:
                for name in sorted(left_names - right_names):
                    issues.append(
                        {
                            "severity": "warning",
                            "code": "platform_skill_mismatch",
                            "path": right_root,
                            "message": (
                                f"Skill '{name}' exists in {left_root} but not "
                                f"{right_root}."
                            ),
                        }
                    )
                for name in sorted(right_names - left_names):
                    issues.append(
                        {
                            "severity": "warning",
                            "code": "platform_skill_mismatch",
                            "path": left_root,
                            "message": (
                                f"Skill '{name}' exists in {right_root} but not "
                                f"{left_root}."
                            ),
                        }
                    )

    @staticmethod
    def _compare_duplicate_skills(
        hashes: dict[tuple[str, str], str],
        issues: list[dict[str, str]],
    ) -> None:
        names = {name for _, name in hashes}
        roots = list(dict.fromkeys(root for root, _ in hashes))
        for name in names:
            copies = [
                (root, hashes[(root, name)]) for root in roots if (root, name) in hashes
            ]
            if len(copies) > 1 and len({digest for _, digest in copies}) > 1:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "divergent_skill_copies",
                        "path": name,
                        "message": (
                            "The skill has different contents in multiple "
                            "platform roots."
                        ),
                    }
                )

    @staticmethod
    def _reference_sources(root: Path) -> list[Path]:
        sources = [root / name for name in _CONFIG_FILES]
        for directory in ("skills", "pipeline_defs"):
            path = root / directory
            if path.is_dir():
                sources.extend(path.rglob("*.md"))
                sources.extend(path.rglob("*.yaml"))
                sources.extend(path.rglob("*.yml"))
        return sorted({path for path in sources if path.is_file()})

    @staticmethod
    def _tool_skill_references(
        root: Path,
    ) -> tuple[list[tuple[str, str]], list[dict[str, str]]]:
        found: list[tuple[str, str]] = []
        issues: list[dict[str, str]] = []
        tools_root = root / "tools"
        if not tools_root.is_dir():
            return found, issues

        for source in tools_root.rglob("*.py"):
            try:
                tree = ast.parse(source.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError as exc:
                issues.append(
                    {
                        "severity": "warning",
                        "code": "tool_source_parse_error",
                        "path": str(source.relative_to(root)),
                        "message": f"Could not inspect tool declarations: {exc.msg}.",
                    }
                )
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.ClassDef):
                    continue
                for statement in node.body:
                    value = None
                    targets = []
                    if isinstance(statement, ast.Assign):
                        targets = statement.targets
                        value = statement.value
                    elif isinstance(statement, ast.AnnAssign):
                        targets = [statement.target]
                        value = statement.value
                    if value is None or not any(
                        isinstance(target, ast.Name) and target.id == "agent_skills"
                        for target in targets
                    ):
                        continue
                    try:
                        names = ast.literal_eval(value)
                    except (ValueError, TypeError):
                        continue
                    if isinstance(names, list):
                        found.extend(
                            (str(source.relative_to(root)), name)
                            for name in names
                            if isinstance(name, str)
                        )
        return found, issues
