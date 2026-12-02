# Inference Platform (Industry Path)

Content Shield local inference:

1. **Pinned, pre-quantized GGUF artifacts** (`models/manifest.json`)
2. **llama.cpp** via `llama-cpp-python` (Metal on Apple Silicon when the API runs on the host)
3. **Stable backend switch:** `LLM_BACKEND=llamacpp` (default) or `gemini` (optional cloud multimodal)
4. **Benchmarks** comparing quantizations and prompt/prefix reuse

**Ollama is not used.** Users do not install a separate LLM runtime.

See also: [LOCAL_INFERENCE_NOTES.md](./LOCAL_INFERENCE_NOTES.md)

---

## Why llama.cpp

| Concern | Approach |
|---------|----------|
| No third-party LLM app | App loads GGUF from `models/` |
| Pre-quantized weights | Q4_K_M (default) / Q5_K_M (benchmark) from Hugging Face |
| Apple Silicon | `GGML_METAL=on`; `n_gpu_layers=-1` on host |
| Versioning | Manifest id + URL (+ sha256 when filled) |
| Observability | `scripts/benchmark_inference.py` |

---

## Layout

```text
models/
  manifest.json
  *.gguf                 # gitignored; download script
backend/app/
  prompts/compliance_system.txt
  services/llm/
    base.py
    llamacpp_backend.py
    factory.py
scripts/
  download_models.py
  benchmark_inference.py
```

---

## Mac M2 (Metal) — recommended run

Docker Desktop does **not** expose Metal. For GPU:

```bash
python scripts/download_models.py --ids llama3.2-8b-q4_k_m,llama3.2-8b-q5_k_m

cd backend
python -m venv .venv && source .venv/bin/activate
CMAKE_ARGS="-DGGML_METAL=on" pip install llama-cpp-python
pip install -r requirements.txt

docker compose up redis -d
export LLM_BACKEND=llamacpp
export LLAMACPP_MODEL_ID=llama3.2-8b-q4_k_m
export LLAMACPP_MODELS_DIR="$(pwd)/../models"
export LLAMACPP_N_GPU_LAYERS=-1
uvicorn app.main:app --reload --port 8000
```

Compose `backend` uses `LLAMACPP_N_GPU_LAYERS=0` (CPU inside Docker).

---

## Analyze API

- Default `LLM_BACKEND=llamacpp`: system prompt from file + RAG context + optional `transcript` form field.
- Optional `LLM_BACKEND=gemini`: cloud multimodal video (requires `GEMINI_API_KEY`).

```bash
curl -X POST http://localhost:8000/analyze \
  -F "file=@sample.mp4" \
  -F "platform=TikTok" \
  -F "transcript=Creator promotes unverified medical cures on screen."
```

---

## Benchmarks

```bash
python scripts/benchmark_inference.py \
  --ids llama3.2-8b-q4_k_m,llama3.2-8b-q5_k_m \
  --out benchmarks/latest.json
```

---

## Config

| Env | Default | Meaning |
|-----|---------|---------|
| `LLM_BACKEND` | `llamacpp` | `llamacpp` \| `gemini` |
| `LLAMACPP_MODEL_ID` | `llama3.2-8b-q4_k_m` | Manifest id |
| `LLAMACPP_MODELS_DIR` | `models/` | GGUF directory |
| `LLAMACPP_N_CTX` | `8192` | Context |
| `LLAMACPP_N_GPU_LAYERS` | `-1` | `-1` Metal/GPU; `0` CPU |
| `LLAMACPP_CHAT_FORMAT` | `llama-3` | Chat template |

---

## Decision

| Date | Decision |
|------|----------|
| 2026-11-28 | Local runtime = **llama.cpp only** (no Ollama) |
| 2026-11-28 | Pre-quantized GGUF + benchmark Q4 vs Q5 |
