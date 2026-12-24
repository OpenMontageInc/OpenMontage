"""Cost ledger and explicit-stop retry tests for the Montage GPU pilot."""
from pathlib import Path

import pytest

from backlot import gpu_sessions as sessions


def test_unlimited_lease_accounts_spend_without_automatic_budget_stop(tmp_path: Path) -> None:
    db = tmp_path / "lease.sqlite3"
    sessions.start_lease_record("pod-123", 0.60, now=1000, path=db)
    calls = []

    def get_pod(pod_id: str):
        calls.append(("get", pod_id))
        return {"id": pod_id, "status": "RUNNING"}

    def delete_pod(pod_id: str):
        calls.append(("delete", pod_id))
        return {"confirmed": True}

    middle = sessions.watchdog_tick(get_pod, delete_pod, now=1000 + 3600, path=db)
    assert middle["state"] == "running"
    assert middle["spent_usd"] == pytest.approx(0.6)
    assert calls == [("get", "pod-123")]

    later = sessions.watchdog_tick(get_pod, delete_pod, now=1000 + 5 * 3600, path=db)
    assert later["state"] == "running"
    assert later["spent_usd"] == pytest.approx(3.0)
    assert later["unlimited"] is True
    assert later["has_pod"] is True
    assert calls[-1] == ("get", "pod-123")


def test_failed_stop_is_retried_and_not_marked_stopped(tmp_path: Path) -> None:
    db = tmp_path / "lease.sqlite3"
    sessions.start_lease_record("pod-retry", 1.0, now=2000, path=db)
    sessions.mark_stopping(now=2001, path=db)
    with pytest.raises(RuntimeError, match="chưa xác nhận"):
        sessions.watchdog_tick(
            lambda _pod: {"id": "pod-retry", "status": "RUNNING"},
            lambda _pod: False,
            now=2000 + 3 * 3600,
            path=db,
        )
    failed = sessions.ledger_snapshot(db)
    assert failed["state"] == "stop_failed"
    assert failed["has_pod"] is True

    retried = []
    ended = sessions.watchdog_tick(
        lambda pod: {"id": pod, "status": "RUNNING"},
        lambda pod: retried.append(pod) or {"confirmed": True},
        now=2000 + 3 * 3600 + 5,
        path=db,
    )
    assert retried == ["pod-retry"]
    assert ended["state"] == "stopped"
    assert ended["has_pod"] is False


def test_stopped_provider_pod_closes_lease_without_charging_stopped_time(tmp_path: Path) -> None:
    db = tmp_path / "lease.sqlite3"
    sessions.start_lease_record("pod-exited", 1.0, now=1000, path=db)
    result = sessions.watchdog_tick(
        lambda _pod: {"id": "pod-exited", "status": "EXITED"},
        lambda _pod: pytest.fail("stopped Pods must not be deleted or restarted"),
        now=1000 + 6 * 3600,
        path=db,
    )
    assert result["state"] == "stopped"
    assert result["has_pod"] is False
    assert result["spent_usd"] == 0
    assert result["stop_reason"] == "provider_reports_exited"


def test_starting_provider_pod_does_not_accrue_gpu_cost(tmp_path: Path) -> None:
    db = tmp_path / "lease.sqlite3"
    sessions.start_lease_record("pod-starting", 1.0, now=1000, path=db)
    sessions.watchdog_tick(
        lambda _pod: {"id": "pod-starting", "status": "CREATED"},
        lambda _pod: None,
        now=1000 + 3600,
        path=db,
    )
    running = sessions.watchdog_tick(
        lambda _pod: {"id": "pod-starting", "status": "RUNNING"},
        lambda _pod: None,
        now=1000 + 3600 + 10,
        path=db,
    )
    assert running["state"] == "running"
    assert running["spent_usd"] == pytest.approx(10 / 3600, abs=0.00005)


def test_active_lease_is_singleton_and_bad_price_is_rejected(tmp_path: Path) -> None:
    db = tmp_path / "lease.sqlite3"
    with pytest.raises(ValueError):
        sessions.start_lease_record("pod-bad", float("nan"), now=3000, path=db)
    sessions.mark_creating(now=3000, path=db)
    with pytest.raises(RuntimeError, match="chưa đóng"):
        sessions.mark_creating(now=3001, path=db)
    sessions.start_lease_record("pod-good", 0.5, now=3003, path=db)
    with pytest.raises(RuntimeError, match="chưa đóng"):
        sessions.start_lease_record("pod-second", 0.5, now=3004, path=db)


def test_created_pod_cleanup_keeps_known_cost_until_confirmed_stop(tmp_path: Path) -> None:
    db = tmp_path / "lease.sqlite3"
    sessions.mark_creating(now=100, path=db)
    sessions.record_unpriced_pod_for_cleanup(
        "pod-cleanup", now=100, path=db, rate_usd_per_hour=0.72, reason="setup_failed"
    )
    sessions.stop_lease_confirmed("setup_failed", now=160, path=db)
    snapshot = sessions.ledger_snapshot(db)
    assert snapshot["state"] == "stopped"
    assert snapshot["spent_usd"] == pytest.approx(0.012)
