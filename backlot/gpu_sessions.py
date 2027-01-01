"""Durable RunPod lease accounting and cleanup for the Montage GPU pilot."""
from __future__ import annotations

import math
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

from backlot.state import REPO_ROOT

PILOT_TEMPLATE_ID = "m0g99a9469"
PILOT_GPU_TYPE = "NVIDIA RTX A5000"
PILOT_DISK_GB = 200
PILOT_MIN_RAM_GB = 48
PILOT_IMAGE = "ghcr.io/trangiabao-vip/ai-video-engine:montage-gpu-pipeline-fixed"
LEDGER_PATH = REPO_ROOT / ".backlot" / "state" / "gpu-sessions.sqlite3"
POLL_SECONDS = 5


@contextmanager
def _connect(path: Path = LEDGER_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        path.parent.chmod(0o700)
    except OSError:
        pass
    db = sqlite3.connect(path, timeout=15, isolation_level="IMMEDIATE")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS gpu_sessions (
        id INTEGER PRIMARY KEY CHECK(id=1),
        pod_id TEXT,
        state TEXT NOT NULL,
        created_at REAL NOT NULL,
        started_at REAL,
        last_accounted_at REAL,
        rate_usd_per_hour REAL,
        budget_usd REAL NOT NULL DEFAULT 0,
        accrued_usd REAL NOT NULL DEFAULT 0,
        stop_reason TEXT,
        updated_at REAL NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS gpu_deepy_sessions (
        pod_id TEXT NOT NULL,
        owner_id TEXT NOT NULL,
        session_id TEXT NOT NULL,
        updated_at REAL NOT NULL,
        PRIMARY KEY (pod_id, owner_id)
    )""")
    # Zero is the durable sentinel for an unlimited lease. Migrate rows from
    # the former pilot cap while preserving their recorded spend.
    db.execute("UPDATE gpu_sessions SET budget_usd=0 WHERE id=1 AND budget_usd<>0")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def ledger_snapshot(path: Path = LEDGER_PATH) -> dict[str, Any]:
    """Return safe non-secret pilot ledger state."""
    with _connect(path) as db:
        row = db.execute("SELECT * FROM gpu_sessions WHERE id=1").fetchone()
    if not row:
        return {"state": "unused", "spent_usd": 0.0, "unlimited": True}
    spent = max(0.0, float(row["accrued_usd"]))
    return {
        "state": row["state"],
        "spent_usd": round(spent, 4),
        "unlimited": True,
        "has_pod": bool(row["pod_id"]),
        "updated_at": row["updated_at"],
        "stop_reason": row["stop_reason"],
    }


def get_deepy_session(pod_id: str, owner_id: str, path: Path = LEDGER_PATH) -> str | None:
    """Return one customer's dedicated Deepy session for the given ephemeral Pod."""
    with _connect(path) as db:
        row = db.execute(
            "SELECT session_id FROM gpu_deepy_sessions WHERE pod_id=? AND owner_id=?",
            (str(pod_id), str(owner_id)),
        ).fetchone()
    return str(row["session_id"]) if row else None


def set_deepy_session(pod_id: str, owner_id: str, session_id: str, path: Path = LEDGER_PATH) -> None:
    """Persist the tenant->Deepy session mapping without storing customer text."""
    now = time.time()
    with _connect(path) as db:
        db.execute(
            "INSERT INTO gpu_deepy_sessions(pod_id, owner_id, session_id, updated_at) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(pod_id, owner_id) DO UPDATE SET session_id=excluded.session_id, updated_at=excluded.updated_at",
            (str(pod_id), str(owner_id), str(session_id), now),
        )


def active_lease(path: Path = LEDGER_PATH) -> dict[str, Any] | None:
    """Internal lease details for server-side reconciliation; never expose directly."""
    with _connect(path) as db:
        row = db.execute("SELECT pod_id,state,rate_usd_per_hour,started_at FROM gpu_sessions WHERE id=1").fetchone()
    if not row:
        return None
    return {"pod_id": row["pod_id"], "state": row["state"],
            "rate_usd_per_hour": row["rate_usd_per_hour"], "started_at": row["started_at"]}


def _account_until(db: sqlite3.Connection, row: sqlite3.Row, now: float) -> sqlite3.Row:
    previous = float(row["last_accounted_at"] or row["started_at"] or now)
    rate = float(row["rate_usd_per_hour"] or 0)
    accrued = max(0.0, float(row["accrued_usd"])) + max(0.0, now - previous) * rate / 3600
    db.execute("UPDATE gpu_sessions SET accrued_usd=?,last_accounted_at=?,updated_at=? WHERE id=1",
               (accrued, now, now))
    return db.execute("SELECT * FROM gpu_sessions WHERE id=1").fetchone()


def start_lease_record(pod_id: str, rate_usd_per_hour: float, now: float | None = None,
                       *, path: Path = LEDGER_PATH) -> dict[str, Any]:
    """Persist provider-confirmed rate and start time; reject unpriced leases."""
    pod_id = str(pod_id).strip()
    rate = float(rate_usd_per_hour)
    if not pod_id or len(pod_id) > 128 or not math.isfinite(rate) or rate <= 0:
        raise ValueError("RunPod phải trả Pod ID và đơn giá hợp lệ trước khi ghi lease")
    now = time.time() if now is None else float(now)
    if not math.isfinite(now):
        raise ValueError("Thời điểm bắt đầu lease không hợp lệ")
    with _connect(path) as db:
        row = db.execute("SELECT * FROM gpu_sessions WHERE id=1").fetchone()
        # A successful provider response completes the reservation made by
        # mark_creating(); only an existing Pod or active lease is a conflict.
        if row and (row["state"] in {"running", "stopping", "stop_failed"}
                    or (row["state"] == "creating" and row["pod_id"])):
            raise RuntimeError("Đã có phiên GPU chưa đóng; không được thuê Pod thứ hai")
        spent = float(row["accrued_usd"]) if row else 0.0
        db.execute("""INSERT INTO gpu_sessions(id,pod_id,state,created_at,started_at,last_accounted_at,
            rate_usd_per_hour,budget_usd,accrued_usd,stop_reason,updated_at)
            VALUES(1,?,'running',?,?,?,?,0,?,NULL,?)
            ON CONFLICT(id) DO UPDATE SET pod_id=excluded.pod_id,state='running',created_at=excluded.created_at,
            started_at=excluded.started_at,last_accounted_at=excluded.last_accounted_at,
            rate_usd_per_hour=excluded.rate_usd_per_hour,budget_usd=0,
            stop_reason=NULL,updated_at=excluded.updated_at""",
            (pod_id, now, now, now, rate, spent, now))
    return ledger_snapshot(path)


def mark_creating(now: float | None = None, *, path: Path = LEDGER_PATH) -> None:
    """Durably reserve the single pilot lease before the provider create call."""
    now = time.time() if now is None else float(now)
    if not math.isfinite(now):
        raise ValueError("Thời điểm tạo lease không hợp lệ")
    with _connect(path) as db:
        row = db.execute("SELECT * FROM gpu_sessions WHERE id=1").fetchone()
        if row and row["state"] in {"creating", "running", "stopping", "stop_failed"}:
            raise RuntimeError("Đã có phiên GPU chưa đóng")
        spent = float(row["accrued_usd"]) if row else 0.0
        db.execute("""INSERT INTO gpu_sessions(id,pod_id,state,created_at,started_at,last_accounted_at,
            rate_usd_per_hour,budget_usd,accrued_usd,stop_reason,updated_at)
            VALUES(1,NULL,'creating',?,NULL,NULL,NULL,0,?,NULL,?)
            ON CONFLICT(id) DO UPDATE SET pod_id=NULL,state='creating',created_at=excluded.created_at,
            started_at=NULL,last_accounted_at=NULL,rate_usd_per_hour=NULL,budget_usd=0,
            accrued_usd=excluded.accrued_usd,stop_reason=NULL,updated_at=excluded.updated_at""", (now, spent, now))


def mark_create_failed(now: float | None = None, *, path: Path = LEDGER_PATH) -> None:
    now = time.time() if now is None else float(now)
    with _connect(path) as db:
        db.execute("UPDATE gpu_sessions SET state='create_failed',stop_reason='provider_create_failed',updated_at=? WHERE id=1 AND state='creating'", (now,))


def record_unpriced_pod_for_cleanup(pod_id: str, now: float | None = None,
                                    *, path: Path = LEDGER_PATH,
                                    rate_usd_per_hour: float | None = None,
                                    reason: str = "provider_price_missing") -> None:
    """Keep a created Pod and any known billable rate visible until deletion."""
    pod_id = str(pod_id).strip()
    if not pod_id or len(pod_id) > 128:
        raise ValueError("RunPod Pod ID không hợp lệ")
    try:
        rate = float(rate_usd_per_hour or 0)
    except (TypeError, ValueError):
        rate = 0
    if not math.isfinite(rate) or rate < 0:
        rate = 0
    now = time.time() if now is None else float(now)
    with _connect(path) as db:
        row = db.execute("SELECT * FROM gpu_sessions WHERE id=1").fetchone()
        if not row or row["state"] != "creating":
            raise RuntimeError("Không còn yêu cầu tạo GPU đang mở")
        db.execute("""UPDATE gpu_sessions SET pod_id=?,state='stop_failed',started_at=?,
            last_accounted_at=?,rate_usd_per_hour=?,budget_usd=0,stop_reason=?,updated_at=? WHERE id=1""",
            (pod_id, now, now, rate, str(reason)[:120], now))


def mark_stopping(now: float | None = None, *, path: Path = LEDGER_PATH) -> str:
    """Reserve an explicit stop while RunPod confirms termination."""
    now = time.time() if now is None else float(now)
    with _connect(path) as db:
        row = db.execute("SELECT pod_id,state FROM gpu_sessions WHERE id=1").fetchone()
        if not row or row["state"] not in {"running", "stop_failed"} or not row["pod_id"]:
            raise RuntimeError("Không có phiên GPU đang chạy để dừng")
        db.execute("UPDATE gpu_sessions SET state='stopping',stop_reason='user_requested',updated_at=? WHERE id=1", (now,))
        return str(row["pod_id"])


def mark_stop_failed(now: float | None = None, *, path: Path = LEDGER_PATH) -> None:
    now = time.time() if now is None else float(now)
    with _connect(path) as db:
        db.execute("UPDATE gpu_sessions SET state='stop_failed',stop_reason='provider_stop_unconfirmed',updated_at=? WHERE id=1 AND state='stopping'", (now,))


def _close_session(reason: str, now: float | None = None, *, path: Path = LEDGER_PATH,
                   account: bool = True) -> None:
    now = time.time() if now is None else float(now)
    with _connect(path) as db:
        row = db.execute("SELECT * FROM gpu_sessions WHERE id=1").fetchone()
        if account and row and row["state"] in {"running", "stopping", "stop_failed"} and row["pod_id"]:
            row = _account_until(db, row, now)
        db.execute("UPDATE gpu_sessions SET state='stopped',pod_id=NULL,stop_reason=?,updated_at=? WHERE id=1", (reason, now))


def stop_lease_confirmed(reason: str = "user_requested", now: float | None = None,
                         *, path: Path = LEDGER_PATH) -> None:
    """Close a lease only after the provider has confirmed Pod termination."""
    _close_session(reason, now, path=path)


def watchdog_tick(get_pod: Callable[[str], dict | None], delete_pod: Callable[[str], Any],
                  now: float | None = None, *, path: Path = LEDGER_PATH) -> dict[str, Any]:
    """Account only provider-confirmed running time and reconcile stopped Pods.

    On provider errors this leaves the lease active and retries on the next
    tick. A provider-reported stopped/missing Pod closes the lease so queued
    work can provision a new Pod; it is never restarted or deleted here.
    """
    now = time.time() if now is None else float(now)
    if not math.isfinite(now):
        raise ValueError("Thời điểm watchdog không hợp lệ")
    with _connect(path) as db:
        row = db.execute("SELECT * FROM gpu_sessions WHERE id=1").fetchone()
        if not row or row["state"] not in {"running", "stopping", "stop_failed"} or not row["pod_id"]:
            return ledger_snapshot(path)
        pod_id = str(row["pod_id"])
        lease_state = str(row["state"])
        should_stop = row["state"] in {"stopping", "stop_failed"}
    try:
        provider_pod = get_pod(pod_id)
        if provider_pod is None:
            _close_session("provider_reports_missing", now, path=path, account=False)
        else:
            from backlot.runpod_client import pod_lifecycle_status
            status = pod_lifecycle_status(provider_pod)
            runtime = provider_pod.get("runtime") if isinstance(provider_pod.get("runtime"), dict) else {}
            runtime_status = str(runtime.get("status") or "").strip().upper()
            stopped = status in {"EXITED", "TERMINATED", "STOPPED"} or runtime_status in {"EXITED", "TERMINATED", "STOPPED"}
            running = status == "RUNNING" and not stopped
            if stopped:
                _close_session(f"provider_reports_{(runtime_status or status).lower()}", now, path=path, account=False)
            elif running:
                with _connect(path) as db:
                    row = db.execute("SELECT * FROM gpu_sessions WHERE id=1").fetchone()
                    if row and row["pod_id"] == pod_id:
                        _account_until(db, row, now)
            else:
                # A Pod still booting is not billable. Advance the cursor so
                # its startup delay is not charged at the next running tick.
                with _connect(path) as db:
                    db.execute("UPDATE gpu_sessions SET last_accounted_at=?,updated_at=? WHERE id=1 AND pod_id=?",
                               (now, now, pod_id))
        if provider_pod is not None and should_stop and ledger_snapshot(path)["state"] != "stopped":
            with _connect(path) as db:
                db.execute("UPDATE gpu_sessions SET state='stopping',updated_at=? WHERE id=1 AND pod_id=?", (now, pod_id))
            deleted = delete_pod(pod_id)
            if deleted is False or (isinstance(deleted, dict) and deleted.get("confirmed") is False):
                raise RuntimeError("RunPod chưa xác nhận đã dừng Pod")
            _close_session("stop_confirmed", now, path=path)
    except Exception:
        with _connect(path) as db:
            # A transient failure while checking an active Pod must never turn
            # into an implicit stop request on the next watchdog tick.
            if should_stop:
                db.execute("UPDATE gpu_sessions SET state='stop_failed',stop_reason='provider_stop_unconfirmed',updated_at=? WHERE id=1 AND pod_id=?", (now, pod_id))
            else:
                db.execute("UPDATE gpu_sessions SET state=?,updated_at=? WHERE id=1 AND pod_id=?", (lease_state, now, pod_id))
        raise
    return ledger_snapshot(path)


def watchdog_loop(get_pod: Callable[[str], dict | None], delete_pod: Callable[[str], Any],
                  sleep: Callable[[float], Any] = time.sleep, *, max_ticks: int | None = None,
                  path: Path = LEDGER_PATH) -> None:
    """Run watchdog continuously; max_ticks exists for deterministic tests."""
    ticks = 0
    while max_ticks is None or ticks < max_ticks:
        snap = ledger_snapshot(path)
        if snap["state"] in {"running", "stopping", "stop_failed"}:
            try:
                watchdog_tick(get_pod, delete_pod, path=path)
            except Exception:
                # Keep the loop alive; an unconfirmed stop is retried next tick.
                pass
        sleep(POLL_SECONDS)
        ticks += 1
