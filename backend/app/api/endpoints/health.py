from fastapi import APIRouter, Request
from app.core.config import settings
import os
from pathlib import Path

router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.get("/debug")
async def debug_info(request: Request):
    """Returns sanitized system status for debugging."""
    from datetime import datetime

    models_dir = Path(settings.LLAMACPP_MODELS_DIR)
    model_file = None
    model_present = False
    try:
        from app.services.llm.llamacpp_backend import resolve_model_entry

        entry = resolve_model_entry(settings.LLAMACPP_MODEL_ID, models_dir)
        model_file = entry["filename"]
        model_present = (models_dir / model_file).exists()
    except Exception:
        pass

    gemini_model = None
    try:
        from app.services.gemini_service import MODEL_NAME

        gemini_model = MODEL_NAME
    except Exception:
        gemini_model = None

    return {
        "status": "online",
        "environment": os.getenv("RAILWAY_ENVIRONMENT", "development"),
        "llm_backend": settings.LLM_BACKEND,
        "llamacpp_model_id": settings.LLAMACPP_MODEL_ID,
        "llamacpp_model_file": model_file,
        "llamacpp_model_present": model_present,
        "llamacpp_n_gpu_layers": settings.LLAMACPP_N_GPU_LAYERS,
        "gemini_model": gemini_model,
        "api_key_status": "present" if settings.GEMINI_API_KEY else "missing",
        "frontend_origin_configured": settings.FRONTEND_ORIGIN,
        "request_origin": request.headers.get("origin"),
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/metrics")
def metrics():
    """Returns cache and cost-saving metrics for reporting."""
    from app.services.redis_service import redis_service

    return redis_service.get_cache_metrics()
