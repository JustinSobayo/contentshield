# Local Inference — Goals

Architecture: [INFERENCE_PLATFORM.md](./INFERENCE_PLATFORM.md) (llama.cpp) · [LOCAL_INFERENCE_NOTES.md](./LOCAL_INFERENCE_NOTES.md).

**Local runtime = llama.cpp + pinned GGUF. Ollama is not part of this project.**

---

## Learning goals

1. Why local instead of a cloud API (privacy, cost, control).
2. Why llama.cpp (in-process / app-owned weights) beats requiring Ollama.
3. Metal on M2: host process + `GGML_METAL`; Docker ≠ GPU.
4. Pre-quantized GGUF (Q4 vs Q5) and how we benchmark them.
5. Task prompt on disk vs runtime KV/prefix reuse vs Redis response cache.

---

## Implementation checklist

- [x] Model manifest + download script
- [x] llama.cpp backend + `LLM_BACKEND=llamacpp`
- [x] Compliance system prompt file
- [x] `/analyze` wired to llama.cpp (optional `transcript` form field)
- [x] Ollama removed from config / compose
- [ ] Download Q4 (+ Q5 for compare) and run benchmarks
- [ ] Metal host run (`N_GPU_LAYERS=-1`)
- [ ] Whisper / progressive scan (next)

---

## Quick path

```bash
python scripts/download_models.py --ids llama3.2-8b-q4_k_m
cd backend && CMAKE_ARGS="-DGGML_METAL=on" pip install llama-cpp-python && pip install -r requirements.txt
export LLM_BACKEND=llamacpp LLAMACPP_MODELS_DIR=../models LLAMACPP_N_GPU_LAYERS=-1
uvicorn app.main:app --reload --port 8000
```
