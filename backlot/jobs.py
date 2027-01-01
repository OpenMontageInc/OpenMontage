"""Small persistent SQLite job queue for Backlot productions."""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from backlot.state import REPO_ROOT

DB_PATH = REPO_ROOT / ".backlot" / "state" / "jobs.sqlite3"


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    DB_PATH.parent.chmod(0o700)
    db = sqlite3.connect(DB_PATH, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
      id TEXT PRIMARY KEY, owner TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL,
      progress INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '',
      payload TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
      pid INTEGER, log_path TEXT, attempts INTEGER NOT NULL DEFAULT 0,
      error TEXT, result_project TEXT, retries INTEGER NOT NULL DEFAULT 0
    )""")
    columns = {row[1] for row in db.execute("PRAGMA table_info(jobs)").fetchall()}
    if "retries" not in columns:
        db.execute("ALTER TABLE jobs ADD COLUMN retries INTEGER NOT NULL DEFAULT 0")
    db.execute("""CREATE TABLE IF NOT EXISTS gpu_queue_control (
      id INTEGER PRIMARY KEY CHECK(id=1), postpone_until REAL NOT NULL DEFAULT 0,
      force_start INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL
    )""")
    db.execute("INSERT OR IGNORE INTO gpu_queue_control(id,updated) VALUES(1,?)", (time.time(),))
    try:
        DB_PATH.chmod(0o600)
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


def create(owner: str, payload: dict) -> dict:
    job_id = uuid.uuid4().hex
    now = time.time()
    with connect() as db:
        db.execute("INSERT INTO jobs(id,owner,status,stage,message,payload,created,updated) VALUES(?,?,?,?,?,?,?,?)",
                   (job_id, owner, "queued", "queued", "Đang chờ trong hàng đợi", json.dumps(payload, ensure_ascii=False), now, now))
    return get(job_id)


def find_by_client_request_id(owner: str, request_id: str, *, job_type: str) -> dict | None:
    """Return a prior idempotent submission for the same owner and job kind."""
    with connect() as db:
        row = db.execute(
            "SELECT * FROM jobs WHERE owner=? AND json_extract(payload,'$.job_type')=? "
            "AND json_extract(payload,'$.client_request_id')=? ORDER BY created DESC LIMIT 1",
            (owner, job_type, request_id),
        ).fetchone()
    return _public(row) if row else None


def get(job_id: str):
    with connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return _public(row) if row else None


def get_internal(job_id: str):
    with connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["payload"] = json.loads(item["payload"])
    return item


def list_for(owner: str | None = None, limit: int = 100) -> list[dict]:
    with connect() as db:
        if owner:
            rows = db.execute("SELECT * FROM jobs WHERE owner=? ORDER BY created DESC LIMIT ?", (owner, limit)).fetchall()
        else:
            rows = db.execute("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    return [_public(row) for row in rows]



def _admin_queue_value(value, key: str = ""):
    """Preserve submitted queue settings for admins while masking credentials and file bytes."""
    normalized = str(key).lower().replace("-", "_")
    if (normalized in {"api_key", "keys", "token", "secret", "password", "authorization", "cookie", "auth", "credential", "credentials"}
            or normalized.endswith(("_api_key", "_token", "_secret", "_password", "_credential", "_credentials"))):
        return "[credential hidden]"
    if isinstance(value, dict):
        return {str(child_key): _admin_queue_value(child, str(child_key))
                for child_key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [_admin_queue_value(child) for child in value]
    if isinstance(value, str):
        if value.lower().startswith("bearer "):
            return "[credential hidden]"
        if normalized in {"base64", "bytes", "file_bytes", "raw_payload"}:
            return {"binary_data": True, "encoded_characters": len(value)}
        if value.startswith("data:") and ";base64," in value[:160]:
            header, encoded = value.split(",", 1)
            return {"binary_data": True, "mime_type": header[5:].split(";", 1)[0],
                    "encoded_characters": len(encoded)}
    return value


def list_wan2gp_admin(limit: int = 100) -> list[dict]:
    """Return active direct Wan2GP jobs with complete prompts and settings for admins."""
    with connect() as db:
        rows = db.execute(
            "SELECT id,status,stage,progress,message,payload,created,updated FROM jobs "
            "WHERE json_extract(payload,'$.job_type')='wan2gp_direct' "
            "AND status IN ('queued','running','processing','starting') "
            "ORDER BY created LIMIT ?",
            (max(1, min(int(limit), 250)),),
        ).fetchall()
    items = []
    for row in rows:
        item = {key: row[key] for key in ("id", "status", "stage", "progress", "message", "created", "updated")}
        item["settings"] = _admin_queue_value(json.loads(row["payload"]))
        items.append(item)
    return items

def next_queued(*, allow_gpu: bool = True):
    # Direct Wan2GP jobs are claimed by their dedicated runner
    # (next_queued_wan2gp), never here: pipeline jobs occupy this loop for
    # their whole subprocess run, and an agent waiting on a queued scene
    # generation would deadlock against it.
    def _claimable(candidate: dict) -> bool:
        payload = json.loads(candidate["payload"])
        if payload.get("job_type") == "wan2gp_direct":
            return False
        return allow_gpu or payload.get("processing_mode") != "gpu"

    with connect() as db:
        rows = db.execute("SELECT id,payload FROM jobs WHERE status='queued' ORDER BY created LIMIT 100").fetchall()
        row = next((candidate for candidate in rows if _claimable(candidate)), None)
        if row:
            db.execute("UPDATE jobs SET status='running',stage='starting',progress=1,message='Worker đang khởi động',updated=?,attempts=attempts+1 WHERE id=? AND status='queued'", (time.time(), row['id']))
            claimed = db.execute("SELECT status FROM jobs WHERE id=?", (row['id'],)).fetchone()
            return row['id'] if claimed and claimed["status"] == "running" else None
    return None


def next_queued_wan2gp():
    """Claim the oldest queued direct Wan2GP job for its dedicated runner."""
    with connect() as db:
        rows = db.execute(
            "SELECT id FROM jobs WHERE status='queued' "
            "AND json_extract(payload, '$.job_type') = 'wan2gp_direct' "
            "ORDER BY created LIMIT 100"
        ).fetchall()
        for candidate in rows:
            db.execute(
                "UPDATE jobs SET status='running',stage='starting',progress=1,"
                "message='Worker đang khởi động',updated=?,attempts=attempts+1 "
                "WHERE id=? AND status='queued'",
                (time.time(), candidate['id']),
            )
            claimed = db.execute("SELECT status FROM jobs WHERE id=?", (candidate['id'],)).fetchone()
            if claimed and claimed["status"] == "running":
                return candidate['id']
        return None


def count_queued_wan2gp() -> int:
    with connect() as db:
        row = db.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE status='queued' "
            "AND json_extract(payload, '$.job_type') = 'wan2gp_direct'"
        ).fetchone()
    return int(row["n"] or 0)


def gpu_queue_status(*, now: float | None = None, threshold: int = 20, max_wait_seconds: int = 86400) -> dict:
    now = time.time() if now is None else float(now)
    with connect() as db:
        queued = db.execute(
            "SELECT id,created FROM jobs WHERE status='queued' AND json_extract(payload,'$.processing_mode')='gpu' ORDER BY created"
        ).fetchall()
        running = db.execute(
            "SELECT COUNT(*) AS count FROM jobs WHERE status='running' AND json_extract(payload,'$.processing_mode')='gpu'"
        ).fetchone()
        control = db.execute("SELECT postpone_until,force_start,updated FROM gpu_queue_control WHERE id=1").fetchone()
    count = len(queued)
    oldest = float(queued[0]["created"]) if queued else None
    age_deadline = (oldest + max_wait_seconds) if oldest is not None else None
    postponed_until = float(control["postpone_until"] or 0) if control else 0
    forced = bool(control and control["force_start"])
    # Policy (2026-12-12): queued jobs NEVER auto-provision a GPU pod.
    # Reaching a queue-size threshold or waiting past a deadline no longer
    # starts anything. A pod starts only on an explicit manual request:
    # the admin "Chạy ngay hàng đợi" button, or a customer confirming
    # "mở Pod ngay" on submit (dispatch_now -> force_start). The threshold
    # and age fields above are kept for visibility only.
    return {
        "queued": count, "running": int(running["count"] or 0),
        "threshold": threshold, "oldest_created_at": oldest,
        "age_deadline": age_deadline, "postponed_until": postponed_until or None,
        "force_start": forced, "should_start": bool(count and forced),
        "trigger": "manual" if forced else None,
        "updated_at": float(control["updated"]) if control else now,
    }


def gpu_queue_jobs(limit: int = 100) -> list[dict]:
    with connect() as db:
        rows = db.execute(
            "SELECT id,status,stage,progress,message,payload,created,updated FROM jobs "
            "WHERE status='queued' AND json_extract(payload,'$.processing_mode')='gpu' ORDER BY created LIMIT ?",
            (max(1, min(int(limit), 250)),),
        ).fetchall()
    items = []
    for row in rows:
        payload = json.loads(row["payload"])
        options = payload.get("options") if isinstance(payload.get("options"), dict) else {}
        items.append({"id": row["id"], "status": row["status"], "stage": row["stage"],
                      "progress": row["progress"], "message": row["message"],
                      "pipeline": payload.get("pipeline", ""), "visual_style": options.get("visual_style", ""),
                      "job_type": payload.get("job_type", "pipeline"),
                      "model_type": payload.get("model_type", ""),
                      "created": row["created"], "updated": row["updated"]})
    return items


def gpu_running_jobs(limit: int = 100) -> list[dict]:
    """Return minimal safe status for GPU jobs currently executing."""
    with connect() as db:
        rows = db.execute(
            "SELECT id,status,stage,progress,message,payload,created,updated FROM jobs "
            "WHERE status='running' AND json_extract(payload,'$.processing_mode')='gpu' "
            "ORDER BY created LIMIT ?",
            (max(1, min(int(limit), 250)),),
        ).fetchall()
    items = []
    for row in rows:
        payload = json.loads(row["payload"])
        items.append({"id": row["id"], "status": row["status"], "stage": row["stage"],
                      "progress": row["progress"], "message": row["message"],
                      "job_type": payload.get("job_type", "pipeline"),
                      "model_type": payload.get("model_type", ""),
                      "created": row["created"], "updated": row["updated"]})
    return items


def tag_wan2gp_jobs_for_pod(pod_id: str) -> list[dict]:
    """Bind queued direct Wan2GP jobs to the RunPod lease that will execute them."""
    pod_id = str(pod_id).strip()
    if not pod_id:
        return []
    with connect() as db:
        rows = db.execute(
            "SELECT id,payload FROM jobs WHERE status='queued' "
            "AND json_extract(payload,'$.job_type')='wan2gp_direct' "
            "AND json_extract(payload,'$.processing_mode')='gpu' ORDER BY created"
        ).fetchall()
        tagged = []
        for row in rows:
            payload = json.loads(row["payload"])
            payload["runpod_pod_id"] = pod_id
            db.execute("UPDATE jobs SET payload=?,updated=? WHERE id=?",
                       (json.dumps(payload, ensure_ascii=False), time.time(), row["id"]))
            tagged.append({"id": row["id"], "model_type": payload.get("model_type", "")})
    return tagged


def wan2gp_jobs_for_pod(pod_id: str) -> list[dict]:
    """List private log handles for direct Wan2GP jobs executed on a Pod."""
    with connect() as db:
        rows = db.execute(
            "SELECT id,payload,status FROM jobs WHERE json_extract(payload,'$.job_type')='wan2gp_direct' "
            "AND json_extract(payload,'$.runpod_pod_id')=? ORDER BY created",
            (str(pod_id),),
        ).fetchall()
    return [{"id": row["id"], "model_type": json.loads(row["payload"]).get("model_type", ""),
             "status": row["status"]} for row in rows]


def postpone_gpu_queue(*, hours: int = 24, now: float | None = None) -> dict:
    now = time.time() if now is None else float(now)
    delay = max(1, min(int(hours), 168)) * 3600
    with connect() as db:
        control = db.execute("SELECT postpone_until FROM gpu_queue_control WHERE id=1").fetchone()
        oldest = db.execute(
            "SELECT MIN(created) AS created FROM jobs "
            "WHERE status='queued' AND json_extract(payload,'$.processing_mode')='gpu'"
        ).fetchone()
        due_at = float(oldest["created"]) + 86400 if oldest and oldest["created"] is not None else now
        current_deadline = max(now, due_at, float(control["postpone_until"] or 0) if control else 0)
        until = current_deadline + delay
        db.execute("UPDATE gpu_queue_control SET postpone_until=?,updated=? WHERE id=1", (until, now))
    return gpu_queue_status(now=now)


def request_gpu_queue_start(*, now: float | None = None) -> dict:
    now = time.time() if now is None else float(now)
    with connect() as db:
        db.execute("UPDATE gpu_queue_control SET force_start=1,updated=? WHERE id=1", (now,))
    return gpu_queue_status(now=now)


def clear_gpu_queue_start_request(*, now: float | None = None) -> None:
    now = time.time() if now is None else float(now)
    with connect() as db:
        db.execute("UPDATE gpu_queue_control SET force_start=0,postpone_until=0,updated=? WHERE id=1", (now,))


def update(job_id: str, **fields) -> None:
    allowed = {"status", "stage", "progress", "message", "pid", "log_path", "error", "result_project"}
    pairs = [(key, value) for key, value in fields.items() if key in allowed]
    if not pairs:
        return
    pairs.append(("updated", time.time()))
    sql = ",".join(f"{key}=?" for key, _ in pairs)
    with connect() as db:
        db.execute(f"UPDATE jobs SET {sql} WHERE id=?", [v for _, v in pairs] + [job_id])


def update_payload(job_id: str, payload: dict) -> None:
    """Persist non-secret workflow metadata without exposing it in public APIs."""
    with connect() as db:
        db.execute("UPDATE jobs SET payload=?,updated=? WHERE id=?",
                   (json.dumps(payload, ensure_ascii=False), time.time(), job_id))


def requeue_review(job_id: str, owner: str, payload: dict, project_id: str) -> bool:
    """Resume a job after a real project checkpoint was reviewed."""
    with connect() as db:
        cur = db.execute(
            "UPDATE jobs SET status='queued',stage='queued',progress=0,message='Đã duyệt; đang xếp hàng chạy bước tiếp theo',error=NULL,pid=NULL,payload=?,result_project=?,updated=? WHERE id=? AND owner=? AND status IN ('awaiting_review','failed','completed')",
            (json.dumps(payload, ensure_ascii=False), project_id, time.time(), job_id, owner),
        )
        return cur.rowcount == 1


def requeue(job_id: str, owner: str) -> bool:
    with connect() as db:
        cur = db.execute("UPDATE jobs SET status='queued',stage='queued',progress=0,message='Đã đưa lại vào hàng đợi',error=NULL,pid=NULL,retries=retries+1,updated=? WHERE id=? AND owner=? AND status IN ('failed','cancelled') AND retries<4", (time.time(), job_id, owner))
        return cur.rowcount == 1


def count_active(owner: str) -> int:
    with connect() as db:
        row = db.execute("SELECT COUNT(*) n FROM jobs WHERE owner=? AND status IN ('queued','running','paused','cancel_requested','awaiting_review')", (owner,)).fetchone()
    return int(row["n"])


def owned_projects(owner: str) -> set[str]:
    with connect() as db:
        rows = db.execute("SELECT result_project FROM jobs WHERE owner=? AND result_project IS NOT NULL", (owner,)).fetchall()
    return {str(row["result_project"]) for row in rows}


def recover_interrupted() -> None:
    """Mark jobs cut off by a server restart as failed and retryable."""
    with connect() as db:
        db.execute("UPDATE jobs SET status='failed',stage='interrupted',message='Backlot restarted while this job was active; re-submit API-key jobs because keys are held only temporarily in memory',error='worker_interrupted',pid=NULL,updated=? WHERE status IN ('running','paused','cancel_requested')", (time.time(),))


def _public(row) -> dict:
    item = dict(row)
    try:
        item["settings"] = json.loads(item.pop("payload"))
    except Exception:
        item["settings"] = {}
        item.pop("payload", None)
    # Never expose owner identifiers, prompt text, or secrets in list/status APIs.
    item.pop("owner", None)
    item.pop("pid", None)
    item.pop("log_path", None)
    item.pop("error", None)  # raw process errors/logs may contain private data
    if isinstance(item.get("settings"), dict):
        item["settings"].pop("prompt", None)
        item["settings"].pop("api_key", None)
        item["settings"].pop("keys", None)
        options = item["settings"].get("options")
        if isinstance(options, dict) and isinstance(options.get("files"), list):
            options["files"] = [{key: file.get(key) for key in ("name", "size", "type") if key in file}
                                 for file in options["files"] if isinstance(file, dict)]
    return item
