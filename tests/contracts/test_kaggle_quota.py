"""Контрактные тесты предохранителя квоты Kaggle (P0.7).

Без сети и ключей: журнал пишется во временный файл, лимит задаётся env.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tools.graphics._kaggle_bridge import (
    KaggleBridgeError,
    assert_within_weekly_quota,
    log_kaggle_usage,
    run_kaggle_job,
    weekly_gpu_hours,
    weekly_gpu_hours_limit,
)


def _entry(ts: datetime, gpu_hours: float, status: str = "complete") -> dict:
    return {"ts": ts.isoformat(), "job": "test", "slug": "o/test", "status": status, "gpu_hours": gpu_hours}


class TestQuotaAccounting:
    def test_default_limit_20_from_factory(self, monkeypatch):
        monkeypatch.delenv("KAGGLE_WEEKLY_GPU_HOURS", raising=False)
        assert weekly_gpu_hours_limit() == 20.0

    def test_env_override(self, monkeypatch):
        monkeypatch.setenv("KAGGLE_WEEKLY_GPU_HOURS", "5")
        assert weekly_gpu_hours_limit() == 5.0

    def test_weekly_sum_only_last_7_days(self, tmp_path):
        log = tmp_path / "logs" / "kaggle_usage.jsonl"
        log.parent.mkdir(parents=True)
        now = datetime.now(timezone.utc)
        rows = [
            _entry(now - timedelta(days=1), 2.0),
            _entry(now - timedelta(days=6), 3.0),
            _entry(now - timedelta(days=8), 100.0),  # вне окна — не считается
        ]
        log.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        assert weekly_gpu_hours(log, now=now) == pytest.approx(5.0)

    def test_log_appends_jsonl(self, tmp_path):
        log = tmp_path / "usage.jsonl"
        log_kaggle_usage(job="j", slug="o/j", status="complete", gpu_hours=1.23456, log_path=log)
        data = json.loads(log.read_text(encoding="utf-8").strip())
        assert data["status"] == "complete"
        assert data["gpu_hours"] == pytest.approx(1.2346)
        assert data["slug"] == "o/j"

    def test_circuit_breaker_blocks_over_limit(self, tmp_path, monkeypatch):
        log = tmp_path / "usage.jsonl"
        now = datetime.now(timezone.utc)
        log.write_text(json.dumps(_entry(now, 25.0)) + "\n", encoding="utf-8")
        monkeypatch.setenv("KAGGLE_WEEKLY_GPU_HOURS", "20")
        with pytest.raises(KaggleBridgeError) as exc:
            assert_within_weekly_quota(log)
        message = str(exc.value)
        assert "квота" in message.lower() or "KAGGLE_WEEKLY_GPU_HOURS" in message

    def test_circuit_breaker_allows_under_limit(self, tmp_path, monkeypatch):
        log = tmp_path / "usage.jsonl"
        log_kaggle_usage(job="j", status="complete", gpu_hours=1.0, log_path=log)
        monkeypatch.setenv("KAGGLE_WEEKLY_GPU_HOURS", "20")
        assert_within_weekly_quota(log)  # не бросает

    def test_run_kaggle_job_blocked_before_push(self, tmp_path, monkeypatch):
        log = tmp_path / "usage.jsonl"
        now = datetime.now(timezone.utc)
        log.write_text(json.dumps(_entry(now, 25.0)) + "\n", encoding="utf-8")
        monkeypatch.setenv("KAGGLE_WEEKLY_GPU_HOURS", "20")

        pushed = {"called": False}

        def fake_push(*args, **kwargs):
            pushed["called"] = True
            return "o/test"

        monkeypatch.setattr("tools.graphics._kaggle_bridge.push_kernel", fake_push)
        with pytest.raises(KaggleBridgeError):
            run_kaggle_job(
                kernel_dir=tmp_path,
                output_dir=tmp_path / "out",
                quota_log_path=log,
            )
        assert pushed["called"] is False
