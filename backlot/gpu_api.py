"""GPU Cloud backend routes for Montage pipeline.

Endpoints (backend only, not Cloudflare Worker):
- GET  /api/gpu/session
- POST /api/gpu/start
- GET  /api/gpu/status
- GET  /api/gpu/availability
- POST /api/gpu/external/connect
- DELETE /api/gpu/external/disconnect
"""

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import logging

logger = logging.getLogger("gpu-cloud")

router = APIRouter(prefix="/api/gpu", tags=["GPU Cloud"])

# ─── Pydantic Models ──────────────────────────────────────────────────────

class GpuStartRequest(BaseModel):
    plan_id: str

class GpuStartResponse(BaseModel):
    session: dict

class GpuStatusResponse(BaseModel):
    session: dict

class GpuAvailabilityResponse(BaseModel):
    gpus: list

# ─── Mock GPU Plans (real data would come from RunPod/cloud pricing) ───────
GPU_PLANS = [
    {"plan_id": "studio-01", "label": "Siêu Cấp",        "label_en": "Ultra",       "gpu": "NVIDIA GeForce RTX 5090", "vram": "32GB", "rate_vnd_per_hour": 34856,  "available": False},
    {"plan_id": "studio-02", "label": "Siêu Cấp+",       "label_en": "Ultra+",      "gpu": "NVIDIA L40S",             "vram": "48GB", "rate_vnd_per_hour": 37619,  "available": True},
    {"plan_id": "studio-03", "label": "Cực Nhanh",        "label_en": "Extreme",     "gpu": "NVIDIA GeForce RTX 4090", "vram": "24GB", "rate_vnd_per_hour": 25185,  "available": False},
    {"plan_id": "studio-04", "label": "Nhanh+",           "label_en": "Fast+",       "gpu": "NVIDIA RTX A6000",        "vram": "48GB", "rate_vnd_per_hour": 24909,  "available": True},
    {"plan_id": "studio-05", "label": "Nhanh",            "label_en": "Fast",        "gpu": "NVIDIA GeForce RTX 3090", "vram": "24GB", "rate_vnd_per_hour": 21869,  "available": True},
    {"plan_id": "studio-06", "label": "Nhanh Pro",        "label_en": "Pro",         "gpu": "NVIDIA A40",              "vram": "48GB", "rate_vnd_per_hour": 32093,  "available": True},
    {"plan_id": "studio-07", "label": "Tốc độ Khá",       "label_en": "Balanced",    "gpu": "NVIDIA L4",               "vram": "24GB", "rate_vnd_per_hour": 27948,  "available": False},
    {"plan_id": "studio-08", "label": "Tiết Kiệm",        "label_en": "Value",       "gpu": "NVIDIA RTX A5000",        "vram": "24GB", "rate_vnd_per_hour": 20211,  "available": False},
    {"plan_id": "studio-09", "label": "Tiết Kiệm",        "label_en": "Value",       "gpu": "NVIDIA RTX 4000 Ada",     "vram": "20GB", "rate_vnd_per_hour": 21316,  "available": False},
    {"plan_id": "studio-10", "label": "Tiết Kiệm",        "label_en": "Value",       "gpu": "NVIDIA RTX 2000 Ada",     "vram": "16GB", "rate_vnd_per_hour": 29606,  "available": False},
    {"plan_id": "studio-11", "label": "Chuyên Nghiệp",    "label_en": "Pro Max",     "gpu": "NVIDIA RTX 6000 Ada",     "vram": "48GB", "rate_vnd_per_hour": 33784,  "available": True},
    {"plan_id": "studio-12", "label": "Đào Tạo AI",       "label_en": "AI Train",    "gpu": "NVIDIA A100 PCIe 80GB",   "vram": "80GB", "rate_vnd_per_hour": 61084,  "available": True},
    {"plan_id": "studio-13", "label": "Đào Tạo AI+",      "label_en": "AI Train+",   "gpu": "NVIDIA A100 SXM 80GB",    "vram": "80GB", "rate_vnd_per_hour": 61084,  "available": True},
    {"plan_id": "studio-14", "label": "Nhanh Vừa",        "label_en": "Mid Fast",    "gpu": "NVIDIA L40",              "vram": "48GB", "rate_vnd_per_hour": 27982,  "available": True},
    {"plan_id": "studio-15", "label": "Siêu Tiết Kiệm",   "label_en": "Budget",      "gpu": "NVIDIA RTX A5000",        "vram": "24GB", "rate_vnd_per_hour": 9214,   "available": True},
    {"plan_id": "studio-16", "label": "Chia Phần",        "label_en": "Partitioned", "gpu": "RTX Pro 6000 MIG 24GB",   "vram": "24GB", "rate_vnd_per_hour": 23546,  "available": True},
    {"plan_id": "studio-17", "label": "Phổ Thông",        "label_en": "Standard",    "gpu": "NVIDIA GeForce RTX 3090", "vram": "24GB", "rate_vnd_per_hour": 17062,  "available": True},
]

