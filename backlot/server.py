"""Backlot server — FastAPI app: board state API, SSE change feed, media.

The watcher observes ``projects/`` with watchfiles; on any change it bumps a
per-project version and wakes SSE subscribers, who tell the browser to
refetch state. The server never writes to project directories.
"""

from __future__ import annotations

import asyncio
import json
import hashlib
import hmac
import logging
import os
import re
import signal
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit
from urllib.error import HTTPError
from urllib.request import Request as UrlRequest, urlopen
import unicodedata
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, UploadFile, File
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from backlot import jobs as job_store
from backlot import gpu_profiles
from backlot import gpu_sessions
from backlot import runpod_readiness
from backlot.runpod_client import RunPodClient, pod_hourly_cost, pod_lifecycle_status
from backlot import user_secrets
from backlot.openchatcut_adapter import OpenChatCutImportError, convert_project
from schemas.artifacts import validate_artifact
from backlot.video_director.storage import storage
from backlot.video_director.runner import run_job

from backlot.state import PROJECTS_DIR, REPO_ROOT, _probe_duration_seconds, list_projects, load_board_state, summarize_project
from lib.pipeline_loader import load_pipeline_readonly

UI_DIR = Path(__file__).resolve().parent / "ui"
THUMB_CACHE_DIR = REPO_ROOT / ".backlot" / "thumbs"
THUMB_WIDTHS = (320, 640, 960)

# Paths inside a project whose changes are pure noise for the board.
_IGNORE_PARTS = {"node_modules", ".git", "__pycache__", ".cache"}

SSE_HEARTBEAT_SECONDS = 15
OLLAMA_URL = os.environ.get("OPENMONTAGE_OLLAMA_URL", "http://127.0.0.1:11434")
QWEN_LOCAL_MODEL = os.environ.get("OPENMONTAGE_QWEN_LOCAL_MODEL", "qwen3.5:4b")
AUTH_ME_URL = os.environ.get("BAO_AUTH_ME_URL", "https://taovideoai-api.bao-trangia012.workers.dev/api/auth/me")
# Internal loopback token handed only to isolated pipeline-agent subprocesses
# (same trust level as the WANGP_API_TOKEN they already receive) so an agent
# can submit scene media into the shared Wan2GP queue as wan2gp_direct jobs
# instead of calling the Pod directly. Stable when BACKLOT_INTERNAL_TOKEN is
# set in the env file; generated per-process otherwise (agent env is rebuilt
# per job from this process, so either way stays consistent).
_INTERNAL_TOKEN = os.environ.get("BACKLOT_INTERNAL_TOKEN", "").strip() or secrets.token_hex(32)
os.environ["BACKLOT_INTERNAL_TOKEN"] = _INTERNAL_TOKEN
# Local VieNeu CPU runtime on this VPS (vieneu-tts.service, port 7864),
# captured at import time from the systemd EnvironmentFile. The GPU
# binding refresh swaps VIENEU_API_BASE_URL to a Pod URL while a lease is
# running; without this snapshot, clearing the GPU binding used to delete
# the local runtime URL from the process env entirely (voice selection
# then silently produced no narration).
_VIENEU_LOCAL_BASE_URL = (os.environ.get("VIENEU_API_BASE_URL") or "http://127.0.0.1:7864").strip().rstrip("/")
_VIENEU_WORKER_BASE_URL = "https://taovideoai-api.bao-trangia012.workers.dev/api/vieneu/v1"
# Jobs that use a customer's private clone voice must go through this
# Backlot gateway (same process, loopback) so public names resolve to
# "<owner>__<name>" server-side; calling VieNeu directly cannot.
_VIENEU_GATEWAY_LOCAL_BASE_URL = "http://127.0.0.1:4750/api/vieneu/v1"
# Shared TTS cache (narration WAVs keyed by voice+model+text hash). The
# server creates it 0o1777 so per-job agent users can share hits; short
# VPS jobs re-speak identical intro lines across runs.
_TTS_CACHE_DIR = REPO_ROOT / ".backlot" / "tts-cache"
# Shared faster-whisper model cache (HF_HOME) so per-job agent users do
# not re-download the base model for every transcription.
_WHISPER_CACHE_DIR = REPO_ROOT / ".backlot" / "whisper-cache"
# Shared Playwright browser builds for per-job agent users (character rig
# MP4 rendering); per-job HOME dirs cannot see the root user's cache.
_PLAYWRIGHT_BROWSERS_DIR = REPO_ROOT / ".backlot" / "ms-playwright"
# Enrolled clone reference clips (3-8s). VieNeu keeps enrolled voices
# only in its process memory, so the gateway stores the clip here and
# re-enrolls on demand after a VieNeu restart.
_VOICE_CLIPS_DIR = REPO_ROOT / ".backlot" / "voice-clips"
_VOICE_PROVIDER_SLUGS = {"vieneu", "vieneu_tts", "vieneu-tts"}


def _voice_selection(options: dict | None) -> dict:
    """Normalise the UI voice choices carried in job options.

    ``voice`` is the provider slug ('vieneu'); ``tts_voice`` is the
    concrete VieNeu preset/clone name; ``tts_voice2`` is the optional
    second host for podcast-style alternating narration; ``tts_speed``
    (or ``speed``) is clamped to the slider range 0.5-2.0. Before this,
    tts_voice was stored on the job but never sent to the runner, so
    picking a named voice in the UI silently kept the default voice.
    """
    opts = options or {}

    def _text(*keys: str) -> str:
        for key in keys:
            value = str(opts.get(key) or "").strip()
            if value:
                return value
        return ""

    slug = _text("voice").lower()
    preset = _text("tts_voice", "ttsVoice")
    if preset.lower() in _VOICE_PROVIDER_SLUGS:
        preset = ""
    voice2 = _text("tts_voice2", "voice2", "ttsVoice2")
    if voice2.lower() in _VOICE_PROVIDER_SLUGS:
        voice2 = ""
    speed = 1.0
    raw_speed = opts.get("tts_speed", opts.get("speed"))
    try:
        parsed = float(raw_speed) if raw_speed not in (None, "") else 1.0
        speed = parsed if 0.5 <= parsed <= 2.0 else 1.0
    except (TypeError, ValueError):
        speed = 1.0
    return {"slug": slug, "preset": preset, "voice2": voice2, "speed": speed}
def _valid_voice_name(name: str) -> bool:
    """Mirror VieNeu's own rule: 1-64 chars, starts alphanumeric, then
    letters/digits/spaces/dots/dashes/underscores (no path separators)."""
    if not (1 <= len(name) <= 64):
        return False
    if not name[0].isalnum():
        return False
    return all(ch.isalnum() or ch in " ._-" for ch in name)


_CLIP_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}


def _voice_clips() -> dict[str, Path]:
    clips: dict[str, Path] = {}
    try:
        if _VOICE_CLIPS_DIR.is_dir():
            for path in sorted(_VOICE_CLIPS_DIR.iterdir()):
                if path.is_file() and path.suffix.lower() in _CLIP_EXTS:
                    clips[path.stem] = path
    except OSError:
        pass
    return clips


def _check_vieneu_gateway_token(request) -> None:
    expected = (os.environ.get("VIENEU_BACKLOT_TOKEN") or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="VieNeu gateway chưa được cấu hình")
    supplied = (request.headers.get("x-vieneu-gateway-token") or "").strip()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Gateway token không hợp lệ")


# Clone voices are private per Bao Studio account. The Worker sends the
# authenticated user id in X-VieNeu-Owner (only the Worker holds the
# gateway token, so the header is trusted). On disk and inside VieNeu a
# clone is named "<owner>__<public name>"; customers only ever see and
# send the public name, so two customers may use the same voice name
# without colliding, and nobody can use another customer's clone.
_OWNER_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _gateway_owner(request) -> str:
    raw = str(request.headers.get("x-vieneu-owner") or "").strip()
    return raw if _OWNER_RE.match(raw) else ""


def _clip_server_name(owner: str, public_name: str) -> str:
    return f"{owner}__{public_name}" if owner else public_name


def _clip_public_name(stem: str) -> tuple[str, str]:
    """(owner, public name) for a stored clip stem."""
    if "__" in stem:
        owner_part, _, rest = stem.partition("__")
        if rest and _OWNER_RE.match(owner_part):
            return owner_part, rest
    return "", stem


def _voice_belongs_to_other(stem_owner: str, current_owner: str) -> bool:
    return current_owner != "" and stem_owner != current_owner


def _vieneu_target() -> tuple[str, str, bool]:
    """(base_url, api_key, is_gpu) for the bound VieNeu server."""
    gpu_url = (os.environ.get("MONTAGE_GPU_RENDER_URL") or "").strip().rstrip("/")
    if gpu_url:
        return gpu_url, (os.environ.get("MONTAGE_GPU_RENDER_TOKEN") or "").strip(), True
    base_url = (os.environ.get("VIENEU_API_BASE_URL") or _VIENEU_LOCAL_BASE_URL).strip().rstrip("/")
    if base_url.endswith("/v1"):
        base_url = base_url[:-3]
    return base_url, "", False


def _multipart_body(fields: dict[str, str], files: dict[str, tuple[str, bytes]]) -> tuple[bytes, str]:
    boundary = "----BaoVoiceClip" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for key, value in fields.items():
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode("utf-8")
        )
    for key, (filename, data) in files.items():
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"; '
                f'filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'
            ).encode("utf-8")
            + data
            + b"\r\n"
        )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _vieneu_voice_names(base_url: str) -> set[str]:
    try:
        with urlopen(UrlRequest(f"{base_url}/v1/voices", headers={"Accept": "application/json"}), timeout=30) as response:
            data = json.loads(response.read().decode("utf-8", errors="replace"))
    except Exception:
        return set()
    names: set[str] = set()
    for voice in data.get("data", []) if isinstance(data, dict) else []:
        if isinstance(voice, dict):
            for key in ("id", "name"):
                if voice.get(key):
                    names.add(str(voice[key]))
            for alias in voice.get("aliases") or []:
                names.add(str(alias))
    return names


def _vieneu_voice_fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "")
    stripped = "".join(char for char in decomposed if not unicodedata.combining(char))
    stripped = stripped.replace("đ", "d").replace("Đ", "D")
    stripped = stripped.replace("-", " ").replace("_", " ")
    return " ".join(stripped.lower().split())


def _normalize_vieneu_voice(voice: str, base_url: str) -> str:
    """Map a requested VieNeu voice to the engine's canonical spelling.

    iOS clients and LLMs often emit Vietnamese voice names in decomposed
    (NFD) form or as ASCII slugs ("hai-dang"); the engine matches voice
    names byte-exactly and 400s otherwise. NFC-normalize first, then fall
    back to a unique diacritic/case-insensitive match against the live
    voice list. Unknown names pass through so the engine's clear
    "unknown voice" 400 still surfaces.
    """
    cleaned = unicodedata.normalize("NFC", (voice or "").strip())
    if not cleaned:
        return cleaned
    names = _vieneu_voice_names(base_url)
    if cleaned in names:
        return cleaned
    folded = _vieneu_voice_fold(cleaned)
    matches = [name for name in names if _vieneu_voice_fold(name) == folded]
    return matches[0] if len(matches) == 1 else cleaned


def _ensure_clone_enrolled(voice: str, base_url: str) -> bool:
    """Re-enroll a stored clone clip when VieNeu has forgotten it.

    VieNeu keeps POST /v1/voices enrollments in process memory only, so
    every gateway restart (or VieNeu restart) loses clone voices. The
    gateway stores the reference clip and re-enrolls on first use.
    """
    clip = _voice_clips().get(voice)
    if clip is None:
        return False
    if voice in _vieneu_voice_names(base_url):
        return True
    try:
        body, content_type = _multipart_body(
            {"name": voice, "description": "clone"},
            {"file": (clip.name, clip.read_bytes())},
        )
        request = UrlRequest(
            f"{base_url}/v1/voices",
            data=body,
            headers={"Content-Type": content_type},
            method="POST",
        )
        with urlopen(request, timeout=180) as response:
            response.read()
        print(f"VieNeu gateway: re-enrolled clone voice '{voice}' from stored clip", flush=True)
        return True
    except Exception as exc:
        print(f"VieNeu gateway: re-enroll clone '{voice}' failed: {type(exc).__name__}: {exc}", flush=True)
        return False


_BACKLOT_PUBLIC_ORIGINS = {
    origin.strip().rstrip("/").lower()
    for origin in os.environ.get("BACKLOT_PUBLIC_ORIGINS", "https://montage.baobaooo.com").split(",")
    if origin.strip()
}
_WANGP_STATIC_CATALOG = REPO_ROOT / "public" / "data" / "wangp-static-catalog.json"
# WanGP's model metadata contains a small set of image/edit pipelines that
# internally use video tensors but return an image (or an image matte). Keep
# the public API's output contract aligned with the actual downloadable file.
_WANGP_OUTPUT_OVERRIDES = {
    "chrono_edit": ["image"],
    "chrono_edit_distill": ["image"],
    "fibo2_dev": ["image"],
    "fibo2_edit_turbo": ["image"],
    "fibo2_rmbg3": ["image"],
    "minimax_h3_image": ["image"],
    "minimax_h3_image_pruned": ["image"],
    "minimax_p_h3_image": ["image"],
    "sensenova_u1_6_8b_mot": ["image"],
}


def _normalize_wangp_model(model: dict) -> dict:
    """Normalize public output types without mutating the catalog snapshot."""
    normalized = dict(model)
    model_type = str(normalized.get("model_type") or "")
    override = _WANGP_OUTPUT_OVERRIDES.get(model_type)
    if override:
        normalized["outputs"] = list(override)
        metadata = normalized.get("metadata")
        if isinstance(metadata, dict):
            normalized["metadata"] = {**metadata, "main_output": list(override), "outputs": list(override)}
    return normalized
_job_wakeup: asyncio.Event | None = None
_gpu_queue_wakeup: asyncio.Event | None = None
_gpu_worker_ready_pods: set[str] = set()
_gpu_worker_health_failures: dict[str, int] = {}
_gpu_worker_last_health_ok: dict[str, float] = {}
_GPU_WORKER_HEALTH_GRACE_SECONDS = max(15, int(os.environ.get('MONTAGE_GPU_WORKER_HEALTH_GRACE_SECONDS', '45')))
_GPU_WORKER_HEALTH_FAILURE_LIMIT = max(2, int(os.environ.get('MONTAGE_GPU_WORKER_HEALTH_FAILURE_LIMIT', '3')))
_volatile_job_secrets: dict[str, str] = {}
_volatile_media_secrets: dict[str, dict[str, str]] = {}
_pending_confirmations: dict[str, dict] = {}
_edit_decisions_write_lock = threading.Lock()
_API_AGENT_PROVIDERS = {"qwen", "openai", "openrouter"}
_OPENAI_AGENT_MODELS = {"gpt-6.1-sol", "gpt-6-luna"}
_OPENAI_AGENT_PRICING = {
    "gpt-6.1-sol": {"input_per_million": 2.0, "cached_input_per_million": 0.2, "output_per_million": 10.0},
    "gpt-6-luna": {"input_per_million": 0.10, "cached_input_per_million": 0.01, "output_per_million": 0.50},
}
_logger = logging.getLogger("backlot")


def _wan2gp_job_log_path(job_id: str) -> Path:
    log_dir = PROJECTS_DIR.parent / ".backlot" / "runner-logs"
    log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        log_dir.chmod(0o700)
    except OSError:
        pass
    return log_dir / f"{job_id}.log"


def _redact_wan2gp_log_value(value, prompt: str = ""):
    if isinstance(value, dict):
        return {
            key: ("[redacted]" if (str(key).lower() in {"prompt", "prompt_text", "user_prompt"}
                                   or any(part in str(key).lower() for part in
                                          ("token", "secret", "password", "api_key", "authorization"))
                                   or str(key).lower() in {"image_start", "image_end", "image_refs", "image_guide",
                                                           "image_mask", "video_source", "video_guide", "video_guide2",
                                                           "video_guide3", "video_mask", "audio_source", "audio_guide",
                                                           "audio_guide2", "audio_guide3", "custom_guide", "audio_data"})
                  else _redact_wan2gp_log_value(item, prompt))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact_wan2gp_log_value(item, prompt) for item in value]
    if isinstance(value, str):
        redacted = value
        if prompt:
            redacted = redacted.replace(prompt, "[prompt redacted]")
        for name in ("RUNPOD_API_KEY", "WANGP_API_TOKEN", "WANGP_AUTH_PASSWORD", "MONTAGE_GPU_WORKER_TOKEN"):
            secret = os.environ.get(name, "").strip()
            if secret:
                redacted = redacted.replace(secret, "[redacted]")
        return redacted[:4000]
    return value


def _append_wan2gp_job_log(job_id: str, event: str, **fields) -> Path:
    """Append a private, structured lifecycle event without logging credentials."""
    path = _wan2gp_job_log_path(job_id)
    job = job_store.get_internal(job_id)
    prompt = str(job.get("payload", {}).get("prompt", "")) if job else ""
    record = {"time": datetime.now(timezone.utc).isoformat(), "job_id": job_id,
              "event": event, **_redact_wan2gp_log_value(fields, prompt)}
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return path


def _log_wan2gp_output_streamed(job_id: str, output_index: int, filename: str,
                                content_type: str, byte_count: int) -> None:
    _append_wan2gp_job_log(
        job_id, "wan2gp_output_streamed_to_gateway", output_index=output_index,
        filename=filename, content_type=content_type, bytes=byte_count,
        streamed_at=datetime.now(timezone.utc).isoformat(),
    )


def _wan2gp_lifecycle_timing(job_id: str, event: str) -> dict:
    """Add measured Pod lifecycle durations to every direct-job log event.

    Durations are derived from already persisted UTC event timestamps. Missing
    milestones stay absent, so a partially observed lifecycle is explicit.
    """
    path = _wan2gp_job_log_path(job_id)
    milestones: dict[str, datetime] = {}
    try:
        if path.is_file():
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    record = json.loads(line)
                    stamp = datetime.fromisoformat(str(record.get("time", "")))
                except (ValueError, TypeError, json.JSONDecodeError):
                    continue
                name = str(record.get("event", ""))
                if name in {"pod_provisioning_started", "pod_created", "pod_provisioned",
                            "gpu_worker_ready", "wan2gp_dispatch_started", "wan2gp_model_load_started",
                            "wan2gp_generate_accepted", "pod_stop_requested", "pod_stopped_confirmed"}:
                    milestones.setdefault(name, stamp)
    except OSError:
        return {}
    now = datetime.now(timezone.utc)
    result: dict[str, object] = {"lifecycle_observed_at": now.isoformat()}
    start = milestones.get("pod_provisioning_started")
    if start:
        result["gpu_lifecycle_elapsed_seconds"] = round((now - start).total_seconds(), 3)
    pairs = {
        "pod_create_seconds": ("pod_provisioning_started", "pod_created"),
        "pod_boot_seconds": ("pod_created", "gpu_worker_ready"),
        "worker_to_dispatch_seconds": ("gpu_worker_ready", "wan2gp_dispatch_started"),
        "dispatch_to_model_load_seconds": ("wan2gp_dispatch_started", "wan2gp_model_load_started"),
        "dispatch_to_accept_seconds": ("wan2gp_dispatch_started", "wan2gp_generate_accepted"),
        "pod_stop_wait_seconds": ("pod_stop_requested", "pod_stopped_confirmed"),
    }
    for key, (left, right) in pairs.items():
        if left in milestones:
            end = milestones.get(right, now if event == right else None)
            if end:
                result[key] = round((end - milestones[left]).total_seconds(), 3)
    return result


def _log_queued_wan2gp_jobs(event: str, **fields) -> None:
    """Attach shared Pod lifecycle events to every queued direct Wan2GP job."""
    try:
        for item in job_store.gpu_queue_jobs():
            if item.get("job_type") == "wan2gp_direct":
                job_id = str(item["id"])
                _append_wan2gp_job_log(job_id, event, model_type=item.get("model_type"),
                                       **_wan2gp_lifecycle_timing(job_id, event), **fields)
    except Exception as exc:
        _logger.warning("Could not append Wan2GP queue lifecycle event (%s)", type(exc).__name__)


def _log_wan2gp_jobs_for_pod(pod_id: str, event: str, **fields) -> None:
    try:
        for item in job_store.wan2gp_jobs_for_pod(pod_id):
            job_id = str(item["id"])
            _append_wan2gp_job_log(job_id, event,
                                   model_type=item.get("model_type"), pod_id=pod_id,
                                   **_wan2gp_lifecycle_timing(job_id, event), **fields)
    except Exception as exc:
        _logger.warning("Could not append Wan2GP Pod lifecycle event (%s)", type(exc).__name__)


