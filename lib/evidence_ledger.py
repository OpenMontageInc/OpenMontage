"""Evidence ledger: хранилище claim-записей фактчек-слоя.

Каждый атомарный факт из сценария/ресёрча становится claim-записью со статусом
``unverified``. Записи хранятся в ``projects/<id>/artifacts/evidence_ledger.json``
и валидируются схемой ``schemas/artifacts/claim_record.schema.json``.

Используется скиллом ``skills/meta/claim-extraction.md`` и ревьюером:
claim с финансовыми данными или причинно-следственным утверждением о реальной
компании БЕЗ источника блокирует переход script → assets.
"""

from __future__ import annotations

import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "schemas" / "artifacts" / "claim_record.schema.json"

LEDGER_VERSION = "1.0"
LEDGER_FILENAME = "evidence_ledger.json"
DEFAULT_PROJECTS_DIR = Path("projects")

# Типы claim, для которых источник обязателен перед assets.
RISKY_CLAIM_TYPES = {"financial", "causal"}


class EvidenceLedgerError(Exception):
    """Ошибка работы с журналом claim-записей."""


@lru_cache(maxsize=1)
def _load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_claim(claim: dict[str, Any]) -> None:
    """Валидирует одну claim-запись по схеме. Бросает EvidenceLedgerError."""
    try:
        import jsonschema
    except ImportError as exc:  # pragma: no cover
        raise EvidenceLedgerError("jsonschema не установлен") from exc
    try:
        jsonschema.validate(instance=claim, schema=_load_schema())
    except jsonschema.ValidationError as exc:
        path = "$" + "".join(f".{p}" for p in exc.absolute_path)
        raise EvidenceLedgerError(f"невалидная claim-запись ({path}): {exc.message}") from exc


def project_dir(project_id: str, projects_dir: Path | None = None) -> Path:
    """Проектная директория: <projects_dir>/<project_id> (по умолчанию projects/)."""
    base = Path(projects_dir) if projects_dir is not None else DEFAULT_PROJECTS_DIR
    return base / project_id


def ledger_path(project_id: str, projects_dir: Path | None = None) -> Path:
    return project_dir(project_id, projects_dir) / "artifacts" / LEDGER_FILENAME


def _read_ledger(project_id: str, projects_dir: Path | None = None) -> dict[str, Any]:
    path = ledger_path(project_id, projects_dir)
    if not path.is_file():
        return {"version": LEDGER_VERSION, "claims": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EvidenceLedgerError(f"журнал повреждён ({path}): {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        raise EvidenceLedgerError(f"журнал имеет неверную структуру: {path}")
    return data


def _write_ledger(project_id: str, data: dict[str, Any], projects_dir: Path | None = None) -> Path:
    path = ledger_path(project_id, projects_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".ledger-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return path


def add_claim(project_id: str, claim: dict[str, Any], projects_dir: Path | None = None) -> dict[str, Any]:
    """Добавляет claim в журнал проекта. Валидирует по схеме и уникальность id."""
    validate_claim(claim)
    data = _read_ledger(project_id, projects_dir)
    if any(c.get("claim_id") == claim["claim_id"] for c in data["claims"]):
        raise EvidenceLedgerError(f"claim_id уже существует: {claim['claim_id']}")
    data["claims"].append(claim)
    _write_ledger(project_id, data, projects_dir)
    return claim


def get_claims(project_id: str, projects_dir: Path | None = None) -> list[dict[str, Any]]:
    """Все claim-записи проекта (пустой список, если журнала нет)."""
    return list(_read_ledger(project_id, projects_dir)["claims"])


def get_claim(project_id: str, claim_id: str, projects_dir: Path | None = None) -> dict[str, Any] | None:
    for claim in get_claims(project_id, projects_dir):
        if claim.get("claim_id") == claim_id:
            return claim
    return None


def update_verification(
    project_id: str,
    claim_id: str,
    verification: dict[str, Any],
    projects_dir: Path | None = None,
) -> dict[str, Any]:
    """Обновляет блок verification существующего claim. Валидирует итоговую запись."""
    data = _read_ledger(project_id, projects_dir)
    for claim in data["claims"]:
        if claim.get("claim_id") == claim_id:
            merged = dict(claim.get("verification") or {})
            merged.update(verification or {})
            updated = {**claim, "verification": merged}
            validate_claim(updated)
            claim.clear()
            claim.update(updated)
            _write_ledger(project_id, data, projects_dir)
            return updated
    raise EvidenceLedgerError(f"claim не найден: {claim_id}")


def has_source(claim: dict[str, Any]) -> bool:
    """У claim указан хотя бы URL/издатель источника."""
    source = claim.get("source") or {}
    return bool(str(source.get("url") or "").strip() or str(source.get("publisher") or "").strip())


def unverified_risky_claims(project_id: str, projects_dir: Path | None = None) -> list[dict[str, Any]]:
    """Claim-ы с финансовыми/причинными утверждениями БЕЗ источника.

    Это критическая находка ревьюера: переход script → assets блокируется.
    Правило GOAL_EVIDENCE: статус верификации не заменяет источник.
    """
    findings: list[dict[str, Any]] = []
    for claim in get_claims(project_id, projects_dir):
        if claim.get("claim_type") in RISKY_CLAIM_TYPES and not has_source(claim):
            findings.append(claim)
    return findings


def script_approval_blocked(project_id: str, projects_dir: Path | None = None) -> dict[str, Any]:
    """Итоговая проверка для гейта script: можно ли переходить в assets.

    Возвращает {"allowed": bool, "critical": [...], "reason": str}.
    """
    findings = unverified_risky_claims(project_id, projects_dir)
    if findings:
        ids = ", ".join(c.get("claim_id", "?") for c in findings)
        return {
            "allowed": False,
            "critical": findings,
            "reason": (
                "критическая находка: финансовые/причинно-следственные claim-ы о реальной "
                f"компании без источника: {ids}. Переход script → assets заблокирован."
            ),
        }
    return {"allowed": True, "critical": [], "reason": "все рискованные claim-ы имеют источник/верификацию"}
