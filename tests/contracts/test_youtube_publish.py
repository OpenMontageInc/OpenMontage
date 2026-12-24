"""Контрактные тесты youtube_publish: dry-run по умолчанию, реальная загрузка только
при YOUTUBE_UPLOAD_ENABLED=true И human_approved. Без реальных сетевых запросов."""

from __future__ import annotations

import json

import pytest

from tools.publishers.youtube_publish import YoutubePublish


@pytest.fixture()
def project(tmp_path, monkeypatch):
    """Проект во временной директории (metadata.json рядом)."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "projects" / "test-pub").mkdir(parents=True)
    return tmp_path


class TestContract:
    def test_identity(self):
        tool = YoutubePublish()
        assert tool.name == "youtube_publish"
        assert tool.capability == "publish"
        assert tool.provider == "youtube"

    def test_registry_discovers(self, isolated_tool_registry):
        isolated_tool_registry.discover()
        assert isolated_tool_registry.get("youtube_publish") is not None


class TestDryRun:
    def test_default_writes_metadata(self, project, monkeypatch):
        monkeypatch.delenv("YOUTUBE_UPLOAD_ENABLED", raising=False)
        result = YoutubePublish().execute(
            {
                "project_id": "test-pub",
                "title": "Демо",
                "description": "Описание",
                "tags": ["a", "b"],
                "script": {"sections": [
                    {"id": "intro", "start": 0, "title": "Вступление"},
                    {"id": "main", "start": 65, "title": "Основное"},
                ]},
            }
        )
        assert result.success, result.error
        assert result.data["mode"] == "dry_run"
        meta_path = project / "projects" / "test-pub" / "publish" / "metadata.json"
        assert meta_path.exists()
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        assert meta["title"] == "Демо"
        assert meta["tags"] == ["a", "b"]
        assert [c["time"] for c in meta["chapters"]] == ["0:00", "1:05"]
        assert "0:00 Вступление" in meta["description"]
        assert meta["mode"] == "dry_run"

    def test_no_secrets_in_metadata(self, project, monkeypatch):
        monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "super-secret-value")
        monkeypatch.delenv("YOUTUBE_UPLOAD_ENABLED", raising=False)
        result = YoutubePublish().execute({"project_id": "test-pub", "title": "x"})
        assert result.success, result.error
        meta = json.loads(
            (project / "projects" / "test-pub" / "publish" / "metadata.json").read_text(encoding="utf-8")
        )
        assert "super-secret-value" not in json.dumps(meta)


class TestRealUploadGating:
    def test_enabled_but_not_approved_stays_dry_run(self, project, monkeypatch):
        monkeypatch.setenv("YOUTUBE_UPLOAD_ENABLED", "true")
        result = YoutubePublish().execute({"project_id": "test-pub", "human_approved": False})
        assert result.success
        assert result.data["mode"] == "dry_run"
        assert "human_approved" in result.data["reason"]

    def test_approved_but_not_enabled_stays_dry_run(self, project, monkeypatch):
        monkeypatch.delenv("YOUTUBE_UPLOAD_ENABLED", raising=False)
        result = YoutubePublish().execute({"project_id": "test-pub", "human_approved": True})
        assert result.success
        assert result.data["mode"] == "dry_run"

    def test_enabled_and_approved_without_oauth_fails_loudly(self, project, monkeypatch):
        monkeypatch.setenv("YOUTUBE_UPLOAD_ENABLED", "true")
        for key in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
            monkeypatch.delenv(key, raising=False)
        video = project / "final.mp4"
        video.write_bytes(b"fake")
        result = YoutubePublish().execute(
            {"project_id": "test-pub", "human_approved": True, "video_path": str(video)}
        )
        assert result.success is False
        assert "OAuth" in result.error

    def test_oauth_from_env_only(self, project, monkeypatch):
        # С OAuth из env, но без установленного googleapiclient -> явная ошибка, без сети.
        monkeypatch.setenv("YOUTUBE_UPLOAD_ENABLED", "true")
        monkeypatch.setenv("YOUTUBE_CLIENT_ID", "cid")
        monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "csec")
        monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "rtok")
        video = project / "final.mp4"
        video.write_bytes(b"fake")
        result = YoutubePublish().execute(
            {"project_id": "test-pub", "human_approved": True, "video_path": str(video)}
        )
        # googleapiclient не установлен в тестовом окружении -> ошибка, но не сетевой запрос.
        if not result.success:
            assert "google-api-python-client" in result.error or "OAuth" in result.error
