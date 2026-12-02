from __future__ import annotations

import logging

from app.core.config import settings
from app.services.llm.base import LLMBackend

logger = logging.getLogger(__name__)

_cached: LLMBackend | None = None


def get_llm_backend(force_reload: bool = False) -> LLMBackend:
    """Return the configured inference backend (singleton for warm llama.cpp loads)."""
    global _cached
    if _cached is not None and not force_reload:
        return _cached

    backend = (settings.LLM_BACKEND or "llamacpp").lower().strip()
    if backend == "llamacpp":
        from app.services.llm.llamacpp_backend import LlamaCppBackend

        _cached = LlamaCppBackend()
        logger.info("LLM backend=llamacpp model_id=%s", _cached.model_id)
        return _cached

    if backend == "gemini":
        raise ValueError(
            "LLM_BACKEND=gemini uses the multimodal path in analyze.py "
            "(gemini_service), not get_llm_backend(). Set LLM_BACKEND=llamacpp for local."
        )

    raise ValueError(f"Unknown LLM_BACKEND={backend!r}. Use llamacpp or gemini.")


def reset_llm_backend():
    global _cached
    if _cached is not None and hasattr(_cached, "unload"):
        _cached.unload()
    _cached = None
