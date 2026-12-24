"""Chat-completions client for DeepSeek and OpenAI.

Used by all Video Director formats to plan / generate / reason. The API key is
passed in explicitly (never read from environment) and is only kept in this
process memory for the lifetime of one request.
"""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
import random
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

_DEEPSEEK_BASE = "https://api.deepseek.com/chat/completions"
_OPENAI_BASE = "https://api.openai.com/v1/chat/completions"
_OPENROUTER_BASE = "https://openrouter.ai/api/v1/chat/completions"
output_token_cap: ContextVar[int] = ContextVar("video_director_output_token_cap", default=2048)
_PROVIDER_REQUEST_GATES = {
    "openai": asyncio.Semaphore(1),
    "openrouter": asyncio.Semaphore(1),
}
_PROVIDER_LAST_REQUEST_AT = {"openai": 0.0, "openrouter": 0.0}


def _error_fields(resp: httpx.Response) -> tuple[str, str, str]:
    """Extract safe, structured provider error fields without echoing credentials."""
    try:
        body = resp.json()
    except (ValueError, TypeError):
        body = {}
    error = body.get("error", {}) if isinstance(body, dict) else {}
    if not isinstance(error, dict):
        error = {}
    code = str(error.get("code") or "")
    kind = str(error.get("type") or "")
    message = str(error.get("message") or "")
    message = re.sub(r"sk-[A-Za-z0-9_-]{8,}", "[đã ẩn API key]", message)
    message = re.sub(r"Bearer\s+\S+", "Bearer [đã ẩn]", message, flags=re.IGNORECASE)
    return code, kind, message[:400]


def _retry_delay(resp: httpx.Response, retry_number: int) -> float:
    """Honor Retry-After when supplied; otherwise use capped exponential backoff + jitter."""
    raw = resp.headers.get("Retry-After")
    if raw:
        try:
            return max(0.0, min(float(raw), 60.0))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(raw)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                return max(0.0, min((retry_at - datetime.now(timezone.utc)).total_seconds(), 60.0))
            except (TypeError, ValueError, OverflowError):
                pass
    return min(2 ** retry_number, 8) + random.uniform(0.1, 0.8)


def _rate_limit_message(code: str, kind: str, message: str, attempts: int) -> str:
    details = f" Mã: {code or kind or 'không có mã'}" + (f" — {message}" if message else "")
    return (
        f"OpenAI đang giới hạn tốc độ gọi API; hệ thống đã thử {attempts} lần rồi dừng để tránh gọi dồn."
        f" Hãy đợi một chút rồi thử lại.{details}"
    )


