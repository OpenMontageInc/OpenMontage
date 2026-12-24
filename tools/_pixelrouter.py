"""Shared quote, submission and receipt handling for the two Pixel Router tools."""

import math
import os
import re
import time
import uuid
from abc import abstractmethod
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlsplit

import requests
from jsonschema import Draft202012Validator

from tools.base_tool import (
    BaseTool,
    Determinism,
    ResourceProfile,
    ResumeSupport,
    ToolResult,
    ToolRuntime,
    ToolStatus,
    ToolTier,
)
from tools.provider_jobs import download, save_job
from tools.provider_pricing import PriceQuoteRequired


class PixelRouterError(ValueError):
    """Only fixed, safe messages can be shown in tool output."""


def _amount(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise PixelRouterError("Invalid Pixel Router amount")
    return value


def _api(key, endpoint, payload=None, token=None):
    headers = {"Authorization": f"Bearer {key}"}
    if token:
        headers["Idempotency-Key"] = token
    try:
        response = requests.request(
            "POST" if payload else "GET",
            "https://pixelrouter.ai/v1/" + endpoint,
            json=payload,
            headers=headers,
            timeout=60,
            allow_redirects=False,
        )
        if response.status_code in (401, 403):
            raise PixelRouterError(
                "Pixel Router denied access. Check key permissions and content policy."
            )
        if response.status_code == 402:
            raise PixelRouterError("Check your Pixel Router balance and key limit.")
        if response.status_code == 422:
            body = response.json()
            if isinstance(body, dict) and body.get("code") == "max_cost_exceeded":
                raise PixelRouterError("Pixel Router quote exceeds the spending limit.")
        if response.status_code in (400, 422):
            raise PixelRouterError(
                "Check the Pixel Router model, settings, references and spending limit."
            )
        if response.status_code not in (200, 202):
            raise PixelRouterError(
                f"Pixel Router returned HTTP {response.status_code}. Check activity before retrying."
            )
        data = response.json()
    except requests.RequestException:
        raise PixelRouterError(
            "Pixel Router request interrupted. Check activity before retrying."
        ) from None
    if not isinstance(data, dict) or data.get("sandbox") is not False:
        raise PixelRouterError("Unexpected Pixel Router response. Check activity before retrying.")
    return data


def media_url(value):
    if isinstance(value, str):
        url = urlsplit(value)
        host = (url.hostname or "").rstrip(".")
        if (
            url.scheme == "https"
            and "." in host
            and url.username is None
            and url.password is None
            and not url.port
            and not url.fragment
            and not re.fullmatch(r"[0-9.]+", host)
            and not host.endswith((".local", ".localhost"))
        ):
            return value
    raise PixelRouterError("Pixel Router requires a public HTTPS media URL.")


URL = {"type": "string", "maxLength": 2048, "pattern": "^https://"}
URLS = {"type": "array", "minItems": 1, "maxItems": 10, "items": URL}
MODEL = r"[a-z0-9][a-z0-9_.-]*/[a-z0-9][a-z0-9_.-]*"
RECEIPT = r"live_[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


def schema(models, **extra):
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "prompt": {"type": "string", "maxLength": 2000, "pattern": r"\S"},
            "model": {"enum": ["auto", *models], "default": "auto"},
            "model_name": {"enum": ["auto", *models]},
            "aspect_ratio": {"type": "string", "pattern": r"^\d+:\d+$"},
            "resolution": {"type": "string", "minLength": 1},
            "output_path": {"type": "string", "minLength": 1},
            "max_cost": {"type": "number", "exclusiveMinimum": 0},
            "quote_only": {"type": "boolean", "default": False},
            "resume_job": {"type": "object"},
            "job_path": {"type": "string", "minLength": 1},
            "poll_timeout": {"type": "number", "exclusiveMinimum": 0, "maximum": 5400},
            **extra,
        },
        "anyOf": [{"required": ["prompt"]}, {"required": ["resume_job"]}],
    }