# ─── Auth ─────────────────────────────────────────────────────────────────

async def verify_token(request: Request):
    """Verify Bearer token from Authorization header."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth[7:]
    # TODO: real token verification against your auth service
    return {"user_id": "demo", "email": "demo@example.com", "token": token}

# ─── Routes ───────────────────────────────────────────────────────────────

@router.get("/session")
async def gpu_session(request: Request):
    """Check GPU Cloud session status."""
    user = await verify_token(request)
    if not user:
        return JSONResponse({"detail": "Đăng nhập Bao Studio để tiếp tục"}, 401)
    return {"worker_ready": False, "can_start": False}

@router.post("/start")
async def gpu_start(request: Request, data: GpuStartRequest):
    """Start GPU Cloud session for a plan."""
    user = await verify_token(request)
    if not user:
        return JSONResponse({"detail": "Đăng nhập Bao Studio để tiếp tục"}, 401)

    # Find plan
    plan = next((p for p in GPU_PLANS if p["plan_id"] == data.plan_id), None)
    if not plan:
        return JSONResponse({"detail": f"Chương trình '{data.plan_id}' không tồn tại"}, 404)

    if plan["available"] != True:
        return JSONResponse({"detail": f"Gói '{plan['label']}' hiện không sẵn"}, 409)

    # Start session
    session_id = f"gpu-{int(__import__('uuid').uuid4().hex[:8])}"
    session = {
        "session_id": session_id,
        "plan_id": data.plan_id,
        "plan_label": plan["label"],
        "rate_vnd_per_hour": plan["rate_vnd_per_hour"],
        "status": "creating",
        "worker_ready": False,
        "created_at": __import__('datetime').datetime.now().__str__(),
    }

    logger.info(f"[GPU-Cloud] Session {session_id} created for plan {data.plan_id}")

    return {"session": session}

@router.get("/status")
async def gpu_status(request: Request):
    """Get current GPU session status."""
    user = await verify_token(request)
    if not user:
        return JSONResponse({"detail": "Đăng nhập Bao Studio để tiếp tục"}, 401)
    # Return current session
    return {"session": {"status": "ready", "worker_ready": True}}

@router.get("/availability")
async def gpu_availability(request: Request):
    """Get available GPU plans."""
    user = await verify_token(request)
    if not user:
        return JSONResponse({"detail": "Đăng nhập Bao Studio để tiếp tục"}, 401)
    return {"gpus": GPU_PLANS}

@router.post("/external/connect")
async def gpu_connect(request: Request, data: GpuStartRequest):
    """Connect to external pod."""
    return {"status": "connected", "pod_url": data.plan_id}

@router.delete("/external/disconnect")
async def gpu_disconnect(request: Request):
    """Disconnect external pod."""
    return {"status": "disconnected"}

# ─── Mount in main app ────────────────────────────────────────────────────

# To mount: app.mount("/api", router)
