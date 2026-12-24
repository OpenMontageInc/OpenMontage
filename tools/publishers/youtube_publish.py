"""YouTube publish tool (P1.9) — по умолчанию только dry-run.

Поведение:
  - По умолчанию (и всегда в тестах) пишет
    ``projects/<id>/publish/metadata.json``: название, описание, теги, главы
    из скрипта, миниатюра, время, планируемая видимость. Реальных запросов нет.
  - Реальная загрузка выполняется ТОЛЬКО при ``YOUTUBE_UPLOAD_ENABLED=true``
    И явном гейте publish (``human_approved: true`` в inputs). OAuth-данные
    берутся только из окружения (переменные), не из файлов проекта.
  - Если реальная загрузка запрошена, но нет зависимостей/OAuth — понятная
    ошибка, без тихой подмены на dry-run.

Секреты не печатаются и не пишутся в metadata.json.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

UPLOAD_ENABLED_ENV = "YOUTUBE_UPLOAD_ENABLED"


def _chapters_from_script(script: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Строит главы YouTube из секций скрипта (start/end/title)."""
    if not isinstance(script, dict):
        return []
    sections = script.get("sections") or []
    chapters: list[dict[str, Any]] = []
    for section in sections:
        if not isinstance(section, dict):
            continue
        start = section.get("start")
        if start is None:
            continue
        try:
            start_s = float(start)
        except (TypeError, ValueError):
            continue
        title = section.get("title") or section.get("id") or "Section"
        minutes, seconds = divmod(int(round(start_s)), 60)
        chapters.append(
            {
                "time": f"{minutes}:{seconds:02d}",
                "seconds": start_s,
                "title": str(title),
            }
        )
    chapters.sort(key=lambda c: c["seconds"])
    return chapters