class PixelRouterTool(BaseTool):
    provider = "pixelrouter"
    tier = ToolTier.GENERATE
    runtime = ToolRuntime.API
    determinism = Determinism.STOCHASTIC
    resource_profile = ResourceProfile(network_required=True)
    resume_support = ResumeSupport.FROM_CHECKPOINT
    agent_skills: ClassVar[list[str]] = ["pixelrouter"]
    not_good_for: ClassVar[list[str]] = ["offline generation", "local reference files"]
    side_effects: ClassVar[list[str]] = [
        "paid API request unless quote_only or resuming",
        "writes media and optional checkpoint",
    ]
    user_visible_verification: ClassVar[list[str]] = [
        "Check the selected model and price, then preview the saved media."
    ]
    output_schema: ClassVar[dict] = {
        "type": "object",
        "properties": {
            "model": {"type": "string"},
            "output": {"type": "string"},
            "quote_usd": {"type": "number"},
            "resume_job": {"type": "object"},
        },
    }

    def __init__(self):
        self.limit_var = f"PIXEL_ROUTER_{self.kind.upper()}_MAX_USD"
        self.dependencies = ["env:PIXEL_ROUTER_LIVE_KEY", "env:" + self.limit_var]
        self.install_instructions = (
            "Set PIXEL_ROUTER_LIVE_KEY from https://pixelrouter.ai/dashboard?tab=keys "
            f"and {self.limit_var} to the maximum USD per {self.kind}."
        )

    def _settings(self):
        key = os.getenv("PIXEL_ROUTER_LIVE_KEY", "").strip()
        try:
            cap = float(os.getenv(self.limit_var, "0"))
        except ValueError:
            cap = 0
        if not re.fullmatch(r"pr_live_[0-9a-f]{64}", key) or not math.isfinite(cap) or cap <= 0:
            raise PixelRouterError(self.install_instructions)
        return key, cap

    def get_status(self):
        try:
            self._settings()
            return ToolStatus.AVAILABLE
        except PixelRouterError:
            return ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs):
        if inputs.get("quote_only"):
            return 0.0
        if "resume_job" in inputs:
            job = inputs["resume_job"]
            if isinstance(job, dict) and "quote_usd" in job:
                return _amount(job["quote_usd"])
        raise PriceQuoteRequired("Use quote_only=true to check this Pixel Router request.")

    @abstractmethod
    def media_parameters(self, inputs):
        """Translate selector-specific inputs to Pixel Router fields."""

    def _quote(self, key, cap, inputs):
        cap = min(cap, _amount(inputs.get("max_cost", cap)))
        model = inputs.get("model", inputs.get("model_name", "auto"))
        if inputs.get("model_name", model) != model:
            raise PixelRouterError("Conflicting model and model_name")
        payload = {
            "type": self.kind,
            "model": model,
            "prompt": inputs["prompt"].strip(),
            "max_cost": cap,
        }
        if "resolution" in inputs:
            payload["resolution"] = inputs["resolution"].lower()
        payload.update(self.media_parameters(inputs))
        if "aspect_ratio" in inputs and "first_frame" not in payload:
            payload["aspect_ratio"] = inputs["aspect_ratio"]

        # Pin Auto's selection and check its exact price before any paid POST.
        attempts = 2 if model == "auto" else 1
        for _ in range(attempts):
            quote = _api(key, "quotes", payload)
            chosen = quote.get("model")
            price = _amount(quote.get("cost_usd"))
            if (
                quote.get("type") != self.kind
                or not isinstance(chosen, str)
                or not re.fullmatch(MODEL, chosen)
                or price > cap
            ):
                raise PixelRouterError("Invalid or over-limit Pixel Router quote")
            if payload["model"] == chosen:
                return payload, price
            if payload["model"] != "auto":
                raise PixelRouterError("Pixel Router changed the requested model")
            payload["model"] = chosen
        raise PixelRouterError("Could not pin a Pixel Router quote")

    def _submit(self, key, payload, price):
        funds = _api(key, "balance")
        remaining = funds.get("key_remaining_usd")
        if (
            funds.get("frozen") is not False
            or price > _amount(funds.get("available_usd"))
            or (remaining is not None and price > _amount(remaining))
        ):
            raise PixelRouterError("Check your Pixel Router balance and key limit.")
        # The API requires a positive cap even for a zero-cost account.
        payload["max_cost"] = price or min(payload["max_cost"], 0.000001)
        receipt = _api(key, "generations", payload, str(uuid.uuid4()))
        return receipt, {
            "provider": self.provider,
            "type": self.kind,
            "id": receipt.get("id"),
            "model": payload["model"],
            "quote_usd": price,
        }

    def execute(self, inputs):
        job = None
        try:
            # Ignore selector routing hints, never forward them to the API.
            hints = {
                "preferred_tool",
                "preferred_provider",
                "hosting_provider",
                "allowed_providers",
                "task_context",
                "preferred_provider_gap",
                "scene_id",
                "project_dir",
            }
            params = {k: v for k, v in inputs.items() if k not in hints}
            if not Draft202012Validator(self.input_schema).is_valid(params):
                raise PixelRouterError(
                    "Unsupported Pixel Router inputs. Use the tool schema and public HTTPS references."
                )
            key, cap = self._settings()
            timeout = params.get("poll_timeout", 600)
            if not math.isfinite(timeout):
                raise PixelRouterError("Invalid poll_timeout")
            receipt = None
            if "resume_job" in params:
                if params.get("quote_only"):
                    raise PixelRouterError("Cannot quote a saved receipt")
                saved = params["resume_job"]
            else:
                payload, price = self._quote(key, cap, params)
                if params.get("quote_only"):
                    return ToolResult(
                        success=True,
                        model=payload["model"],
                        data={
                            "model": payload["model"],
                            "quote_usd": price,
                            "provider": self.provider,
                        },
                    )
                receipt, saved = self._submit(key, payload, price)

            if (
                saved.get("provider") != self.provider
                or saved.get("type") != self.kind
                or not re.fullmatch(RECEIPT, saved.get("id") or "")
                or not re.fullmatch(MODEL, saved.get("model") or "")
            ):
                raise PixelRouterError("Invalid Pixel Router receipt. Check activity before retrying.")
            price = _amount(saved.get("quote_usd"))
            job = {k: saved[k] for k in ("provider", "type", "id", "model", "quote_usd")}
            save_job(params.get("job_path"), job)

            deadline = time.monotonic() + timeout
            while True:
                if receipt is None:
                    receipt = _api(key, "generations/" + job["id"])
                if (
                    any(receipt.get(k) != job[k] for k in ("id", "type", "model"))
                    or _amount(receipt.get("cost_usd")) > price
                ):
                    raise PixelRouterError("Unexpected Pixel Router receipt")
                status = receipt.get("status")
                if status == "completed":
                    break
                if status not in ("pending", "unknown"):
                    raise PixelRouterError(
                        "Pixel Router generation stopped. Check the receipt in your dashboard."
                    )
                delay = _amount(receipt.get("retry_after_seconds", 5)) or 5
                if time.monotonic() + delay >= deadline:
                    raise PixelRouterError(
                        "Pixel Router job still pending. Pass resume_job to continue polling."
                    )
                time.sleep(delay)
                receipt = None

            path = Path(params.get("output_path") or self.default_output)
            download(media_url(receipt.get("output")), path)
            return ToolResult(
                success=True,
                artifacts=[str(path)],
                model=job["model"],
                # A timeout has no settled cost. Report it on completion,
                # including when polling resumed from a pending checkpoint.
                cost_usd=receipt["cost_usd"],
                data={
                    "output": str(path),
                    "model": job["model"],
                    "provider": self.provider,
                    "resume_job": job,
                    "receipt_cost_usd": receipt["cost_usd"],
                },
            )
        except PixelRouterError as exc:
            error = str(exc)
        except (OSError, TypeError, ValueError, OverflowError):
            error = "Pixel Router request or download failed. Check the dashboard before retrying."
        return ToolResult(
            success=False, error=error, cost_usd=None, data={"resume_job": job} if job else {}
        )