def _record_openai_usage(job_id: str, log_path: Path, model: str) -> None:
    """Save token usage/cost from Codex JSON events without retaining the API key."""
    if model not in _OPENAI_AGENT_PRICING or not log_path.is_file():
        return
    usage = None
    try:
        with log_path.open("r", encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except (json.JSONDecodeError, TypeError):
                    continue
                if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
                    usage = event["usage"]
    except OSError:
        return
    if not usage:
        return
    try:
        input_tokens = max(0, int(usage.get("input_tokens", 0)))
        cached_tokens = min(input_tokens, max(0, int(usage.get("cached_input_tokens", 0))))
        output_tokens = max(0, int(usage.get("output_tokens", 0)))
    except (TypeError, ValueError):
        return
    rates = _OPENAI_AGENT_PRICING[model]
    cost = ((input_tokens - cached_tokens) * rates["input_per_million"]
            + cached_tokens * rates["cached_input_per_million"]
            + output_tokens * rates["output_per_million"]) / 1_000_000
    job = job_store.get_internal(job_id)
    if not job:
        return
    payload = job["payload"]
    payload["openai_usage"] = {"model": model, "input_tokens": input_tokens, "cached_input_tokens": cached_tokens,
                               "output_tokens": output_tokens, "cost_usd": round(cost, 8), "pricing": rates}
    job_store.update_payload(job_id, payload)


def _ollama_model_available(model_name: str = QWEN_LOCAL_MODEL) -> bool:
    try:
        with urlopen(f"{OLLAMA_URL.rstrip('/')}/api/tags", timeout=2) as response:
            models = json.load(response).get("models", [])
        return any(item.get("name") == model_name or item.get("model") == model_name for item in models)
    except (OSError, ValueError, TypeError):
        return False


def _qwen_local_ready() -> bool:
    return bool(shutil.which("qwen") and _ollama_model_available())

# These names are read by OpenMontage provider tools. Keys are accepted per job,
# kept only in this process, and never copied into the persistent job payload.
# Bao-only media policy (CEO decision): Bao WanGP is the single media
# provider for Backlot pipelines. Only the Bao WanGP customer key and the
# VieNeu TTS key are accepted from clients; every other provider key is
# rejected so pipelines never silently depend on a hidden third party.
_MEDIA_SECRET_NAMES = {
    "BAO_WANGP_MEDIA_API_KEY", "VIENEU_TTS_API_KEY",
}


def _media_secrets(body: dict) -> dict[str, str]:
    raw = body.get("media_keys", {})
    if not isinstance(raw, dict):
        raise HTTPException(status_code=400, detail="Danh sách API key media không hợp lệ")
    if len(raw) > len(_MEDIA_SECRET_NAMES):
        raise HTTPException(status_code=400, detail="Quá nhiều API key")
    cleaned = {}
    for name, value in raw.items():
        name = str(name).upper()
        if name not in _MEDIA_SECRET_NAMES:
            raise HTTPException(status_code=400, detail=f"Nhà cung cấp API không được hỗ trợ: {name}")
        value = str(value or "").strip()
        if len(value) > 4096:
            raise HTTPException(status_code=400, detail=f"API key {name} quá dài")
        if value:
            cleaned[name] = value
    return cleaned


def _retained_vieneu_key(body: dict) -> dict[str, str]:
    """Extract only the customer's VieNeu key from a job body.

    In VPS processing mode the UI still sends the locally-stored
    VIENEU_TTS_API_KEY (Settings -> Giọng đọc / TTS). Other media keys
    stay discarded in VPS mode, but dropping the VieNeu key made the
    selected voice unreachable whenever the local runtime was busy or
    absent, so it is retained (in-memory only, like other media keys).
    """
    raw = body.get("media_keys") if isinstance(body, dict) else None
    if not isinstance(raw, dict):
        return {}
    value = str(raw.get("VIENEU_TTS_API_KEY") or "").strip()
    if not value or len(value) > 4096:
        return {}
    return {"VIENEU_TTS_API_KEY": value}


def _same_site_request(request: Request) -> bool:
    """Validate cookie-authenticated writes against the public site origin.

    Reverse proxies can replace Host with an internal address, so it cannot
    safely be compared to the browser's public Origin header.
    """
    origin = request.headers.get("origin", "").strip().rstrip("/").lower()
    if not origin:
        return False
    if origin in _BACKLOT_PUBLIC_ORIGINS:
        return True
    # Permit same-origin development setups when an explicit public origin is
    # not configured and Host is not a trusted reverse-proxy internal address.
    if not _BACKLOT_PUBLIC_ORIGINS:
        parsed = urlsplit(origin)
        host = request.headers.get("host", "").lower()
        return bool(parsed.netloc and parsed.netloc == host and parsed.scheme in {"http", "https"})
    return False


async def _verify_bao_token(token: str) -> dict | None:
    if not token or len(token) > 8192:
        return None
    def verify():
        import requests
        response = requests.get(AUTH_ME_URL, headers={"Authorization": f"Bearer {token}"}, timeout=8)
        if response.status_code != 200:
            return None
        body = response.json()
        user = body.get("user") if isinstance(body, dict) else None
        return user if isinstance(user, dict) and user.get("id") is not None else None
    try:
        user = await asyncio.to_thread(verify)
    except Exception:
        user = None
    if not user:
        return None
    email = str(user.get("email", "")).lower()
    role = str(user.get("role", "")).lower()
    return {"id": str(user["id"]), "email": email, "is_admin": role in {"admin", "owner"} or email == "bao.trangia012@gmail.com"}


async def _identity(request: Request) -> dict:
    """Resolve Bao identity from a verified bearer token or HttpOnly session."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        presented = header[7:].strip()
        if presented and hmac.compare_digest(presented, _INTERNAL_TOKEN):
            return {"id": "backlot-internal", "email": "internal@backlot.local", "is_admin": True}
        user = await _verify_bao_token(presented)
        if user:
            return user
        raise HTTPException(status_code=401, detail="Phiên Bao Studio hết hạn hoặc không hợp lệ")
    session_id = request.cookies.get("backlot_session", "")
    session = getattr(request.app.state, "auth_sessions", {}).get(session_id)
    if session and session["expires"] > time.time():
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if not _same_site_request(request):
                raise HTTPException(status_code=403, detail="Yêu cầu khác nguồn bị từ chối")
        return session["user"]
    raise HTTPException(status_code=401, detail="Đăng nhập Bao Studio để tiếp tục")


def _job_owner(user: dict) -> str:
    return hashlib.sha256(user["id"].encode()).hexdigest()


def _draft_fingerprint(body: dict) -> str:
    options = body.get("options") if isinstance(body.get("options"), dict) else {}
    try:
        duration = int(options.get("duration_seconds", 30))
    except (TypeError, ValueError):
        duration = -1
    try:
        max_output_tokens = int(options.get("max_output_tokens", 2048))
    except (TypeError, ValueError):
        max_output_tokens = -1
    files = options.get("files", [])
    if not isinstance(files, list):
        files = []
    raw_keys = body.get("media_keys", {})
    key_names = body.get("media_key_names", [])
    if str(body.get("processing_mode", "vps")).strip().lower() != "api":
        key_names = []
    elif isinstance(raw_keys, dict):
        key_names = [str(name).upper() for name, value in raw_keys.items() if str(value or "").strip()]
    if not isinstance(key_names, list):
        key_names = []
    draft = {
        "prompt": str(body.get("prompt", "")).strip(),
        "pipeline": str(body.get("pipeline", "")).strip(),
        "provider": str(body.get("provider", "codex")).strip().lower(),
        "processing_mode": str(body.get("processing_mode", "vps")).strip().lower(),
        "media_key_names": sorted(set(str(name).upper() for name in key_names)),
        "options": {
            "aspect_ratio": str(options.get("aspect_ratio", "16:9")),
            "visual_style": str(options.get("visual_style") or _pipeline_default_visual_style(str(body.get("pipeline", "")).strip())),
            "documentary_tone": str(options.get("documentary_tone", "")),
            "resolution": str(options.get("resolution", "1080p")),
            "duration_seconds": duration,
            "max_output_tokens": max_output_tokens,
            "openrouter_model": str(options.get("openrouter_model", "")),
            "voice": str(options.get("voice", "piper")),
            "language": str(options.get("language", "vi")),
            "subtitles": bool(options.get("subtitles", True)),
            "music_opt_out": bool(options.get("music_opt_out", False)),
            "qwen_region": str(options.get("qwen_region", "intl")),
            "workflow_mode": str(options.get("workflow_mode", "guided")),
            "stage_modes": options.get("stage_modes", {}),
            "stage_inputs": options.get("stage_inputs", {}),
            "openai_model": str(options.get("openai_model", "gpt-6.1-sol")),
            "files": [{key: item.get(key) for key in ("name", "size", "role") if key in item}
                      for item in files if isinstance(item, dict)],
        },
    }
    packed = json.dumps(draft, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(packed.encode("utf-8")).hexdigest()


def _visual_style_is_supported(pipeline: str, visual_style: str) -> bool:
    if pipeline == "documentary-montage":
        return visual_style == "footage-led-documentary"
    if visual_style == "footage-led-documentary":
        return pipeline == "documentary-montage"
    # A style that does not exist in the backend playbook catalog can never
    # run: the runner's checkpoint writer fails closed on unknown playbooks.
    # Reject it here, at estimate/create time, instead of queueing a job
    # that is guaranteed to die in the runner. (custom_allowed below may
    # widen which *existing* playbooks fit a pipeline, never invent new ones.)
    try:
        from styles.playbook_loader import list_playbooks
        known_styles = set(list_playbooks())
    except Exception:
        known_styles = set()
    if known_styles and visual_style not in known_styles:
        return False
    try:
        compatible = load_pipeline_readonly(pipeline).get("compatible_playbooks", {})
    except (FileNotFoundError, ValueError):
        return True
    if compatible.get("custom_allowed", False):
        return True
    choices = set(compatible.get("recommended", [])) | set(compatible.get("also_works", []))
    return not choices or visual_style in choices


def _pipeline_default_visual_style(pipeline: str | None) -> str:
    """Resolve the pipeline's recommended visual_style when the client omits one.

    Mirrors pipeline_defs' ``compatible_playbooks.recommended[0]`` so each
    pipeline gets its authored default look instead of a single global style.
    ``documentary-montage`` has no compatible_playbooks block and is enforced
    to ``footage-led-documentary`` by ``_visual_style_is_supported``.
    """
    if pipeline == "documentary-montage":
        return "footage-led-documentary"
    if not pipeline:
        return "clean-professional"
    try:
        compatible = load_pipeline_readonly(pipeline).get("compatible_playbooks", {})
    except (FileNotFoundError, ValueError):
        return "clean-professional"
    recommended = compatible.get("recommended") or []
    also_works = compatible.get("also_works") or []
    for candidate in (list(recommended) + list(also_works)):
        if candidate:
            return candidate
    return "clean-professional"


# Pipelines whose authored input is a real customer source medium (their
# own talking-head footage, screen recording, podcast audio, avatar
# reference...). Without an upload these pipelines must stop with a clear
# "upload required" error instead of silently substituting stock clips or
# text slides, which previously made every output look alike and off-topic.
_SOURCE_REQUIRED_PIPELINES = {
    "talking-head", "screen-demo", "clip-factory", "podcast-repurpose",
    "localization-dub", "hybrid", "avatar-spokesperson",
}

_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm"}
_AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".flac", ".m4a"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _source_upload_satisfies(pipeline: str, uploaded_files: list) -> bool:
    """True when the job's uploads include the source medium this pipeline needs."""
    def _has(exts: set[str]) -> bool:
        return any(
            isinstance(item, dict)
            and Path(str(item.get("path") or "")).suffix.lower() in exts
            for item in uploaded_files
        )

    if pipeline == "podcast-repurpose":
        return _has(_VIDEO_EXTS) or _has(_AUDIO_EXTS)
    if pipeline == "avatar-spokesperson":
        return _has(_VIDEO_EXTS) or _has(_IMAGE_EXTS)
    return _has(_VIDEO_EXTS)


_SPEECH_SOURCE_PIPELINES = {"talking-head", "podcast-repurpose", "localization-dub", "avatar-spokesperson", "hybrid"}
_PERSON_SOURCE_PIPELINES = {"talking-head", "avatar-spokesperson", "localization-dub"}
_SCREEN_SOURCE_PIPELINES = {"screen-demo"}


def _first_uploaded_file(uploaded_files: list, exts: set[str]) -> Path | None:
    for item in uploaded_files:
        if isinstance(item, dict) and str(item.get("path") or ""):
            candidate = REPO_ROOT / str(item["path"])
            if candidate.suffix.lower() in exts and candidate.is_file():
                return candidate
    return None


def _is_constant_tone_audio(path: Path) -> bool:
    """True when the audio is a steady test tone (e.g. sine 440Hz), not speech.

    Deterministic and $0: extract 12s mono WAV, then compare per-0.5s RMS
    and zero-crossing rate. Speech/music vary strongly; a sine tone is
    near-constant on both. Silence returns False (vision gate judges it).
    """
    import math
    import struct
    import tempfile
    import wave as _wave

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fh:
            tmp = fh.name
        proc = subprocess.run(
            [ffmpeg, "-v", "error", "-y", "-i", str(path), "-t", "12", "-ac", "1", "-ar", "16000", tmp],
            capture_output=True, timeout=45,
        )
        if proc.returncode != 0 or not Path(tmp).is_file() or Path(tmp).stat().st_size < 1000:
            return False
        with _wave.open(tmp) as wav:
            frames = wav.getnframes()
            raw = wav.readframes(frames)
        samples = struct.unpack("<" + "h" * (len(raw) // 2), raw[: (len(raw) // 2) * 2])
        seg_len = 8000
        rms_list: list[float] = []
        zcr_list: list[float] = []
        for start in range(0, len(samples) - seg_len + 1, seg_len):
            seg = samples[start:start + seg_len]
            energy = math.sqrt(sum(x * x for x in seg) / len(seg))
            if energy < 50:
                continue
            crossings = sum(1 for a, b in zip(seg, seg[1:]) if (a < 0) != (b < 0))
            rms_list.append(energy)
            zcr_list.append(crossings / 0.5)
        if len(rms_list) < 6:
            return False

        def _cv(values: list[float]) -> float:
            mean = sum(values) / len(values)
            if mean <= 0:
                return 1.0
            var = sum((v - mean) ** 2 for v in values) / len(values)
            return math.sqrt(var) / mean

        return _cv(rms_list) < 0.05 and _cv(zcr_list) < 0.05 and (sum(zcr_list) / len(zcr_list)) > 100
    except Exception:
        return False
    finally:
        if tmp:
            with suppress(OSError):
                Path(tmp).unlink()


def _is_test_pattern_frame(path: Path) -> bool:
    """True when a representative frame is mostly exact SMPTE pure colours
    (ffmpeg testsrc/testsrc2 colour bars), unlike any real footage."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    try:
        proc = subprocess.run(
            [ffmpeg, "-v", "error", "-ss", "1", "-i", str(path), "-frames:v", "1",
             "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True, timeout=45,
        )
        data = proc.stdout or b""
        expected = 64 * 36 * 3
        if len(data) < expected:
            return False
        pure = {(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255)}

        def _snap(channel: int) -> int:
            # YUV round-trip shifts pure colours by a few units
            # (e.g. 252,0,0 / 0,254,254) — snap near-extremes to 0/255.
            if channel <= 8:
                return 0
            if channel >= 247:
                return 255
            return channel

        total = 64 * 36
        hits = 0
        for i in range(total):
            pixel = (_snap(data[i * 3]), _snap(data[i * 3 + 1]), _snap(data[i * 3 + 2]))
            if pixel in pure:
                hits += 1
        return (hits / total) > 0.15
    except Exception:
        return False


def _vision_verdict(image_path: Path, question: str, api_key: str) -> bool | None:
    """One free-vision-model judgement. None = unavailable (fail open);
    the deterministic tone/pattern gates above remain the backstop."""
    if not api_key:
        return None
    import base64

    try:
        encoded = base64.b64encode(Path(image_path).read_bytes()).decode()
        body = json.dumps({
            "model": "nvidia/nemotron-3.5-super-vl:free",
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": question + " Answer with exactly one word: YES or NO."},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
                ],
            }],
            "max_tokens": 8,
            "temperature": 0,
        }).encode()
        req = UrlRequest(
            "https://openrouter.ai/api/v1/chat/completions", data=body,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode(errors="replace"))
        content = str((((payload.get("choices") or [{}])[0].get("message") or {}).get("content")) or "").strip().upper()
        if content.startswith("YES"):
            return True
        if content.startswith("NO"):
            return False
        return None
    except Exception:
        return None


def _extract_frame_jpg(path: Path, at_seconds: float = 2.0) -> Path | None:
    import tempfile

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as fh:
            tmp = Path(fh.name)
        proc = subprocess.run(
            [ffmpeg, "-v", "error", "-y", "-ss", str(at_seconds), "-i", str(path),
             "-frames:v", "1", "-vf", "scale=512:-1", str(tmp)],
            capture_output=True, timeout=45,
        )
        if proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
            return tmp
        with suppress(OSError):
            tmp.unlink()
    except Exception:
        pass
    return None


def _validate_source_content(pipeline: str, uploaded_files: list, api_key: str = "") -> None:
    """Content gate for source-required pipelines (shared, $0 deterministic
    checks first, one free vision call only when a key is available).

    Blocks the exact failure seen in QA: a colour-bar test pattern with a
    440Hz tone sailed through as 'talking-head' because only the file
    extension was checked. Real footage/speech passes; vision failure is
    fail-open so a quota outage never blocks legitimate jobs.
    """
    if pipeline not in _SOURCE_REQUIRED_PIPELINES:
        return
    video = _first_uploaded_file(uploaded_files, _VIDEO_EXTS)
    audio = _first_uploaded_file(uploaded_files, _AUDIO_EXTS)
    speech_target = video or audio
    if pipeline in _SPEECH_SOURCE_PIPELINES and speech_target is not None and _is_constant_tone_audio(speech_target):
        raise HTTPException(
            status_code=400,
            detail=(
                f"File nguồn của pipeline {pipeline} chỉ có tone kiểm tra đều (không có tiếng người). "
                "Hãy tải lên video/audio có tiếng nói thật rồi tạo lại job."
            ),
        )
    if video is not None and _is_test_pattern_frame(video):
        raise HTTPException(
            status_code=400,
            detail=(
                f"File nguồn của pipeline {pipeline} là pattern kiểm tra màu (color bars), không phải nội dung thật. "
                "Hãy tải lên video quay thật rồi tạo lại job."
            ),
        )
    question = None
    if pipeline in _PERSON_SOURCE_PIPELINES:
        question = "Does this frame show a real person facing the camera (a talking-head / presenter shot)?"
    elif pipeline in _SCREEN_SOURCE_PIPELINES:
        question = "Does this frame show a computer screen recording or software user interface?"
    elif pipeline == "clip-factory":
        question = "Is this a real moving video scene (not colour bars, test pattern, or a static text slide)?"
    if question and video is not None and api_key:
        frame = _extract_frame_jpg(video)
        if frame is not None:
            try:
                verdict = _vision_verdict(frame, question, api_key)
            finally:
                with suppress(OSError):
                    frame.unlink()
            if verdict is False:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Nội dung file nguồn chưa khớp pipeline {pipeline}: {question} "
                        "Hãy tải lên đúng loại nội dung rồi tạo lại job."
                    ),
                )
    if pipeline == "avatar-spokesperson" and video is None and api_key:
        image = _first_uploaded_file(uploaded_files, _IMAGE_EXTS)
        if image is not None:
            verdict = _vision_verdict(image, "Does this image show a real person (face visible)?", api_key)
            if verdict is False:
                raise HTTPException(
                    status_code=400,
                    detail="Ảnh avatar cần là hình người thật (nhìn thấy mặt). Hãy tải lên ảnh đúng rồi tạo lại job.",
                )


def _validate_stage_inputs(pipeline: str, options: dict) -> None:
    """Validate customer-selected AI/manual modes before estimate or queueing."""
    modes = options.get("stage_modes", {})
    inputs = options.get("stage_inputs", {})
    if not isinstance(modes, dict) or not isinstance(inputs, dict):
        raise HTTPException(status_code=400, detail="Cấu hình AI/tự nhập theo bước không hợp lệ")
    try:
        known_stages = {str(stage.get("name")) for stage in load_pipeline_readonly(pipeline).get("stages", []) if isinstance(stage, dict)}
    except Exception:
        known_stages = set()
    allowed = {"proposal", "script", "scene_plan"}
    if any(key not in allowed or value not in {"ai", "manual"} for key, value in modes.items()):
        raise HTTPException(status_code=400, detail="Bước hoặc chế độ AI/tự nhập không được hỗ trợ")
    if any(key not in allowed or not isinstance(value, str) or len(value) > 12000 for key, value in inputs.items()):
        raise HTTPException(status_code=400, detail="Nội dung tự nhập không hợp lệ hoặc vượt quá 12.000 ký tự mỗi bước")
    for stage, mode in modes.items():
        if stage not in known_stages:
            raise HTTPException(status_code=400, detail=f"Pipeline này không có bước {stage}")
        if mode == "manual" and not str(inputs.get(stage, "")).strip():
            raise HTTPException(status_code=400, detail=f"Bạn chọn tự nhập nhưng chưa điền bước {stage}")
    workflow_mode = str(options.get("workflow_mode", "guided"))
    if workflow_mode not in {"guided", "ai_all"}:
        raise HTTPException(status_code=400, detail="Cách chuẩn bị nội dung không hợp lệ")


def _topic_broll_preflight(processing_mode: str, provider: str, options: dict, media_keys: dict[str, str] | set[str] | list[str] | None = None) -> dict:
    """Check Topic B-roll's mandatory media capabilities before planning/queueing."""
    checks: list[dict[str, str | bool]] = []
    files = options.get("files", []) if isinstance(options.get("files", []), list) else []
    has_uploaded_footage = any(isinstance(item, dict) and item.get("role") == "footage" for item in files)
    sources = []
    if not has_uploaded_footage:
        try:
            from tools.video.stock_sources import available_sources
            sources = [source for source in available_sources() if bool(getattr(source, "supports", {}).get("video"))]
        except Exception:
            sources = []
        details = ", ".join(getattr(source, "name", "") for source in sources)
        checks.append({"name": "Nguồn B-roll video", "ok": True, "detail": f"Nguồn khả dụng: {details}" if sources else "Lưu ý: chưa tìm thấy nguồn stock. Pipeline sẽ dùng footage tải lên hoặc tìm kiếm qua công cụ direct_clip_search. Có thể cần bổ sung footage thủ công nếu không tìm được clip phù hợp."})
    else:
        checks.append({"name": "Nguồn B-roll video", "ok": True, "detail": "Đã có footage tải lên; vẫn có thể bổ sung bằng nguồn stock khả dụng."})
    voice = str(options.get("voice", "piper")).lower()
    has_uploaded_narration = any(isinstance(item, dict) and item.get("role") == "narration" for item in files)
    voice_keys = set(media_keys or [])
    voice_available = voice in {"none", "off", "disabled"} or has_uploaded_narration
    if voice in {"piper", "piper_local", "local"}:
        piper_bin = shutil.which("piper") or REPO_ROOT / ".venv" / "bin" / "piper"
        piper_model = REPO_ROOT / "shared" / "piper" / "vi_VN-vais1000-medium.onnx"
        piper_config = Path(f"{piper_model}.json")
        piper_ready = Path(piper_bin).is_file() and piper_model.is_file() and piper_config.is_file()
        voice_available = voice_available or piper_ready
    elif voice in {"vieneu", "vieneu_tts"}:
        vieneu_customer_key = "VIENEU_TTS_API_KEY" in voice_keys
        try:
            from tools.audio.vieneu_tts import VieNeuTTS
            from tools.base_tool import ToolStatus
            vieneu_ready = vieneu_customer_key or VieNeuTTS().get_status() == ToolStatus.AVAILABLE
        except Exception:
            vieneu_ready = vieneu_customer_key
        voice_available = voice_available or vieneu_ready
    elif voice in {"elevenlabs", "elevenlabs_v2", "azure", "azure_speech"}:
        # Bao-only media policy: third-party TTS providers are hidden; the
        # VieNeu customer key is the only API voice path.
        voice_available = voice_available or (processing_mode == "api" and "VIENEU_TTS_API_KEY" in voice_keys)
    if voice_available:
        if voice in {"piper", "piper_local", "local"}:
            voice_detail = "Đã có audio lời đọc hoặc Piper cùng model tiếng Việt."
        elif voice in {"vieneu", "vieneu_tts"}:
            voice_detail = "Đã có audio lời đọc, key VieNeu theo job, hoặc VieNeu runtime đang hoạt động."
        else:
            voice_detail = "Đã có audio lời đọc hoặc bộ TTS phù hợp."
    elif voice in {"piper", "piper_local", "local"}:
        voice_detail = "Thiếu Piper hoặc model tiếng Việt. Quản trị viên cần cài piper-tts và vi_VN-vais1000-medium.onnx trước khi nhận job."
    elif voice in {"vieneu", "vieneu_tts"}:
        voice_detail = "VieNeu chưa sẵn sàng. Cần lưu key VieNeu trong OpenChatCut hoặc quản trị viên cấu hình VieNeu runtime."
    else:
        voice_detail = "Tải audio lời đọc lên hoặc nhập đủ API key cho giọng đọc đã chọn."
    checks.append({"name": "Giọng đọc", "ok": voice_available, "detail": voice_detail})
    vlm_model = os.environ.get("OPENMONTAGE_VIDEO_VLM_MODEL", "qwen3-vl:2b-instruct-q4_K_M")
    ollama_url = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    if not ollama_url.startswith(("http://", "https://")):
        ollama_url = f"http://{ollama_url}"
    try:
        with urlopen(f"{ollama_url.rstrip('/')}/api/tags", timeout=1.5) as response:
            installed_models = json.load(response).get("models", [])
        vlm_available = any(item.get("name") == vlm_model or item.get("model") == vlm_model for item in installed_models)
    except (OSError, ValueError):
        vlm_available = False
    checks.append({"name": "Đọc hiểu hình ảnh video", "ok": vlm_available,
                   "detail": f"Qwen3-VL chạy local sẵn sàng ({vlm_model})." if vlm_available else
                             f"Qwen3-VL local chưa sẵn sàng. Cần Ollama và model {vlm_model} để phân tích B-roll trước khi nhận job."})
    whisper_model_root = REPO_ROOT / "shared" / "whisper" / "models--Systran--faster-whisper-small" / "snapshots"
    whisper_package = any((REPO_ROOT / ".venv" / "lib").glob("python*/site-packages/faster_whisper/__init__.py"))
    whisper_model_ready = any(whisper_model_root.glob("*/model.bin"))
    whisper_ready = whisper_package and whisper_model_ready
    checks.append({"name": "Nghe hiểu lời thoại", "ok": True,
                   "detail": "Whisper small tiếng Việt chạy local sẵn sàng." if whisper_ready else
                             "Lưu ý: faster-whisper hoặc model small chưa sẵn sàng. Pipeline sẽ bỏ qua bước phân tích giọng nói; chất lượng có thể giảm."})
    ffmpeg_available = bool(shutil.which("ffmpeg") or (REPO_ROOT / ".venv" / "bin" / "ffmpeg").is_file())
    checks.append({"name": "Bộ dựng video", "ok": ffmpeg_available, "detail": "FFmpeg sẵn sàng." if ffmpeg_available else "Thiếu FFmpeg trên VPS; cần cài trước khi tạo job."})
    composer_dir = REPO_ROOT / "remotion-composer"
    node_available = bool(shutil.which("node"))
    npx_available = bool(shutil.which("npx"))
    remotion_available = node_available and npx_available and (composer_dir / "node_modules").is_dir() and (composer_dir / "package.json").is_file()
    checks.append({"name": "Remotion cho chữ/chuyển động", "ok": remotion_available, "detail": "Remotion và dependencies đã sẵn sàng." if remotion_available else "Node/npx hoặc dependencies Remotion còn thiếu; cài môi trường dựng này trên VPS trước khi nhận job Topic B-roll."})
    if provider == "codex":
        codex_home = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
        runner_available = bool(shutil.which("codex") and (codex_home / "auth.json").is_file())
        detail = "Codex runner và phiên đăng nhập VPS sẵn sàng." if runner_available else "Codex CLI hoặc phiên đăng nhập Codex trên VPS chưa sẵn sàng."
    elif provider == "openai":
        runner_available = bool(shutil.which("codex"))
        detail = "OpenAI API agent sẵn sàng; key sẽ được xác thực khi chạy job." if runner_available else "Bộ chạy OpenAI API chưa được cài trên VPS."
    elif provider == "openrouter":
        runner_available = True
        detail = "OpenRouter API agent sẵn sàng; job gọi trực tiếp model đã chọn trong cài đặt."
    elif provider == "qwen-local":
        runner_available = _qwen_local_ready()
        detail = (f"Qwen Code + model local {QWEN_LOCAL_MODEL} sẵn sàng qua Ollama."
                  if runner_available else
                  f"Cần Qwen Code, Ollama và model {QWEN_LOCAL_MODEL} trên VPS.")
    else:
        runner_available = bool(shutil.which("qwen"))
        detail = "Qwen Code runner sẵn sàng." if runner_available else "Qwen Code runner chưa được cài trên VPS."
    checks.append({"name": "AI điều khiển", "ok": True, "detail": detail if runner_available else f"Lưu ý: {detail}. Job sẽ fail nếu không chọn provider hoặc agent key hợp lệ trước khi tạo."})
    return {"ok": all(bool(item["ok"]) for item in checks), "checks": checks, "available_video_sources": [getattr(source, "name", "") for source in sources]}


def _has_symlink(root: Path) -> bool:
    if root.is_symlink():
        return True
    for parent, dirs, files in os.walk(root, followlinks=False):
        if any((Path(parent) / name).is_symlink() for name in (*dirs, *files)):
            return True
    return False


def _awaiting_checkpoint(project_dir: Path) -> dict | None:
    """Return the newest valid-looking human gate in a completed agent turn."""
    found = []
    for path in project_dir.glob("checkpoint_*.json"):
        try:
            if path.is_symlink() or not path.is_file():
                continue
            checkpoint = json.loads(path.read_text(encoding="utf-8"))
            if checkpoint.get("status") == "awaiting_human":
                found.append((path.stat().st_mtime_ns, path, checkpoint))
        except (OSError, ValueError, TypeError):
            continue
    if not found:
        return None
    _, path, checkpoint = max(found, key=lambda item: item[0])
    checkpoint["_path"] = path
    return checkpoint


def _approved_checkpoint(project_dir: Path, stage: str, project_id: str) -> dict | None:
    """Return a checkpoint already approved by the user for safe resume."""
    if not stage or not stage.replace("-", "").replace("_", "").isalnum():
        return None
    path = project_dir / f"checkpoint_{stage}.json"
    try:
        if path.is_symlink() or not path.is_file():
            return None
        checkpoint = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(checkpoint, dict):
        return None
    review = checkpoint.get("review")
    if (
        checkpoint.get("project_id") != project_id
        or checkpoint.get("stage") != stage
        or checkpoint.get("status") != "completed"
        or checkpoint.get("human_approved") is not True
        or not isinstance(review, dict)
        or review.get("decision") != "approved"
    ):
        return None
    checkpoint["_path"] = path
    return checkpoint


def _rebind_project_id(project_dir: Path, project_id: str) -> None:
    """Make project/checkpoint identities match the stable Backlot URL."""
    targets = [project_dir / "project.json", *project_dir.glob("checkpoint_*.json")]
    for path in targets:
        if path.is_symlink() or not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "project_id" in data:
                data["project_id"] = project_id
                tmp = path.with_suffix(path.suffix + ".tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                os.replace(tmp, path)
        except (OSError, ValueError):
            continue


def _record_checkpoint_review(project_id: str, action: str, notes: str) -> str:
    """Record a user's gate decision through the canonical checkpoint writer."""
    from lib.checkpoint import write_checkpoint

    project_dir = _safe_project_dir(project_id)
    checkpoint = _awaiting_checkpoint(project_dir)
    if not checkpoint:
        raise HTTPException(status_code=409, detail="Checkpoint này không còn chờ duyệt")
    stage = str(checkpoint.get("stage", ""))
    if checkpoint.get("project_id") != project_id:
        # Older Backlot versions moved the workspace into a generated folder
        # without rebinding checkpoint ids. Repair the identity before the
        # canonical writer validates prerequisites for this review.
        _rebind_project_id(project_dir, project_id)
        checkpoint = _awaiting_checkpoint(project_dir)
        if not checkpoint or checkpoint.get("project_id") != project_id:
            raise HTTPException(status_code=409, detail="Project/checkpoint không khớp; không thể duyệt an toàn")
    review = dict(checkpoint.get("review") or {})
    review.update({
        "decision": "approved" if action == "approve" else "changes_requested",
        "reviewer": "Bao Studio user",
        "notes": notes,
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
    })
    write_checkpoint(
        PROJECTS_DIR, project_id, stage,
        "completed" if action == "approve" else "awaiting_human",
        dict(checkpoint.get("artifacts") or {}),
        pipeline_type=checkpoint.get("pipeline_type"),
        style_playbook=checkpoint.get("style_playbook"),
        checkpoint_policy=checkpoint.get("checkpoint_policy", "guided"),
        human_approval_required=True,
        human_approved=action == "approve",
        review=review,
        cost_snapshot=checkpoint.get("cost_snapshot"),
        metadata=checkpoint.get("metadata"),
    )
    return stage


def _delete_agent_account(name: str) -> None:
    if not name.startswith("omj"):
        return
    try:
        import pwd
        account = pwd.getpwnam(name)
        home = Path(account.pw_dir)
    except (KeyError, ImportError):
        home = None
    subprocess.run(["/usr/sbin/userdel", "--force", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if home and home.is_absolute() and str(home).startswith("/var/lib/openmontage-agent/sessions/"):
        shutil.rmtree(home, ignore_errors=True)
        job_id = home.name
        if len(job_id) == 32 and all(char in "0123456789abcdef" for char in job_id):
            work_root = REPO_ROOT / ".backlot" / "agent-work" / job_id
            shutil.rmtree(work_root, ignore_errors=True)


def _cleanup_stale_agent_accounts() -> None:
    # Agent accounts only exist in the Linux deployment. Backlot's API tests
    # also run on Windows; skip this Linux-specific maintenance there.
    if os.name != "posix" or not Path("/usr/bin/getent").is_file():
        return
    result = subprocess.run(["/usr/bin/getent", "passwd"], capture_output=True, text=True)
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            name = line.split(":", 1)[0]
            if name.startswith("omj") and len(name) == 15:
                _delete_agent_account(name)


async def _run_job_queue() -> None:
    """Single-process persistent queue; subprocesses are isolated by process group."""
    job_store.recover_interrupted()
    _cleanup_stale_agent_accounts()
    for stale_auth in Path("/dev/shm").glob("openmontage-codex-*"):
        if stale_auth.is_dir() and not stale_auth.is_symlink():
            shutil.rmtree(stale_auth, ignore_errors=True)
    while True:
        queued_gpu = await asyncio.to_thread(job_store.gpu_queue_status)
        try:
            gpu_health = await _refresh_gpu_worker_binding() if queued_gpu["queued"] else None
        except Exception:
            _logger.exception("GPU worker binding refresh failed; continuing")
            gpu_health = None
        job_id = job_store.next_queued(allow_gpu=not queued_gpu["queued"] or bool(gpu_health))
        if not job_id:
            try:
                await asyncio.wait_for(_job_wakeup.wait(), timeout=2)
            except asyncio.TimeoutError:
                pass
            _job_wakeup.clear()
            continue
        job = job_store.get_internal(job_id)
        if not job:
            continue
        payload = job["payload"]
        review_request = payload.pop("_review_request", None)
        review_project_id = payload.pop("_review_project", None)
        voice_owner = str(payload.pop("_voice_owner", "") or "")
        if review_request or voice_owner:
            job_store.update_payload(job_id, payload)
        provider = payload.get("provider", "codex")
        prompt = payload["prompt"]
        pipeline = payload.get("pipeline", "")
        options = dict(payload.get("options", {}))
        media_keys = _volatile_media_secrets.pop(job_id, {})
        api_key = None
        work_root = None
        proxy = None
        agent_name = None
        active_projects_dir = PROJECTS_DIR
        log_dir = PROJECTS_DIR.parent / ".backlot" / "runner-logs"
        log_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(log_dir, 0o700)
        attempt_number = max(1, int(job.get("attempts", 1)))
        log_name = f"{job_id}.log" if attempt_number == 1 else f"{job_id}.attempt-{attempt_number}.log"
        log_path = log_dir / log_name
        if payload.get("job_type") == "wan2gp_direct":
            if job.get("log_path"):
                log_path = Path(str(job["log_path"]))
            await _run_wan2gp_direct_job(job_id, payload, log_path)
            continue
        projects_before = {p.name for p in PROJECTS_DIR.iterdir() if p.is_dir()} if PROJECTS_DIR.is_dir() else set()
        process = None
        try:
            visual_style = str(options.get("visual_style") or _pipeline_default_visual_style(pipeline))
            if pipeline == "documentary-montage":
                documentary_tone = str(options.get("documentary_tone", "elegiac"))
                prompt = f"Use the {pipeline} pipeline.\nUser-selected documentary tone register: {documentary_tone}. Preserve this tone through narrative pacing, footage choices, music, transitions, color grading, and end-tag. Keep source footage visually primary; do not replace it with a motion-graphics playbook.\n\n{prompt}"
            elif pipeline:
                prompt = f"Use the {pipeline} pipeline.\nSelected visual style playbook: {visual_style}. Apply this style consistently to the proposal, storyboard, graphics, and final render; do not silently substitute another style.\n\n{prompt}"
            manual_stage_inputs = {
                stage: str(value).strip()
                for stage, value in (options.get("stage_inputs", {}) or {}).items()
                if isinstance(value, str) and value.strip()
                and (options.get("stage_modes", {}) or {}).get(stage) == "manual"
            }
            if manual_stage_inputs:
                prompt += (
                    "\n\nCUSTOMER WORKFLOW CHOICES: The customer selected AI or manual entry separately for proposal, script, and scene_plan. "
                    "For any stage marked manual below, treat the supplied text as the customer's authored source of truth. Do not brainstorm, rewrite, expand, or invent creative content for that stage. "
                    "Only map the supplied text into the stage's canonical artifact/schema, preserving the customer's wording and intent; ask for correction through the normal review gate if required fields are missing. "
                    "Do not generate that stage's content with AI. Record metadata.input_mode='manual' in the artifact and checkpoint metadata so the Backlot review card labels it as customer-entered. The customer still reviews the resulting artifact in Backlot before the next stage runs.\n"
                    + json.dumps(manual_stage_inputs, ensure_ascii=False)
                )
            if options.get("workflow_mode") == "ai_all":
                prompt += (
                    "\n\nCUSTOMER WORKFLOW CHOICE: The customer selected 'AI prepare all stages'. "
                    "Use the AI agent to prepare content for every stage by default. "
                    "Backlot auto-approves every pipeline human-approval gate in this mode: write each stage checkpoint normally (awaiting_human is fine) \u2014 Backlot records the approval and continues to the next stage automatically. Do not stop and wait for the user. "
                    "A per-stage manual input submitted later from the Backlot board overrides this default for that one next stage only."
                )
            else:
                prompt += (
                    "\n\nCUSTOMER WORKFLOW CHOICE: The customer selected guided, per-stage preparation. "
                    "At each Backlot approval gate the customer chooses whether the next stage is AI-prepared or based on their supplied template. "
                    "Do not skip the next stage's review gate or any manifest approval gate."
                )
            if pipeline == "topic-broll":
                try:
                    from tools.video.stock_sources import available_sources
                    source_names = [source.name for source in available_sources() if bool(getattr(source, "supports", {}).get("video"))]
                except Exception:
                    source_names = []
                if source_names:
                    prompt += ("\n\nBACKLOT PREFLIGHT VERIFIED these direct_clip_search video sources are available in the isolated runner: "
                              + ", ".join(source_names)
                              + ". User uploads are optional when these sources exist. Run direct_clip_search for the approved scene queries; do not report that there are no configured sources merely because no footage was uploaded. If the search tool itself fails, report its concrete invocation/network error. A configured source does not guarantee a matching clip for every named person or event; mark gaps for user review.")
            qwen_cli = shutil.which("qwen")
            codex_cli = shutil.which("codex")
            processing_mode = payload.get("processing_mode", "vps")
            media_policy = (
                "the media API credentials explicitly provided for this job, only for the selected video production, plus local/free tools. Never print credentials, read them back to the user, add them to artifacts, or put them in URLs or logs"
                if processing_mode == "api" else
                "the selected OpenRouter model and key for agent planning, plus local/free media and render tools; do not call other paid media providers"
                if provider == "openrouter" else
                "the Qwen agent key supplied for this job (agent only), plus local/free media and render tools; do not call other paid media providers"
                if provider == "qwen" else "local/free tools only, without paid provider APIs"
            )
            missing_api_policy = (
                "Use only the provider APIs for which this customer supplied credentials. Do not silently replace a failed paid generation step with a mock, stock asset, or local substitute; explain the provider error and stop at that blocker. Never inspect or print the process environment."
                if processing_mode == "api" else
                "The isolated runner cannot read the repository .env; discover only local/free capabilities available in this process and continue without paid media APIs."
            )
            openai_model = str(options.get("openai_model", "gpt-6.1-sol"))
            if provider in {"qwen", "qwen-local", "openai", "openrouter"}:
                if provider in _API_AGENT_PROVIDERS:
                    api_key = _volatile_job_secrets.pop(job_id, None)
                    if not api_key:
                        job_store.update(job_id, status="failed", stage="credentials_expired", message="API key chỉ được giữ tạm trong bộ nhớ và đã hết sau khi Backlot khởi động lại; hãy tạo job mới", error="volatile_key_missing")
                        continue
                if provider == "openai" and openai_model not in _OPENAI_AGENT_MODELS:
                    job_store.update(job_id, status="failed", stage="provider_error", message="Model OpenAI không được hỗ trợ", error="unsupported_openai_model")
                    continue
                if provider in {"qwen", "qwen-local"} and not qwen_cli:
                    job_store.update(job_id, status="failed", stage="runner_missing", message="Qwen Code runner chưa được cài trên VPS", error="qwen_cli_missing")
                    continue
                if provider == "openai" and not codex_cli:
                    job_store.update(job_id, status="failed", stage="runner_missing", message="Bộ chạy OpenAI API chưa được cài trên VPS", error="openai_runner_missing")
                    continue
                if provider == "qwen-local" and not _qwen_local_ready():
                    job_store.update(job_id, status="failed", stage="runner_not_ready", message=f"Qwen local chưa sẵn sàng; cần Ollama và model {QWEN_LOCAL_MODEL}", error="qwen_local_model_missing")
                    continue
            elif provider == "codex":
                if not codex_cli:
                    job_store.update(job_id, status="failed", stage="runner_missing", message="Codex CLI chưa được cài trên VPS", error="codex_cli_missing")
                    continue
                source_codex_home = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
                if not (source_codex_home / "auth.json").is_file():
                    job_store.update(job_id, status="failed", stage="runner_not_ready", message="Tài khoản Codex trên VPS chưa đăng nhập", error="codex_auth_missing")
                    continue
            else:
                job_store.update(job_id, status="failed", stage="provider_error", message="Nhà cung cấp agent không được hỗ trợ", error="unsupported_provider")
                continue

            # Both coding agents run under a disposable, non-root Linux UID.
            import pwd
            work_root = REPO_ROOT / ".backlot" / "agent-work" / job_id
            active_projects_dir = work_root / "projects"
            agent_name = f"omj{job_id[:12]}"
            home_dir = Path("/var/lib/openmontage-agent/sessions") / job_id
            created_user = subprocess.run(["/usr/sbin/useradd", "--system", "--no-create-home", "--home-dir", str(home_dir), "--shell", "/usr/sbin/nologin", agent_name], capture_output=True)
            if created_user.returncode != 0:
                job_store.update(job_id, status="failed", stage="runner_not_ready", message="Không tạo được runner riêng cho job", error="agent_user_create_failed")
                agent_name = None
                continue
            agent_account = pwd.getpwnam(agent_name)
            active_projects_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            input_dir = work_root / "inputs"
            input_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            if review_request and review_project_id:
                source_project = _safe_project_dir(str(review_project_id))
                resumed_project = active_projects_dir / str(review_project_id)
                shutil.copytree(source_project, resumed_project, symlinks=False)
                for path in [resumed_project, *resumed_project.rglob("*")]:
                    if path.is_symlink():
                        raise RuntimeError("project_contains_symlink")
                    os.chown(path, agent_account.pw_uid, agent_account.pw_gid)
                    os.chmod(path, 0o700 if path.is_dir() else 0o600)
            copied = []
            for uploaded in options.get("files", []):
                uploaded_path = str(uploaded.get("path", ""))
                # Check path safety before resolve (uploads dir is symlinked to /opt/openmontage-data-backup)
                candidate = REPO_ROOT / uploaded_path
                if not candidate.is_relative_to(REPO_ROOT):
                    raise RuntimeError("uploaded_file_missing")
                source = candidate.resolve()
                safe_name = (str(uploaded.get("name") or source.name).replace("\\", "/").rsplit("/", 1)[-1])
                destination = input_dir / f"{uuid.uuid4().hex[:8]}-{safe_name}"
                if not source.is_file():
                    raise RuntimeError("uploaded_file_missing")
                shutil.copy2(source, destination)
                copied.append({**uploaded, "path": str(destination), "name": destination.name})
            options["files"] = copied
            upload_policy = "Uploaded input files include a `role` field (`footage`, `music`, `narration`, `reference`, `avatar`, `logo`, `transcript`, or `source`). Respect those roles: use footage as source video, music as the approved music bed, narration as supplied voice, transcript as source text, and references only as visual references. Do not use unrelated file types as substitutes."
            if pipeline == "documentary-montage":
                footage_count = sum(item.get("role") == "footage" for item in copied)
                music_count = sum(item.get("role") == "music" for item in copied)
                upload_policy += f" Documentary Montage user inputs: {footage_count} uploaded footage clips and {music_count} uploaded music track(s). Use each uploaded footage clip at most once and prioritize these user files when matching planned slots. The pipeline requires one distinct video asset per scene slot; use available local/free stock tools only for remaining slots when actually accessible in this processing mode. If there still are not enough suitable distinct video clips, stop at the assets stage, write a clear blocker listing the number of slots and missing footage needed, and do not claim the production is complete or fabricate/duplicate/still-image-substitute clips. "
                upload_policy += "A supplied music file must be used. If `music_opt_out` is true, the user explicitly approved silence; record that opt-out in the brief and do not generate or add music."
            home_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            for path in [work_root, active_projects_dir, input_dir, home_dir]:
                os.chown(path, agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(path, 0o700)
            if provider in {"qwen", "qwen-local"}:
                qwen_config_dir = work_root / ".qwen"
                qwen_config_dir.mkdir(mode=0o700)
                (qwen_config_dir / ".env").write_text("", encoding="utf-8")
                os.chown(qwen_config_dir, agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(qwen_config_dir, 0o700)
                os.chown(qwen_config_dir / ".env", agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(qwen_config_dir / ".env", 0o600)
                if provider == "qwen-local":
                    qwen_home_dir = home_dir / ".qwen"
                    qwen_home_dir.mkdir(mode=0o700)
                    settings_path = qwen_home_dir / "settings.json"
                    settings_path.write_text(json.dumps({
                        "model": {"generationConfig": {
                            "contextWindowSize": 8192,
                            "samplingParams": {"max_tokens": 1024, "temperature": 0.1},
                        }},
                        "tools": {"disabled": ["get_goal", "update_goal", "notebook_edit"]},
                    }, ensure_ascii=False), encoding="utf-8")
                    os.chown(qwen_home_dir, agent_account.pw_uid, agent_account.pw_gid)
                    os.chmod(qwen_home_dir, 0o700)
                    os.chown(settings_path, agent_account.pw_uid, agent_account.pw_gid)
                    os.chmod(settings_path, 0o600)
            elif provider == "openai":
                codex_home = Path("/dev/shm") / f"openmontage-codex-{job_id}"
                codex_home.mkdir(parents=True, mode=0o700)
                login_env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(home_dir), "CODEX_HOME": str(codex_home), "LANG": "C.UTF-8"}
                try:
                    login = subprocess.run([codex_cli, "login", "--with-api-key"], input=(api_key + "\n").encode("utf-8"),
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, env=login_env)
                except (OSError, subprocess.TimeoutExpired):
                    login = None
                if login is None or login.returncode != 0 or not (codex_home / "auth.json").is_file():
                    job_store.update(job_id, status="failed", stage="openai_auth_failed", message="Không xác thực được OpenAI API key. Kiểm tra key và quyền API của tài khoản.", error="openai_api_key_login_failed")
                    continue
                os.chown(codex_home, agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(codex_home, 0o700)
                os.chown(codex_home / "auth.json", agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(codex_home / "auth.json", 0o600)
            elif provider == "codex":
                codex_home = home_dir / ".codex"
                codex_home.mkdir(mode=0o700)
                shutil.copy2(source_codex_home / "auth.json", codex_home / "auth.json")
                os.chown(codex_home, agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(codex_home, 0o700)
                os.chown(codex_home / "auth.json", agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(codex_home / "auth.json", 0o600)
            for path in work_root.rglob("*"):
                os.chown(path, agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(path, 0o700 if path.is_dir() else 0o600)
            os.chown(home_dir, agent_account.pw_uid, agent_account.pw_gid)
            os.chmod(home_dir, 0o700)
            qwen_local_project_id = None
            if provider == "qwen-local":
                # Give the small local model an explicit, canonical workspace.
                # It has repeatedly hallucinated project paths when asked to
                # discover/create one itself, which leaves Backlot with no
                # project marker and reports a misleading missing_output.
                qwen_local_project_id = str(review_project_id) if review_project_id else f"qwen-{job_id[:12]}"
                qwen_project_dir = active_projects_dir / qwen_local_project_id
                if not review_project_id:
                    from lib.checkpoint import init_project
                    title = next((line.strip() for line in reversed(prompt.splitlines()) if line.strip()), "Qwen video project")[:120]
                    qwen_project_dir = init_project(
                        qwen_local_project_id,
                        title=title,
                        pipeline_type=pipeline or "animated-explainer",
                        pipeline_dir=active_projects_dir,
                        style_playbook=str(options.get("visual_style") or _pipeline_default_visual_style(pipeline)),
                    )
                for path in [qwen_project_dir, *qwen_project_dir.rglob("*")]:
                    if path.is_symlink():
                        raise RuntimeError("project_contains_symlink")
                    os.chown(path, agent_account.pw_uid, agent_account.pw_gid)
                    os.chmod(path, 0o700 if path.is_dir() else 0o600)
            def demote_agent():
                os.setgroups([])
                os.setgid(agent_account.pw_gid)
                os.setuid(agent_account.pw_uid)

            if provider == "openrouter":
                project_id = str(review_project_id) if review_project_id else f"or-{job_id[:12]}"
                command = [sys.executable, str(REPO_ROOT / "backlot" / "openrouter_pipeline_agent.py")]
                # Short jobs (<=60s) auto-approve human gates (the UI
                # sends workflow_mode='guided', which would otherwise
                # stop the agent at stage 1 for review). Content itself
                # is model-driven for every job: synth-first/synth
                # fallback are disabled below (see env), because the
                # deterministic templates drifted off-topic.
                try:
                    _job_duration = int(float(options.get("duration_seconds") or 30))
                except (TypeError, ValueError):
                    _job_duration = 30
                _SHORT_VPS_PIPELINES = {
                    "animated-explainer", "animation", "avatar-spokesperson",
                    "cartoon-3d-short", "character-animation", "cinematic",
                    "clip-factory", "documentary-montage", "hybrid",
                    "localization-dub", "podcast-repurpose", "screen-demo",
                    "talking-head", "topic-broll",
                }
                _is_short_vps = pipeline in _SHORT_VPS_PIPELINES and _job_duration <= 60
                _job_workflow_mode = "ai_all" if _is_short_vps else str(options.get("workflow_mode") or "guided")
                _voice_sel = _voice_selection(options)
                try:
                    _TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    os.chmod(_TTS_CACHE_DIR, 0o1777)
                    _WHISPER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    os.chmod(_WHISPER_CACHE_DIR, 0o1777)
                except OSError:
                    pass
                env = {"PATH": f"/usr/local/bin:/usr/bin:/bin:{REPO_ROOT / '.venv' / 'bin'}", "HOME": str(home_dir), "LANG": "C.UTF-8",
                       "OPENROUTER_API_KEY": api_key,
                       "OPENROUTER_MODEL": str(options.get("openrouter_model") or options.get("model") or "openrouter/free"),
                       "OPENMONTAGE_PROMPT": prompt + "\n\nRender requirements:\n" + json.dumps(options, ensure_ascii=False),
                       "OPENMONTAGE_PIPELINE": pipeline,
                       "OPENMONTAGE_PROJECT_ID": project_id, "OPENMONTAGE_TITLE": prompt.strip().splitlines()[0][:120],
                       "OPENMONTAGE_DURATION": str(options.get("duration_seconds") or 30),
                       "OPENMONTAGE_MAX_OUTPUT_TOKENS": str(max(256, min(4096, int(options.get("max_output_tokens") or 1024)))),
                       "OPENMONTAGE_VISUAL_STYLE": str(options.get("visual_style") or _pipeline_default_visual_style(pipeline)),
                       "OPENMONTAGE_WORKFLOW_MODE": _job_workflow_mode,
                       "OPENMONTAGE_VOICE": str(options.get("voice") or "vieneu"),
                       "OPENMONTAGE_TTS_VOICE": _voice_sel["preset"],
                       "OPENMONTAGE_TTS_VOICE2": _voice_sel["voice2"],
                       "OPENMONTAGE_TTS_SPEED": str(_voice_sel["speed"]),
                       "OPENMONTAGE_TTS_CACHE_DIR": str(_TTS_CACHE_DIR),
                       "HF_HOME": str(_WHISPER_CACHE_DIR),
                       "PLAYWRIGHT_BROWSERS_PATH": str(_PLAYWRIGHT_BROWSERS_DIR),
                       "OPENMONTAGE_JOB_CLASS": str(options.get("job_class") or "standard"),
                       # Model-driven for every job (Bao decision
                       # 2026-12-12): synth-first deterministic templates
                       # produced off-topic narration and fake slide
                       # footage, so synthesis is fully disabled at the
                       # server level. Short jobs still auto-approve
                       # gates (ai_all above) but content is written by
                       # the model from the customer prompt.
                       "OPENMONTAGE_SYNTH_FIRST": str(options.get("synth_first") or "0"),
                       "OPENMONTAGE_SYNTH_FALLBACK": str(options.get("synth_fallback") or "0"),
                       "OPENMONTAGE_RENDER_RUNTIME": str(options.get("render_runtime") or ""),
                       "OPENMONTAGE_RENDERER_FAMILY": str(options.get("renderer_family") or ""),
                       "OPENMONTAGE_MAX_TURNS": str(max(48, min(200, int(options.get("max_turns") or 48)))),
                       "OPENMONTAGE_PROJECTS_DIR": str(active_projects_dir), "PYTHONPATH": str(REPO_ROOT)}
                # Same voice->env mapping as the MCP runner: preset name,
                # second voice, speed, and the VieNeu base/key binding.
                _apply_vieneu_env(env, media_keys, options, processing_mode, voice_owner)
                # Real WanGP scene media is allowed only while a Montage GPU
                # lease is actually running; otherwise the agent falls back
                # to local slides so short VPS jobs still complete.
                try:
                    _lease = gpu_sessions.active_lease() or {}
                except Exception:
                    _lease = {}
                if _lease.get("state") == "running" and _lease.get("pod_id"):
                    env["OPENMONTAGE_ALLOW_WANGP_MEDIA"] = "1"
                    env.setdefault("WANGP_API_TOKEN", os.environ.get("WANGP_API_TOKEN", "").strip())
                    env.setdefault("MONTAGE_WANGP_DIRECT_RENDER_ENABLED", "1")
                    env.setdefault("BACKLOT_INTERNAL_TOKEN", _INTERNAL_TOKEN)
                if processing_mode == "gpu":
                    # Do not expose the Wan2GP credential to the browser or
                    # non-GPU jobs. This isolated agent starts only after the
                    # provisioned Pod passes the authenticated worker+model
                    # health gate, then calls Wan2GP's API on that Pod.
                    wangp_token = os.environ.get("WANGP_API_TOKEN", "").strip()
                    if not wangp_token:
                        raise RuntimeError("WANGP_API_TOKEN chưa được cấu hình cho job GPU")
                    env.update({
                        "WANGP_API_TOKEN": wangp_token,
                        "MONTAGE_WANGP_DIRECT_RENDER_ENABLED": "1",
                        "OPENMONTAGE_GPU_MEDIA_ENABLED": "1",
                        "OPENMONTAGE_ALLOW_WANGP_MEDIA": "1",
                        "BACKLOT_INTERNAL_TOKEN": _INTERNAL_TOKEN,
                    })
            elif provider == "qwen":
                raise RuntimeError("Qwen runner đã bị loại bỏ; chọn OpenRouter trong Cài đặt")
            elif provider == "qwen-local":
                ollama_base_url = f"{OLLAMA_URL.rstrip('/')}/v1"
                manifest_path = REPO_ROOT / "pipeline_defs" / f"{pipeline}.yaml"
                producer_skill = REPO_ROOT / "skills" / "pipelines" / "topic-broll" / "executive-producer.md"
                project_path = active_projects_dir / str(qwen_local_project_id)
                manifest = load_pipeline_readonly(pipeline)
                # Expose only tools for this run's next stage so the local model does not
                # carry every media-tool schema in context through approval-gated stages.
                from lib.checkpoint import get_next_stage
                next_stage = get_next_stage(active_projects_dir, qwen_local_project_id, pipeline)
                stage_def = next((item for item in manifest.get("stages", [])
                                  if isinstance(item, dict) and item.get("name") == next_stage), None)
                pipeline_tool_names: set[str] = set()
                if stage_def:
                    for field in ("tools_available", "required_tools", "optional_tools", "fallback_tools"):
                        values = stage_def.get(field, [])
                        if isinstance(values, list):
                            pipeline_tool_names.update(str(value) for value in values if value)
                if next_stage in {"assets", "compose"}:
                    selected_voice = str(options.get("voice", "piper")).strip().lower()
                    if selected_voice in {"vieneu", "vieneu_tts"}:
                        pipeline_tool_names.add("vieneu_tts")
                    elif selected_voice in {"piper", "piper_local", "local"}:
                        pipeline_tool_names.add("piper_tts")
                mcp_config_path = qwen_config_dir / "mcp.json"
                mcp_env = {
                    "PYTHONPATH": str(REPO_ROOT),
                    "OPENMONTAGE_PROJECTS_DIR": str(active_projects_dir),
                    "OPENMONTAGE_PIPELINE": pipeline,
                    "OPENMONTAGE_PROJECT_ID": str(qwen_local_project_id),
                    "OPENMONTAGE_VISUAL_STYLE": str(options.get("visual_style") or _pipeline_default_visual_style(pipeline)),
                    "OPENMONTAGE_MCP_ALLOWED_TOOLS": ",".join(sorted(pipeline_tool_names)),
                }
                # The vieneu_tts MCP tool reads VIENEU_API_BASE_URL/KEY from
                # its own process env; without this it was allowed in the
                # tool list but could never reach a VieNeu server.
                _apply_vieneu_env(mcp_env, media_keys, options, processing_mode, voice_owner)
                mcp_config_path.write_text(json.dumps({
                    "mcpServers": {"openmontage": {
                        "command": str(REPO_ROOT / ".venv" / "bin" / "python"),
                        "args": [str(REPO_ROOT / "backlot" / "mcp_server.py")],
                        "env": mcp_env,
                    }}
                }, ensure_ascii=False), encoding="utf-8")
                os.chown(mcp_config_path, agent_account.pw_uid, agent_account.pw_gid)
                os.chmod(mcp_config_path, 0o600)
                prompt += (f"\n\nOpenMontage repo: {REPO_ROOT}. The exact selected pipeline manifest is {manifest_path}. "
                           f"The exact project workspace already exists: {project_path} (project id {qwen_local_project_id}). "
                           f"All artifacts and checkpoints MUST be written inside that exact folder; never invent a projects/topic-broll directory. "
                           f"Use only {media_policy}. {missing_api_policy} {upload_policy} "
                           "This request has already passed Backlot preflight. Follow every human_approval_default gate: "
                           "complete the current stage, write its canonical artifact and valid checkpoint, recording any required user choices and your recommendation in the artifact before stopping at the first awaiting_human gate. Never exit with only a chat question or draft-only artifact. "
                           "Do not attempt later stages past a gate. Do not render or claim a final MP4 unless all required gates have been approved. "
                           "If a real tool is unavailable, write a concrete blocker checkpoint instead of returning a prose-only summary. "
                           f"Uploaded files are listed below. Job options: {json.dumps(options, ensure_ascii=False)}")
                selected_skill = (producer_skill if pipeline == "topic-broll" else
                                  REPO_ROOT / "skills" / "pipelines" / pipeline / "research-director.md")
                command = [qwen_cli, "--bare", "--auth-type", "openai", "--model", QWEN_LOCAL_MODEL,
                           "--system-prompt",
                           (f"You are OpenMontage's production agent. Backlot already validated AGENT_GUIDE, the selected manifest, and checkpoint protocol; do not reread those large files. "
                            f"The exact project is {project_path} (id {qwen_local_project_id}); never create or guess another path. "
                            "First call openmontage.checkpoint_get_next_stage. Read only the returned stage director skill (limit 120 lines), once. "
                            "For research, use openmontage.web_search and openmontage.web_fetch. For media and rendering, use registered openmontage MCP tools, not invented shell commands. "
                            "Write each canonical artifact and a schema-valid checkpoint using openmontage.checkpoint_write. "
                            "Follow stage order and stop at the first human approval gate. Do not claim success without a valid checkpoint or verified MP4. "
                            "If a required tool is missing, write a concrete blocker checkpoint. Do not reread unchanged files or use goal/notebook tools."),
                           "--exclude-tools", "get_goal,update_goal,notebook_edit",
                           "--mcp-config", str(mcp_config_path),
                           "--openai-base-url", ollama_base_url, "--approval-mode", "yolo",
                           "--max-wall-time", "3h", "--max-tool-calls", "250",
                           "--output-format", "stream-json", "--include-directories", str(REPO_ROOT), "--prompt",
                           prompt + "\n\nRender requirements:\n" + json.dumps(options, ensure_ascii=False)]
                env = {"PATH": f"/usr/local/bin:/usr/bin:/bin:{REPO_ROOT / '.venv' / 'bin'}", "HOME": str(home_dir), "LANG": "C.UTF-8",
                       "OPENAI_API_KEY": "ollama", "OPENAI_BASE_URL": ollama_base_url, "OPENAI_MODEL": QWEN_LOCAL_MODEL,
                       "OPENMONTAGE_PROJECTS_DIR": str(active_projects_dir), "PYTHONPATH": str(REPO_ROOT), "QWEN_CODE_SUPPRESS_YOLO_WARNING": "1",
                       "QWEN_CODE_API_TIMEOUT_MS": "600000", "QWEN_STREAM_IDLE_TIMEOUT_MS": "600000",
                       "QWEN_STREAM_MAX_LIFETIME_MS": "1800000"}
            else:
                prompt += (f"\n\nOpenMontage repo: {REPO_ROOT}. Follow pipeline {pipeline}; write outputs only inside OPENMONTAGE_PROJECTS_DIR and do not modify source. "
                           f"Use {media_policy}. {missing_api_policy} {upload_policy} Follow the pipeline's human-approval gates: complete the current canonical artifact, write a valid checkpoint, and stop at the first awaiting-human gate. "
                           "Do not render before required approvals or claim an MP4 without verifying it. Record a concrete blocker if no real render path exists. Uploaded files are listed below.")
            if provider in {"openai", "codex"}:
                prompt += ("\n\nTOKEN EFFICIENCY: Work only on the next incomplete stage from saved checkpoints. Read AGENT_GUIDE.md and the selected pipeline manifest at most once; then read only that stage's director skill and schemas/tools it directly needs. "
                           "Do not dump the tool registry or repeat full files/tool outputs. Keep intermediate notes concise and reuse existing artifacts rather than reproducing them in context. "
                           "For research, start with up to 2 focused searches and 3 source pages; expand only when required to meet the manifest's evidence criteria. "
                           "These are efficiency limits, not permission to omit required artifact fields, evidence, validation, or approval gates.")
                command = [codex_cli, "exec", "--dangerously-bypass-approvals-and-sandbox", "-C", str(REPO_ROOT)]
                if provider == "openai":
                    command.extend(["--model", openai_model, "--json", "--ephemeral"])
                command.extend([
                    prompt + "\n\nRender requirements:\n" + json.dumps(options, ensure_ascii=False)])
                env = {"PATH": f"/usr/local/bin:/usr/bin:/bin:{REPO_ROOT / '.venv' / 'bin'}", "HOME": str(home_dir), "LANG": "C.UTF-8",
                       "CODEX_HOME": str(codex_home), "CODEX_NONINTERACTIVE": "1",
                       "OPENMONTAGE_PROJECTS_DIR": str(active_projects_dir), "PYTHONPATH": str(REPO_ROOT)}
            if review_request and review_project_id:
                stage_name = str(review_request.get("stage", ""))
                note = str(review_request.get("notes", ""))[:2000]
                if review_request.get("action") == "approve":
                    prompt += f"\n\nRESUME APPROVED PROJECT: Continue the existing project folder `{review_project_id}` from its saved checkpoints. The user explicitly approved stage `{stage_name}` in Backlot. Do not recreate or revise that approved stage. Use checkpoint.get_next_stage() and proceed from the next incomplete stage, stopping at the next required human gate. Preserve all existing artifacts and history."
                    next_name = str(review_request.get("next_stage", ""))
                    next_mode = str(review_request.get("next_stage_mode", "ai"))
                    next_content = str(review_request.get("next_stage_content", ""))
                    if next_name and next_mode == "manual" and next_content:
                        prompt += (
                            f"\n\nNEXT STAGE CUSTOMER INPUT: The next incomplete stage is `{next_name}`. "
                            "The customer chose to prepare it themselves using the following template content. Treat it as the source of truth: do not invent, brainstorm, rewrite, or expand the creative material. "
                            "Only map it into the stage's canonical artifact/schema, preserve wording and intent, and identify any missing required fields at the normal review gate. "
                            "Set artifact metadata.input_mode='manual'. Complete this next stage, self-review it, write its canonical artifact and checkpoint awaiting human approval, then stop before any later stage.\n"
                            + json.dumps(next_content, ensure_ascii=False)
                        )
                    elif next_name:
                        prompt += (
                            f"\n\nNEXT STAGE CUSTOMER INPUT: The next incomplete stage is `{next_name}` and the customer chose AI preparation. "
                            "Follow that stage's director skill and produce its canonical artifact. Stop at its review gate before starting later stages."
                        )
                else:
                    prompt += f"\n\nREVISE CURRENT REVIEW GATE: Continue the existing project folder `{review_project_id}`. The user requested changes to stage `{stage_name}` and left these notes: {note!r}. Revise that stage and its artifacts to address the notes, preserve the existing project/history, self-review, then write a fresh awaiting_human checkpoint and stop. Do not proceed to a later stage until the user approves."
                if provider == "openrouter":
                    env["OPENMONTAGE_PROMPT"] = prompt + "\n\nRender requirements:\n" + json.dumps(options, ensure_ascii=False)
                elif provider in {"qwen", "qwen-local"}:
                    command[-1] = prompt + "\n\nRender requirements:\n" + json.dumps(options, ensure_ascii=False)
                else:
                    command[-1] = prompt + "\n\nRender requirements:\n" + json.dumps(options, ensure_ascii=False)
            # Provider tools read their conventional environment names. These
            # values live only in the disposable job process environment and
            # are erased from this worker's secret map as soon as the job starts.
            if processing_mode == "gpu":
                # Recheck immediately before launching a queued runner, then
                # pass the authenticated worker binding into that isolated
                # process. VideoCompose consumes these only for Remotion jobs;
                # neither URL nor token is persisted in the job payload/log.
                gpu_health = await _refresh_gpu_worker_binding()
                gpu_url = os.environ.get("MONTAGE_GPU_RENDER_URL", "").strip()
                gpu_token = os.environ.get("MONTAGE_GPU_RENDER_TOKEN", "").strip()
                if not gpu_health or not gpu_url or not gpu_token:
                    job_store.update(
                        job_id, status="failed", stage="gpu_worker_unavailable",
                        message="GPU worker không còn sẵn sàng; không chạy job trên cấu hình cũ.",
                        error="gpu_worker_unavailable", pid=None,
                    )
                    _volatile_job_secrets.pop(job_id, None)
                    _volatile_media_secrets.pop(job_id, None)
                    continue
                env["MONTAGE_GPU_RENDER_URL"] = gpu_url
                env["MONTAGE_GPU_RENDER_TOKEN"] = gpu_token
                if provider == "openrouter":
                    prompt += (
                        "\n\nGPU MEDIA COMMAND ROUTE: This Backlot job was held in the persistent GPU queue. "
                        "The selected Pod is now provisioned, and Backlot has verified the authenticated Montage worker, GPU, "
                        "Wan2GP API/model catalog, and password-gated Studio before starting this agent. In the assets stage, "
                        "use the registered wan2gp_api_video tool for any approved generated video clips: call catalog, inspect "
                        "the exact model schema, then generate once with a project-local output_path. The tool submits the command "
                        "to the ready Pod's Wan2GP API, tracks its job, and downloads the MP4 before returning. Do not send a "
                        "generation request before this stage or retry a timed-out generation blindly. Final Remotion composition "
                        "is a separate render request to the same Pod's authenticated worker."
                    )
                    env["OPENMONTAGE_PROMPT"] = prompt + "\n\nRender requirements:\n" + json.dumps(options, ensure_ascii=False)
            env.update(media_keys)
            _apply_vieneu_env(env, media_keys, options, processing_mode, voice_owner)
            # Bao-only mode: no third-party provider aliases are forwarded.
            # The agent materializes these customer uploads (with their
            # roles) into the project before its assets stage runs.
            env["OPENMONTAGE_UPLOADED_FILES"] = json.dumps(options.get("files", []) or [], ensure_ascii=False)
            with log_path.open("ab") as log:
                os.chmod(log_path, 0o600)
                current = job_store.get_internal(job_id)
                if current and current["status"] == "cancel_requested":
                    job_store.update(job_id, status="cancelled", stage="cancelled", message="Đã huỷ trước khi runner khởi động", pid=None)
                    continue
                agent_cwd = REPO_ROOT if provider == "qwen-local" else work_root
                process = subprocess.Popen(command, cwd=str(agent_cwd), stdout=log, stderr=subprocess.STDOUT,
                                           start_new_session=True, env=env, preexec_fn=demote_agent)
                job_store.update(job_id, pid=process.pid, log_path=str(log_path), stage="agent", progress=5, message=f"{provider.capitalize()} đang chạy")
                while process.poll() is None:
                    current = job_store.get_internal(job_id)
                    if current and current["status"] == "cancel_requested":
                        try:
                            os.killpg(process.pid, signal.SIGCONT)
                        except ProcessLookupError:
                            pass
                        try:
                            os.killpg(process.pid, signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                        try:
                            process.wait(timeout=8)
                        except subprocess.TimeoutExpired:
                            try: os.killpg(process.pid, signal.SIGKILL)
                            except ProcessLookupError: pass
                        break
                    if current and current["status"] == "paused":
                        await asyncio.sleep(1)
                        continue
                    if not (current or {}).get("result_project") and active_projects_dir.is_dir():
                        created = [p for p in active_projects_dir.iterdir() if p.is_dir() and not p.is_symlink() and (active_projects_dir != PROJECTS_DIR or p.name not in projects_before)]
                        if created:
                            active_project = max(created, key=lambda p: p.stat().st_mtime).name
                            if active_projects_dir == PROJECTS_DIR:
                                job_store.update(job_id, result_project=active_project)
                    stage, progress = _infer_progress(log_path, active_projects_dir)
                    job_store.update(job_id, stage=stage, progress=progress, message=f"Đang xử lý: {stage}")
                    await asyncio.sleep(2)
                code = process.wait()
                if provider == "openai":
                    _record_openai_usage(job_id, log_path, openai_model)
                # A runner can finish while a detached helper remains in its process group.
                # Stop every child before inspecting or moving its output tree.
                try: os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
                await asyncio.sleep(0.2)
                try: os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError: pass
                current = job_store.get_internal(job_id)
                if current and current["status"] == "cancel_requested":
                    job_store.update(job_id, status="cancelled", stage="cancelled", message="Đã huỷ", progress=0, pid=None)
                elif code == 0:
                    candidates = [p for p in active_projects_dir.iterdir() if p.is_dir() and not p.is_symlink() and not _has_symlink(p) and (active_projects_dir != PROJECTS_DIR or p.name not in projects_before)] if active_projects_dir.is_dir() else []
                    project_id = None
                    if candidates and active_projects_dir != PROJECTS_DIR:
                        PROJECTS_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
                        os.chmod(PROJECTS_DIR, 0o700)
                        if review_project_id:
                            source = active_projects_dir / str(review_project_id)
                            project_id = str(review_project_id)
                        else:
                            source = max(candidates, key=lambda p: (bool(list(p.glob("checkpoint_*.json"))), p.stat().st_mtime_ns))
                            project_id = source.name
                            if (PROJECTS_DIR / project_id).exists():
                                project_id = f"{provider}_{job_id[:8]}_{uuid.uuid4().hex[:6]}"
                        _rebind_project_id(source, project_id)
                        destination = PROJECTS_DIR / project_id
                        if review_project_id and destination.exists():
                            backup_root = REPO_ROOT / ".backlot" / "state" / "project-revisions"
                            backup_root.mkdir(parents=True, exist_ok=True, mode=0o700)
                            backup = backup_root / f"{project_id}-{uuid.uuid4().hex}"
                            destination.rename(backup)
                            try:
                                shutil.move(str(source), str(destination))
                            except Exception:
                                backup.rename(destination)
                                raise
                            shutil.rmtree(backup, ignore_errors=True)
                        else:
                            shutil.move(str(source), str(destination))
                        for path in [destination, *destination.rglob("*")]:
                            os.chown(path, 0, 0)
                            executable = bool(path.stat().st_mode & 0o111)
                            os.chmod(path, 0o700 if path.is_dir() or executable else 0o600)
                    elif candidates:
                        project_id = max(candidates, key=lambda p: p.stat().st_mtime).name
                    if project_id:
                        job_store.update(job_id, result_project=project_id)
                        _invalidate_summary(project_id)
                        checkpoint = _awaiting_checkpoint(PROJECTS_DIR / project_id)
                        if checkpoint:
                            if provider in _API_AGENT_PROVIDERS and api_key:
                                _volatile_job_secrets[job_id] = api_key
                            if media_keys:
                                _volatile_media_secrets[job_id] = media_keys
                            gate_stage = str(checkpoint.get("stage", "review"))
                            job_store.update(job_id, status="awaiting_review", stage=gate_stage, progress=100,
                                             message=f"Storyboard đã sẵn sàng. Đang chờ bạn duyệt bước {gate_stage}.", pid=None)
                            continue
                    output_files = []
                    if project_id:
                        output_root = PROJECTS_DIR / project_id
                        output_files = [p for p in output_root.rglob("*") if p.is_file() and p.suffix.lower() == ".mp4" and not _IGNORE_PARTS.intersection(p.parts) and any(part.lower() in {"renders", "exports", "output"} for part in p.relative_to(output_root).parts)]
                    if output_files:
                        job_store.update(job_id, status="completed", stage="completed", progress=100, message="Đã render video", pid=None, result_project=project_id)
                    else:
                        job_store.update(job_id, status="failed", stage="missing_output", progress=95, message="Agent kết thúc nhưng chưa tạo video đầu ra hoặc điểm duyệt nào. Mở storyboard để xem lỗi hoặc chạy lại.", pid=None, result_project=project_id, error="video_output_missing")
                else:
                    job_store.update(job_id, status="failed", stage="failed", message=f"{provider} runner gặp lỗi (mã {code})", error=f"exit_code:{code}", pid=None)
        except Exception as exc:
            _logger.exception("job execution failed job=%s", job_id)
            try:
                job_store.update(job_id, status="failed", stage="failed", message="Không chạy được job", error=type(exc).__name__, pid=None)
            except Exception:
                # Never let the failure-marking itself kill the queue loop:
                # a wedged runner blocks every queued job behind it.
                _logger.exception("failed to mark job failed job=%s", job_id)
        finally:
            if process is not None and process.poll() is None:
                try: os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError: pass
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    try: os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError: pass
            if proxy:
                proxy.close()
            if provider == "openai":
                shutil.rmtree(Path("/dev/shm") / f"openmontage-codex-{job_id}", ignore_errors=True)
            if work_root and work_root.exists():
                shutil.rmtree(work_root, ignore_errors=True)
            if agent_name:
                _delete_agent_account(agent_name)


async def _run_wan2gp_queue() -> None:
    """Execute direct Wan2GP jobs on a dedicated loop.

    Pipeline jobs occupy _run_job_queue for their whole agent subprocess
    run. An agent that submits a scene generation into the shared queue
    and waits for it would deadlock against that single loop. Running
    wan2gp_direct jobs here (still gated on the same GPU worker health
    check) lets scene media resolve while the pipeline keeps running.
    Jobs remain strictly sequential within this loop, on the one Pod.
    """
    while True:
        try:
            queued = await asyncio.to_thread(job_store.count_queued_wan2gp)
            gpu_health = await _refresh_gpu_worker_binding() if queued else None
            job_id = await asyncio.to_thread(job_store.next_queued_wan2gp) if (queued and gpu_health) else None
        except asyncio.CancelledError:
            raise
        except Exception:
            _logger.exception("Wan2GP queue claim failed; retrying")
            await asyncio.sleep(2)
            continue
        if not job_id:
            try:
                await asyncio.wait_for(_gpu_queue_wakeup.wait(), timeout=2)
            except asyncio.TimeoutError:
                pass
            _gpu_queue_wakeup.clear()
            continue
        job = await asyncio.to_thread(job_store.get_internal, job_id)
        if not job:
            continue
        log_path = Path(str(job["log_path"])) if job.get("log_path") else _wan2gp_job_log_path(job_id)
        try:
            await _run_wan2gp_direct_job(job_id, job["payload"], log_path)
        except asyncio.CancelledError:
            raise
        except Exception:
            _logger.exception("Wan2GP direct job %s crashed", job_id)
            try:
                job_store.update(
                    job_id, status="failed", stage="failed",
                    message="Worker Wan2GP lỗi nội bộ", error="wan2gp_runner_crash",
                )
            except Exception:
                pass


async def _run_wan2gp_direct_job(job_id: str, payload: dict, log_path: Path) -> None:
    """Run a queued Wan2GP request only after the GPU worker health gate passes."""
    project_id = f"wan2gp-{job_id}"
    project_dir = PROJECTS_DIR / project_id
    # WanGP artifacts keep their native extensions in this per-job directory.
    output_rel = f"{project_id}/renders"
    options = payload.get("options") if isinstance(payload.get("options"), dict) else {}

    def log(event: str, **fields) -> None:
        _append_wan2gp_job_log(job_id, event, **fields)
        if event == "wan2gp_remote_job_progress":
            try:
                remote_progress = max(0, min(100, int(fields.get("progress", 0) or 0)))
                progress = 5 + round(remote_progress * 0.9)
                detail = str(fields.get("remote_message") or "Wan2GP đang render")[:400]
                job_store.update(
                    job_id, stage="wan2gp_rendering", progress=progress,
                    message=f"Wan2GP đang render · {remote_progress}% · {detail}",
                    log_path=str(log_path), result_project=project_id,
                )
            except (TypeError, ValueError):
                pass

    try:
        (project_dir / "renders").mkdir(parents=True, exist_ok=True, mode=0o700)
        lease = await asyncio.to_thread(gpu_sessions.active_lease) or {}
        if lease.get("pod_id"):
            job = await asyncio.to_thread(job_store.get_internal, job_id)
            if job and isinstance(job.get("payload"), dict):
                job_payload = job["payload"]
                if job_payload.get("runpod_pod_id") != lease["pod_id"]:
                    job_payload["runpod_pod_id"] = lease["pod_id"]
                    await asyncio.to_thread(job_store.update_payload, job_id, job_payload)
        log("wan2gp_dispatch_started", model_type=payload.get("model_type"),
            gpu_type=gpu_sessions.PILOT_GPU_TYPE,
            gpu_rate_usd_per_hour=lease.get("rate_usd_per_hour"),
            gpu_lease_started_at=lease.get("started_at"),
            output_path=f"projects/{output_rel}", parameters={key: options.get(key) for key in
                ("width", "height", "num_frames", "num_inference_steps", "seed") if key in options},
            settings=options.get("settings", {}))
        job_store.update(job_id, stage="wan2gp_model_loading", progress=5,
                         message="GPU đã sẵn sàng; Wan2GP đang nạp model và xử lý yêu cầu",
                         log_path=str(log_path), result_project=project_id)
        from tools.video.wan2gp_api_video import Wan2GPApiVideo
        wan2gp = Wan2GPApiVideo()
        schema = await asyncio.to_thread(
            wan2gp._request, "GET",
            f"/model-schema/{quote(str(payload.get('model_type', '')), safe='')}", timeout=30,
        )
        schema_fingerprint = hashlib.sha256(json.dumps(
            schema, ensure_ascii=False, sort_keys=True, default=str,
        ).encode("utf-8")).hexdigest()
        log("wan2gp_live_schema_verified", model_type=payload.get("model_type"),
            schema_sha256=schema_fingerprint,
            defaults=(schema.get("defaults", {}) if isinstance(schema, dict) else {}),
            setting_count=len(schema.get("setting_values", {})) if isinstance(schema, dict)
            and isinstance(schema.get("setting_values"), dict) else None)

        tool_inputs = {
            "operation": "generate",
            "model_type": str(payload.get("model_type", "")),
            "prompt": str(payload.get("prompt", "")),
            "output_path": output_rel,
            "max_wait_seconds": int(options.get("max_wait_seconds", 1800)),
        }
        for key in ("width", "height", "num_frames", "num_inference_steps", "seed"):
            if options.get(key) is not None:
                tool_inputs[key] = options[key]
        if isinstance(options.get("settings"), dict):
            tool_inputs["settings"] = options["settings"]
        tool_inputs["_event_callback"] = log
        tool_inputs["_cancel_requested"] = lambda: (
            (job_store.get_internal(job_id) or {}).get("status") == "cancel_requested"
        )

        result = await asyncio.to_thread(wan2gp.execute, tool_inputs)
        if not result.success:
            result_status = str((result.data or {}).get("status", "")).lower()
            if result_status in {"cancelled", "canceled"}:
                job_store.update(job_id, status="cancelled", stage="cancelled", progress=0,
                                 message="Wan2GP đã xác nhận hủy job.", log_path=str(log_path))
                return
            error = str(result.error or "Wan2GP không tạo được media")[:1200]
            log("wan2gp_generation_failed", model_type=payload.get("model_type"), error=error)
            job_store.update(job_id, status="failed", stage="wan2gp_failed", progress=100,
                             message="Wan2GP không tạo được video; mở log job để xem lỗi.",
                             error=error, result_project=project_id)
            return
        output_values = (result.data or {}).get("outputs", [])
        output_dir = (PROJECTS_DIR / project_id / "renders").resolve()
        outputs = [Path(str(value)).resolve() for value in output_values if isinstance(value, str)]
        if not outputs or any(not path.is_file() or not path.is_relative_to(output_dir) for path in outputs):
            raise RuntimeError("wan2gp_output_path_invalid")
        log("wan2gp_generation_completed", model_type=payload.get("model_type"),
            duration_seconds=result.duration_seconds,
            output_count=len(outputs), outputs=[{"name": path.name, "bytes": path.stat().st_size} for path in outputs],
            wan2gp_job_id=(result.data or {}).get("job_id"))
        job_store.update(job_id, status="completed", stage="completed", progress=100,
                         message=f"Wan2GP đã tạo {len(outputs)} tệp media; mở kết quả job để tải.",
                         result_project=project_id, log_path=str(log_path))
    except Exception as exc:
        error = type(exc).__name__
        log("wan2gp_dispatch_error", model_type=payload.get("model_type"), error=error)
        job_store.update(job_id, status="failed", stage="wan2gp_failed", progress=100,
                         message="Lỗi khi xử lý job Wan2GP; mở log job để xem lỗi.",
                         error=error, result_project=project_id, log_path=str(log_path))


def _infer_progress(log_path: Path, projects_dir: Path | None = None) -> tuple[str, int]:
    """Infer progress only from persisted stage checkpoints, never prompt/log keywords."""
    stage_progress = {
        "research": 12, "idea": 16, "proposal": 22, "script": 35,
        "scene_plan": 48, "assets": 65, "edit": 78, "compose": 90, "publish": 96,
    }
    if projects_dir and projects_dir.is_dir():
        checkpoints = [path for path in projects_dir.glob("*/checkpoint_*.json") if path.is_file()]
        if checkpoints:
            latest = max(checkpoints, key=lambda path: path.stat().st_mtime_ns)
            stage = latest.stem.removeprefix("checkpoint_")
            if stage in stage_progress:
                return stage, stage_progress[stage]
    return "agent", 5


def _ui_html(name: str, assets: tuple[str, ...]) -> HTMLResponse:
    html = (UI_DIR / name).read_text(encoding="utf-8")
    for asset in assets:
        path = UI_DIR / asset
        if path.is_file():
            version = str(int(path.stat().st_mtime))
            html = html.replace(f"/ui/{asset}", f"/ui/{asset}?v={version}")
    return HTMLResponse(html)


class ChangeHub:
    """Fan-out of project-change notifications to SSE subscribers.

    Subscriptions are filtered: a board subscribed to one project only ever
    receives that project's ids, so unrelated-project bursts can't flood its
    queue and starve out the one notification it actually needs.
    """

    def __init__(self) -> None:
        self._subscribers: dict[asyncio.Queue, Optional[str]] = {}

    def subscribe(self, project_id: Optional[str] = None) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        self._subscribers[q] = project_id
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.pop(q, None)

    def publish(self, project_id: str) -> None:
        for q, only in list(self._subscribers.items()):
            if only is not None and only != project_id:
                continue
            try:
                q.put_nowait(project_id)
            except asyncio.QueueFull:
                # Queue holds only THIS subscriber's relevant ids, so a full
                # queue already guarantees a pending wake-up → safe to drop.
                pass


hub = ChangeHub()

# Library summaries are expensive to derive (full state parse per project);
# cache per project and invalidate from the watcher.
_summary_cache: dict[str, dict] = {}


def _invalidate_summary(project_id: str) -> None:
    _summary_cache.pop(project_id, None)


def _cached_summaries() -> list[dict]:
    if not PROJECTS_DIR.is_dir():
        return []
    summaries = []
    for entry in sorted(PROJECTS_DIR.iterdir()):
        if not entry.is_dir() or entry.is_symlink() or entry.name.startswith(("_", ".")):
            continue
        cached = _summary_cache.get(entry.name)
        if cached is None:
            try:
                cached = summarize_project(entry)
            except Exception:
                cached = {
                    "project_id": entry.name, "title": entry.name,
                    "pipeline_type": "unknown", "has_pipeline_state": False,
                    "poster": None, "live": False, "last_activity": 0,
                    "active_stage": None, "awaiting_human": False,
                    "stage_states": [], "completed_count": 0,
                    "render_count": 0, "scene_count": 0, "error": "unreadable",
                }
            _summary_cache[entry.name] = cached
        summaries.append(cached)
    summaries.sort(key=lambda s: (not s["live"], -(s["last_activity"] or 0)))
    return summaries


# Watch-loop hot path: pure string comparison, no per-path filesystem calls
# (change batches can be thousands of paths during a render).
import os as _os

_PROJECTS_ROOT_STR = _os.path.normcase(str(PROJECTS_DIR.resolve()))


def _project_of_change(path_str: str) -> Optional[str]:
    """Map a changed filesystem path to a project id (None = irrelevant)."""
    norm = _os.path.normcase(_os.path.normpath(path_str))
    if not norm.startswith(_PROJECTS_ROOT_STR):
        return None
    rel = norm[len(_PROJECTS_ROOT_STR):].lstrip("\\/")
    if not rel:
        return None
    parts = rel.replace("\\", "/").split("/")
    if _IGNORE_PARTS.intersection(parts):
        return None
    return parts[0]


async def _watch_projects() -> None:
    """Background task: watch projects/ and publish debounced changes."""
    try:
        from watchfiles import awatch
    except ImportError:
        return  # watcher unavailable → board still works via manual refresh
    if not PROJECTS_DIR.is_dir():
        return
    async for changes in awatch(PROJECTS_DIR, recursive=True, step=400):
        touched: set[str] = set()
        for _change, path_str in changes:
            pid = _project_of_change(path_str)
            if pid:
                touched.add(pid)
        for pid in touched:
            _invalidate_summary(pid)
            hub.publish(pid)


def _init_video_director_jobs(db: sqlite3.Connection) -> None:
    """Tạo bảng video_director_jobs nếu chưa tồn tại (theo schema spec)."""
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS video_director_jobs (
          id TEXT PRIMARY KEY,
          user_id INTEGER NOT NULL,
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


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Own and cleanly stop the project watcher with FastAPI's lifespan API."""

    task = asyncio.create_task(_watch_projects())
    global _job_wakeup, _gpu_queue_wakeup
    _job_wakeup = asyncio.Event()
    _gpu_queue_wakeup = asyncio.Event()
    backlot_data = REPO_ROOT / ".backlot"
    backlot_data.mkdir(parents=True, exist_ok=True, mode=0o711)
    os.chmod(backlot_data, 0o711)
    (backlot_data / "agent-work").mkdir(mode=0o711, exist_ok=True)
    os.chmod(backlot_data / "agent-work", 0o711)
    import sqlite3
    _vd_db_path = REPO_ROOT / ".backlot" / "state" / "jobs.sqlite3"
    _vd_db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _vd_db = sqlite3.connect(str(_vd_db_path), timeout=15)
    _vd_db.row_factory = sqlite3.Row
    _init_video_director_jobs(_vd_db)
    _vd_db.commit()
    _vd_db.close()
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(PROJECTS_DIR, 0o700)
    app.state.auth_sessions = {}
    jobs_task = asyncio.create_task(_run_job_queue())
    gpu_watchdog_task = asyncio.create_task(_run_gpu_lease_watchdog())
    gpu_queue_task = asyncio.create_task(_run_gpu_queue_scheduler())
    wan2gp_queue_task = asyncio.create_task(_run_wan2gp_queue())
    app.state.watch_task = task
    app.state.jobs_task = jobs_task
    app.state.gpu_watchdog_task = gpu_watchdog_task
    app.state.gpu_queue_task = gpu_queue_task
    app.state.wan2gp_queue_task = wan2gp_queue_task
    try:
        yield
    finally:
        task.cancel()
        jobs_task.cancel()
        gpu_watchdog_task.cancel()
        gpu_queue_task.cancel()
        wan2gp_queue_task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        with suppress(asyncio.CancelledError):
            await jobs_task
        with suppress(asyncio.CancelledError):
            await gpu_watchdog_task
        with suppress(asyncio.CancelledError):
            await gpu_queue_task
        with suppress(asyncio.CancelledError):
            await wan2gp_queue_task


async def _run_gpu_lease_watchdog() -> None:
    """Reconcile an active RunPod lease after startup and throughout runtime.

    This only reconciles an already-created lease. It retries a failed
    user-requested stop; it never imposes a spend cap.
    """
    while True:
        snapshot = {}
        try:
            snapshot = await asyncio.to_thread(gpu_sessions.ledger_snapshot)
            if snapshot["state"] in {"running", "stopping", "stop_failed"}:
                pod_id = str(snapshot.get("pod_id") or "")
                if not os.environ.get("RUNPOD_API_KEY", "").strip():
                    _logger.critical("GPU lease is active but RunPod API credential is unavailable to the watchdog")
                else:
                    client = RunPodClient()
                    await asyncio.to_thread(gpu_sessions.watchdog_tick, client.get_pod, client.delete_pod)
                    updated = await asyncio.to_thread(gpu_sessions.ledger_snapshot)
                    if pod_id and updated.get("state") == "stopped":
                        _log_wan2gp_jobs_for_pod(
                            pod_id, "pod_stopped_confirmed", stop_reason=updated.get("stop_reason"),
                            final_gpu_spend_usd=updated.get("spent_usd"),
                            stopped_at=datetime.now(timezone.utc).isoformat(),
                        )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            try:
                if snapshot.get("state") in {"stopping", "stop_failed"} and snapshot.get("pod_id"):
                    _log_wan2gp_jobs_for_pod(str(snapshot["pod_id"]), "pod_stop_retry_failed",
                                             error_type=type(exc).__name__)
            except Exception:
                pass
            _logger.error("GPU lease watchdog tick failed (%s); will retry", type(exc).__name__)
        try:
            await _refresh_gpu_worker_binding()
        except Exception as exc:
            _logger.error("GPU worker health refresh failed (%s)", type(exc).__name__)
        await asyncio.sleep(gpu_sessions.POLL_SECONDS)


async def _create_gpu_pod() -> dict:
    """Create exactly one priced pilot Pod after a queue/manual trigger."""
    static = await asyncio.to_thread(runpod_readiness.inspect_runpod_readiness)
    if not static.get("ready"):
        raise RuntimeError("GPU chưa sẵn sàng: " + " ".join(static.get("blockers", [])))
    await asyncio.to_thread(gpu_sessions.mark_creating)
    pod = None
    rate = None
    cleanup_attempted = False
    try:
        client = RunPodClient()
        pod = await asyncio.to_thread(client.create_pilot_pod)
        rate = pod_hourly_cost(pod)
        _log_queued_wan2gp_jobs("pod_created", pod_id=pod.get("id"),
                                 gpu_type=gpu_sessions.PILOT_GPU_TYPE,
                                 rate_usd_per_hour=rate,
                                 provider_status=pod_lifecycle_status(pod))
        if rate is None:
            await asyncio.to_thread(gpu_sessions.record_unpriced_pod_for_cleanup, str(pod["id"]),
                                    rate_usd_per_hour=None)
            cleanup_attempted = True
            cleanup = await asyncio.to_thread(client.delete_pod, str(pod["id"]))
            if cleanup.get("confirmed"):
                await asyncio.to_thread(gpu_sessions.stop_lease_confirmed, "provider_price_missing")
                _log_queued_wan2gp_jobs("pod_stop_confirmed", pod_id=pod.get("id"),
                                         reason="provider_price_missing", rate_usd_per_hour=None)
            else:
                _logger.critical("RunPod created an unpriced GPU Pod and termination was not confirmed")
                _log_queued_wan2gp_jobs("pod_stop_unconfirmed", pod_id=pod.get("id"),
                                         reason="provider_price_missing")
            raise RuntimeError("RunPod không trả đơn giá hợp lệ; Backlot đã gửi lệnh dừng Pod và watchdog sẽ tiếp tục xác nhận.")
        await asyncio.to_thread(gpu_sessions.start_lease_record, str(pod["id"]), rate)
    except Exception:
        if pod and pod.get("id") and not cleanup_attempted:
            try:
                await asyncio.to_thread(gpu_sessions.record_unpriced_pod_for_cleanup, str(pod["id"]),
                                        rate_usd_per_hour=rate, reason="pod_setup_failed")
                cleanup = await asyncio.to_thread(RunPodClient().delete_pod, str(pod["id"]))
                if cleanup.get("confirmed"):
                    await asyncio.to_thread(gpu_sessions.stop_lease_confirmed, "pod_setup_failed")
                    _log_queued_wan2gp_jobs("pod_stop_confirmed", pod_id=pod.get("id"),
                                             reason="pod_setup_failed", rate_usd_per_hour=rate)
                else:
                    _log_queued_wan2gp_jobs("pod_stop_unconfirmed", pod_id=pod.get("id"),
                                             reason="pod_setup_failed", rate_usd_per_hour=rate)
            except Exception:
                _logger.critical("Failed to confirm cleanup of newly created GPU Pod")
        else:
            await asyncio.to_thread(gpu_sessions.mark_create_failed)
        raise
    return {"ok": True, "state": "starting", "worker_ready": False,
            "gpu_type": gpu_sessions.PILOT_GPU_TYPE, "cost_per_hr": round(rate, 4),
            "managed_by_runpod": True, "pod_id": str(pod["id"]),
            "message": "Đã tạo Pod GPU pilot. Đang chờ worker khởi động và qua kiểm tra sức khỏe."}


async def _run_gpu_queue_scheduler() -> None:
    """Provision when the persistent Backlot GPU queue reaches its policy."""
    threshold = max(1, int(os.environ.get("MONTAGE_GPU_QUEUE_MIN_JOBS", "20")))
    max_wait = max(60, int(os.environ.get("MONTAGE_GPU_QUEUE_MAX_WAIT_SECONDS", "86400")))
    while True:
        try:
            status = await asyncio.to_thread(job_store.gpu_queue_status, threshold=threshold, max_wait_seconds=max_wait)
            lease = await asyncio.to_thread(gpu_sessions.active_lease)
            lease_can_start = not lease or lease.get("state") in {"stopped", "create_failed"}
            if status["should_start"] and lease_can_start:
                _log_queued_wan2gp_jobs("pod_provisioning_started", trigger=status.get("trigger"),
                                         queue_count=status.get("queued"), gpu_type=gpu_sessions.PILOT_GPU_TYPE)
                try:
                    provisioned = await _create_gpu_pod()
                except Exception as exc:
                    _log_queued_wan2gp_jobs("pod_provisioning_failed", trigger=status.get("trigger"),
                                             error_type=type(exc).__name__, error=str(exc)[:1200])
                    raise
                await asyncio.to_thread(job_store.clear_gpu_queue_start_request)
                _logger.info("GPU queue provisioned after %s trigger (%s queued)", status.get("trigger"), status["queued"])
                tagged = await asyncio.to_thread(job_store.tag_wan2gp_jobs_for_pod,
                                                  str(provisioned.get("pod_id", "")))
                _log_wan2gp_jobs_for_pod(str(provisioned.get("pod_id", "")), "pod_provisioned",
                                         trigger=status.get("trigger"),
                                         gpu_type=provisioned.get("gpu_type"),
                                         gpu_rate_usd_per_hour=provisioned.get("cost_per_hr"),
                                         lease_state=provisioned.get("state"),
                                         tagged_direct_jobs=len(tagged))
                if _job_wakeup:
                    _job_wakeup.set()
            elif lease and lease.get("state") == "running":
                worker = await _refresh_gpu_worker_binding()
                if worker:
                    if status.get("force_start"):
                        await asyncio.to_thread(job_store.clear_gpu_queue_start_request)
                    if status["queued"] and _job_wakeup:
                        _job_wakeup.set()
                    running_jobs = await asyncio.to_thread(job_store.gpu_running_jobs)
                    if not status["queued"] and not running_jobs and not status.get("force_start"):
                        # Output has already been downloaded before a direct
                        # Wan2GP job leaves `running`. Require WanGP itself to
                        # confirm idle, then recheck our durable queue before
                        # requesting deletion so a task still rendering on the
                        # Pod can never be cut off.
                        from tools.video.wan2gp_api_video import Wan2GPApiVideo
                        health = await asyncio.to_thread(
                            Wan2GPApiVideo()._request, "GET", "/health", timeout=8,
                        )
                        queue_now = await asyncio.to_thread(
                            job_store.gpu_queue_status, threshold=threshold,
                            max_wait_seconds=max_wait,
                        )
                        running_now = await asyncio.to_thread(job_store.gpu_running_jobs)
                        if (health.get("active_job") is False and not queue_now["queued"]
                                and not running_now):
                            pod_id = await asyncio.to_thread(gpu_sessions.mark_stopping)
                            _log_wan2gp_jobs_for_pod(
                                pod_id, "pod_stop_requested", reason="idle_queue_empty",
                                requested_at=datetime.now(timezone.utc).isoformat(),
                            )
                            try:
                                deleted = await asyncio.to_thread(RunPodClient().delete_pod, pod_id)
                                if not deleted.get("confirmed"):
                                    await asyncio.to_thread(gpu_sessions.mark_stop_failed)
                                    _log_wan2gp_jobs_for_pod(pod_id, "pod_stop_pending_confirmation",
                                                             reason="idle_queue_empty")
                                else:
                                    await asyncio.to_thread(gpu_sessions.stop_lease_confirmed,
                                                            "idle_queue_empty")
                                    ledger = await asyncio.to_thread(gpu_sessions.ledger_snapshot)
                                    _log_wan2gp_jobs_for_pod(
                                        pod_id, "pod_stopped_confirmed",
                                        stop_reason="idle_queue_empty",
                                        final_gpu_spend_usd=ledger.get("spent_usd"),
                                        stopped_at=datetime.now(timezone.utc).isoformat(),
                                    )
                                    await _refresh_gpu_worker_binding()
                            except Exception as exc:
                                await asyncio.to_thread(gpu_sessions.mark_stop_failed)
                                _log_wan2gp_jobs_for_pod(
                                    pod_id, "pod_stop_failed", reason="idle_queue_empty",
                                    error_type=type(exc).__name__,
                                )
                                raise
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _logger.error("GPU queue scheduler failed (%s): %s; queued jobs remain pending; retry_in=1s",
                          type(exc).__name__, str(exc)[:500])
        # Bao explicitly requested one provisioning attempt per second while
        # waiting for an A40 allocation to become available.
        await asyncio.sleep(1)


def _probe_gpu_worker(base_url: str, token: str, timeout: float = 4.0) -> dict | None:
    """Require the worker and Wan2GP catalog/API to be ready before dispatch."""
    parsed = urlsplit(base_url)
    if (parsed.scheme != "https" or not parsed.hostname
            or not parsed.hostname.endswith("-7863.proxy.runpod.net")
            or not parsed.hostname[:-len("-7863.proxy.runpod.net")]
            or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-" for ch in parsed.hostname[:-len("-7863.proxy.runpod.net")])):
        return None
    if parsed.username or parsed.password or parsed.port or parsed.query or parsed.fragment:
        return None
    request = UrlRequest(
        base_url.rstrip("/") + "/v1/health",
        headers={
            "X-Worker-Token": token,
            "Accept": "application/json",
            # RunPod's proxy rejects Python's default urllib signature with 403.
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return None
            data = json.loads(response.read(16_384).decode("utf-8"))
        if not isinstance(data, dict) or data.get("ok") is not True or data.get("worker") != "openmontage-remotion-gpu":
            return None
        gpu = data.get("gpu") if isinstance(data.get("gpu"), dict) else {}
        if gpu.get("ok") is not True:
            return None
        wangp = data.get("wangp") if isinstance(data.get("wangp"), dict) else {}
        deepy = data.get("deepy") if isinstance(data.get("deepy"), dict) else {}
        models_available = max(0, int(wangp.get("models_available", 0) or 0))
        if (wangp.get("ok") is not True or deepy.get("ok") is not True
                or models_available < 1
                or deepy.get("authentication_required") is not True):
            return None
        return {
            "ok": True,
            "gpu": str(gpu.get("device", "NVIDIA GPU"))[:100],
            "wangp_ready": True,
            "wangp_models_available": models_available,
            "deepy_ready": True,
            "deepy_authentication_required": bool(deepy.get("authentication_required")),
        }
    except Exception:
        return None


def _restore_local_vieneu_binding() -> None:
    """Restore the local VieNeu runtime URL after a GPU binding clears.

    VIENEU_API_KEY only ever holds the GPU worker token in this process,
    so it is always removed; the local CPU runtime (port 7864) needs no
    key and must stay configured so VieNeu stays available without a Pod.
    """
    os.environ.pop("VIENEU_API_KEY", None)
    if _VIENEU_LOCAL_BASE_URL.startswith(("http://", "https://")):
        os.environ["VIENEU_API_BASE_URL"] = _VIENEU_LOCAL_BASE_URL
    else:
        os.environ.pop("VIENEU_API_BASE_URL", None)


def _apply_vieneu_env(env: dict, media_keys: dict, options: dict, processing_mode: str, owner: str = "") -> None:
    """Map the customer's voice selection into the job subprocess env.

    The UI sends media_keys.VIENEU_TTS_API_KEY (the customer's own
    'VieNeu · OpenChatCut' key) while the OpenMontage vieneu_tts tool and
    the synth renderer read VIENEU_API_KEY + VIENEU_API_BASE_URL — without
    this mapping the selected voice never reached either consumer.
    Priority: in API mode the customer's own VieNeu key via the Bao
    Studio Worker (usage is recorded against that key); otherwise the
    server process binding (GPU Pod or local VPS runtime, no key
    needed, matching the UI's 'runtime VPS' promise); the customer's
    Worker route remains as fallback when no runtime is bound.
    """
    selection = _voice_selection(options)
    selected_voice = selection["slug"]
    env["OPENMONTAGE_VOICE"] = selected_voice or "vieneu"
    # Per-account clone voices: the gateway resolves the customer's
    # public voice names against this owner id (from the verified
    # job owner, never from client input).
    if owner and _OWNER_RE.match(str(owner)):
        env["OPENMONTAGE_VOICE_OWNER"] = str(owner)
    if selection["preset"]:
        env["OPENMONTAGE_TTS_VOICE"] = selection["preset"]
    if selection["voice2"]:
        env["OPENMONTAGE_TTS_VOICE2"] = selection["voice2"]
    if selection["speed"] != 1.0:
        env["OPENMONTAGE_TTS_SPEED"] = str(selection["speed"])
    if selected_voice not in _VOICE_PROVIDER_SLUGS and not selection["preset"] and not selection["voice2"]:
        return
    customer_key = str((media_keys or {}).get("VIENEU_TTS_API_KEY") or "").strip()
    if customer_key and str(processing_mode or "").strip().lower() == "api":
        env["VIENEU_API_KEY"] = customer_key
        env["VIENEU_API_BASE_URL"] = _VIENEU_WORKER_BASE_URL
        return
    if str(owner or "").strip() and _OWNER_RE.match(str(owner)):
        # Clone voices are stored server-side under "<owner>__<name>";
        # only this Backlot gateway can resolve the customer's public
        # voice name (and re-enroll after a VieNeu restart). Route the
        # job through the local gateway with the owner header instead
        # of calling the VieNeu runtime directly.
        env["VIENEU_API_BASE_URL"] = _VIENEU_GATEWAY_LOCAL_BASE_URL
        gateway_token = str(os.environ.get("VIENEU_BACKLOT_TOKEN") or "").strip()
        if gateway_token:
            env["VIENEU_GATEWAY_TOKEN"] = gateway_token
        return
    bound_base = str(os.environ.get("VIENEU_API_BASE_URL") or "").strip().rstrip("/")
    if bound_base.startswith(("http://", "https://")):
        env["VIENEU_API_BASE_URL"] = bound_base
        bound_key = str(os.environ.get("VIENEU_API_KEY") or "").strip()
        gpu_url = str(os.environ.get("MONTAGE_GPU_RENDER_URL") or "").strip().rstrip("/")
        # Only forward the key when the bound base is the GPU worker
        # (same token the binding installed); never leak it to local.
        if bound_key and gpu_url and gpu_url in bound_base:
            env["VIENEU_API_KEY"] = bound_key
        return
    if customer_key:
        env["VIENEU_API_KEY"] = customer_key
        env["VIENEU_API_BASE_URL"] = _VIENEU_WORKER_BASE_URL
        return
    env["VIENEU_API_BASE_URL"] = _VIENEU_LOCAL_BASE_URL


async def _refresh_gpu_worker_binding() -> dict | None:
    """Bind the worker URL only after its authenticated health check succeeds."""
    lease = await asyncio.to_thread(gpu_sessions.active_lease)
    pod_id = str((lease or {}).get("pod_id") or "").strip()
    if not pod_id or (lease or {}).get("state") not in {"running", "stopping", "stop_failed"}:
        os.environ.pop("MONTAGE_GPU_RENDER_URL", None)
        os.environ.pop("MONTAGE_GPU_RENDER_TOKEN", None)
        _restore_local_vieneu_binding()
        return None
    token = os.environ.get("MONTAGE_GPU_WORKER_TOKEN", "").strip()
    if not token:
        return None
    base_url = RunPodClient.worker_url(pod_id)
    health = await asyncio.to_thread(_probe_gpu_worker, base_url, token)
    now = time.monotonic()
    if health:
        _gpu_worker_health_failures.pop(pod_id, None)
        _gpu_worker_last_health_ok[pod_id] = now
        os.environ["MONTAGE_GPU_RENDER_URL"] = base_url
        os.environ["MONTAGE_GPU_RENDER_TOKEN"] = token
        os.environ["VIENEU_API_BASE_URL"] = f"{base_url}/v1"
        os.environ["VIENEU_API_KEY"] = token
        if pod_id not in _gpu_worker_ready_pods:
            _gpu_worker_ready_pods.add(pod_id)
            _log_wan2gp_jobs_for_pod(pod_id, "gpu_worker_ready", gpu_device=health.get("gpu"),
                                     wan2gp_catalog_count=health.get("wangp_models_available"),
                                     deepy_ready=health.get("deepy_ready"),
                                     checked_at=datetime.now(timezone.utc).isoformat())
        return health
    failures = _gpu_worker_health_failures.get(pod_id, 0) + 1
    _gpu_worker_health_failures[pod_id] = failures
    last_ok = _gpu_worker_last_health_ok.get(pod_id, 0.0)
    bound_url = str(os.environ.get("MONTAGE_GPU_RENDER_URL") or "").strip().rstrip("/")
    if bound_url == base_url and (failures < _GPU_WORKER_HEALTH_FAILURE_LIMIT
                                  or now - last_ok < _GPU_WORKER_HEALTH_GRACE_SECONDS):
        _logger.warning("GPU worker health probe failed transiently for %s (failure=%s); keeping lease", pod_id, failures)
        return {"ok": True, "stale": True, "gpu": "NVIDIA GPU",
                "wangp_ready": True, "deepy_ready": True,
                "deepy_authentication_required": True}
    os.environ.pop("MONTAGE_GPU_RENDER_URL", None)
    os.environ.pop("MONTAGE_GPU_RENDER_TOKEN", None)
    _restore_local_vieneu_binding()
    _gpu_worker_last_health_ok.pop(pod_id, None)
    if pod_id in _gpu_worker_ready_pods:
        _gpu_worker_ready_pods.discard(pod_id)
        _log_wan2gp_jobs_for_pod(pod_id, "gpu_worker_health_lost",
                                 checked_at=datetime.now(timezone.utc).isoformat())
    return None


def create_app() -> FastAPI:
    import sys
    from pathlib import Path
    # Add workspace root to sys.path for local imports
    ws_path = Path(__file__).parent.parent.parent
    if str(ws_path) not in sys.path:
        sys.path.insert(0, str(ws_path))

    app = FastAPI(title="Backlot", docs_url=None, redoc_url=None, lifespan=_lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(_BACKLOT_PUBLIC_ORIGINS | {"https://ai.baobaooo.com", "https://edit.baobaooo.com"}),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-VieNeu-Gateway-Token"],
        allow_credentials=False,
    )

    # gpu_api stub removed — real /api/gpu/* routes defined below via @app decorators

    @app.post("/api/auth/session")
    async def create_auth_session(request: Request):
        header = request.headers.get("authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
        user = await _verify_bao_token(token)
        if not user:
            raise HTTPException(status_code=401, detail="Phiên Bao Studio hết hạn hoặc không hợp lệ")
        sessions = request.app.state.auth_sessions
        now = time.time()
        for key in [key for key, value in sessions.items() if value["expires"] <= now]:
            sessions.pop(key, None)
        session_id = secrets.token_urlsafe(32)
        sessions[session_id] = {"user": user, "expires": now + 8 * 60 * 60}
        response = JSONResponse({"ok": True, "user": {"email": user["email"], "is_admin": user["is_admin"]}})
        response.set_cookie("backlot_session", session_id, max_age=8 * 60 * 60, httponly=True, secure=True, samesite="lax", path="/")
        return response

    @app.delete("/api/auth/session")
    async def delete_auth_session(request: Request):
        session_id = request.cookies.get("backlot_session", "")
        if session_id:
            if not _same_site_request(request):
                raise HTTPException(status_code=403, detail="Yêu cầu khác nguồn bị từ chối")
        request.app.state.auth_sessions.pop(session_id, None)
        response = JSONResponse({"ok": True})
        response.delete_cookie("backlot_session", path="/", secure=True, httponly=True, samesite="lax")
        return response

    @app.get("/api/agent/openai-key")
    async def get_openai_key_status(request: Request) -> dict:
        user = await _identity(request)
        saved = user_secrets.get_openai_key(_job_owner(user))
        return {"saved": bool(saved), "label": f"••••{saved[-4:]}" if saved else ""}

    @app.put("/api/agent/openai-key")
    async def save_openai_key(request: Request) -> dict:
        user = await _identity(request)
        body = await request.json()
        api_key = str(body.get("api_key", "")).strip() if isinstance(body, dict) else ""
        if not api_key or len(api_key) > 2048:
            raise HTTPException(status_code=400, detail="Nhập OpenAI API key hợp lệ trước khi lưu")
        user_secrets.save_openai_key(_job_owner(user), api_key)
        return {"ok": True, "saved": True, "label": f"••••{api_key[-4:]}"}

    @app.delete("/api/agent/openai-key")
    async def delete_openai_key(request: Request) -> dict:
        user = await _identity(request)
        user_secrets.delete_openai_key(_job_owner(user))
        return {"ok": True, "saved": False}

    @app.get("/api/agent/provider-key")
    async def get_provider_key_status(request: Request) -> dict:
        user = await _identity(request)
        provider = str(request.query_params.get("provider", "openrouter")).strip().lower()
        if provider not in {"openrouter", "openai", "deepseek"}:
            raise HTTPException(status_code=400, detail="Nhà cung cấp không hợp lệ")
        saved = user_secrets.get_key(_job_owner(user), provider)
        return {"saved": bool(saved), "label": f"••••{saved[-4:]}" if saved else ""}

    @app.put("/api/agent/provider-key")
    async def save_provider_key(request: Request) -> dict:
        user = await _identity(request)
        body = await request.json()
        provider = str(body.get("provider", "openrouter")).strip().lower() if isinstance(body, dict) else ""
        api_key = str(body.get("api_key", "")).strip() if isinstance(body, dict) else ""
        if provider not in {"openrouter", "openai", "deepseek"} or not api_key or len(api_key) > 2048:
            raise HTTPException(status_code=400, detail="Nhập API key hợp lệ trước khi lưu")
        user_secrets.save_key(_job_owner(user), api_key, provider)
        return {"ok": True, "saved": True, "label": f"••••{api_key[-4:]}"}

    @app.delete("/api/agent/provider-key")
    async def delete_provider_key(request: Request) -> dict:
        user = await _identity(request)
        provider = str(request.query_params.get("provider", "openrouter")).strip().lower()
        user_secrets.delete_key(_job_owner(user), provider)
        return {"ok": True, "saved": False}
    @app.get("/api/health")
    async def health() -> dict:
        return {"ok": True, "app": "backlot"}

    @app.post("/api/vieneu/v1/audio/speech")
    async def vieneu_gateway_speech(request: Request):
        """Bao Studio Worker -> Backlot VieNeu gateway.

        The Worker validates the customer's 'VieNeu · OpenChatCut' API
        key and applies its per-key rate limit, then forwards here with
        X-VieNeu-Gateway-Token (VIENEU_BACKLOT_TOKEN, loaded from
        /etc/openmontage-vieneu.env). Re-check that shared token, then
        proxy to the bound VieNeu server: the GPU Pod while a lease is
        bound, otherwise the local CPU runtime on this VPS (port 7864).
        This endpoint is what makes Settings -> Giọng đọc / TTS with
        provider 'vieneu' actually return audio; it previously 404'd.
        """
        expected_token = (os.environ.get("VIENEU_BACKLOT_TOKEN") or "").strip()
        if not expected_token:
            raise HTTPException(status_code=503, detail="VieNeu gateway chưa được cấu hình")
        supplied_token = (request.headers.get("x-vieneu-gateway-token") or "").strip()
        if not supplied_token or not hmac.compare_digest(supplied_token, expected_token):
            raise HTTPException(status_code=401, detail="Gateway token không hợp lệ")
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Body JSON không hợp lệ")
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Body JSON không hợp lệ")
        text = str(body.get("input") or "").strip()
        model = str(body.get("model") or "vieneu-v3-turbo").strip()
        voice = str(body.get("voice") or "Hải Đăng").strip()
        if not text or len(text) > 20_000:
            raise HTTPException(status_code=400, detail="input bắt buộc và tối đa 20000 ký tự")
        if model != "vieneu-v3-turbo":
            raise HTTPException(status_code=400, detail="Model VieNeu không hợp lệ")
        if not voice or len(voice) > 100:
            raise HTTPException(status_code=400, detail="voice không hợp lệ")
        if str(body.get("response_format") or "wav").strip().lower() != "wav":
            raise HTTPException(status_code=400, detail="VieNeu hiện chỉ hỗ trợ response_format=wav")
        gpu_url = (os.environ.get("MONTAGE_GPU_RENDER_URL") or "").strip().rstrip("/")
        if gpu_url:
            base_url = gpu_url
            api_key = (os.environ.get("MONTAGE_GPU_RENDER_TOKEN") or "").strip()
        else:
            base_url = (os.environ.get("VIENEU_API_BASE_URL") or _VIENEU_LOCAL_BASE_URL).strip().rstrip("/")
            if base_url.endswith("/v1"):
                base_url = base_url[:-3]
            # The local CPU runtime needs no key; never forward a
            # customer or GPU token to it.
            api_key = ""
        if not base_url.startswith(("http://", "https://")):
            raise HTTPException(status_code=503, detail="VieNeu server chưa được cấu hình")
        owner = _gateway_owner(request)
        if owner:
            # Private clone: resolve the public name to this account's
            # server-side name; a same-named clone of another account
            # must never be usable here.
            server_name = _clip_server_name(owner, voice)
            clips = _voice_clips()
            if server_name in clips:
                voice = server_name
                if not gpu_url:
                    await asyncio.to_thread(_ensure_clone_enrolled, voice, base_url)
            else:
                for stem in clips:
                    stem_owner, public_name = _clip_public_name(stem)
                    if public_name == voice and _voice_belongs_to_other(stem_owner, owner):
                        raise HTTPException(status_code=403, detail="Giọng clone này không thuộc tài khoản của bạn")
        elif not gpu_url:
            # Clone voices live in VieNeu process memory only; re-enroll
            # from the stored clip when this process has forgotten it.
            await asyncio.to_thread(_ensure_clone_enrolled, voice, base_url)
        if "__" not in voice:
            # System voice: canonicalize spelling (NFD/slug inputs from
            # iOS clients and LLMs) so the engine's byte-exact match hits.
            voice = await asyncio.to_thread(_normalize_vieneu_voice, voice, base_url)
        payload = {"model": model, "voice": voice, "input": text, "response_format": "wav"}
        headers = {"Content-Type": "application/json", "Accept": "audio/wav"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        def _call_vieneu() -> bytes:
            upstream_request = UrlRequest(
                f"{base_url}/v1/audio/speech",
                data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urlopen(upstream_request, timeout=300) as upstream_response:
                return upstream_response.read()

        try:
            audio = await asyncio.to_thread(_call_vieneu)
        except HTTPError as exc:
            detail = exc.read(1200).decode("utf-8", errors="replace")
            raise HTTPException(status_code=exc.code, detail=f"VieNeu trả HTTP {exc.code}: {detail}")
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Không gọi được VieNeu server: {type(exc).__name__}")
        if not audio:
            raise HTTPException(status_code=502, detail="VieNeu server trả về file WAV rỗng")
        return Response(content=audio, media_type="audio/wav")

    @app.post("/api/vieneu/v1/voices")
    async def vieneu_gateway_enroll_voice(request: Request):
        """Enroll a clone voice from a 3-8s reference clip.

        Called by the Bao Studio Worker (session or customer key) with
        the shared gateway token. Stores the clip under
        .backlot/voice-clips so the voice survives VieNeu restarts
        (see _ensure_clone_enrolled), then forwards to VieNeu.
        """
        _check_vieneu_gateway_token(request)
        owner = _gateway_owner(request)
        form = await request.form()
        name = str(form.get("name") or "").strip()
        description = str(form.get("description") or "").strip()
        server_name = _clip_server_name(owner, name)
        upload = form.get("file")
        if not _valid_voice_name(name):
            raise HTTPException(status_code=400, detail="Tên giọng clone không hợp lệ (1-64 ký tự)")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(status_code=400, detail="Thiếu file clip mẫu (.wav/.mp3/.flac/.ogg/.m4a, 3-8 giây)")
        data = await upload.read()
        if not data:
            raise HTTPException(status_code=400, detail="File clip mẫu rỗng")
        if len(data) > 20 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Clip mẫu tối đa 20 MB")
        ext = Path(str(getattr(upload, "filename", "") or "")).suffix.lower()
        if ext not in _CLIP_EXTS:
            ext = ".wav"
        base_url, api_key, _is_gpu = _vieneu_target()
        if not base_url.startswith(("http://", "https://")):
            raise HTTPException(status_code=503, detail="VieNeu server chưa được cấu hình")

        def _forward() -> tuple[int, bytes]:
            body, content_type = _multipart_body(
                {"name": server_name, "description": description or "clone", "denoise": "true"},
                {"file": (f"clip{ext}", data)},
            )
            headers = {"Content-Type": content_type}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            enrol_request = UrlRequest(f"{base_url}/v1/voices", data=body, headers=headers, method="POST")
            try:
                with urlopen(enrol_request, timeout=180) as upstream:
                    return upstream.status, upstream.read()
            except HTTPError as exc:
                return exc.code, exc.read(4000)

        try:
            status, upstream_body = await asyncio.to_thread(_forward)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Không gọi được VieNeu server: {type(exc).__name__}") from exc
        if 200 <= status < 300:
            try:
                _VOICE_CLIPS_DIR.mkdir(parents=True, exist_ok=True)
                (_VOICE_CLIPS_DIR / f"{server_name}{ext}").write_bytes(data)
            except OSError:
                pass  # enrollment live in VieNeu; storage is best-effort
            if owner:
                # Report the public name back; the "<owner>__" prefix is
                # an internal server-side detail customers never see.
                try:
                    parsed = json.loads(upstream_body.decode("utf-8", errors="replace"))
                    if isinstance(parsed, dict):
                        for key in ("id", "name"):
                            if parsed.get(key) == server_name:
                                parsed[key] = name
                        upstream_body = json.dumps(parsed, ensure_ascii=False).encode("utf-8")
                except Exception:
                    pass
        return Response(content=upstream_body, status_code=status, media_type="application/json")

    @app.get("/api/vieneu/v1/voices")
    async def vieneu_gateway_list_voices(request: Request):
        """Preset + enrolled voice list, including stored clones that
        VieNeu currently has forgotten (marked stored=true)."""
        _check_vieneu_gateway_token(request)
        owner = _gateway_owner(request)
        base_url, api_key, _is_gpu = _vieneu_target()

        def _list_upstream() -> list:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            with urlopen(UrlRequest(f"{base_url}/v1/voices", headers=headers), timeout=30) as upstream:
                parsed = json.loads(upstream.read().decode("utf-8", errors="replace"))
            return parsed.get("data", []) if isinstance(parsed, dict) else []

        try:
            voices = await asyncio.to_thread(_list_upstream)
        except Exception:
            voices = []
        if owner:
            # Hide other accounts' clones entirely and un-prefix our own
            # server-side names back to the customer's public voice names.
            # Legacy clips enrolled before per-account isolation have no
            # owner prefix; they belong to nobody and stay hidden too.
            legacy_public = {
                public for stem in _voice_clips()
                for stem_owner, public in [_clip_public_name(stem)]
                if stem_owner == ""
            }
            filtered: list = []
            for voice in voices:
                if not isinstance(voice, dict):
                    continue
                voice_id = str(voice.get("id") or voice.get("name") or "")
                id_owner, public_name = _clip_public_name(voice_id)
                if id_owner and id_owner != owner:
                    continue
                if not id_owner and public_name in legacy_public:
                    continue
                if id_owner == owner:
                    voice = {**voice, "id": public_name, "name": public_name}
                filtered.append(voice)
            voices = filtered
        known = {str(v.get("id") or v.get("name")) for v in voices if isinstance(v, dict)}
        for stem in _voice_clips():
            stem_owner, public_name = _clip_public_name(stem)
            if owner and stem_owner != owner:
                continue  # other customers' clips and legacy unowned clips
            if public_name not in known:
                voices.append({
                    "id": public_name, "name": public_name,
                    "description": "Giọng clone đã lưu clip",
                    "gender": "", "featured": None, "aliases": [], "stored": True,
                })
        return {"object": "list", "data": voices}

    @app.get("/api/gpu/profiles")
    async def gpu_pipeline_profiles(request: Request) -> dict:
        """Describe the existing Montage pipeline stages available for GPU mode.

        This is intentionally read-only: it never allocates a RunPod Pod or
        returns provider credentials. Profiles remain marked unavailable until
        a separately implemented server-side GPU worker passes readiness.
        """
        await _identity(request)
        return gpu_profiles.build_pipeline_catalog()

    @app.get("/api/gpu/profiles/{pipeline}")
    async def gpu_pipeline_profile(pipeline: str, request: Request) -> dict:
        """Return one manifest-derived GPU execution profile without side effects."""
        await _identity(request)
        try:
            return gpu_profiles.build_pipeline_profile(pipeline)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/gpu/readiness")
    async def gpu_readiness(request: Request) -> dict:
        """Run a read-only, administrator-only check of configured GPU assets."""
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Chỉ quản trị viên được xem trạng thái GPU nội bộ")
        result = await asyncio.to_thread(runpod_readiness.inspect_runpod_readiness)
        result["checks"]["worker_runtime_verified"] = bool(await _refresh_gpu_worker_binding())
        return result

    @app.get("/api/gpu/session")
    async def gpu_session_status(request: Request) -> dict:
        user = await _identity(request)
        ledger = await asyncio.to_thread(gpu_sessions.ledger_snapshot)
        lease = await asyncio.to_thread(gpu_sessions.active_lease)
        pod_id = str((lease or {}).get("pod_id") or "").strip()
        pod = None
        provider_error = False
        if pod_id and os.environ.get("RUNPOD_API_KEY", "").strip():
            try:
                pod = await asyncio.to_thread(RunPodClient().get_pod, pod_id)
            except Exception:
                provider_error = True
        worker = await _refresh_gpu_worker_binding()
        desired = pod_lifecycle_status(pod)
        runtime = (pod or {}).get("runtime") if isinstance((pod or {}).get("runtime"), dict) else {}
        # The provider's public REST response may omit runtime.status for a
        # running Pod; the authenticated worker health probe remains the
        # definitive runtime check.
        runtime_status = str(runtime.get("status") or "").strip().upper()
        provider_stopped = desired in {"EXITED", "TERMINATED", "STOPPED"} or runtime_status in {"EXITED", "TERMINATED", "STOPPED"}
        provider_missing = bool(pod_id and pod is None and not provider_error)
        pod_running = bool(pod and desired == "RUNNING" and not provider_stopped)
        rate = pod_hourly_cost(pod)
        return {
            "state": (ledger["state"] if ledger["state"] in {"creating", "stopping", "stop_failed"}
                      else "provider_stopped" if provider_stopped else "provider_missing" if provider_missing
                      else "running" if pod_running and worker else "starting" if pod_id and not provider_error
                      else "provider_unreachable" if provider_error else ledger["state"]),
            "has_pod": bool(pod),
            "provider_status": desired or None,
            "provider_runtime_status": runtime_status or None,
            "worker_ready": bool(worker and pod_running),
            "gpu": worker.get("gpu") if worker else None,
            "wangp_ready": bool(worker and worker.get("wangp_ready")),
            "wangp_models_available": worker.get("wangp_models_available") if worker else None,
            "deepy_ready": bool(worker and worker.get("deepy_ready")),
            "deepy_authentication_required": bool(worker and worker.get("deepy_authentication_required")),
            "rate_usd_per_hour": round(float(rate), 4) if rate else None,
            "rate_vnd_per_hour": round((float(rate) * 26250 + 15000), 2) if rate else None,
            "provider_unreachable": provider_error,
            "template": gpu_sessions.PILOT_TEMPLATE_ID if user.get("is_admin") else None,
            "gpu_type": gpu_sessions.PILOT_GPU_TYPE,
            "container_disk_gb": gpu_sessions.PILOT_DISK_GB,
            "persistent_volume": False,
            "managed_by_runpod": True,
            # This is one shared platform lease; do not expose aggregate spend
            # on the platform's RunPod account to ordinary customers.
            "spent_usd": ledger["spent_usd"] if user.get("is_admin") else None,
            "unlimited": True,
            "can_manage": bool(user.get("is_admin")),
            "can_start": True,
        }

    @app.get("/api/admin/gpu/queue")
    async def admin_gpu_queue(request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Chỉ quản trị viên được quản lý hàng đợi GPU")
        threshold = max(1, int(os.environ.get("MONTAGE_GPU_QUEUE_MIN_JOBS", "20")))
        max_wait = max(60, int(os.environ.get("MONTAGE_GPU_QUEUE_MAX_WAIT_SECONDS", "86400")))
        status = await asyncio.to_thread(job_store.gpu_queue_status, threshold=threshold, max_wait_seconds=max_wait)
        lease = await asyncio.to_thread(gpu_sessions.active_lease)
        pod_id = str((lease or {}).get("pod_id") or "").strip()
        pod = None
        provider_error = False
        if pod_id and os.environ.get("RUNPOD_API_KEY", "").strip():
            try:
                pod = await asyncio.to_thread(RunPodClient().get_pod, pod_id)
            except Exception:
                provider_error = True
        runtime = (pod or {}).get("runtime") if isinstance((pod or {}).get("runtime"), dict) else {}
        return {**status, "pod_state": (lease or {}).get("state", "unused"),
                "pod_id": pod_id or None,
                "pod_provider_status": pod_lifecycle_status(pod) or None,
                "pod_runtime_status": str(runtime.get("status") or "").strip().upper() or None,
                "pod_provider_unreachable": provider_error,
                "pod_started_at": (lease or {}).get("started_at"),
                "gpu_rate_usd_per_hour": (lease or {}).get("rate_usd_per_hour"),
                "jobs": await asyncio.to_thread(job_store.gpu_queue_jobs),
                "running_jobs": await asyncio.to_thread(job_store.gpu_running_jobs)}

    @app.post("/api/admin/gpu/queue/start")
    async def admin_start_gpu_queue(request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Chỉ quản trị viên được chạy hàng đợi GPU")
        status = await asyncio.to_thread(job_store.gpu_queue_status)
        if not status["queued"]:
            raise HTTPException(status_code=409, detail="Hàng đợi Montage hiện không có job GPU đang chờ")
        result = await asyncio.to_thread(job_store.request_gpu_queue_start)
        if _gpu_queue_wakeup:
            _gpu_queue_wakeup.set()
        return {"ok": True, "message": "Đã yêu cầu xử lý hàng đợi. Backlot sẽ kiểm tra trạng thái Pod thật, tạo Pod mới nếu phiên cũ đã dừng, rồi chỉ gửi job khi Worker và WanGP sẵn sàng.", "queue": result}

    @app.post("/api/admin/gpu/queue/postpone")
    async def admin_postpone_gpu_queue(request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Chỉ quản trị viên được hoãn hàng đợi GPU")
        result = await asyncio.to_thread(job_store.postpone_gpu_queue, hours=24)
        return {"ok": True, "message": "Đã hoãn mốc tự mở Pod theo thời gian thêm 24 giờ.", "queue": result}

    @app.get("/api/gpu/deepy/chat")
    async def gpu_deepy_chat_history(request: Request) -> dict:
        user = await _identity(request)
        lease = await asyncio.to_thread(gpu_sessions.active_lease)
        pod_id = str((lease or {}).get("pod_id") or "").strip()
        if not pod_id or (lease or {}).get("state") != "running":
            raise HTTPException(status_code=503, detail="Chưa có phiên GPU đang chạy.")
        worker = await _refresh_gpu_worker_binding()
        if not worker or not worker.get("deepy_ready"):
            raise HTTPException(status_code=503, detail="Deepy/Qwen trên GPU chưa sẵn sàng.")
        from backlot.deepy_gateway import DeepyGatewayError, history_for_owner
        try:
            return await asyncio.to_thread(history_for_owner, pod_id, _job_owner(user))
        except DeepyGatewayError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
        except Exception as exc:
            _logger.error("Deepy GPU history failed (%s)", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Không tải được lịch sử Deepy của tài khoản.") from None

    @app.post("/api/gpu/deepy/chat")
    async def gpu_deepy_chat(request: Request) -> dict:
        """Route customer chat to their isolated session in the current Deepy Pod."""
        user = await _identity(request)
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Yêu cầu không hợp lệ")
        message = body.get("message")
        if not isinstance(message, str) or not message.strip() or len(message) > 8000:
            raise HTTPException(status_code=400, detail="Tin nhắn cần có nội dung và tối đa 8000 ký tự.")
        lease = await asyncio.to_thread(gpu_sessions.active_lease)
        pod_id = str((lease or {}).get("pod_id") or "").strip()
        if not pod_id or (lease or {}).get("state") != "running":
            raise HTTPException(status_code=503, detail="Chưa có phiên GPU đang chạy. Quản trị viên cần bắt đầu GPU Cloud trước.")
        worker = await _refresh_gpu_worker_binding()
        if not worker or not worker.get("deepy_ready"):
            raise HTTPException(status_code=503, detail="Deepy/Qwen trên GPU chưa sẵn sàng.")
        from backlot.deepy_gateway import DeepyGatewayError, chat_for_owner
        try:
            result = await asyncio.to_thread(chat_for_owner, pod_id, _job_owner(user), message)
            return {**result, "gpu": worker.get("gpu"), "rate_usd_per_hour": lease.get("rate_usd_per_hour")}
        except DeepyGatewayError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
        except Exception as exc:
            _logger.error("Deepy GPU request failed (%s)", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Deepy GPU chưa xử lý được yêu cầu; thử lại sau.") from None

    @app.get("/api/gpu/deepy/media/{media_id}")
    async def gpu_deepy_media(media_id: str, request: Request) -> FileResponse:
        """Download a media item only after selecting the requesting owner's Deepy session."""
        user = await _identity(request)
        lease = await asyncio.to_thread(gpu_sessions.active_lease)
        pod_id = str((lease or {}).get("pod_id") or "").strip()
        if not pod_id or (lease or {}).get("state") != "running":
            raise HTTPException(status_code=503, detail="Chưa có phiên GPU đang chạy.")
        worker = await _refresh_gpu_worker_binding()
        if not worker or not worker.get("deepy_ready"):
            raise HTTPException(status_code=503, detail="Deepy/Qwen trên GPU chưa sẵn sàng.")
        from backlot.deepy_gateway import DeepyGatewayError, download_for_owner
        try:
            target, media_type, filename = await asyncio.to_thread(
                download_for_owner, pod_id, _job_owner(user), media_id
            )
            return FileResponse(
                target, media_type=media_type, filename=filename,
                background=BackgroundTask(lambda: Path(target).unlink(missing_ok=True)),
            )
        except DeepyGatewayError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
        except Exception as exc:
            _logger.error("Deepy GPU media download failed (%s)", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Không tải được media từ phiên Deepy này.") from None

    @app.post("/api/gpu/session/start")
    async def start_gpu_session(request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Chỉ quản trị viên được mở GPU Pod")
        static = await asyncio.to_thread(runpod_readiness.inspect_runpod_readiness)
        if not static.get("ready"):
            raise HTTPException(status_code=503, detail="GPU chưa sẵn sàng: " + " ".join(static.get("blockers", [])))
        try:
            await asyncio.to_thread(gpu_sessions.mark_creating)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        pod = None
        cleanup_attempted = False
        try:
            client = RunPodClient()
            pod = await asyncio.to_thread(client.create_pilot_pod)
            rate = pod_hourly_cost(pod)
            if rate is None:
                await asyncio.to_thread(gpu_sessions.record_unpriced_pod_for_cleanup, str(pod["id"]))
                cleanup_attempted = True
                cleanup = await asyncio.to_thread(client.delete_pod, str(pod["id"]))
                if cleanup.get("confirmed"):
                    await asyncio.to_thread(gpu_sessions.stop_lease_confirmed, "provider_price_missing")
                else:
                    _logger.critical("RunPod created an unpriced GPU Pod and termination was not confirmed")
                raise RuntimeError("RunPod không trả đơn giá hợp lệ; Backlot đã gửi lệnh dừng Pod và watchdog sẽ tiếp tục xác nhận.")
            await asyncio.to_thread(gpu_sessions.start_lease_record, str(pod["id"]), rate)
        except Exception as exc:
            if pod and pod.get("id") and not cleanup_attempted:
                try:
                    # Preserve a durable cleanup handle before attempting
                    # provider deletion; losing the Pod ID here could leave a
                    # billable, untracked GPU running indefinitely.
                    await asyncio.to_thread(
                        gpu_sessions.record_unpriced_pod_for_cleanup, str(pod["id"])
                    )
                    cleanup = await asyncio.to_thread(
                        RunPodClient().delete_pod, str(pod["id"])
                    )
                    if cleanup.get("confirmed"):
                        await asyncio.to_thread(
                            gpu_sessions.stop_lease_confirmed, "pod_setup_failed"
                        )
                except Exception:
                    _logger.critical("Failed to confirm cleanup of newly created GPU Pod")
            else:
                await asyncio.to_thread(gpu_sessions.mark_create_failed)
            if isinstance(exc, HTTPException):
                raise
            detail = str(exc) if isinstance(exc, RuntimeError) else f"Không tạo được GPU Pod ({type(exc).__name__})."
            raise HTTPException(status_code=503, detail=detail) from None
        if _gpu_queue_wakeup:
            _gpu_queue_wakeup.set()
        return {"ok": True, "state": "starting", "worker_ready": False,
                "gpu_type": gpu_sessions.PILOT_GPU_TYPE, "cost_per_hr": round(rate, 4),
                "managed_by_runpod": True,
                "message": "Đã tạo Pod GPU pilot. Đang chờ worker khởi động và qua kiểm tra sức khỏe."}

    @app.post("/api/gpu/session/stop")
    async def stop_gpu_session(request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Phiên GPU pilot chỉ dành cho quản trị viên")
        try:
            pod_id = await asyncio.to_thread(gpu_sessions.mark_stopping)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        _log_wan2gp_jobs_for_pod(pod_id, "pod_stop_requested",
                                 requested_at=datetime.now(timezone.utc).isoformat(),
                                 requested_by=str(_job_owner(user)))
        try:
            result = await asyncio.to_thread(RunPodClient().delete_pod, pod_id)
            if not result.get("confirmed"):
                await asyncio.to_thread(gpu_sessions.mark_stop_failed)
                _log_wan2gp_jobs_for_pod(pod_id, "pod_stop_pending_confirmation")
                raise HTTPException(status_code=502, detail="RunPod chưa xác nhận đã dừng Pod. Backlot sẽ tiếp tục thử lại tự động.")
            await asyncio.to_thread(gpu_sessions.stop_lease_confirmed, "user_requested")
            await _refresh_gpu_worker_binding()
        except HTTPException:
            raise
        except Exception as exc:
            await asyncio.to_thread(gpu_sessions.mark_stop_failed)
            _log_wan2gp_jobs_for_pod(pod_id, "pod_stop_failed", error_type=type(exc).__name__)
            _logger.error("GPU Pod stop failed (%s); watchdog will retry", type(exc).__name__)
            raise HTTPException(status_code=502, detail="Không xác nhận được việc dừng Pod; Backlot sẽ tiếp tục thử lại tự động.") from None
        ledger = await asyncio.to_thread(gpu_sessions.ledger_snapshot)
        _log_wan2gp_jobs_for_pod(pod_id, "pod_stopped_confirmed",
                                 stop_reason="user_requested", final_gpu_spend_usd=ledger["spent_usd"],
                                 stopped_at=datetime.now(timezone.utc).isoformat())
        return {"ok": True, "state": "stopped", "spent_usd": ledger["spent_usd"],
                "message": "GPU Pod đã dừng và chi phí pilot đã chốt."}

    @app.post("/api/estimate")
    async def estimate_job(request: Request) -> dict:
        user = await _identity(request)
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Yêu cầu không hợp lệ")
        options = body.get("options") if isinstance(body.get("options"), dict) else {}
        prompt = str(body.get("prompt", "")).strip()
        pipeline = str(body.get("pipeline", "")).strip()
        provider = str(body.get("provider", "codex")).strip().lower()
        processing_mode = str(body.get("processing_mode", "vps")).strip().lower()
        if not prompt or len(prompt) > 8000:
            raise HTTPException(status_code=400, detail="Mô tả video bắt buộc và tối đa 8000 ký tự")
        if processing_mode not in {"vps", "api", "gpu"}:
            raise HTTPException(status_code=400, detail="Chế độ xử lý không hợp lệ")
        try:
            max_output_tokens = int(options.get("max_output_tokens", 2048))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Giới hạn token đầu ra không hợp lệ")
        if not 256 <= max_output_tokens <= 4096:
            raise HTTPException(status_code=400, detail="Giới hạn token đầu ra phải từ 256 đến 4096")
        options["max_output_tokens"] = max_output_tokens
        if processing_mode == "gpu":
            if not user.get("is_admin"):
                raise HTTPException(status_code=403, detail="GPU pilot hiện chỉ dành cho quản trị viên")
        media_key_names = body.get("media_key_names", [])
        if not isinstance(media_key_names, list) or any(str(name).upper() not in _MEDIA_SECRET_NAMES for name in media_key_names):
            raise HTTPException(status_code=400, detail="Danh sách provider API không hợp lệ")
        if processing_mode == "api" and not {str(name).upper() for name in media_key_names}:
            raise HTTPException(status_code=400, detail="Chế độ API media cần API key Bao WanGP hoặc VieNeu TTS. Nhập key rồi lập lại kế hoạch.")
        if provider not in {"codex", "qwen", "qwen-local", "openai", "openrouter"}:
            raise HTTPException(status_code=400, detail="Nhà cung cấp agent không được hỗ trợ")
        if provider == "codex" and not user["is_admin"]:
            raise HTTPException(status_code=403, detail="Codex VPS chỉ dành cho tài khoản admin")
        if provider == "qwen-local" and not _qwen_local_ready():
            raise HTTPException(status_code=503, detail=f"Qwen local chưa sẵn sàng: cần Qwen Code, Ollama và model {QWEN_LOCAL_MODEL}.")
        if pipeline and pipeline not in {path.stem for path in (REPO_ROOT / "pipeline_defs").glob("*.yaml")}:
            raise HTTPException(status_code=400, detail="Pipeline không hợp lệ")
        _validate_stage_inputs(pipeline, options)
        visual_style = str(options.get("visual_style") or _pipeline_default_visual_style(pipeline))
        if not _visual_style_is_supported(pipeline, visual_style):
            raise HTTPException(status_code=400, detail="Phong cách này không tương thích với pipeline đã chọn")
        documentary_tone = str(options.get("documentary_tone", "elegiac" if pipeline == "documentary-montage" else ""))
        if pipeline == "documentary-montage" and documentary_tone not in {"elegiac", "urgent", "reverent", "wry", "dreamlike"}:
            raise HTTPException(status_code=400, detail="Tone phim tài liệu không hợp lệ")
        try:
            seconds = max(1, int(options.get("duration_seconds", 30)))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Thời lượng video không hợp lệ")
        if seconds > 3600:
            raise HTTPException(status_code=400, detail="Thời lượng video tối đa 60 phút")
        files = options.get("files", [])
        if not isinstance(files, list) or len(files) > 20 or any(not isinstance(item, dict) or len(str(item.get("name", ""))) > 255 for item in files):
            raise HTTPException(status_code=400, detail="Danh sách file không hợp lệ")
        media_key_set = {str(name).upper() for name in media_key_names}
        if provider in _API_AGENT_PROVIDERS and not bool(body.get("agent_key_present")):
            label = "OpenAI" if provider == "openai" else ("OpenRouter" if provider == "openrouter" else "Qwen")
            raise HTTPException(status_code=400, detail=f"Thiếu {label} API key. Nhập key trước khi lập kế hoạch.")
        if provider == "openai" and str(options.get("openai_model", "gpt-6.1-sol")) not in _OPENAI_AGENT_MODELS:
            raise HTTPException(status_code=400, detail="Model OpenAI không hợp lệ")
        if provider == "openrouter":
            openrouter_model = str(options.get("openrouter_model", "")).strip()
            if openrouter_model.startswith("@openrouter:"):
                openrouter_model = openrouter_model.removeprefix("@openrouter:")
            if openrouter_model.startswith("openrouter:"):
                openrouter_model = openrouter_model.removeprefix("openrouter:")
            if not openrouter_model:
                raise HTTPException(status_code=400, detail="Model OpenRouter không hợp lệ")
            options["openrouter_model"] = openrouter_model
        preflight = _topic_broll_preflight(processing_mode, provider, {**options, "files": files}, media_key_set) if pipeline == "topic-broll" else None
        if preflight and not preflight["ok"]:
            summary = "\n".join(f"{'✓' if check['ok'] else '✗'} {check['name']}: {check['detail']}" for check in preflight["checks"])
            raise HTTPException(status_code=422, detail="Kiểm tra điều kiện bắt buộc Topic B-roll:\n" + summary)
        has_cloud = processing_mode in {"api", "gpu"} or provider in _API_AGENT_PROVIDERS or options.get("voice") in {"elevenlabs", "azure"}
        now = time.time()
        for token in [token for token, entry in _pending_confirmations.items() if entry["expires"] <= now]:
            _pending_confirmations.pop(token, None)
        user_confirmations = sorted(((token, entry) for token, entry in _pending_confirmations.items() if entry["owner"] == _job_owner(user)), key=lambda item: item[1]["expires"])
        while len(user_confirmations) >= 5:
            token, _entry = user_confirmations.pop(0)
            _pending_confirmations.pop(token, None)
        if len(_pending_confirmations) >= 5000:
            oldest = min(_pending_confirmations, key=lambda token: _pending_confirmations[token]["expires"])
            _pending_confirmations.pop(oldest, None)
        confirmation_id = secrets.token_urlsafe(32)
        _pending_confirmations[confirmation_id] = {"owner": _job_owner(user), "fingerprint": _draft_fingerprint(body), "expires": now + 20 * 60, "confirmed": False}
        note = ("Job GPU được đưa vào hàng đợi Montage; Pod tự mở khi đủ 20 job GPU hoặc job chờ đủ 24 giờ. Admin có thể chạy sớm hoặc hoãn mốc 24 giờ. Khi Pod chạy, GPU tính phí theo đơn giá RunPod hiển thị." if processing_mode == "gpu" else "Chi phí media phụ thuộc provider và số lần gọi; Backlot chưa có bảng giá trực tiếp cho mọi model. Job sẽ dùng các key đã chọn và báo lỗi nếu provider không khả dụng." if processing_mode == "api" else "Media được dựng trên VPS bằng công cụ local. Qwen local chạy trên CPU VPS; model phản hồi chậm và không tính phí API agent." if provider == "qwen-local" else "OpenAI API điều khiển pipeline bằng key riêng của bạn. Chi phí hiển thị dưới mỗi job theo token sử dụng; API media nếu chọn sẽ tính riêng." if provider == "openai" else "OpenRouter gọi trực tiếp model bạn đã chọn cho từng stage OpenMontage. Chi phí agent phụ thuộc bảng giá model và số token; media provider tính riêng nếu được bật.")
        try:
            manifest = load_pipeline_readonly(pipeline) if pipeline else {}
            stage_plan = [
                {
                    "name": str(stage.get("name")),
                    "checkpoint_required": bool(stage.get("checkpoint_required", False)),
                    "human_approval_default": bool(stage.get("human_approval_default", False)),
                    "sub_stages": [
                        {"name": str(sub.get("name")), "condition": str(sub.get("condition", ""))}
                        for sub in stage.get("sub_stages", [])
                        if isinstance(sub, dict) and sub.get("name")
                    ],
                }
                for stage in manifest.get("stages", [])
                if isinstance(stage, dict) and stage.get("name")
            ]
        except (FileNotFoundError, ValueError):
            stage_plan = []
        if not stage_plan:
            raise HTTPException(status_code=500, detail="Manifest pipeline không khai báo stage hợp lệ; không thể lập kế hoạch an toàn")
        cost_vnd = None
        cost_note = "VPS mode: không tính phí API agent. Chi phí thực tế tuỳ thuộc vào tài nguyên GPU/API media nếu được bật." if processing_mode == "vps" else None
        return {"ok": True, "confirmation_id": confirmation_id, "plan": {"pipeline": body.get("pipeline"), "visual_style": visual_style, "documentary_tone": documentary_tone, "processing_mode": processing_mode, "checkpoint_policy": manifest.get("default_checkpoint_policy", "guided"), "stages": stage_plan, "duration_seconds": seconds, "preflight": preflight["checks"] if preflight else [], "cost_vnd": cost_vnd, "cost_note": cost_note}, "estimate": {"currency": "USD", "amount": None, "cloud_api": has_cloud, "note": note}}

    @app.post("/api/estimate/confirm")
    async def confirm_estimate(request: Request) -> dict:
        user = await _identity(request)
        body = await request.json()
        confirmation_id = str(body.get("confirmation_id", "")) if isinstance(body, dict) else ""
        entry = _pending_confirmations.get(confirmation_id)
        if not entry or entry["expires"] <= time.time() or entry["owner"] != _job_owner(user):
            _pending_confirmations.pop(confirmation_id, None)
            raise HTTPException(status_code=409, detail="Bản kế hoạch đã hết hạn. Hãy lập lại kế hoạch.")
        entry["confirmed"] = True
        return {"ok": True}



    @app.post("/api/upload")
    async def upload_media(request: Request, files: list[UploadFile] = File(...)) -> dict:
        """Store customer uploads in an owner-scoped VPS inbox."""
        user = await _identity(request)
        owner = _job_owner(user)
        upload_root = REPO_ROOT / ".backlot" / "uploads"
        upload_root.mkdir(parents=True, exist_ok=True, mode=0o711)
        os.chmod(upload_root, 0o711)
        owner_dir = upload_root / owner
        owner_dir.mkdir(mode=0o700, exist_ok=True)
        os.chmod(owner_dir, 0o700)
        inbox = owner_dir / uuid.uuid4().hex
        inbox.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(inbox, 0o700)
        saved = []
        if len(files) > 20:
            raise HTTPException(status_code=413, detail="Tối đa 20 file mỗi lượt")
        total_upload = 0
        allowed_extensions = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".bmp", ".tif", ".tiff", ".mp4", ".mov", ".webm", ".mkv", ".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".txt", ".srt", ".vtt"}
        for item in files:
            name = (item.filename or "upload.bin").replace("\\", "/").rsplit("/", 1)[-1]
            if Path(name).suffix.lower() not in allowed_extensions:
                raise HTTPException(status_code=415, detail=f"Định dạng file chưa hỗ trợ: {name}")
            target = inbox / f"{uuid.uuid4().hex[:8]}-{name}"
            total = 0
            with target.open("wb") as output:
                while chunk := await item.read(1024 * 1024):
                    total += len(chunk)
                    if total > 500 * 1024 * 1024:
                        target.unlink(missing_ok=True)
                        raise HTTPException(status_code=413, detail=f"File quá lớn: {name} (tối đa 500 MB)")
                    total_upload += len(chunk)
                    if total_upload > 1024 * 1024 * 1024:
                        target.unlink(missing_ok=True)
                        raise HTTPException(status_code=413, detail="Tổng dung lượng upload tối đa 1 GB mỗi lượt")
                    output.write(chunk)
            saved.append({"name": name, "path": target.relative_to(REPO_ROOT).as_posix(), "size": total, "type": item.content_type})
        return {"ok": True, "files": saved}

    @app.get("/api/uploads")
    async def list_uploaded_media(request: Request) -> dict:
        """List the current user's persisted uploads for reuse in later jobs."""
        user = await _identity(request)
        owner_dir = REPO_ROOT / ".backlot" / "uploads" / _job_owner(user)
        files = []
        if owner_dir.exists():
            for path in owner_dir.glob("*/**/*"):
                if not path.is_file() or path.is_symlink():
                    continue
                stat = path.stat()
                files.append({"name": path.name.split("-", 1)[-1], "path": path.relative_to(REPO_ROOT).as_posix(), "size": stat.st_size, "created_at": stat.st_mtime})
        files.sort(key=lambda item: item["created_at"], reverse=True)
        return {"ok": True, "files": files[:100]}

    @app.post("/api/create")
    async def create_project(request: Request) -> dict:
        """Persist a production request and let the single worker run it."""
        user = await _identity(request)
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Yêu cầu không hợp lệ")
        prompt = str(body.get("prompt", "")).strip()
        pipeline = str(body.get("pipeline", "")).strip()
        provider = str(body.get("provider", "codex")).strip().lower()
        processing_mode = str(body.get("processing_mode", "vps")).strip().lower()
        options = body.get("options") if isinstance(body.get("options"), dict) else {}
        if not prompt or len(prompt) > 8000:
            raise HTTPException(status_code=400, detail="Prompt is required (max 8000 characters)")
        if processing_mode not in {"vps", "api", "gpu"}:
            raise HTTPException(status_code=400, detail="Chế độ xử lý không hợp lệ")
        try:
            max_output_tokens = int(options.get("max_output_tokens", 2048))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Giới hạn token đầu ra không hợp lệ")
        if not 256 <= max_output_tokens <= 4096:
            raise HTTPException(status_code=400, detail="Giới hạn token đầu ra phải từ 256 đến 4096")
        options["max_output_tokens"] = max_output_tokens
        if processing_mode == "gpu":
            if not user.get("is_admin"):
                raise HTTPException(status_code=403, detail="GPU pilot hiện chỉ dành cho quản trị viên")
        known_pipelines = {path.stem for path in (REPO_ROOT / "pipeline_defs").glob("*.yaml")}
        if pipeline and pipeline not in known_pipelines:
            raise HTTPException(status_code=400, detail="Pipeline không hợp lệ")
        _validate_stage_inputs(pipeline, options)
        ratio = str(options.get("aspect_ratio", "16:9"))
        resolution = str(options.get("resolution", "1080p"))
        try:
            duration = int(options.get("duration_seconds", 30))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Thời lượng video không hợp lệ")
        if ratio not in {"16:9", "9:16", "1:1"} or resolution not in {"480p", "720p", "1080p"} or not 1 <= duration <= 3600:
            raise HTTPException(status_code=400, detail="Tùy chọn video không hợp lệ")
        visual_style = str(options.get("visual_style") or _pipeline_default_visual_style(pipeline))
        if not _visual_style_is_supported(pipeline, visual_style):
            raise HTTPException(status_code=400, detail="Phong cách này không tương thích với pipeline đã chọn")
        documentary_tone = str(options.get("documentary_tone", "elegiac" if pipeline == "documentary-montage" else ""))
        if pipeline == "documentary-montage" and documentary_tone not in {"elegiac", "urgent", "reverent", "wry", "dreamlike"}:
            raise HTTPException(status_code=400, detail="Tone phim tài liệu không hợp lệ")
        if options.get("qwen_region", "intl") not in {"intl", "cn"}:
            raise HTTPException(status_code=400, detail="Khu vực Qwen không hợp lệ")
        api_key = None
        if provider in _API_AGENT_PROVIDERS:
            api_key = str(body.get("api_key", "")).strip()
            if not api_key and provider == "openai":
                api_key = user_secrets.get_openai_key(_job_owner(user)) or ""
            elif not api_key and provider == "openrouter":
                api_key = user_secrets.get_key(_job_owner(user), "openrouter") or ""
            if not api_key:
                raise HTTPException(status_code=400, detail="API key bắt buộc cho agent đã chọn. Nhập key hoặc lưu key OpenAI trong cấu hình agent.")
            if len(api_key) > 2048:
                raise HTTPException(status_code=400, detail="API key có định dạng không hợp lệ")
            if provider == "qwen" and not shutil.which("qwen"):
                raise HTTPException(status_code=503, detail="Qwen Code runner đã bị loại bỏ; chọn OpenRouter trong Cài đặt")
            if provider == "openai" and not shutil.which("codex"):
                raise HTTPException(status_code=503, detail="Codex CLI chưa được cài trên VPS")
        if provider == "openai" and str(options.get("openai_model", "gpt-6.1-sol")) not in _OPENAI_AGENT_MODELS:
            raise HTTPException(status_code=400, detail="Model OpenAI không hợp lệ")
        if provider == "openrouter":
            openrouter_model = str(options.get("openrouter_model", "")).strip()
            if openrouter_model.startswith("@openrouter:"):
                openrouter_model = openrouter_model.removeprefix("@openrouter:")
            if openrouter_model.startswith("openrouter:"):
                openrouter_model = openrouter_model.removeprefix("openrouter:")
            if not openrouter_model:
                raise HTTPException(status_code=400, detail="Model OpenRouter không hợp lệ")
            options["openrouter_model"] = openrouter_model
        media_keys = _media_secrets(body) if processing_mode == "api" else (
            _retained_vieneu_key(body)
            if str(options.get("voice", "")).strip().lower() in {"vieneu", "vieneu_tts", "vieneu-tts"}
            else {}
        )
        if processing_mode == "api" and not media_keys:
            raise HTTPException(status_code=400, detail="Chế độ API media cần API key Bao WanGP hoặc VieNeu TTS. Key chỉ dùng cho job này.")
        if provider not in {"codex", "qwen", "qwen-local", "openai", "openrouter"}:
            raise HTTPException(status_code=400, detail="Unsupported agent")
        if provider == "codex" and not user["is_admin"]:
            raise HTTPException(status_code=403, detail="Codex VPS chỉ dành cho tài khoản admin; khách hàng dùng API riêng khi runner được cấu hình")
        owner_root = (REPO_ROOT / ".backlot" / "uploads" / _job_owner(user)).resolve()
        uploaded_files = options.get("files", [])
        if not isinstance(uploaded_files, list) or len(uploaded_files) > 20 or any(not isinstance(item, dict) for item in uploaded_files):
            raise HTTPException(status_code=400, detail="Danh sách file không hợp lệ")
        for item in uploaded_files:
            role = str(item.get("role", "source"))
            if role not in {"footage", "music", "narration", "reference", "avatar", "logo", "transcript", "source"}:
                raise HTTPException(status_code=400, detail="Loại file upload không hợp lệ")
            relative = str(item.get("path", ""))
            candidate = (REPO_ROOT / relative).resolve()
            try:
                candidate.relative_to(owner_root)
            except ValueError:
                raise HTTPException(status_code=400, detail="Đường dẫn upload không thuộc tài khoản hiện tại")
            if not candidate.is_file():
                raise HTTPException(status_code=400, detail=f"File upload không tồn tại: {item.get('name', '')}")
        if pipeline in _SOURCE_REQUIRED_PIPELINES and not _source_upload_satisfies(pipeline, uploaded_files):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Pipeline {pipeline} yêu cầu upload file nguồn thật trước khi tạo job "
                    "(video quay sẵn / bản ghi màn hình / audio podcast / ảnh avatar tuỳ loại). "
                    "Hãy tải lên file nguồn rồi tạo lại job — hệ thống không tự thay bằng slide chữ hay stock chung chung."
                ),
            )
        _validate_source_content(pipeline, uploaded_files, api_key if provider in _API_AGENT_PROVIDERS else "")
        if provider in _API_AGENT_PROVIDERS and not api_key:
            raise HTTPException(status_code=400, detail="Thiếu API key cho agent đã chọn. Nhập key trước khi tạo job.")
        if provider == "qwen-local" and not _qwen_local_ready():
            raise HTTPException(status_code=503, detail=f"Qwen local chưa sẵn sàng: cần Qwen Code, Ollama và model {QWEN_LOCAL_MODEL}.")
        if pipeline == "topic-broll":
            preflight = _topic_broll_preflight(processing_mode, provider, options, media_keys)
            if not preflight["ok"]:
                summary = "\n".join(f"{'✓' if check['ok'] else '✗'} {check['name']}: {check['detail']}" for check in preflight["checks"])
                raise HTTPException(status_code=422, detail="Kiểm tra điều kiện bắt buộc Topic B-roll:\n" + summary)
        owner = _job_owner(user)
        if job_store.count_active(owner) >= 5:
            raise HTTPException(status_code=429, detail="Bạn đang có 5 job đang chờ hoặc chạy. Hãy hoàn tất hoặc huỷ job trước.")
        confirmation_id = str(body.get("confirmation_id", ""))
        confirmation = _pending_confirmations.get(confirmation_id)
        if not confirmation or confirmation["expires"] <= time.time() or confirmation["owner"] != owner or not confirmation["confirmed"] or confirmation["fingerprint"] != _draft_fingerprint(body):
            _pending_confirmations.pop(confirmation_id, None)
            raise HTTPException(status_code=409, detail="Hãy lập kế hoạch và xác nhận lại với đúng các tùy chọn hiện tại.")
        _pending_confirmations.pop(confirmation_id, None)
        provider_rules = []
        if "BAO_WANGP_MEDIA_API_KEY" in media_keys:
            provider_rules.append("Khi stage manifest cần tạo ảnh, dùng image_selector với preferred_tool=bao_wan2gp_image. Chỉ gọi khi cần cho video; không âm thầm đổi provider hoặc tạo thêm asset ngoài kế hoạch.")
            if not bool(options.get("music_opt_out", False)):
                provider_rules.append("Khi stage manifest cần nhạc nền, dùng bao_wan2gp_music. Không tự thêm nhạc nếu manifest/brief không cần.")
        if "VIENEU_TTS_API_KEY" in media_keys and str(options.get("voice", "")).lower() in {"vieneu", "vieneu_tts"}:
            provider_rules.append("Lời đọc đã chọn VieNeu; dùng tool vieneu_tts cho narration khi pipeline yêu cầu, không đổi nhà cung cấp.")
        elif str(options.get("voice", "")).strip().lower() in {"vieneu", "vieneu_tts", "vieneu-tts"}:
            provider_rules.append("Lời đọc đã chọn VieNeu runtime VPS; Backlot đã cấu hình VIENEU_API_BASE_URL vào môi trường job, dùng tool vieneu_tts cho narration khi pipeline yêu cầu, không đổi nhà cung cấp.")
        if provider_rules:
            prompt += "\n\nProvider đã được khách kết nối cho job này (chỉ dùng theo stage/manifest):\n- " + "\n- ".join(provider_rules)
        payload = {"prompt": prompt, "pipeline": pipeline, "provider": provider, "processing_mode": processing_mode, "media_key_names": sorted(media_keys), "options": options, "_voice_owner": str(user.get("id") or "")}
        job = job_store.create(owner, payload)
        if provider in _API_AGENT_PROVIDERS:
            _volatile_job_secrets[job["id"]] = api_key
        if media_keys:
            _volatile_media_secrets[job["id"]] = media_keys
        _job_wakeup.set()
        if processing_mode == "gpu" and _gpu_queue_wakeup:
            _gpu_queue_wakeup.set()
        return {"ok": True, "message": "Đã thêm vào hàng đợi", "job_id": job["id"], "status": job["status"]}

    @app.get("/api/wan2gp/models")
    async def wan2gp_models(request: Request, family: str | None = None,
                            base_type: str | None = None) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Wan2GP GPU queue hiện chỉ dành cho quản trị viên")
        try:
            with _WANGP_STATIC_CATALOG.open("r", encoding="utf-8") as stream:
                catalog = json.load(stream)
        except (OSError, json.JSONDecodeError):
            raise HTTPException(status_code=503, detail="Danh mục model Wan2GP tĩnh hiện không khả dụng") from None
        models = [
            {"model_type": normalized.get("model_type"), "name": normalized.get("label") or normalized.get("metadata", {}).get("name"),
             "family": normalized.get("family"), "family_label": normalized.get("family_label"),
             "base_type": normalized.get("base_type"), "inputs": normalized.get("inputs", []),
             "outputs": normalized.get("outputs", []), "capabilities": normalized.get("capabilities", {})}
            for item in catalog.get("models", [])
            for normalized in [_normalize_wangp_model(item)]
            if isinstance(item, dict) and item.get("model_type")
            and (not family or normalized.get("family") == family)
            and (not base_type or normalized.get("base_type") == base_type)
        ]
        return {"ok": True, "source": catalog.get("source"),
                "upstream_commit": catalog.get("upstream_commit"), "count": len(models), "models": models,
                "media_types": sorted({kind for model in models for kind in model.get("outputs", [])}),
                "note": "Danh mục và schema lấy từ mã WanGP của tác giả đã đóng gói trong image GHCR; Pod chỉ cần khi chạy job.",
                "ghcr_image": catalog.get("ghcr_image"), "ghcr_digest": catalog.get("ghcr_digest")}

    @app.get("/api/wan2gp/models/{model_type}/schema")
    async def wan2gp_model_schema(model_type: str, request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Wan2GP GPU queue hiện chỉ dành cho quản trị viên")
        try:
            with _WANGP_STATIC_CATALOG.open("r", encoding="utf-8") as stream:
                catalog = json.load(stream)
        except (OSError, json.JSONDecodeError):
            raise HTTPException(status_code=503, detail="Danh mục model Wan2GP tĩnh hiện không khả dụng") from None
        model = next((_normalize_wangp_model(item) for item in catalog.get("models", [])
                      if isinstance(item, dict) and item.get("model_type") == model_type), None)
        if not model:
            raise HTTPException(status_code=404, detail="Không tìm thấy model trong mã WanGP đã đóng gói")
        definition = model.get("definition", {}) if isinstance(model.get("definition"), dict) else {}
        schema = {**model,
                  "custom_controls": definition.get("custom_settings", []),
                  "frames_minimum": definition.get("frames_minimum", 9),
                  "frames_steps": definition.get("frames_steps", 4),
                  "frames_offset": definition.get("frames_offset", 1),
                  "fps": definition.get("fps", model.get("metadata", {}).get("fps", 16))}
        return {"ok": True, "model_type": model_type,
                "schema": schema,
                "note": "Schema WanGP lấy từ mã tác giả đã đóng gói trong image GHCR.",
                "source": catalog.get("source"), "upstream_commit": catalog.get("upstream_commit"),
                "ghcr_image": catalog.get("ghcr_image"), "ghcr_digest": catalog.get("ghcr_digest")}

    @app.post("/api/wan2gp/jobs")
    async def submit_wan2gp_job(request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Wan2GP GPU queue hiện chỉ dành cho quản trị viên")
        body = await request.json()
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Yêu cầu không hợp lệ")
        model_type = str(body.get("model_type", "")).strip()
        prompt = str(body.get("prompt", "")).strip()
        request_id = str(body.get("client_request_id", "")).strip()
        if not model_type or len(model_type) > 200 or len(prompt) > 12000:
            raise HTTPException(status_code=400, detail="Cần model_type hợp lệ; prompt tối đa 12.000 ký tự")
        if not (8 <= len(request_id) <= 128) or not all(c.isalnum() or c in "._:-" for c in request_id):
            raise HTTPException(status_code=400, detail="client_request_id bắt buộc, dài 8–128 ký tự")
        dispatch_now = body.get("dispatch_now", False)
        if not isinstance(dispatch_now, bool):
            raise HTTPException(status_code=400, detail="dispatch_now phải là true hoặc false")
        if body.get("confirm_queue") is not True:
            raise HTTPException(status_code=400, detail="Xác nhận gửi job. Nếu dispatch_now=true, Backlot sẽ mở Pod A40 ngay và bắt đầu tính phí GPU.")
        try:
            with _WANGP_STATIC_CATALOG.open("r", encoding="utf-8") as stream:
                catalog = json.load(stream)
        except (OSError, json.JSONDecodeError):
            raise HTTPException(status_code=503, detail="Danh mục model Wan2GP không khả dụng") from None
        model = next((_normalize_wangp_model(item) for item in catalog.get("models", [])
                      if isinstance(item, dict) and item.get("model_type") == model_type), None)
        if not model:
            raise HTTPException(status_code=400, detail="model_type không có trong mã nguồn WanGP đã đóng gói")
        options = {key: body[key] for key in ("width", "height", "num_frames", "num_inference_steps", "seed", "max_wait_seconds") if key in body}
        for key, low, high in (("width", 256, 1920), ("height", 256, 1920), ("num_frames", 1, 1200),
                               ("num_inference_steps", 1, 100), ("seed", -1, 2147483647),
                               ("max_wait_seconds", 60, 3600)):
            if key in options:
                try:
                    value = int(options[key])
                except (TypeError, ValueError):
                    raise HTTPException(status_code=400, detail=f"{key} phải là số nguyên") from None
                if value < low or value > high:
                    raise HTTPException(status_code=400, detail=f"{key} ngoài giới hạn {low}–{high}")
                options[key] = value
        settings = body.get("settings", {})
        if not isinstance(settings, dict) or len(settings) > 500 or len(json.dumps(settings, ensure_ascii=False)) > 90 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="settings phải là object hợp lệ, tối đa 500 trường/90 MB")
        if "width" in options or "height" in options:
            if not ("width" in options and "height" in options):
                raise HTTPException(status_code=400, detail="width và height phải được gửi cùng nhau")
            settings["resolution"] = f"{options['width']}x{options['height']}"
        if "num_frames" in options:
            settings["video_length"] = options["num_frames"]
        for key in ("num_inference_steps", "seed"):
            if key in options:
                settings[key] = options[key]
        allowed_settings = set(model.get("defaults", {})) | set(model.get("setting_values", {})) | {
            "resolution", "video_length", "duration_seconds", "force_fps", "num_inference_steps",
            "seed", "batch_size", "repeat_generation", "custom_settings",
            "image_start", "image_end", "image_refs", "video_source", "video_guide", "video_guide2",
            "video_guide3", "video_mask", "image_mask", "image_mask_guide", "audio_guide",
            "audio_guide2", "audio_guide3", "audio_source", "replace_voice_sample",
            "replace_voice_sample2", "custom_guide",
        }
        if isinstance(model.get("definition"), dict):
            allowed_settings |= set(model["definition"])
        invalid_settings = sorted(set(settings) - allowed_settings)
        if invalid_settings:
            raise HTTPException(status_code=400, detail=f"Setting không có trong schema WanGP của model: {', '.join(invalid_settings[:20])}")
        options["settings"] = settings
        for key in ("width", "height", "num_frames", "num_inference_steps", "seed"):
            options.pop(key, None)
        owner = _job_owner(user)
        previous = await asyncio.to_thread(job_store.find_by_client_request_id, owner, request_id,
                                           job_type="wan2gp_direct")
        fingerprint = hashlib.sha256(json.dumps(
            {"model_type": model_type, "prompt": prompt, "options": options},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()).hexdigest()
        if previous:
            existing = await asyncio.to_thread(job_store.get_internal, previous["id"])
            if not existing or existing["payload"].get("request_fingerprint") != fingerprint:
                raise HTTPException(status_code=409, detail="client_request_id đã dùng cho yêu cầu khác")
            if dispatch_now and existing["status"] == "queued":
                start = await asyncio.to_thread(job_store.request_gpu_queue_start)
                _append_wan2gp_job_log(previous["id"], "immediate_pod_start_requested",
                                       trigger="api_dispatch_now", queue=start)
                if _gpu_queue_wakeup:
                    _gpu_queue_wakeup.set()
            return {"ok": True, "duplicate": True, "job_id": previous["id"],
                    "status": previous["status"], "pod_start_requested": dispatch_now}
        if await asyncio.to_thread(job_store.count_active, owner) >= 20:
            raise HTTPException(status_code=429, detail="Đã có 20 job của tài khoản đang chờ hoặc chạy")
        payload = {"job_type": "wan2gp_direct", "provider": "wan2gp", "processing_mode": "gpu",
                   "prompt": prompt, "model_type": model_type, "client_request_id": request_id,
                   "request_fingerprint": fingerprint, "options": options}
        job = await asyncio.to_thread(job_store.create, owner, payload)
        log_path = _wan2gp_job_log_path(job["id"])
        await asyncio.to_thread(job_store.update, job["id"], log_path=str(log_path))
        _append_wan2gp_job_log(
            job["id"], "request_queued", model_type=model_type,
            prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
            prompt_characters=len(prompt), options=options,
            dispatch_mode="immediate" if dispatch_now else "batch",
            request_fingerprint=fingerprint,
        )
        if dispatch_now:
            start = await asyncio.to_thread(job_store.request_gpu_queue_start)
            _append_wan2gp_job_log(job["id"], "immediate_pod_start_requested",
                                   trigger="api_dispatch_now", queue=start)
            if _gpu_queue_wakeup:
                _gpu_queue_wakeup.set()
        if _gpu_queue_wakeup:
            _gpu_queue_wakeup.set()
        if _job_wakeup:
            _job_wakeup.set()
        queue = await asyncio.to_thread(job_store.gpu_queue_status,
                                        threshold=max(1, int(os.environ.get("MONTAGE_GPU_QUEUE_MIN_JOBS", "20"))),
                                        max_wait_seconds=max(60, int(os.environ.get("MONTAGE_GPU_QUEUE_MAX_WAIT_SECONDS", "86400"))))
        return {"ok": True, "job_id": job["id"], "status": job["status"], "queue": queue,
                "pod_start_requested": dispatch_now,
                "cost_policy": "Phí GPU bắt đầu khi Pod được mở; giá vốn theo đơn giá RunPod của phiên. Khi dispatch_now=true, Backlot yêu cầu mở Pod ngay; Wan2GP chỉ nhận lệnh sau khi Pod và API sẵn sàng."}

    @app.get("/api/wan2gp/jobs")
    async def list_wan2gp_jobs(request: Request) -> list:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Wan2GP GPU queue hiện chỉ dành cho quản trị viên")
        # Admins (incl. the internal agent identity) see every owner's direct
        # jobs so pipeline-submitted scene generations show in the same tab.
        return await asyncio.to_thread(job_store.list_wan2gp_admin, 250)

    @app.get("/api/wan2gp/jobs/{job_id}")
    async def get_wan2gp_job(job_id: str, request: Request) -> dict:
        user = await _identity(request)
        job = await asyncio.to_thread(job_store.get_internal, job_id)
        if not job or (job["owner"] != _job_owner(user) and not user.get("is_admin")) or job["payload"].get("job_type") != "wan2gp_direct":
            raise HTTPException(status_code=404, detail="Không tìm thấy Wan2GP job")
        snapshot = await asyncio.to_thread(job_store.get, job_id)
        if snapshot and snapshot.get("status") == "completed" and job.get("result_project"):
            project_dir = _safe_project_dir(str(job["result_project"]))
            output_files = sorted((project_dir / "renders").glob("[0-9][0-9]-*"))
            snapshot["output_count"] = len(output_files)
            try:
                with _WANGP_STATIC_CATALOG.open("r", encoding="utf-8") as stream:
                    catalog = json.load(stream)
                model = next((_normalize_wangp_model(item) for item in catalog.get("models", [])
                              if isinstance(item, dict) and item.get("model_type") == job["payload"].get("model_type")), {})
                snapshot["output_types"] = model.get("outputs", [])
            except (OSError, json.JSONDecodeError):
                snapshot["output_types"] = []
        return snapshot

    @app.post("/api/wan2gp/jobs/{job_id}/cancel")
    async def cancel_wan2gp_job(job_id: str, request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Wan2GP API queue chỉ dành cho quản trị viên")
        job = await asyncio.to_thread(job_store.get_internal, job_id)
        if not job or (job["owner"] != _job_owner(user) and not user.get("is_admin")) or job["payload"].get("job_type") != "wan2gp_direct":
            raise HTTPException(status_code=404, detail="Không tìm thấy job Wan2GP API")
        state = job.get("status")
        if state == "queued":
            await asyncio.to_thread(job_store.update, job_id, status="cancelled", stage="cancelled", progress=0,
                                     message="Đã hủy trước khi chạy", pid=None)
            _volatile_job_secrets.pop(job_id, None)
            _volatile_media_secrets.pop(job_id, None)
        elif state in {"running", "paused"}:
            await asyncio.to_thread(job_store.update, job_id, status="cancel_requested", message="Đang dừng job…")
            if job.get("pid"):
                if state == "paused":
                    try: os.killpg(int(job["pid"]), signal.SIGCONT)
                    except ProcessLookupError: pass
                try: os.killpg(int(job["pid"]), signal.SIGTERM)
                except ProcessLookupError: pass
        elif state == "awaiting_review":
            await asyncio.to_thread(job_store.update, job_id, status="cancelled", stage="cancelled",
                                     message="Đã hủy tại điểm duyệt", pid=None)
            _volatile_job_secrets.pop(job_id, None)
            _volatile_media_secrets.pop(job_id, None)
        elif state in {"cancel_requested", "cancelled", "failed", "completed"}:
            return {"ok": True, "job_id": job_id, "status": state, "message": "Job đã dừng hoặc đã kết thúc"}
        else:
            raise HTTPException(status_code=409, detail="Job không ở trạng thái có thể hủy")
        if _job_wakeup:
            _job_wakeup.set()
        return {"ok": True, "job_id": job_id, "status": "cancelled" if state in {"queued", "awaiting_review"} else "cancel_requested",
                "message": "Đã gửi yêu cầu hủy job"}

    @app.get("/api/wan2gp/jobs/{job_id}/output")
    async def get_wan2gp_output(job_id: str, request: Request) -> FileResponse:
        user = await _identity(request)
        job = await asyncio.to_thread(job_store.get_internal, job_id)
        if not job or (job["owner"] != _job_owner(user) and not user.get("is_admin")) or job["payload"].get("job_type") != "wan2gp_direct":
            raise HTTPException(status_code=404, detail="Không tìm thấy Wan2GP job")
        if job["status"] != "completed" or not job.get("result_project"):
            raise HTTPException(status_code=409, detail="Wan2GP job chưa hoàn tất")
        project_dir = _safe_project_dir(str(job["result_project"]))
        files = sorted((project_dir / "renders").glob("[0-9][0-9]-*"))
        if not files:
            raise HTTPException(status_code=404, detail="Chưa có media đầu ra")
        try:
            index = max(0, int(request.query_params.get("index", "0")))
        except ValueError:
            raise HTTPException(status_code=400, detail="index phải là số nguyên") from None
        if index >= len(files):
            raise HTTPException(status_code=404, detail="Không có output ở index này")
        target = files[index].resolve()
        if not target.is_file() or not target.is_relative_to(project_dir):
            raise HTTPException(status_code=404, detail="Media đầu ra không hợp lệ")
        import mimetypes
        with target.open("rb") as output_file:
            signature = output_file.read(16)
        media_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        filename = target.name
        if len(signature) >= 8 and signature[4:8] == b"ftyp":
            media_type = "video/mp4"
            if target.suffix.lower() != ".mp4":
                filename = f"{target.stem}.mp4"
        return FileResponse(target, media_type=media_type, filename=filename,
                            content_disposition_type="inline" if media_type.startswith("video/") else "attachment",
                            background=BackgroundTask(
                                _log_wan2gp_output_streamed, job_id, index, filename,
                                media_type, target.stat().st_size,
                            ))

    @app.post("/api/admin/wan2gp/jobs/{job_id}/customer-received")
    async def record_wan2gp_customer_receipt(job_id: str, request: Request) -> dict:
        user = await _identity(request)
        if not user.get("is_admin"):
            raise HTTPException(status_code=403, detail="Chỉ quản trị viên được ghi nhận biên nhận Wan2GP")
        job = await asyncio.to_thread(job_store.get_internal, job_id)
        if not job or job["payload"].get("job_type") != "wan2gp_direct":
            raise HTTPException(status_code=404, detail="Không tìm thấy Wan2GP job")
        if job.get("status") != "completed":
            raise HTTPException(status_code=409, detail="Chỉ ghi nhận tệp sau khi job hoàn tất")
        body = await request.json()
        outputs = body.get("outputs") if isinstance(body, dict) else None
        if not isinstance(outputs, list) or not outputs or len(outputs) > 20:
            raise HTTPException(status_code=400, detail="Danh sách output không hợp lệ")
        safe_outputs = []
        seen_indexes = set()
        for item in outputs:
            if not isinstance(item, dict):
                raise HTTPException(status_code=400, detail="Output không hợp lệ")
            try:
                index = int(item.get("index"))
                size = int(item.get("bytes"))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="Thiếu index hoặc kích thước output") from None
            content_type = str(item.get("content_type") or "application/octet-stream")[:120]
            if index < 0 or index >= 20 or index in seen_indexes or size < 0 or size > 1024 * 1024 * 1024:
                raise HTTPException(status_code=400, detail="Thông tin output ngoài giới hạn")
            seen_indexes.add(index)
            safe_outputs.append({"index": index, "content_type": content_type, "bytes": size})
        total_bytes = sum(item["bytes"] for item in safe_outputs)
        _append_wan2gp_job_log(
            job_id, "customer_received_output", outputs=safe_outputs,
            output_count=len(safe_outputs), total_bytes=total_bytes,
            received_at=datetime.now(timezone.utc).isoformat(),
        )
        return {"ok": True, "output_count": len(safe_outputs), "total_bytes": total_bytes}

    @app.get("/api/wan2gp/jobs/{job_id}/log")
    async def get_wan2gp_log(job_id: str, request: Request) -> FileResponse:
        user = await _identity(request)
        job = await asyncio.to_thread(job_store.get_internal, job_id)
        if not job or (job["owner"] != _job_owner(user) and not user.get("is_admin")) or job["payload"].get("job_type") != "wan2gp_direct":
            raise HTTPException(status_code=404, detail="Không tìm thấy Wan2GP job")
        log_path = Path(str(job.get("log_path") or "")).resolve()
        log_root = (PROJECTS_DIR.parent / ".backlot" / "runner-logs").resolve()
        if not log_path.is_file() or not log_path.is_relative_to(log_root):
            raise HTTPException(status_code=404, detail="Log chưa sẵn sàng")
        return FileResponse(log_path, media_type="text/plain; charset=utf-8", filename=f"{job_id}.log")

    def _job_duration_seconds(result_project: str):
        """Actual duration of the job's rendered MP4 (ffprobe, cached).

        Only looks at the top level of renders/exports/output (no recursive
        scan): /api/jobs serves 100+ jobs and ffprobe per file dominates.
        Callers batch this with a thread pool.
        """
        try:
            project_dir = _safe_project_dir(result_project)
        except HTTPException:
            return None
        videos = []
        for sub in ("renders", "exports", "output"):
            d = project_dir / sub
            if d.is_dir():
                videos.extend(p for p in d.iterdir() if p.is_file() and p.suffix.lower() == ".mp4")
        if not videos:
            return None
        target = max(videos, key=lambda p: p.stat().st_mtime)
        return _probe_duration_seconds(target)

    def _job_cost_usd(result_project: str):
        """Recorded production cost for a finished job, or None.

        Latest checkpoint wins: its ``cost_snapshot.total_spent_usd``, else
        the asset manifest total recorded in that checkpoint's artifacts.
        Returns None when the pipeline recorded no cost (never estimates).
        """
        try:
            project_dir = _safe_project_dir(result_project)
        except HTTPException:
            return None
        try:
            checkpoints = sorted(
                project_dir.glob("checkpoint_*.json"),
                key=lambda p: p.stat().st_mtime, reverse=True,
            )
        except OSError:
            return None
        for cp_path in checkpoints[:3]:
            try:
                cp = json.loads(cp_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(cp, dict):
                continue
            snap = cp.get("cost_snapshot")
            if isinstance(snap, dict) and snap.get("total_spent_usd") is not None:
                try:
                    return float(snap["total_spent_usd"])
                except (TypeError, ValueError):
                    pass
            arts = cp.get("artifacts")
            manifest = arts.get("asset_manifest") if isinstance(arts, dict) else None
            if isinstance(manifest, dict) and manifest.get("total_cost_usd") is not None:
                try:
                    return float(manifest["total_cost_usd"])
                except (TypeError, ValueError):
                    pass
        return None

    def _enrich_job_creation_log(item: dict) -> None:
        """Attach creation-log fields (elapsed, finished_at, cost) in place."""
        terminal = {"completed", "failed", "cancelled"}
        created, updated = item.get("created"), item.get("updated")
        if isinstance(created, (int, float)) and isinstance(updated, (int, float)) and updated >= created:
            item["elapsed_seconds"] = round(updated - created, 1) if item.get("status") in terminal else None
            item["finished_at"] = updated if item.get("status") in terminal else None
        usage = (item.get("settings") or {}).get("openai_usage") or {}
        if isinstance(usage, dict) and usage.get("cost_usd") is not None:
            item["cost_usd"] = usage["cost_usd"]
            item["cost_source"] = "openai_usage"
        elif item.get("result_project") and item.get("status") in {"completed", "awaiting_review"}:
            cost = _job_cost_usd(str(item["result_project"]))
            if cost is not None:
                item["cost_usd"] = cost
                item["cost_source"] = "project_cost_snapshot"

    @app.get("/api/jobs")
    async def get_jobs(request: Request) -> list:
        user = await _identity(request)
        jobs = job_store.list_for(_job_owner(user))
        # Reclassify workspaces left at a real review gate by older runners.
        # Previous releases called these completed/missing_output even though
        # the project checkpoint correctly said awaiting_human.
        for item in jobs:
            if item.get("status") not in {"failed", "completed"} or not item.get("result_project"):
                continue
            try:
                checkpoint = _awaiting_checkpoint(_safe_project_dir(str(item["result_project"])))
            except HTTPException:
                checkpoint = None
            if checkpoint:
                gate_stage = str(checkpoint.get("stage", "review"))
                job_store.update(item["id"], status="awaiting_review", stage=gate_stage, progress=100,
                                 message=f"Storyboard đã sẵn sàng. Đang chờ bạn duyệt bước {gate_stage}.")
        jobs = job_store.list_for(_job_owner(user))
        # Attach real durations only where the panel shows them (finished
        # jobs). Probing is ffprobe-bound, so run it in parallel — a serial
        # loop over ~90 jobs took ~15s cold and left the panel on "Đang tải…".
        probe_targets = [item for item in jobs
                         if item.get("result_project") and item.get("status") in {"completed", "awaiting_review"}]
        if probe_targets:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=8) as pool:
                durations = list(pool.map(lambda it: _job_duration_seconds(str(it["result_project"])), probe_targets))
            for item, dur in zip(probe_targets, durations):
                item["duration_seconds"] = dur
        # Creation log: elapsed creation time, finish time and recorded cost
        # per job (checkpoint reads are small; run them in the same pool style).
        if jobs:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(_enrich_job_creation_log, jobs))
        return jobs

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str, request: Request) -> dict:
        user = await _identity(request)
        job = job_store.get_internal(job_id)
        if not job or job["owner"] != _job_owner(user):
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        result = job_store.get(job_id)
        if result and result.get("result_project"):
            result["duration_seconds"] = _job_duration_seconds(str(result["result_project"]))
        if result:
            _enrich_job_creation_log(result)
        return result

    @app.get("/api/jobs/{job_id}/output")
    async def job_output(job_id: str, request: Request) -> FileResponse:
        user = await _identity(request)
        job = job_store.get_internal(job_id)
        if not job or job["owner"] != _job_owner(user):
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        project_id = job.get("result_project")
        if not project_id:
            raise HTTPException(status_code=404, detail="Job chưa có project đầu ra")
        project_dir = _safe_project_dir(project_id)
        videos = [p for p in project_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".mp4" and not _IGNORE_PARTS.intersection(p.parts) and any(part.lower() in {"renders", "exports", "output"} for part in p.relative_to(project_dir).parts) and p.resolve().is_relative_to(project_dir.resolve())]
        if not videos:
            raise HTTPException(status_code=404, detail="Chưa tìm thấy video đã render")
        target = max(videos, key=lambda p: p.stat().st_mtime)
        return FileResponse(target, filename=target.name)

    @app.post("/api/jobs/{job_id}/pause")
    async def pause_job(job_id: str, request: Request) -> dict:
        user = await _identity(request)
        job = job_store.get_internal(job_id)
        if not job or job["owner"] != _job_owner(user):
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        if job["status"] != "running" or not job.get("pid"):
            raise HTTPException(status_code=409, detail="Chỉ job đang chạy mới tạm dừng được")
        try: os.killpg(int(job["pid"]), signal.SIGSTOP)
        except ProcessLookupError: raise HTTPException(status_code=409, detail="Tiến trình đã kết thúc")
        job_store.update(job_id, status="paused", message="Đã tạm dừng")
        return {"ok": True, "job": job_store.get(job_id)}

    @app.post("/api/jobs/{job_id}/resume")
    async def resume_job(job_id: str, request: Request) -> dict:
        user = await _identity(request)
        job = job_store.get_internal(job_id)
        if not job or job["owner"] != _job_owner(user):
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        if job["status"] != "paused" or not job.get("pid"):
            raise HTTPException(status_code=409, detail="Job không ở trạng thái tạm dừng")
        try: os.killpg(int(job["pid"]), signal.SIGCONT)
        except ProcessLookupError: raise HTTPException(status_code=409, detail="Tiến trình đã kết thúc")
        job_store.update(job_id, status="running", message="Đang tiếp tục")
        return {"ok": True, "job": job_store.get(job_id)}

    @app.post("/api/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str, request: Request) -> dict:
        user = await _identity(request)
        job = job_store.get_internal(job_id)
        if not job or job["owner"] != _job_owner(user):
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        if job["status"] == "queued":
            job_store.update(job_id, status="cancelled", stage="cancelled", progress=0, message="Đã huỷ trước khi chạy")
        elif job["status"] in {"running", "paused"}:
            job_store.update(job_id, status="cancel_requested", message="Đang dừng job…")
            if job.get("pid"):
                if job["status"] == "paused":
                    try: os.killpg(int(job["pid"]), signal.SIGCONT)
                    except ProcessLookupError: pass
                try: os.killpg(int(job["pid"]), signal.SIGTERM)
                except ProcessLookupError: pass
        elif job["status"] == "awaiting_review":
            job_store.update(job_id, status="cancelled", stage="cancelled", message="Đã huỷ tại điểm duyệt", pid=None)
            _volatile_job_secrets.pop(job_id, None)
            _volatile_media_secrets.pop(job_id, None)
        else:
            raise HTTPException(status_code=409, detail="Job không còn chạy")
        if job["status"] == "queued":
            _volatile_job_secrets.pop(job_id, None)
            _volatile_media_secrets.pop(job_id, None)
        return {"ok": True, "job": job_store.get(job_id)}

    @app.post("/api/jobs/{job_id}/review")
    async def review_job(job_id: str, request: Request) -> dict:
        global _job_wakeup
        user = await _identity(request)
        owner = _job_owner(user)
        job = job_store.get_internal(job_id)
        if not job or job["owner"] != owner:
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        if job["status"] not in {"awaiting_review", "failed", "completed"} or not job.get("result_project"):
            raise HTTPException(status_code=409, detail="Job chưa đến điểm duyệt")
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Yêu cầu duyệt không hợp lệ")
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Yêu cầu duyệt không hợp lệ")
        action = str(body.get("action", ""))
        notes = str(body.get("notes", "")).strip()
        if action not in {"approve", "revise"}:
            raise HTTPException(status_code=400, detail="Chọn duyệt hoặc yêu cầu chỉnh sửa")
        if action == "revise" and not notes:
            raise HTTPException(status_code=400, detail="Hãy ghi nội dung cần chỉnh sửa")
        if len(notes) > 2000:
            raise HTTPException(status_code=400, detail="Ghi chú tối đa 2000 ký tự")
        if job["payload"].get("provider") in _API_AGENT_PROVIDERS and job_id not in _volatile_job_secrets:
            if job["payload"].get("provider") == "openai":
                saved_key = user_secrets.get_openai_key(owner)
                if saved_key:
                    _volatile_job_secrets[job_id] = saved_key
            elif job["payload"].get("provider") == "openrouter":
                saved_key = user_secrets.get_key(owner, "openrouter")
                if saved_key:
                    _volatile_job_secrets[job_id] = saved_key
        if job["payload"].get("provider") in _API_AGENT_PROVIDERS and job_id not in _volatile_job_secrets:
            raise HTTPException(status_code=409, detail="API key agent đã hết hạn sau khi VPS khởi động lại. Tạo job mới để nhập key lại.")
        if job["payload"].get("processing_mode") == "api" and not _volatile_media_secrets.get(job_id):
            raise HTTPException(status_code=409, detail="API key media đã hết hạn sau khi VPS khởi động lại. Tạo job mới để nhập key lại.")
        project_id = str(job["result_project"])
        project_dir = _safe_project_dir(project_id)
        checkpoint = _awaiting_checkpoint(project_dir)
        already_approved = False
        if not checkpoint and action == "approve" and job["status"] == "failed":
            requested_stage = str(body.get("stage", ""))
            checkpoint = _approved_checkpoint(project_dir, requested_stage, project_id)
            already_approved = checkpoint is not None
        if not checkpoint:
            raise HTTPException(status_code=409, detail="Storyboard không còn checkpoint chờ duyệt hoặc checkpoint đã duyệt để tiếp tục")
        expected_stage = str(checkpoint.get("stage", ""))
        if body.get("stage") and str(body["stage"]) != expected_stage:
            raise HTTPException(status_code=409, detail="Điểm duyệt đã thay đổi; hãy tải lại storyboard")
        next_stage = ""
        next_stage_mode = "ai"
        next_stage_content = ""
        if action == "approve":
            next_stage_mode = str(body.get("next_stage_mode", "ai"))
            next_stage_content = str(body.get("next_stage_content", "")).strip()
            if next_stage_mode not in {"ai", "manual"}:
                raise HTTPException(status_code=400, detail="Cách chuẩn bị bước tiếp theo không hợp lệ")
            pipeline_type = str(checkpoint.get("pipeline_type") or job["payload"].get("pipeline") or "")
            try:
                pipeline_stages = load_pipeline_readonly(pipeline_type).get("stages", [])
                stage_names = [str(item.get("name", "")) for item in pipeline_stages if isinstance(item, dict)]
                if expected_stage in stage_names and stage_names.index(expected_stage) + 1 < len(stage_names):
                    next_stage = stage_names[stage_names.index(expected_stage) + 1]
            except Exception:
                next_stage = ""
            if next_stage_mode == "manual" and next_stage:
                if not next_stage_content:
                    raise HTTPException(status_code=400, detail="Điền mẫu cho bước tiếp theo trước khi duyệt")
                if len(next_stage_content) > 12000:
                    raise HTTPException(status_code=400, detail="Nội dung tối đa 12.000 ký tự")
            elif next_stage_mode == "manual" and not next_stage:
                next_stage_mode = "ai"
        if already_approved:
            stage = expected_stage
        else:
            try:
                stage = _record_checkpoint_review(project_id, action, notes)
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(status_code=409, detail=f"Không thể ghi quyết định duyệt: {type(exc).__name__}")
        payload = dict(job["payload"])
        payload["_review_request"] = {
            "action": action,
            "stage": stage,
            "notes": notes,
            "next_stage": next_stage,
            "next_stage_mode": next_stage_mode,
            "next_stage_content": next_stage_content if next_stage_mode == "manual" else "",
        }
        payload["_review_project"] = project_id
        if not job_store.requeue_review(job_id, owner, payload, project_id):
            raise HTTPException(status_code=409, detail="Job đã được xử lý ở nơi khác; hãy tải lại trang")
        if _job_wakeup:
            _job_wakeup.set()
        return {"ok": True, "message": "Đã duyệt; project sẽ tiếp tục từ checkpoint đã lưu", "job": job_store.get(job_id)}

    @app.post("/api/jobs/{job_id}/retry")
    async def retry_job(job_id: str, request: Request) -> dict:
        global _job_wakeup
        user = await _identity(request)
        job = job_store.get_internal(job_id)
        if not job or job["owner"] != _job_owner(user):
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        body = await request.json()
        agent_api_key = None
        provider = job["payload"].get("provider")
        if provider in _API_AGENT_PROVIDERS:
            api_key = str(body.get("api_key", "")).strip()
            if not api_key and provider == "openai":
                api_key = user_secrets.get_openai_key(_job_owner(user)) or ""
            elif not api_key and provider == "openrouter":
                api_key = user_secrets.get_key(_job_owner(user), "openrouter") or ""
            if not api_key or len(api_key) > 2048:
                label = "OpenAI" if provider == "openai" else ("OpenRouter" if provider == "openrouter" else "Qwen")
                raise HTTPException(status_code=400, detail=f"Nhập API key {label} hoặc lưu key trong cấu hình agent để chạy lại job")
            agent_api_key = api_key
        if job["payload"].get("processing_mode") == "api":
            media_keys = _media_secrets(body)
            expected = set(job["payload"].get("media_key_names", []))
            if not expected.issubset(media_keys):
                raise HTTPException(status_code=400, detail="Nhập lại các API key provider đã dùng trước đó để chạy lại")
        else:
            retry_options = job["payload"].get("options") if isinstance(job["payload"].get("options"), dict) else {}
            media_keys = (
                _retained_vieneu_key(body)
                if str((retry_options or {}).get("voice", "")).strip().lower() in {"vieneu", "vieneu_tts", "vieneu-tts"}
                else {}
            )
        if agent_api_key:
            _volatile_job_secrets[job_id] = agent_api_key
        if media_keys:
            _volatile_media_secrets[job_id] = media_keys
        if not job_store.requeue(job_id, _job_owner(user)):
            _volatile_job_secrets.pop(job_id, None)
            _volatile_media_secrets.pop(job_id, None)
            raise HTTPException(status_code=409, detail="Chỉ job lỗi hoặc đã huỷ mới chạy lại được")
        _job_wakeup.set()
        return {"ok": True, "job": job_store.get(job_id)}

    @app.get("/api/jobs/{job_id}/events")
    async def job_events(job_id: str, request: Request) -> StreamingResponse:
        user = await _identity(request)
        job = job_store.get_internal(job_id)
        if not job or job["owner"] != _job_owner(user):
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        async def stream():
            previous = None
            while not await request.is_disconnected():
                current = job_store.get(job_id)
                if current != previous:
                    yield _sse({"type": "job", "job": current})
                    previous = current
                if current["status"] in {"completed", "failed", "cancelled", "awaiting_review"}:
                    return
                await asyncio.sleep(2)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/projects")
    async def projects(request: Request) -> list:
        user = await _identity(request)
        summaries = await asyncio.to_thread(_cached_summaries)
        if user["is_admin"]:
            return summaries
        allowed = job_store.owned_projects(_job_owner(user))
        return [item for item in summaries if item["project_id"] in allowed]

    @app.get("/api/project/{project_id}/state")
    async def project_state(project_id: str, request: Request) -> dict:
        user = await _identity(request)
        if not user["is_admin"] and project_id not in job_store.owned_projects(_job_owner(user)):
            raise HTTPException(status_code=404, detail="Không tìm thấy project")
        project_dir = _safe_project_dir(project_id)
        return await asyncio.to_thread(load_board_state, project_dir)

    @app.get("/api/project/{project_id}/edit-decisions")
    async def get_edit_decisions(project_id: str, request: Request) -> dict:
        user = await _identity(request)
        if not user["is_admin"] and project_id not in job_store.owned_projects(_job_owner(user)):
            raise HTTPException(status_code=404, detail="Không tìm thấy project")
        project_dir = _safe_project_dir(project_id)
        artifacts_dir = project_dir / "artifacts"
        artifact = artifacts_dir / "edit_decisions.json"
        if artifacts_dir.is_symlink() or artifact.is_symlink() or not artifact.is_file():
            raise HTTPException(status_code=404, detail="Project chưa có edit_decisions")
        try:
            raw = artifact.read_bytes()
            value = json.loads(raw)
        except (OSError, ValueError):
            raise HTTPException(status_code=409, detail="Artifact edit_decisions hiện không đọc được")
        manifest_path = project_dir / "artifacts" / "asset_manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() and not manifest_path.is_symlink() else None
        except (OSError, ValueError):
            manifest = None
        return {"artifact": value, "asset_manifest": manifest, "version": hashlib.sha256(raw).hexdigest()}

    @app.put("/api/project/{project_id}/edit-decisions")
    async def save_edit_decisions(project_id: str, request: Request) -> dict:
        user = await _identity(request)
        if not user["is_admin"] and project_id not in job_store.owned_projects(_job_owner(user)):
            raise HTTPException(status_code=404, detail="Không tìm thấy project")
        raw_body = await request.body()
        if len(raw_body) > 2_000_000:
            raise HTTPException(status_code=413, detail="Artifact tối đa 2 MB")
        try:
            body = json.loads(raw_body)
        except Exception:
            raise HTTPException(status_code=400, detail="JSON không hợp lệ")
        if not isinstance(body, dict) or not (isinstance(body.get("artifact"), dict) or isinstance(body.get("openchatcut_project"), dict)):
            raise HTTPException(status_code=400, detail="Cần edit_decisions hoặc ProjectDoc JSON đã xuất từ OpenChatCut")
        expected_version = str(body.get("version", ""))
        if len(expected_version) > 64:
            raise HTTPException(status_code=400, detail="Phiên bản artifact không hợp lệ")
        project_dir = _safe_project_dir(project_id)
        artifacts_dir = project_dir / "artifacts"
        artifact = artifacts_dir / "edit_decisions.json"
        if artifacts_dir.is_symlink():
            raise HTTPException(status_code=409, detail="Thư mục artifacts không hợp lệ")
        try:
            current = artifact.read_bytes() if artifact.is_file() and not artifact.is_symlink() else b""
        except OSError:
            raise HTTPException(status_code=409, detail="Không đọc được artifact hiện tại")
        current_version = hashlib.sha256(current).hexdigest() if current else ""
        if current_version != expected_version:
            raise HTTPException(status_code=409, detail="Artifact đã đổi ở nơi khác; tải lại trước khi lưu")
        try:
            current_edit = json.loads(current) if current else {}
            if not isinstance(current_edit, dict):
                raise ValueError("artifact hiện tại không phải object")
            if isinstance(body.get("openchatcut_project"), dict):
                manifest_path = artifacts_dir / "asset_manifest.json"
                if manifest_path.is_symlink() or not manifest_path.is_file():
                    raise FileNotFoundError
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                next_artifact = convert_project(body["openchatcut_project"], manifest, current_edit)
            else:
                next_artifact = body["artifact"]
                # Keep proposal-locked production choices immutable at the edit gate.
                for field in ("render_runtime", "renderer_family", "composition_mode", "bespoke"):
                    if field in current_edit:
                        next_artifact[field] = current_edit[field]
                locked_metadata = current_edit.get("metadata")
                if isinstance(locked_metadata, dict):
                    next_metadata = dict(next_artifact.get("metadata") or {})
                    for field in ("proposal_render_runtime", "proposal_renderer_family"):
                        if field in locked_metadata:
                            next_metadata[field] = locked_metadata[field]
                    next_artifact["metadata"] = next_metadata
            validate_artifact("edit_decisions", next_artifact)
        except OpenChatCutImportError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        except FileNotFoundError:
            raise HTTPException(status_code=422, detail="Project chưa có asset_manifest để nối media từ OpenChatCut")
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"edit_decisions không đúng schema: {type(exc).__name__}")
        encoded = json.dumps(next_artifact, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
        if len(encoded) > 2_000_000:
            raise HTTPException(status_code=413, detail="Artifact tối đa 2 MB")
        with _edit_decisions_write_lock:
            checkpoint = _awaiting_checkpoint(project_dir)
            if not checkpoint or checkpoint.get("stage") != "edit":
                raise HTTPException(status_code=409, detail="Chỉ sửa được khi checkpoint edit đang chờ duyệt")
            try:
                latest = artifact.read_bytes() if artifact.is_file() and not artifact.is_symlink() else b""
            except OSError:
                raise HTTPException(status_code=409, detail="Không đọc được artifact hiện tại")
            latest_version = hashlib.sha256(latest).hexdigest() if latest else ""
            if latest_version != expected_version:
                raise HTTPException(status_code=409, detail="Artifact đã đổi ở nơi khác; tải lại trước khi lưu")
            artifact.parent.mkdir(parents=True, exist_ok=True)
            tmp = artifact.with_name(f".{artifact.name}.{uuid.uuid4().hex}.tmp")
            try:
                tmp.write_bytes(encoded)
                os.replace(tmp, artifact)
            finally:
                with suppress(OSError):
                    tmp.unlink()
        hub.publish(project_id)
        return {"ok": True, "version": hashlib.sha256(encoded).hexdigest(), "awaiting_approval": True,
                "converted_from": "OpenChatCut" if isinstance(body.get("openchatcut_project"), dict) else None}

    @app.get("/api/project/{project_id}/events")
    async def project_events(project_id: str, request: Request) -> StreamingResponse:
        user = await _identity(request)
        if not user["is_admin"] and project_id not in job_store.owned_projects(_job_owner(user)):
            raise HTTPException(status_code=404, detail="Không tìm thấy project")
        _safe_project_dir(project_id)  # 404 early for unknown projects

        async def stream():
            q = hub.subscribe(project_id)
            try:
                yield _sse({"type": "hello", "project_id": project_id})
                while True:
                    if await request.is_disconnected():
                        return
                    try:
                        await asyncio.wait_for(q.get(), timeout=SSE_HEARTBEAT_SECONDS)
                    except asyncio.TimeoutError:
                        yield _sse({"type": "heartbeat", "ts": time.time()})
                        continue
                    # Coalesce bursts: drain anything else queued.
                    while not q.empty():
                        try:
                            q.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                    yield _sse({"type": "change", "project_id": project_id})
            finally:
                hub.unsubscribe(q)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        })

    @app.get("/api/library/events")
    async def library_events(request: Request) -> StreamingResponse:
        await _identity(request)
        async def stream():
            q = hub.subscribe()
            try:
                yield _sse({"type": "hello"})
                while True:
                    if await request.is_disconnected():
                        return
                    try:
                        changed = await asyncio.wait_for(q.get(), timeout=SSE_HEARTBEAT_SECONDS)
                    except asyncio.TimeoutError:
                        yield _sse({"type": "heartbeat", "ts": time.time()})
                        continue
                    while not q.empty():
                        try:
                            q.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                    yield _sse({"type": "change", "project_id": changed})
            finally:
                hub.unsubscribe(q)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        })

    # ── Video Director API ──────────────────────────────────────────────



    @app.post("/api/video-director/jobs")

    async def video_director_create_jobs(request: Request) -> dict:

        user = await _identity(request)

        body = await request.json()

        if not isinstance(body, dict):

            raise HTTPException(status_code=400, detail="Yêu cầu không hợp lệ")



        brief = str(body.get("brief", "")).strip()

        if len(brief) > 2000:

            raise HTTPException(status_code=400, detail="Thông điệp tối đa 2000 ký tự.")



        formats = body.get("formats", [])

        if not isinstance(formats, list) or not formats:

            raise HTTPException(status_code=400, detail="formats là danh sách không trống.")

        valid = {"stickman", "procedural", "webgl", "cinematic", "viral_clone", "ghost_editor", "animate_shorts"}

        if not all(isinstance(f, str) and f in valid for f in formats):

            raise HTTPException(status_code=400, detail="Format không hợp lệ.")

        openmontage_pipeline = str(body.get("openmontage_pipeline", "")).strip()
        known_openmontage_pipelines = {path.stem for path in (REPO_ROOT / "pipeline_defs").glob("*.yaml")}
        if openmontage_pipeline and openmontage_pipeline not in known_openmontage_pipelines:
            raise HTTPException(status_code=400, detail="Pipeline OpenMontage không hợp lệ.")

        storyboard = body.get("storyboard")
        if storyboard is not None:
            if not isinstance(storyboard, dict) or not isinstance(storyboard.get("scenes"), list) or not storyboard["scenes"]:
                raise HTTPException(status_code=400, detail="Storyboard phải có dạng JSON với scenes là danh sách không rỗng.")
            if len(storyboard["scenes"]) > 60:
                raise HTTPException(status_code=400, detail="Storyboard tối đa 60 cảnh.")
            for index, scene in enumerate(storyboard["scenes"], 1):
                if not isinstance(scene, dict):
                    raise HTTPException(status_code=400, detail=f"Cảnh {index} trong storyboard không hợp lệ.")
                for field in ("duration", "setting", "subject", "action", "movement", "text"):
                    if field not in scene or scene[field] in (None, ""):
                        raise HTTPException(status_code=400, detail=f"Cảnh {index} thiếu trường {field}.")
                try:
                    if float(scene["duration"]) <= 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise HTTPException(status_code=400, detail=f"duration của cảnh {index} phải là số dương.")

        canvas_code = str(body.get("canvas_code", "") or "").strip()
        if len(canvas_code) > 500_000:
            raise HTTPException(status_code=413, detail="Mã Canvas vượt quá 500 KB.")
        if canvas_code and "<canvas" not in canvas_code.lower():
            raise HTTPException(status_code=400, detail="Mã Canvas phải chứa thẻ <canvas>.")

        non_ghost_formats = [fmt for fmt in formats if fmt != "ghost_editor"]
        if non_ghost_formats and not brief:
            raise HTTPException(status_code=400, detail="Nhập thông điệp trước khi tạo các kiểu video AI.")
        if not brief:
            brief = "Dựng video gốc theo preset Ghost Editor đã chọn."



        duration_s = max(1, int(body.get("duration_s", 30)))

        render_target = str(body.get("render_target", "vps") or "vps").strip().lower()
        if render_target not in {"vps", "local"}:
            raise HTTPException(status_code=400, detail="Nơi render không hợp lệ.")

        language = str(body.get("language", "vi")).lower()

        if language not in {"vi", "en"}:

            language = "vi"



        ai_provider = str(body.get("ai_provider", "deepseek")).strip().lower()
        if ai_provider not in {"deepseek", "openai", "openrouter"}:
            raise HTTPException(status_code=400, detail="Nhà cung cấp AI không hợp lệ.")
        try:
            max_output_tokens = int(body.get("max_output_tokens", 2048))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Giới hạn token không hợp lệ.")
        if not 256 <= max_output_tokens <= 4096:
            raise HTTPException(status_code=400, detail="Giới hạn mỗi lượt gọi AI phải từ 256 đến 4096 token.")
        # These Video Director choices have a deterministic local renderer and
        # must remain usable when the customer has no LLM credentials.
        local_video_director = openmontage_pipeline in {"animation", "character-animation"}
        if ai_provider == "openai":
            deepseek_api_key = str(body.get("openai_api_key", "")).strip()
            openai_model = str(body.get("openai_model", "gpt-4.1-mini")).strip()
            if formats and not local_video_director and not deepseek_api_key:
                raise HTTPException(status_code=400, detail="Nhập OpenAI API Key để lên kịch bản.")
            deepseek_model = f"openai:{openai_model}"
        elif ai_provider == "openrouter":
            deepseek_api_key = str(body.get("openrouter_api_key", "")).strip() or user_secrets.get_key(_job_owner(user), "openrouter") or ""
            # The model picker may send either a raw OpenRouter id or the
            # display-prefixed form used by Hermes (``@openrouter:vendor/id``).
            # Normalize it here so the selected model is the one sent to the
            # provider instead of falling back to the default model.
            openrouter_model = str(body.get("openrouter_model", "openrouter/free")).strip()
            if openrouter_model.startswith("@openrouter:"):
                openrouter_model = openrouter_model.removeprefix("@openrouter:")
            elif openrouter_model.startswith("openrouter:"):
                openrouter_model = openrouter_model.removeprefix("openrouter:")
            if not openrouter_model:
                raise HTTPException(status_code=400, detail="Chọn một model OpenRouter hợp lệ.")
            if formats and not local_video_director and not deepseek_api_key:
                raise HTTPException(status_code=400, detail="Nhập OpenRouter API Key để lên kịch bản.")
            deepseek_model = f"openrouter:{openrouter_model}"
        else:
            deepseek_api_key = str(body.get("deepseek_api_key", "")).strip()
            deepseek_model = str(body.get("deepseek_model", "deepseek-chat")).strip()
            if formats and not local_video_director and not deepseek_api_key:
                raise HTTPException(status_code=400, detail="Nhập DeepSeek API Key để lên kịch bản.")
            if deepseek_model not in {"deepseek-chat", "deepseek-reasoner"}:
                deepseek_model = "deepseek-chat"

        reference_url = str(body.get("reference_url", "") or "").strip()

        wangp_url = str(body.get("wangp_url", "") or "").strip()
        openrouter_image_model = str(body.get("openrouter_image_model", "") or "").strip()
        if len(openrouter_image_model) > 160:
            raise HTTPException(status_code=400, detail="Model tạo ảnh OpenRouter không hợp lệ.")
        if openrouter_image_model and (
            ai_provider != "openrouter"
            or openmontage_pipeline != "animated-explainer"
            or "stickman" not in formats
        ):
            raise HTTPException(status_code=400, detail="Model ảnh chỉ dùng được cho Stickman · Animated Explainer với OpenRouter.")
        if openmontage_pipeline == "animated-explainer" and "stickman" in formats:
            if ai_provider != "openrouter":
                raise HTTPException(status_code=400, detail="Stickman Autopilot cần OpenRouter để gọi model storyboard và model tạo ảnh.")
            if not openrouter_image_model:
                raise HTTPException(status_code=400, detail="Stickman Autopilot cần chọn model tạo ảnh; không thể bỏ qua bước tạo asset.")
        # ── Video Director new fields ───────────────────────────────────────
        styles = body.get("styles") if isinstance(body.get("styles"), dict) else {}
        stickman_style = str(body.get("stickman_style", styles.get("stickman", "classic_bw")))
        procedural_style = str(body.get("procedural_style", styles.get("procedural", "cut_paper")))
        webgl_style = str(body.get("webgl_style", styles.get("webgl", "cyberpunk_neon")))
        tts_voice = str(body.get("tts_voice", ""))
        tts_enabled = bool(body.get("tts_enabled", False))
        karaoke = bool(body.get("karaoke", False))
        source_video_path = str(body.get("source_video_path", "")).strip()
        ghost_style = str(body.get("ghost_style", "clean_os")).strip()
        ghost_styles = {
            "clean_os", "seoul_list", "result", "stan", "animated_explainer", "pov",
            "face_result", "kinetic_doc", "whiteboard", "step_deck", "product_page",
            "tactile_paper", "caption_news", "news_package", "telestrator",
            "halftone_dossier", "swiss_grid", "data_story", "hologram_hud",
        }
        if "ghost_editor" in formats:
            if not source_video_path or Path(source_video_path).is_absolute():
                raise HTTPException(status_code=400, detail="Tải video gốc lên trước khi dựng Ghost Editor.")
            if ghost_style not in ghost_styles:
                raise HTTPException(status_code=400, detail="Preset Ghost Editor không hợp lệ.")
            owner_root = (REPO_ROOT / ".backlot" / "uploads" / str(_job_owner(user))).resolve()
            candidate = (REPO_ROOT / source_video_path).resolve()
            try:
                candidate.relative_to(owner_root)
            except ValueError:
                raise HTTPException(status_code=403, detail="Video nguồn không thuộc tài khoản này.")
            if not candidate.is_file() or candidate.suffix.lower() not in {".mp4", ".mov", ".webm", ".mkv"}:
                raise HTTPException(status_code=400, detail="Không tìm thấy video gốc hợp lệ.")
            if candidate.stat().st_size > 500 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Video gốc vượt quá 500 MB.")




        owner = _job_owner(user)

        job_ids = []



        for fmt in formats:

            record = storage.create_job(

                user_id=owner,

                format=fmt,

                brief=brief,

                settings={

                    "formats": formats,

                    "brief": brief,
                    "storyboard": storyboard,
                    "canvas_code": canvas_code if fmt == "stickman" else "",

                    "reference_url": reference_url,

                    "duration_s": duration_s,
                    "render_target": render_target,

                    "language": language,
                    "styles": {
                        "stickman": stickman_style,
                        "procedural": procedural_style,
                        "webgl": webgl_style,
                    },
                    "tts_voice": tts_voice,
                    # Autopilot's output contract includes narration and
                    # synchronized captions even if an old browser submits
                    # stale unchecked values for these controls.
                    "tts_enabled": tts_enabled or (openmontage_pipeline == "animated-explainer" and fmt == "stickman"),
                    "karaoke": karaoke or (openmontage_pipeline == "animated-explainer" and fmt == "stickman"),
                    "source_video_path": source_video_path if fmt == "ghost_editor" else "",
                    "ghost_style": ghost_style if fmt == "ghost_editor" else "",


                    "ai_provider": ai_provider,
                    # Store the requested model without a provider prefix so
                    # OpenRouter jobs stay visibly on the selected free route
                    # instead of looking like they were switched to DeepSeek.
                    "ai_model": deepseek_model.removeprefix("openai:").removeprefix("openrouter:"),
                    "openrouter_image_model": openrouter_image_model if fmt == "stickman" else "",
                    "autopilot_mode": "stickman" if openmontage_pipeline == "animated-explainer" and fmt == "stickman" else "",
                    "max_output_tokens": max_output_tokens,

                    "wangp_url": wangp_url,
                    "openmontage_pipeline": openmontage_pipeline,
                    "openmontage_playbook": str(body.get("openmontage_playbook", "") or "").strip(),

                },

            )

            job_ids.append(record["id"])

            asyncio.create_task(

                run_job(

                    record["id"], fmt, brief, duration_s, language,

                    deepseek_api_key, deepseek_model, reference_url, wangp_url, max_output_tokens,

                )

            )



        return {"job_ids": job_ids, "message": f"Đã tạo {len(job_ids)} jobs"}



    @app.get("/api/video-director/jobs")

    async def video_director_list_jobs(request: Request) -> dict:

        user = await _identity(request)

        owner = _job_owner(user)

        jobs = storage.list_jobs(user_id=owner, limit=20)

        return {"jobs": jobs}



    @app.get("/api/video-director/jobs/{job_id}")

    async def video_director_get_job(request: Request, job_id: str) -> dict:

        user = await _identity(request)

        owner = _job_owner(user)

        record = storage.get_job(job_id)

        if record is None or record.get("user_id") != owner:

            raise HTTPException(status_code=404, detail="Không tìm thấy job")

        return record


    @app.post("/api/video-director/jobs/{job_id}/approval")
    async def video_director_approve_autopilot(request: Request, job_id: str) -> dict:
        user = await _identity(request)
        owner = _job_owner(user)
        record = storage.get_job(job_id)
        if record is None or record.get("user_id") != owner:
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        settings = record.get("settings", {})
        if settings.get("autopilot_mode") != "stickman":
            raise HTTPException(status_code=400, detail="Job này không dùng Stickman Autopilot.")
        body = await request.json()
        action = str(body.get("action", "")) if isinstance(body, dict) else ""
        if action == "approve_script" and record.get("status") == "awaiting_script_approval":
            edited = body.get("storyboard") if isinstance(body, dict) else None
            if edited is not None:
                if not isinstance(edited, dict) or not isinstance(edited.get("scenes"), list) or not edited["scenes"] or len(edited["scenes"]) > 60:
                    raise HTTPException(status_code=400, detail="Kịch bản sửa phải có scenes dạng danh sách (1–60 cảnh).")
                for index, scene in enumerate(edited["scenes"], 1):
                    if not isinstance(scene, dict) or not any(str(scene.get(key, "")).strip() for key in ("action", "subject", "setting")):
                        raise HTTPException(status_code=400, detail=f"Cảnh {index} cần có bối cảnh, nhân vật hoặc hành động.")
                    try:
                        if float(scene.get("duration", 0)) <= 0:
                            raise ValueError
                    except (TypeError, ValueError):
                        raise HTTPException(status_code=400, detail=f"Thời lượng cảnh {index} phải là số dương.")
                settings["generated_storyboard"] = edited
            settings["autopilot_script_approved"] = True
        elif action == "approve_preview" and record.get("status") == "awaiting_approval" and settings.get("autopilot_preview_ready"):
            settings["autopilot_preview_approved"] = True
        else:
            raise HTTPException(status_code=409, detail="Job không ở bước cần duyệt tương ứng.")
        provider = settings.get("ai_provider", "openrouter")
        model = str(settings.get("ai_model", "openrouter/free"))
        if provider == "openrouter":
            model = f"openrouter:{model.removeprefix('openrouter:')}"
        elif provider == "openai":
            model = f"openai:{model.removeprefix('openai:')}"
        else:
            model = model.removeprefix("deepseek:")
        api_key = str(body.get("api_key", "") or "").strip()
        if not api_key:
            raise HTTPException(status_code=400, detail="Thiếu API key để tiếp tục tạo asset.")
        storage.update_job(job_id, status="queued", stage="planning", progress=0.0, error=None,
                           settings=json.dumps(settings, ensure_ascii=False))
        asyncio.create_task(run_job(
            job_id, record["format"], record["brief"], int(settings.get("duration_s", 30)),
            settings.get("language", "vi"), api_key, model,
            settings.get("reference_url"), settings.get("wangp_url"),
            int(settings.get("max_output_tokens", 2048)),
        ))
        return {"ok": True, "message": "Đã ghi nhận duyệt; Autopilot đang tiếp tục."}



    @app.get("/api/video-director/jobs/{job_id}/output")

    async def video_director_get_output(request: Request, job_id: str):

        user = await _identity(request)

        owner = _job_owner(user)

        record = storage.get_job(job_id)

        if record is None or record.get("user_id") != owner:

            raise HTTPException(status_code=404, detail="Không tìm thấy job")

        output_path = record.get("output_path")

        if not output_path:

            raise HTTPException(status_code=404, detail="Video chưa có output")

        path = Path(output_path)

        if not path.is_file():

            raise HTTPException(status_code=404, detail="File output không tồn tại")

        return FileResponse(path, media_type="video/mp4", filename=f"{job_id}.mp4")



    # ---- Thumbnails (downscaled, cached on disk) ------------------------

    @app.get("/thumb/{project_id}/{file_path:path}")
    async def thumb(project_id: str, file_path: str, request: Request, w: int = 640) -> FileResponse:
        user = await _identity(request)
        if not user["is_admin"] and project_id not in job_store.owned_projects(_job_owner(user)):
            raise HTTPException(status_code=404, detail="Không tìm thấy media")
        project_dir = _safe_project_dir(project_id)
        target = (project_dir / file_path).resolve()
        try:
            target.relative_to(project_dir.resolve())
        except ValueError:
            raise HTTPException(status_code=403, detail="path escapes project")
        if not target.is_file():
            raise HTTPException(status_code=404, detail="media not found")
        width = min(THUMB_WIDTHS, key=lambda x: abs(x - w))
        cached = await asyncio.to_thread(_thumbnail_for, target, width)
        if cached is None:
            # Never fall back to raw video bytes for an <img> consumer (F-03);
            # non-thumbable images are safe to serve as-is.
            if target.suffix.lower() in {".mp4", ".webm", ".mov"}:
                raise HTTPException(status_code=404, detail="no poster frame available")
            return FileResponse(target)
        return FileResponse(cached, media_type="image/jpeg")

    # ---- Media (range requests handled by FileResponse) ---------------

    @app.get("/media/{project_id}/{file_path:path}")
    async def media(project_id: str, file_path: str, request: Request) -> FileResponse:
        user = await _identity(request)
        if not user["is_admin"] and project_id not in job_store.owned_projects(_job_owner(user)):
            raise HTTPException(status_code=404, detail="Không tìm thấy media")
        project_dir = _safe_project_dir(project_id)
        target = (project_dir / file_path).resolve()
        try:
            target.relative_to(project_dir.resolve())
        except ValueError:
            raise HTTPException(status_code=403, detail="path escapes project")
        if not target.is_file():
            raise HTTPException(status_code=404, detail="media not found")
        return FileResponse(target)



    @app.get("/p/{project_id}")
    async def board_page(project_id: str) -> HTMLResponse:
        return _ui_html("board.html", ("board.css", "board.js"))

    @app.get("/p/{project_path:path}")
    async def board_page_path(project_path: str) -> HTMLResponse:
        return _ui_html("board.html", ("board.css", "board.js"))

    @app.get("/")
    async def library_page() -> HTMLResponse:
        return _ui_html("index.html", ("board.css", "library.js"))

    if UI_DIR.is_dir():
        app.mount("/ui", StaticFiles(directory=UI_DIR), name="ui")

    # The board is a long-lived SPA: a tab keeps running whatever board.js it
    # loaded, and browsers heuristically cache /ui assets. no-cache forces a
    # conditional revalidation (cheap 304 via ETag) on every load so UI fixes
    # show up on a plain refresh. Media/thumb responses keep normal caching.
    @app.middleware("http")
    async def ui_no_cache(request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.startswith("/ui") or path.startswith("/p/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    return app


def _safe_project_dir(project_id: str) -> Path:
    # ':' rejects Windows drive-relative ids like "C:" (PROJECTS_DIR / "C:"
    # collapses back to PROJECTS_DIR itself).
    if any(c in project_id for c in "/\\:") or project_id in (".", ".."):
        raise HTTPException(status_code=400, detail="invalid project id")
    project_dir = PROJECTS_DIR / project_id
    if project_dir.is_symlink() or not project_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"unknown project: {project_id}")
    resolved = project_dir.resolve()
    if resolved.parent != PROJECTS_DIR.resolve():
        raise HTTPException(status_code=404, detail=f"unknown project: {project_id}")
    return resolved


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def _thumbnail_for(source: Path, width: int) -> Optional[Path]:
    """Downscale an image (or extract a video poster frame) to a cached JPEG."""
    suffix = source.suffix.lower()
    is_image = suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif"}
    is_video = suffix in {".mp4", ".webm", ".mov"}
    if not (is_image or is_video):
        return None
    try:
        import hashlib
        stat = source.stat()
        key = hashlib.sha1(
            f"{source}|{stat.st_mtime_ns}|{stat.st_size}|{width}".encode()
        ).hexdigest()[:20]
        cached = THUMB_CACHE_DIR / f"{key}.jpg"
        if cached.is_file():
            return cached
        THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        # Unique temp per request — concurrent misses for the same source
        # must not write (and replace from) the same temp file.
        import uuid
        tmp = THUMB_CACHE_DIR / f"{key}.{uuid.uuid4().hex[:8]}.tmp.jpg"
        if is_video:
            import subprocess
            result = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.5",
                 "-i", str(source), "-frames:v", "1",
                 "-vf", f"scale={width}:-2", str(tmp)],
                capture_output=True, timeout=30,
            )
            if result.returncode != 0 or not tmp.is_file():
                return None
        else:
            from PIL import Image
            with Image.open(source) as img:
                img = img.convert("RGB")
                img.thumbnail((width, width * 3))
                img.save(tmp, "JPEG", quality=82)
        tmp.replace(cached)
        return cached
    except Exception:
        return None


app = create_app()