async def call_deepseek(
    api_key: str,
    model: str,
    messages: list[dict],
    tools: list[dict] | None = None,
    response_format: dict | None = None,
) -> dict:
    """Call the selected provider; ``openai:MODEL`` or ``openrouter:MODEL`` selects a compatible API."""
    if not api_key:
        raise ValueError("API key is required")
    if not messages:
        raise ValueError("messages is required")

    is_openai = model.startswith("openai:")
    is_openrouter = model.startswith("openrouter:")
    provider = "OpenAI" if is_openai else ("OpenRouter" if is_openrouter else "DeepSeek")
    request_model = model.removeprefix("openai:") if is_openai else (model.removeprefix("openrouter:") if is_openrouter else model)
    endpoint = _OPENAI_BASE if is_openai else (_OPENROUTER_BASE if is_openrouter else _DEEPSEEK_BASE)
    payload = {
        "model": request_model,
        "messages": messages,
        "max_tokens": output_token_cap.get(),
    }
    # OpenRouter's free endpoints are not required to implement OpenAI's
    # tool-calling/JSON-schema extensions.  Sending either field can make the
    # router reject an otherwise valid free request (often surfaced as 402).
    # The prompts already require JSON, so plain content is sufficient and is
    # parsed by each format adapter.
    is_free_router = is_openrouter and (request_model == "openrouter/free" or request_model.endswith(":free"))
    if tools and not is_free_router:
        payload["tools"] = tools
    if response_format and not is_free_router:
        payload["response_format"] = response_format

    attempts = 0
    max_attempts = 3 if (is_openai or is_openrouter) else 1
    provider_key = "openai" if is_openai else ("openrouter" if is_openrouter else "deepseek")
    gate = _PROVIDER_REQUEST_GATES.get(provider_key, _NoopAsyncLock())
    min_request_spacing = 0.75 if provider_key == "openai" else (3.1 if provider_key == "openrouter" else 0)
    async with gate:
        while True:
            if min_request_spacing:
                # Serialize the three parallel format jobs and space OpenRouter
                # more conservatively; free-tier RPM is often much lower.
                wait_for_spacing = min_request_spacing - (
                    time.monotonic() - _PROVIDER_LAST_REQUEST_AT[provider_key]
                )
                if wait_for_spacing > 0:
                    await asyncio.sleep(wait_for_spacing)
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.post(
                    endpoint,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json=payload,
                )
            attempts += 1
            if min_request_spacing:
                _PROVIDER_LAST_REQUEST_AT[provider_key] = time.monotonic()
            if resp.status_code != 429 or attempts >= max_attempts:
                break
            code, kind, message = _error_fields(resp)
            non_retryable_codes = {
                "credit_balance_exhausted",
                "insufficient_quota",
                "organization_spend_limit_exceeded",
                "project_spend_limit_exceeded",
                "organization_usage_limit_exceeded",
            }
            if code in non_retryable_codes or "insufficient_quota" in kind:
                break
            # Only retry explicit transient rate limiting. Unknown 429 responses are
            # surfaced with their provider code instead of repeatedly billed.
            if code not in {"rate_limit_exceeded", "slow_down"} and kind != "rate_limit_error":
                break
            await asyncio.sleep(_retry_delay(resp, attempts))

    if resp.status_code != 200:
        if resp.status_code == 401:
            if is_openrouter:
                raise RuntimeError(
                    "OpenRouter từ chối key (HTTP 401). Video Director cần key gọi model tạo ở mục API Keys; "
                    "Management Key chỉ quản lý tài khoản/key và không gọi được model. Hãy chọn đúng provider và lưu API key inference."
                )
            raise RuntimeError(f"{provider} không chấp nhận API key (HTTP 401). Hãy kiểm tra key inference thuộc đúng nhà cung cấp đang chọn.")
        if resp.status_code == 429:
            code, kind, message = _error_fields(resp)
            if code in {"credit_balance_exhausted", "insufficient_quota"} or "insufficient_quota" in kind:
                raise RuntimeError(
                    "OpenAI đã hết credit/quota API; cần nạp credit hoặc kiểm tra billing/giới hạn tổ chức trong OpenAI Platform."
                    f" Mã: {code or kind or 'không có mã'}" + (f" — {message}" if message else "")
                )
            if code in {"organization_spend_limit_exceeded", "project_spend_limit_exceeded"}:
                raise RuntimeError(
                    f"OpenAI đã chạm giới hạn chi tiêu ({code}); cần tăng giới hạn trong cài đặt tổ chức/dự án."
                    + (f" — {message}" if message else "")
                )
            if code == "organization_usage_limit_exceeded":
                raise RuntimeError(
                    "OpenAI đã chạm hạn mức sử dụng của tổ chức; cần yêu cầu tăng hạn mức hoặc liên hệ OpenAI."
                    + (f" — {message}" if message else "")
                )
            if code in {"rate_limit_exceeded", "slow_down"} or kind == "rate_limit_error":
                raise RuntimeError(_rate_limit_message(code, kind, message, attempts))
            raise RuntimeError(
                f"{provider} trả HTTP 429 nhưng không có mã lỗi đủ rõ để phân loại. Không tự lặp lại để tránh phát sinh gọi/billing."
                f" Mã: {code or kind or 'không có mã'}" + (f" — {message}" if message else "")
            )
        if resp.status_code >= 500:
            raise RuntimeError(f"Dịch vụ {provider} đang lỗi (HTTP {resp.status_code}). Hãy thử lại sau.")
        if resp.status_code == 402 and is_openrouter:
            code, kind, message = _error_fields(resp)
            raise RuntimeError(
                "OpenRouter không cấp được lượt gọi cho model đã chọn (HTTP 402). "
                "Nếu đang dùng model :free, hãy chọn đúng model có hậu tố ':free' và dùng inference API key "
                "(không phải Management Key); một số provider free vẫn yêu cầu tài khoản có credit hoặc hết quota ngày."
                + (f" Mã: {code or kind}" if (code or kind) else "")
                + (f" — {message}" if message else "")
            )
        raise RuntimeError(f"{provider} từ chối định dạng yêu cầu (HTTP {resp.status_code}). Kiểm tra model hoặc cấu hình đầu ra.")

    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"{provider} API error: {data['error']}")
    return data


class _NoopAsyncLock:
    """Async context manager so DeepSeek retains its existing concurrency behavior."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False