class YoutubePublish(BaseTool):
    name = "youtube_publish"
    version = "0.1.0"
    tier = ToolTier.PUBLISH
    capability = "publish"
    provider = "youtube"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.API

    dependencies = []  # OAuth проверяется динамически, только для реальной загрузки
    install_instructions = (
        "Dry-run не требует настройки. Для реальной загрузки: "
        "set YOUTUBE_UPLOAD_ENABLED=true и задайте OAuth в окружении "
        "(YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN), "
        "установите google-api-python-client google-auth-oauthlib. "
        "Непроверенные API-проекты YouTube могут загружать только приватные видео."
    )
    agent_skills = ["avatar-video"]

    capabilities = ["export_metadata", "upload_video"]
    supports = {
        "dry_run": True,
        "real_upload_gated": True,
        "offline_metadata": True,
    }
    best_for = ["подготовка метаданных публикации и безопасный dry-run"]
    not_good_for = ["массовая публикация без гейта publish"]

    input_schema = {
        "type": "object",
        "required": ["project_id"],
        "properties": {
            "project_id": {"type": "string"},
            "title": {"type": "string"},
            "description": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "video_path": {"type": "string", "description": "final.mp4 для реальной загрузки"},
            "thumbnail_path": {"type": "string"},
            "visibility": {
                "type": "string",
                "enum": ["private", "unlisted", "public"],
                "default": "private",
            },
            "script": {"type": "object", "description": "Скрипт для глав (sections с start/title)"},
            "scheduled_time": {"type": "string", "description": "ISO время публикации (опционально)"},
            "human_approved": {
                "type": "boolean",
                "default": False,
                "description": "Явный гейт publish: без него реальная загрузка запрещена",
            },
            "metadata_path": {"type": "string", "description": "Переопределить путь metadata.json"},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "mode": {"type": "string", "enum": ["dry_run", "uploaded"]},
            "metadata_path": {"type": "string"},
            "video_id": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=50, network_required=False
    )
    retry_policy = RetryPolicy(max_retries=1, retryable_errors=["timeout"])
    idempotency_key_fields = [
        "project_id", "title", "description", "tags", "visibility", "video_path",
    ]
    side_effects = [
        "writes projects/<id>/publish/metadata.json",
        "uploads to YouTube only when explicitly enabled and approved",
    ]
    user_visible_verification = [
        "Открыть metadata.json и проверить название/описание/главы",
        "При реальной загрузке — проверить видео в YouTube Studio",
    ]

    @staticmethod
    def upload_enabled() -> bool:
        return os.environ.get(UPLOAD_ENABLED_ENV, "").strip().lower() == "true"

    def get_status(self) -> "ToolStatus":
        from tools.base_tool import ToolStatus

        return ToolStatus.AVAILABLE  # dry-run доступен всегда

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        try:
            result = self._publish(inputs)
        except Exception as exc:  # noqa: BLE001
            return ToolResult(success=False, error=f"youtube_publish failed: {exc}")
        result.duration_seconds = round(time.time() - start, 2)
        return result

    # --- helpers -----------------------------------------------------

    def _metadata(self, inputs: dict[str, Any]) -> dict[str, Any]:
        project_id = str(inputs["project_id"])
        title = inputs.get("title") or f"[ПЛЕЙСХОЛДЕР] {project_id}"
        description = inputs.get("description") or ""
        chapters = _chapters_from_script(inputs.get("script"))
        if chapters and "chapters" not in description.lower():
            lines = [description, "", "Главы:"]
            lines += [f"{c['time']} {c['title']}" for c in chapters]
            description = "\n".join(lines).strip()
        return {
            "platform": "youtube",
            "project_id": project_id,
            "title": title,
            "description": description,
            "tags": list(inputs.get("tags") or []),
            "chapters": chapters,
            "thumbnail_path": inputs.get("thumbnail_path") or "",
            "video_path": inputs.get("video_path") or "",
            "visibility": inputs.get("visibility", "private"),
            "scheduled_time": inputs.get("scheduled_time") or "",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "upload_enabled": self.upload_enabled(),
            "human_approved": bool(inputs.get("human_approved")),
        }

    def _metadata_path(self, inputs: dict[str, Any]) -> Path:
        if inputs.get("metadata_path"):
            return Path(inputs["metadata_path"])
        return Path("projects") / str(inputs["project_id"]) / "publish" / "metadata.json"

    # --- main path ---------------------------------------------------

    def _publish(self, inputs: dict[str, Any]) -> ToolResult:
        metadata = self._metadata(inputs)
        metadata_path = self._metadata_path(inputs)
        metadata_path.parent.mkdir(parents=True, exist_ok=True)

        approved = bool(inputs.get("human_approved"))
        enabled = self.upload_enabled()

        if not (enabled and approved):
            metadata["mode"] = "dry_run"
            metadata_path.write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            return ToolResult(
                success=True,
                data={
                    "mode": "dry_run",
                    "metadata_path": str(metadata_path),
                    "upload_enabled": enabled,
                    "human_approved": approved,
                    "reason": (
                        "YOUTUBE_UPLOAD_ENABLED не true"
                        if not enabled
                        else "нет явного гейта publish (human_approved)"
                    ),
                    "metadata": metadata,
                },
                artifacts=[str(metadata_path)],
            )

        # Реальная загрузка: только при enabled + approved.
        video_path = inputs.get("video_path")
        if not video_path or not Path(video_path).is_file():
            return ToolResult(
                success=False,
                error="Реальная загрузка запрошена, но video_path не существует. Задайте final.mp4.",
            )
        oauth = self._oauth_creds()
        if oauth is None:
            return ToolResult(
                success=False,
                error=(
                    "Реальная загрузка запрошена, но OAuth не задан в окружении "
                    "(YOUTUBE_CLIENT_ID/YOUTUBE_CLIENT_SECRET/YOUTUBE_REFRESH_TOKEN). "
                    + self.install_instructions
                ),
            )
        try:
            import googleapiclient.discovery  # noqa: F401
            from googleapiclient.http import MediaFileUpload  # noqa: F401
        except ImportError:
            return ToolResult(
                success=False,
                error=(
                    "Реальная загрузка запрошена, но google-api-python-client не установлен. "
                    "pip install google-api-python-client google-auth-oauthlib. "
                    "Или уберите YOUTUBE_UPLOAD_ENABLED (dry-run)."
                ),
            )

        video_id = self._upload(metadata, Path(video_path), oauth)  # pragma: no cover - сеть
        metadata["mode"] = "uploaded"
        metadata["video_id"] = video_id
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return ToolResult(
            success=True,
            data={
                "mode": "uploaded",
                "metadata_path": str(metadata_path),
                "video_id": video_id,
            },
            artifacts=[str(metadata_path)],
        )

    @staticmethod
    def _oauth_creds() -> dict[str, str] | None:
        keys = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
        values = {k: os.environ.get(k, "").strip() for k in keys}
        if all(values.values()):
            return values
        return None

    def _upload(self, metadata: dict[str, Any], video_path: Path, oauth: dict[str, str]) -> str:  # pragma: no cover
        """Реальная загрузка через YouTube Data API (только при явном включении)."""
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        creds = Credentials(
            token=None,
            refresh_token=oauth["YOUTUBE_REFRESH_TOKEN"],
            client_id=oauth["YOUTUBE_CLIENT_ID"],
            client_secret=oauth["YOUTUBE_CLIENT_SECRET"],
            token_uri="https://oauth2.googleapis.com/token",
        )
        service = build("youtube", "v3", credentials=creds)
        body = {
            "snippet": {
                "title": metadata["title"],
                "description": metadata["description"],
                "tags": metadata["tags"],
            },
            "status": {"privacyStatus": metadata["visibility"]},
        }
        if metadata.get("scheduled_time"):
            body["status"]["publishAt"] = metadata["scheduled_time"]
        request = service.videos().insert(
            part="snippet,status",
            body=body,
            media_body=MediaFileUpload(str(video_path), chunksize=-1, resumable=True),
        )
        response = request.execute()
        return str(response.get("id", ""))
