"""Shared base for the Wondercraft video, image, music and sound effect tools.

One API key, one credit balance. Each tool turns its inputs into one request
body; this base prices it from the live model list, waits for a yes, starts the
job once and collects the result.

``dry_run`` returns the price as an ``approval``. ``execute`` starts only with an
approval that still matches the request and the price. The paid POST is sent once
and never retried. The job file next to the output remembers every approval used there,
so sending one again, after the first call ended, collects its job and pays nothing.
Two calls at the same moment with one approval are not covered.
"""

from __future__ import annotations

import hashlib
import json
import math
import mimetypes
import os
import re
import time
import uuid
from abc import abstractmethod
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests

from tools.analysis.audio_probe import probe_duration
from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ResumeSupport,
    RetryPolicy,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)
from tools.provider_jobs import save_job
from tools.provider_pricing import PriceQuoteRequired

BASE_URL = "https://api.wondercraft.ai/v1"
USER_AGENT = "wondercraft-openmontage/0.1"
GET_ATTEMPTS = 3
POLL_SECONDS = 5.0
# Seconds the uploaded clip may differ from the local reading the price was based on.
LENGTH_TOLERANCE = 0.5
_ID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
_SUFFIXES = {
    "video/mp4": ".mp4", "video/quicktime": ".mov",
    "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
    "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav",
}
_HINTS = {
    401: "Wondercraft did not accept the API key. Check WONDERCRAFT_API_KEY.",
    402: (
        "Not enough credits, or the plan does not include API access or this model. "
        "See https://www.wondercraft.ai/pricing."
    ),
    403: "Wondercraft refused access with this API key. Check the key and the plan.",
    404: "Wondercraft did not find it, or it belongs to another user.",
    429: "Too many requests. Wait a little and try again.",
}

# Inputs every tool shares.
JOB_PROPERTIES = {
    "approval": {
        "type": "object",
        "description": (
            "dry_run()['approval'], after the user said yes to its credits. Without it nothing "
            "is started. Sending it again after that collects the same job; another take needs a new one."
        ),
    },
    "resume_job": {
        "type": "object",
        "description": "resume_job from an earlier run. Collects that job; starts and costs nothing.",
    },
    "job_path": {"type": "string", "description": "Where to save resume_job. Default: <output_path>.job.json"},
    "poll_timeout": {"type": "number", "default": 900},
    "output_path": {"type": "string"},
}


class WondercraftError(RuntimeError):
    """A plain message for the user. ``unsure``: a paid job may have started."""

    def __init__(self, message: str, *, unsure: bool = False):
        super().__init__(message)
        self.unsure = unsure


def is_id(value: Any) -> bool:
    """Whether a media input is a Wondercraft id (from an earlier result), not a path."""
    return bool(_ID.fullmatch(str(value)))


def amount(credits: float) -> str:
    return f"{credits:.4f}".rstrip("0").rstrip(".")


def price(value: Any, what: str) -> float:
    """A usable number from the live price list, or a refusal."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < math.inf:
        raise ValueError(f"The live price list has no price for {what}")
    return float(value)


def number(inputs: dict[str, Any], name: str, low: float, high: float, *, whole: bool = True):
    """An optional numeric input; selectors send some of them as text ('5', '5s')."""
    raw = inputs.get(name)
    if raw is None or raw == "":
        return None
    try:
        value = float(str(raw).strip().lower().removesuffix("s"))
    except ValueError:
        raise ValueError(f"{name} must be a number, got {raw!r}") from None
    if not low <= value <= high or (whole and value != int(value)):
        raise ValueError(f"{name} must be a {'whole ' if whole else ''}number from {low} to {high}")
    return int(value) if whole else value


def choice(inputs: dict[str, Any], name: str, allowed: list[Any], default: Any = None) -> Any:
    """An optional input that must be in the model's live list."""
    value = str(inputs.get(name) or "").strip().lower() or default
    if value is not None and value not in allowed:
        raise ValueError(f"{name} {value} is not offered; choose from {', '.join(map(str, allowed))}")
    return value


def _api_key() -> str:
    key = os.environ.get("WONDERCRAFT_API_KEY", "").strip()
    if not key:
        raise WondercraftError("WONDERCRAFT_API_KEY is not set")
    if not re.fullmatch(r"[!-~]+", key):  # requests would quote a malformed header in its error
        raise WondercraftError("WONDERCRAFT_API_KEY contains a space or an unusual character")
    return key


