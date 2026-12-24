"""Editorial gate tool — additive, local, no paid APIs.

Operations:
- validate_proposal: central_question + hook_15s mandatory fields + banned hook phrases;
- validate_scene_plan: hybrid visual_mode policy, B-roll hold limits, flash/focus limits;
- check_footage: blocking stock/archive safety gate (people/logo/watermark/text);
- validate_asset_manifest: safety reviews + hash duplicate check across assets.

Failures return ``ToolResult(success=False, error="<CODE>: ...")`` with a
machine-readable report in ``data``. Nothing is silently replaced or warned-only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lib.editorial_gates import (
    validate_asset_manifest_policy,
    validate_proposal_packet,
    validate_scene_plan_policy,
)
from lib.footage_safety import FootageSafetyError, assert_footage_safe
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolTier,
)


class EditorialGate(BaseTool):
    name = "editorial_gate"
    version = "0.1.0"
    tier = ToolTier.ANALYZE
    capability = "analysis"
    provider = "openmontage"
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies: list[str] = []
    install_instructions = ""

    capabilities = [
        "validate_proposal",
        "validate_scene_plan",
        "check_footage",
        "validate_asset_manifest",
    ]
    best_for = [
        "enforcing proposal hook_15s and central_question before script stage",
        "validating hybrid visual_mode and B-roll pacing in scene_plan",
        "blocking stock/archive footage with people/logos/watermarks",
        "blocking duplicate footage fingerprints in an asset manifest",
    ]
    not_good_for = ["generating assets", "editing video"]

    input_schema = {
        "type": "object",
        "required": ["operation"],
        "properties": {
            "operation": {
                "type": "string",
                "enum": [
                    "validate_proposal",
                    "validate_scene_plan",
                    "check_footage",
                    "validate_asset_manifest",
                ],
            },
            "proposal_packet": {"type": "object"},
            "proposal_path": {"type": "string"},
            "scene_plan": {"type": "object"},
            "scene_plan_path": {"type": "string"},
            "asset_manifest": {"type": "object"},
            "asset_manifest_path": {"type": "string"},
            "asset_path": {"type": "string"},
            "metadata": {"type": "object"},
            "safety_review": {"type": "object"},
            "safety_review_map": {"type": "object"},
            "detector_results": {"type": "object"},
            "project_dir": {"type": "string"},
            "strict_visual_modes": {"type": "boolean", "default": True},
            "strict_focus_gap": {"type": "boolean", "default": True},
        },
    }
    output_schema = {"type": "object"}

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=10, network_required=False
    )
    idempotency_key_fields = ["operation"]
    side_effects = []
    user_visible_verification = [
        "Confirm every failure has an explicit code and reason; no clip was silently replaced."
    ]

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        return 0.0

    @staticmethod
    def _load_json(path: str | Path) -> dict[str, Any]:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"JSON file not found: {p}")
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"expected JSON object in {p}")
        return data

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        operation = inputs.get("operation")
        try:
            if operation == "validate_proposal":
                packet = inputs.get("proposal_packet")
                if packet is None and inputs.get("proposal_path"):
                    packet = self._load_json(inputs["proposal_path"])
                if not isinstance(packet, dict):
                    return ToolResult(
                        success=False,
                        error="PROPOSAL_GATE_FAILED: proposal_packet or proposal_path required",
                    )
                report = validate_proposal_packet(packet)
                if not report["passed"]:
                    return ToolResult(
                        success=False,
                        error=report.get("error") or "PROPOSAL_GATE_FAILED",
                        data=report,
                    )
                return ToolResult(success=True, data=report)

            if operation == "validate_scene_plan":
                plan = inputs.get("scene_plan")
                if plan is None and inputs.get("scene_plan_path"):
                    plan = self._load_json(inputs["scene_plan_path"])
                if not isinstance(plan, dict):
                    return ToolResult(
                        success=False,
                        error="SCENE_PLAN_GATE_FAILED: scene_plan or scene_plan_path required",
                    )
                report = validate_scene_plan_policy(
                    plan,
                    strict_visual_modes=bool(inputs.get("strict_visual_modes", True)),
                    strict_focus_gap=bool(inputs.get("strict_focus_gap", True)),
                )
                if not report["passed"]:
                    return ToolResult(
                        success=False,
                        error=report.get("error") or "SCENE_PLAN_GATE_FAILED",
                        data=report,
                    )
                return ToolResult(success=True, data=report)

            if operation == "check_footage":
                asset_path = inputs.get("asset_path")
                report = assert_footage_safe(
                    asset_path=asset_path,
                    metadata=inputs.get("metadata") or {},
                    inputs=inputs,
                    safety_review=inputs.get("safety_review"),
                    detector_results=inputs.get("detector_results"),
                    force=True,
                )
                return ToolResult(success=True, data=report)

            if operation == "validate_asset_manifest":
                manifest = inputs.get("asset_manifest")
                if manifest is None and inputs.get("asset_manifest_path"):
                    manifest = self._load_json(inputs["asset_manifest_path"])
                if not isinstance(manifest, dict):
                    return ToolResult(
                        success=False,
                        error="ASSET_MANIFEST_GATE_FAILED: asset_manifest or asset_manifest_path required",
                    )
                report = validate_asset_manifest_policy(
                    manifest,
                    project_dir=inputs.get("project_dir"),
                    safety_review_map=inputs.get("safety_review_map"),
                )
                if not report["passed"]:
                    return ToolResult(
                        success=False,
                        error=report.get("error") or "ASSET_MANIFEST_GATE_FAILED",
                        data=report,
                    )
                return ToolResult(success=True, data=report)

            return ToolResult(success=False, error=f"Unknown editorial_gate operation: {operation!r}")
        except FootageSafetyError as exc:
            return ToolResult(
                success=False,
                error=f"{exc.code}: {exc.message}",
                data=exc.report,
            )
        except Exception as exc:  # noqa: BLE001
            return ToolResult(success=False, error=f"EDITORIAL_GATE_ERROR: {exc}")
