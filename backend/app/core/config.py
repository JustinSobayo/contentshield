import os
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    GEMINI_API_KEY: Optional[str] = None
    REDIS_URL: Optional[str] = os.getenv("REDIS_URL") or os.getenv("REDISURL") or "redis://redis:6379/0"
    ENVIRONMENT: str = os.getenv("RAILWAY_ENVIRONMENT", "development")
    FRONTEND_ORIGIN: str = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")

    # Inference: llamacpp (default, local) | gemini (optional multimodal cloud)
    LLM_BACKEND: str = os.getenv("LLM_BACKEND", "llamacpp")

    # llama.cpp + pinned GGUF
    LLAMACPP_MODEL_ID: str = os.getenv("LLAMACPP_MODEL_ID", "llama3.2-8b-q4_k_m")
    LLAMACPP_MODELS_DIR: str = os.getenv(
        "LLAMACPP_MODELS_DIR", str(_REPO_ROOT / "models")
    )
    LLAMACPP_N_CTX: int = int(os.getenv("LLAMACPP_N_CTX", "8192"))
    # -1 = offload all layers (Metal/CUDA when available); 0 = CPU
    LLAMACPP_N_GPU_LAYERS: int = int(os.getenv("LLAMACPP_N_GPU_LAYERS", "-1"))
    LLAMACPP_CHAT_FORMAT: str = os.getenv("LLAMACPP_CHAT_FORMAT", "llama-3")

    class Config:
        env_file = str(_BACKEND_DIR / ".env")
        extra = "ignore"


settings = Settings()
