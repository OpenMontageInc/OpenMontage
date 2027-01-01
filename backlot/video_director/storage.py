"""SQLite storage for Video Director jobs (Backlot database).

Job records use the schema defined in VIDEO_DIRECTOR_SPEC.md:
id, user_id, format, brief, status, progress, stage, output_path,
error, settings (JSON), created_at, updated_at.

Jobs live in the SAME database that Backlot uses for its own jobs
(``jobs.sqlite3``) so the system keeps a single data store.

Output files are written to
``/opt/openmontage/backlot/video_director_outputs/{user_id}/{job_id}.mp4``.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
import sys
from pathlib import Path

from backlot.state import REPO_ROOT

_DB_PATH = REPO_ROOT / ".backlot" / "state" / "jobs.sqlite3"
_OUTPUT_ROOT = Path("/opt/openmontage/backlot/video_director_outputs")


@contextmanager
def connect():
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _DB_PATH.parent.chmod(0o700)
    db = sqlite3.connect(str(_DB_PATH), timeout=15)
    db.row_factory = sqlite3.Row
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS video_director_jobs (
          id TEXT PRIMARY KEY,
          user_id TEXT NOT NULL,
          format TEXT NOT NULL,
          brief TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'queued',
          progress REAL NOT NULL DEFAULT 0,
          stage TEXT,
          output_path TEXT,
          error TEXT,
          message TEXT NOT NULL DEFAULT '',
          settings TEXT,
          created_at INTEGER NOT NULL,
          updated_at INTEGER NOT NULL
        )
        """
    )
    columns = {row[1] for row in db.execute("PRAGMA table_info(video_director_jobs)").fetchall()}
    if "message" not in columns:
        try:
            db.execute("ALTER TABLE video_director_jobs ADD COLUMN message TEXT NOT NULL DEFAULT ''")
        except sqlite3.OperationalError:
            columns = {row[1] for row in db.execute("PRAGMA table_info(video_director_jobs)").fetchall()}
            if "message" not in columns:
                raise
    try:
        _DB_PATH.chmod(0o600)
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


def _now() -> int:
    return int(time.time())


def create_job(user_id: str, format: str, brief: str, settings: dict) -> dict:
    job_id = uuid.uuid4().hex
    now = _now()
    with connect() as db:
        db.execute(
            "INSERT INTO video_director_jobs "
            "(id, user_id, format, brief, status, progress, stage, settings, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 'queued', 0.0, ?, ?, ?, ?)",
            (job_id, user_id, format, brief, None, json.dumps(settings, ensure_ascii=False), now, now),
        )
    return get_job(job_id)


def get_job(job_id: str) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT * FROM video_director_jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    try:
        item["settings"] = json.loads(item["settings"]) if item.get("settings") else {}
    except Exception:
        item["settings"] = {}
    return item


def list_jobs(user_id: str, limit: int = 20) -> list[dict]:
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM video_director_jobs WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        try:
            item["settings"] = json.loads(item["settings"]) if item.get("settings") else {}
        except Exception:
            item["settings"] = {}
        out.append(item)
    return out


def update_job(job_id: str, **fields) -> None:
    """Update mutable fields. Allowed keys: status, progress, stage, output_path, error, settings."""
    allowed = {"status", "progress", "stage", "output_path", "error", "settings", "message"}
    pairs = [(key, value) for key, value in fields.items() if key in allowed]
    if not pairs:
        return
    pairs.append(("updated_at", _now()))
    sql = (
        "UPDATE video_director_jobs SET "
        + ",".join(f"{key}=?" for key, _ in pairs)
        + " WHERE id=?"
    )
    with connect() as db:
        db.execute(sql, [v for _, v in pairs] + [job_id])
        db.commit()


def output_path_for(user_id: str, job_id: str) -> Path:
    """Return the output MP4 path for a job and ensure its directory exists."""
    out_dir = Path("/opt/openmontage/backlot/video_director_outputs") / str(user_id)
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    out_dir.chmod(0o700)
    return out_dir / f"{job_id}.mp4"

# Module alias so `from ...storage import storage` resolves to the module itself.
storage = sys.modules[__name__]