def _send(method: str, url: str, **kwargs: Any) -> requests.Response:
    """One request. Only a GET is repeated. Errors never quote the URL or the headers."""
    attempts = GET_ATTEMPTS if method == "GET" else 1
    for left in reversed(range(attempts)):
        wait = 2.0
        try:
            # No automatic redirects: they could repeat a POST or take the key to another host.
            response = requests.request(
                method, url, allow_redirects=False, **{"timeout": 60, **kwargs}
            )
        except requests.RequestException as exc:
            if not left:
                raise WondercraftError(f"No answer from Wondercraft ({type(exc).__name__})") from None
        else:
            if not left or not (response.status_code == 429 or response.status_code >= 500):
                return response
            after = str(response.headers.get("Retry-After") or "")
            wait = min(float(after), 30.0) if after.isdigit() else wait
        time.sleep(wait)
    raise AssertionError("unreachable")


def _detail(body: Any, text: str) -> str:
    """The API's own words: a string, or a list of field errors."""
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, list):
        parts = []
        for item in detail:
            item = item if isinstance(item, dict) else {"msg": item}
            field = ".".join(str(p) for p in item.get("loc") or [] if p != "body")
            parts.append(f"{field}: {item.get('msg')}" if field else str(item.get("msg")))
        detail = "; ".join(parts)
    return str(detail or text.strip() or "no detail")[:500]


def api(method: str, path: str, *, paid: bool = False, **kwargs: Any) -> dict[str, Any]:
    """Call the API. ``paid`` marks the POST that starts a job."""
    key = _api_key()
    headers = {"X-API-KEY": key, "User-Agent": USER_AGENT}
    try:
        response = _send(method, BASE_URL + path, headers=headers, **kwargs)
    except WondercraftError as exc:
        exc.unsure = paid
        raise
    # The one place answers come in, so a key echoed by the API goes no further.
    text = response.content.decode("utf-8", "replace").replace(key, "[hidden]")
    try:
        body = json.loads(text)
    except ValueError:
        body = None
    status = response.status_code
    if 200 <= status < 300 and isinstance(body, dict):
        return body
    refused = 400 <= status < 500 and status != 408
    hint = _HINTS.get(status, "Wondercraft refused the request." if refused else "Unexpected answer.")
    raise WondercraftError(
        f"{hint} HTTP {status}: {_detail(body, text)}", unsure=paid and not refused
    )


