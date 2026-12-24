"""Video Director job runner.

Dispatch each created format to its own async handler. Runner never blocks on
subprocesses directly -- the format modules own their own worker steps.
"""

from __future__ import annotations

import asyncio

from . import formats
from . import deepseek_client
from . import storage as vd_storage


async def run_job(
    job_id: str,
    format: str,
    brief: str,
    duration_s: int,
    language: str,
    deepseek_api_key: str,
    deepseek_model: str,
    reference_url: str | None = None,
    wangp_url: str | None = None,
    max_output_tokens: int = 2048,
):
    """Dispatch the job to the correct format handler.

    Each format handler is responsible for updating the job record (status,
    progress, stage, output_path, error) via the backlot job store or a
    shared in-memory state that the API read endpoints mirror.
    """
    # Resolve the handler lazily (any format module not yet implemented is
    # imported on demand, per formats/__init__.py._format_handler).
    handler = formats._format_handler(format)

    cap_token = deepseek_client.output_token_cap.set(max_output_tokens)
    try:
        try:
            await handler(
                job_id,
                brief,
                duration_s,
                language,
                deepseek_api_key,
                deepseek_model,
                reference_url,
                wangp_url,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            vd_storage.update_job(job_id, status="failed", stage=None, error=str(exc))
        else:
            record = vd_storage.get_job(job_id)
            if record and record.get("stage") == "failed" and record.get("status") != "failed":
                vd_storage.update_job(job_id, status="failed", stage=None)
    finally:
        deepseek_client.output_token_cap.reset(cap_token)
