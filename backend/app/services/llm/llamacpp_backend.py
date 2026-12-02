from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.services.llm.base import ChatMessage, GenerationResult

logger = logging.getLogger(__name__)


def _repo_root() -> Path:
    # backend/app/services/llm -> repo root
    return Path(__file__).resolve().parents[4]


def load_manifest(models_dir: Path) -> dict[str, Any]:
    path = models_dir / "manifest.json"
    if not path.exists():
        # Compose may mount models at /models; also try repo-relative
        alt = _repo_root() / "models" / "manifest.json"
        path = alt if alt.exists() else path
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def resolve_model_entry(model_id: str, models_dir: Path) -> dict[str, Any]:
    manifest = load_manifest(models_dir)
    for entry in manifest.get("models", []):
        if entry["id"] == model_id:
            return entry
    known = [m["id"] for m in manifest.get("models", [])]
    raise ValueError(f"Unknown model id {model_id!r}. Known: {known}")


class LlamaCppBackend:
    """In-process llama.cpp runtime (Metal when built with GGML_METAL and n_gpu_layers>0)."""

    backend_name = "llamacpp"

    def __init__(
        self,
        model_id: str | None = None,
        models_dir: str | Path | None = None,
        n_ctx: int | None = None,
        n_gpu_layers: int | None = None,
    ):
        self.model_id = model_id or settings.LLAMACPP_MODEL_ID
        self.models_dir = Path(models_dir or settings.LLAMACPP_MODELS_DIR)
        if not self.models_dir.is_absolute():
            self.models_dir = (_repo_root() / self.models_dir).resolve()

        self.n_ctx = n_ctx if n_ctx is not None else settings.LLAMACPP_N_CTX
        self.n_gpu_layers = (
            n_gpu_layers if n_gpu_layers is not None else settings.LLAMACPP_N_GPU_LAYERS
        )
        self._entry = resolve_model_entry(self.model_id, self.models_dir)
        self._model_path = self.models_dir / self._entry["filename"]
        self._llm = None

    @property
    def model_path(self) -> Path:
        return self._model_path

    def ensure_loaded(self):
        if self._llm is not None:
            return self._llm
        if not self._model_path.exists():
            raise FileNotFoundError(
                f"GGUF not found at {self._model_path}. "
                f"Run: python scripts/download_models.py --ids {self.model_id}"
            )
        try:
            from llama_cpp import Llama
        except ImportError as e:
            raise ImportError(
                "llama-cpp-python is not installed. On Apple Silicon with Metal:\n"
                '  CMAKE_ARGS="-DGGML_METAL=on" pip install llama-cpp-python\n'
                "See docs/INFERENCE_PLATFORM.md"
            ) from e

        chat_format = self._entry.get("chat_format") or settings.LLAMACPP_CHAT_FORMAT
        logger.info(
            "Loading GGUF %s (n_ctx=%s n_gpu_layers=%s chat_format=%s)",
            self._model_path.name,
            self.n_ctx,
            self.n_gpu_layers,
            chat_format,
        )
        t0 = time.perf_counter()
        self._llm = Llama(
            model_path=str(self._model_path),
            n_ctx=self.n_ctx,
            n_gpu_layers=self.n_gpu_layers,
            chat_format=chat_format,
            verbose=False,
        )
        logger.info("Model loaded in %.1f ms", (time.perf_counter() - t0) * 1000)
        return self._llm

    def generate(
        self,
        messages: list[ChatMessage],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.1,
    ) -> GenerationResult:
        llm = self.ensure_loaded()
        payload = [{"role": m.role, "content": m.content} for m in messages]
        t0 = time.perf_counter()
        out = llm.create_chat_completion(
            messages=payload,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000
        choice = out["choices"][0]["message"]["content"] or ""
        usage = out.get("usage") or {}
        return GenerationResult(
            text=choice,
            model_id=self.model_id,
            backend=self.backend_name,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            total_ms=elapsed_ms,
            extra={"quantization": self._entry.get("quantization")},
        )

    def unload(self):
        self._llm = None