def download(url: str, target: Path) -> Path:
    """Save a result over https only. Keeps the file type that was returned."""
    for _ in range(5):
        if urlparse(url).scheme != "https":
            raise WondercraftError("The download link is not https; nothing was downloaded")
        response = _send("GET", url, headers={"User-Agent": USER_AGENT}, timeout=300)
        location = response.headers.get("Location")
        if not (300 <= response.status_code < 400 and location):
            break
        url = urljoin(url, location)
    if response.status_code != 200 or not response.content:
        raise WondercraftError(f"Download failed with HTTP {response.status_code}")
    kind = str(response.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    suffix = _SUFFIXES.get(kind) or Path(urlparse(url).path).suffix.lower()
    same = {suffix, target.suffix.lower()} <= {".jpg", ".jpeg"}
    if suffix in _SUFFIXES.values() and not same:
        target = target.with_suffix(suffix)
    part = target.with_name(target.name + ".part")
    part.write_bytes(response.content)
    part.replace(target)
    return target


def _read_record(record: Path) -> dict[str, Any]:
    """Approval id -> the job it started, for every approval used at this place, oldest first."""
    try:
        used = json.loads(record.read_text(encoding="utf-8")).get("used")
    except (OSError, ValueError, AttributeError):
        return {}
    return {k: v for k, v in used.items() if isinstance(v, dict)} if isinstance(used, dict) else {}


class WondercraftTool(BaseTool):
    """Price from the live list, one yes, one start, then poll."""

    version = "0.1.0"
    tier = ToolTier.GENERATE
    provider = "wondercraft"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    resume_support = ResumeSupport.FROM_CHECKPOINT
    dependencies = ["env:WONDERCRAFT_API_KEY"]
    install_instructions = (
        "Set WONDERCRAFT_API_KEY to a Wondercraft API key.\n"
        "  It needs a paid plan with API access: https://www.wondercraft.ai/pricing\n"
        "  There is no free tier for the API. Docs: https://docs.wondercraft.ai"
    )
    not_good_for = ["offline generation", "runs with no user present to approve the price"]
    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=512, vram_mb=0, disk_mb=500, network_required=True
    )
    # Paid submission: never retried automatically.
    retry_policy = RetryPolicy(max_retries=0)
    side_effects = [
        "spends Wondercraft credits after approval",
        "uploads the local images and clips named in the request to Wondercraft, after approval",
        "writes the result to output_path and resume_job next to it",
    ]

    kind = ""  # the API path: video, image, music or sound-effect
    default_output = ""

    @abstractmethod
    def _body(self, inputs: dict, model: dict, media: dict, seconds: float | None) -> tuple[dict, float]:
        """The request body (without media) and its credits, or ValueError if the model can't do it.

        ``seconds`` is the length of the clip to edit, when it can be read."""

    def _media(self, inputs: dict[str, Any]) -> dict[str, Any]:
        """Request field -> local path or Wondercraft id, or a list of them."""
        return {}

    # ---- Price ----

    def _record(self, inputs: dict[str, Any]) -> Path:
        """The job file: which approval was used, and the job it started."""
        output = inputs.get("output_path") or self.default_output
        return Path(inputs.get("job_path") or f"{output}.job.json").expanduser().absolute()

    def _quote(self, inputs: dict[str, Any]) -> dict[str, Any]:
        """Price the exact request from the live model list. Uploads and starts nothing."""
        prompt = str(inputs.get("prompt") or "").strip()
        limit = self.input_schema["properties"]["prompt"].get("maxLength", math.inf)
        if not prompt or len(prompt) > limit:
            raise ValueError("prompt is required" if not prompt else f"prompt is longer than {limit}")
        urls = [k for k, v in inputs.items() if v and k.endswith(("_url", "_urls")) and k != "callback_url"]
        if urls:
            raise ValueError(f"{', '.join(urls)}: links are not supported. Download the file and pass its path")
        media = self._media(inputs)
        files = {}
        for field, value in media.items():
            for item in value if isinstance(value, list) else [value]:
                if not is_id(item):
                    path = Path(item).expanduser()
                    if not path.is_file():
                        raise ValueError(f"Input file not found: {path}")
                    kind = "video" if "video" in field else "image"
                    if not str(mimetypes.guess_type(path.name)[0]).startswith(f"{kind}/"):
                        raise ValueError(f"{path.name} does not look like {'a clip' if kind == 'video' else 'an image'}")
                    files[str(item)] = hashlib.sha256(path.read_bytes()).hexdigest()
        clip = media.get("source_video_id")
        seconds = probe_duration(Path(clip).expanduser()) if clip and not is_id(clip) else None

        listed = api("GET", f"/{self.kind}/models").get("models") or []
        wanted = inputs.get("model") or inputs.get("model_name")
        models = [m for m in listed if m.get("id") == wanted] if wanted else (
            [m for m in listed if m.get("is_default")] or listed
        )
        if not models:
            names = ", ".join(str(m.get("id")) for m in listed) or "none"
            raise ValueError(f"Model {wanted or ''} is not offered. Available: {names}")
        fits, reasons = [], {}
        for model in models:
            try:
                body, credits = self._body(inputs, model, media, seconds)
                body = {"prompt": prompt, "model_id": model["id"], **body}
                fits.append((round(credits, 4), body))
            except ValueError as exc:
                reasons.setdefault(str(exc), []).append(str(model["id"]))
            except (KeyError, TypeError) as exc:
                reasons.setdefault(f"the live list is incomplete ({exc})", []).append(str(model.get("id")))
        if not fits:
            raise ValueError("; ".join(f"{', '.join(ids)}: {why}" for why, ids in reasons.items()))
        # Without a named model and without a default in the list: the lowest price that fits.
        credits, body = min(fits, key=lambda fit: fit[0])
        exact = json.dumps(
            {
                "tool": self.name, "body": body, "media": media, "files": files,
                # A used approval is looked up here, so it can't move to another place.
                "record": str(self._record(inputs)),
            },
            sort_keys=True,
        )
        return {
            "body": body,
            "media": media,
            "seconds": seconds,  # of the clip to edit, checked again after the upload
            "options": {b["model_id"]: c for c, b in fits},
            "approval": {
                "credits": credits,
                "model": body["model_id"],
                "fingerprint": hashlib.sha256(exact.encode()).hexdigest(),
                "id": uuid.uuid4().hex,
            },
        }

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        if inputs.get("resume_job"):
            return 0.0
        raise PriceQuoteRequired(
            "Wondercraft charges credits, which have no fixed dollar value; dry_run returns the credits"
        )

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        return 180.0 if self.kind == "video" else 60.0

    def dry_run(self, inputs: dict[str, Any]) -> dict[str, Any]:
        result = super().dry_run(inputs)
        if inputs.get("resume_job"):
            return result
        result["would_execute"] = False
        try:
            quoted = self._quote(inputs)
        except Exception as exc:
            return {**result, "quote_reason": str(exc)}
        return {
            **result,
            "estimated_credits": quoted["approval"]["credits"],
            "approval": quoted["approval"],
            "request": {**quoted["body"], **quoted["media"]},
            "credits_by_model": quoted["options"],
        }

    def _needs_yes(self, quoted: dict[str, Any], given: Any) -> ToolResult | None:
        """None when the approval matches this request at this price, else the price to show."""
        now, reason = quoted["approval"], ""
        if given:
            given = given if isinstance(given, dict) else {}
            if given.get("fingerprint") != now["fingerprint"] or not given.get("id"):
                reason = (
                    "The request, its output path, or the model that fits it, is not the one "
                    "that was approved. "
                )
            elif given.get("credits") != now["credits"]:
                reason = f"The price changed from {given.get('credits')} credits. "
            else:
                return None
        return ToolResult(
            success=False,
            error=(
                f"{reason}This costs about {amount(now['credits'])} Wondercraft credits with "
                f"{now['model']}. Nothing was started. Show the user this price, then run again "
                "with this approval after their yes."
            ),
            data={
                "approval_required": True,
                "approval": now,
                "estimated_credits": now["credits"],
                "credits_by_model": quoted["options"],
                "cost_status": "unquoted",
            },
            cost_usd=0.0,
        )

    # ---- Run ----

    def _upload(self, item: str, field: str, seconds: float | None) -> str:
        if is_id(item):
            return item
        kind = "video" if "video" in field else "image"
        path = Path(item).expanduser()
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        try:
            with path.open("rb") as handle:
                sent = api("POST", f"/{kind}/upload", files={kind: (path.name, handle, mime)}, timeout=300)
        except WondercraftError as exc:
            raise WondercraftError(f"Upload of {path.name} failed, nothing was started. {exc}") from None
        length = sent.get("duration_ms")
        if seconds and length and abs(length / 1000 - seconds) > LENGTH_TOLERANCE:
            raise WondercraftError(
                f"Wondercraft reads {path.name} as {length / 1000:g} s, but the price was for "
                f"{seconds:g} s. Nothing was started. Re-encode the clip and ask for a new price"
            )
        if not sent.get(f"{kind}_id"):
            raise WondercraftError(f"Upload of {path.name} returned no id, nothing was started")
        return str(sent[f"{kind}_id"])

    def _start(self, quoted: dict[str, Any], approval_id: str, record: Path) -> dict[str, Any]:
        """Upload the files, then send the one paid POST. Returns resume_job."""
        # The jobs of earlier approvals stay in the file, so none of them can pay again.
        used = _read_record(record)
        body, seconds = dict(quoted["body"]), quoted["seconds"]
        for field, value in quoted["media"].items():
            body[field] = (
                [self._upload(v, field, None) for v in value] if isinstance(value, list)
                else self._upload(value, field, seconds)
            )
        credits = quoted["approval"]["credits"]
        job = {
            "job_id": None,
            "tool": self.name,
            "model": body["model_id"],
            "approval_id": approval_id,
            "approved_credits": credits,
            "estimated_credits": credits,
        }
        # Written before paying: if the answer gets lost, the approval still counts as used.
        try:
            save_job(record, {**job, "used": {**used, approval_id: job}})
        except OSError as exc:
            raise WondercraftError(f"Cannot write {record} ({exc.strerror}), nothing was started") from None
        try:
            answer = api("POST", f"/{self.kind}", paid=True, json=body)
        except WondercraftError as exc:
            if not exc.unsure and used:
                save_job(record, {**list(used.values())[-1], "used": used})
            elif not exc.unsure:
                record.unlink(missing_ok=True)
            raise
        if not is_id(answer.get("job_id")):
            raise WondercraftError("The answer had no job id.", unsure=True)
        job.update(
            job_id=answer["job_id"], estimated_credits=answer.get("estimated_credits", credits)
        )
        try:
            save_job(record, {**job, "used": {**used, approval_id: job}})
        except OSError:
            pass  # the job is running; resume_job is still in every result
        return job

    def _used(self, approval_id: str, record: Path) -> dict[str, Any] | None:
        """The job this approval already started, if it did."""
        earlier = _read_record(record).get(approval_id)
        if earlier is None:
            return None
        if not is_id(earlier.get("job_id")):
            raise WondercraftError(
                "This approval was used before and that start got no clear answer", unsure=True
            )
        return earlier

    def _wait(self, job_id: str, timeout: float) -> dict[str, Any] | None:
        """Poll until the job ends. None when the time is up."""
        deadline = time.monotonic() + timeout
        while True:
            status = api("GET", f"/{self.kind}/{job_id}")
            if status.get("status") in ("succeeded", "failed"):
                return status
            if time.monotonic() >= deadline:
                return None
            time.sleep(min(POLL_SECONDS, max(0.0, deadline - time.monotonic())))

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        started = time.time()
        job = inputs.get("resume_job")
        ended = False
        try:
            # Everything that can be wrong locally is checked before the paid POST.
            _api_key()
            output = Path(inputs.get("output_path") or self.default_output)
            timeout = float(inputs.get("poll_timeout", 900))
            if job and not (isinstance(job, dict) and is_id(job.get("job_id"))
                            and job.get("tool", self.name) == self.name):
                job = None
                raise ValueError(f"resume_job is not a {self.name} job")
            if not job:
                quoted = self._quote(inputs)
                stop = self._needs_yes(quoted, None if inputs.get("dry_run") else inputs.get("approval"))
                if stop:
                    return stop
                used, record = str(inputs["approval"]["id"]), self._record(inputs)
                job = self._used(used, record) or self._start(quoted, used, record)

            status = self._wait(job["job_id"], timeout)
            if status is None:
                raise WondercraftError(
                    "The job is still running. Run again with resume_job; that starts and costs nothing"
                )
            if status["status"] == "failed":
                ended = True
                raise WondercraftError(f"The job failed: {status.get('error') or 'no reason given'}")
            links = [i.get("url") for i in status.get("images") or []] or [status.get("url")]
            if not all(links):
                raise WondercraftError("The job succeeded but returned no download link")
            output.parent.mkdir(parents=True, exist_ok=True)
            files = [
                str(download(link, output if i == 1 else output.with_stem(f"{output.stem}_{i}")))
                for i, link in enumerate(links, 1)
            ]
        except Exception as exc:
            unsure = getattr(exc, "unsure", False)
            message = f"{self.name}: {str(exc).rstrip('.')}."
            if unsure:
                message += (
                    " A job may have started and may be charged. Look in your Wondercraft library "
                    "before trying again."
                )
            data: dict[str, Any] = {"provider": self.provider, "may_have_started": unsure}
            if job:
                data.update(job_id=job["job_id"], cost_status="unquoted")
                data.update({} if ended else {"resume_job": job})
            return ToolResult(
                success=False, error=message, data=data,
                cost_usd=None if job or unsure else 0.0,
                duration_seconds=round(time.time() - started, 2),
            )

        facts = {
            key: status[key]
            for key in ("video_id", "music_id", "sound_effect_id", "title", "lyrics", "width", "height")
            if status.get(key)
        }
        if status.get("images"):
            facts.update(image_ids=[i.get("image_id") for i in status["images"]], images_generated=len(files))
        if status.get("duration_ms"):
            facts["duration_seconds"] = status["duration_ms"] / 1000
        if job.get("estimated_credits") != job.get("approved_credits"):
            facts["credits_note"] = "After the start, Wondercraft estimated other credits than were approved"
        model = job.get("model") or status.get("model")
        return ToolResult(
            success=True,
            data={
                "provider": self.provider,
                "model": model,
                "job_id": job["job_id"],
                "output": files[0],
                "output_path": files[0],
                "outputs": files,
                "format": Path(files[0]).suffix.lstrip("."),
                # Credits have no fixed dollar value, and the job status does not report the charge.
                "cost_status": "unquoted",
                "estimated_credits": job.get("estimated_credits"),
                "approved_credits": job.get("approved_credits"),
                "resume_job": job,
                **facts,
            },
            artifacts=files,
            cost_usd=None,
            duration_seconds=round(time.time() - started, 2),
            model=model,
        )
