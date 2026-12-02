# Local Inference — Architecture & Thinking Notes

Living notes for Content Shield on Apple Silicon (M2). Use this to organize decisions before/while implementing.

Related: [LOCAL_INFERENCE_TODAY.md](./LOCAL_INFERENCE_TODAY.md)

---

## 1. Hardware & model sizing (M2)

### Does Llama 3.2 8B need ≥16 GB VRAM?

**Only at full / high precision — not for a typical Q4 GGUF.**

| Precision | Approx. weight memory | Fits M2 16 GB unified? |
|-----------|------------------------|-------------------------|
| FP16 / BF16 | ~16 GB weights alone | Very tight / often no (OS + KV + activations) |
| Q8_0 | ~8–9 GB | Usually yes, less headroom |
| **Q4_K_M (our default GGUF)** | **~4.5–5.5 GB** | **Yes — this is the realistic baseline** |

- Mac uses **unified memory**, not a separate NVIDIA-style VRAM pool.
- We download pinned GGUFs into `models/` via `scripts/download_models.py` (llama.cpp loads them directly).
- **Interview line:** “8B ≈ 16 GB in FP16; we run Q4_K_M GGUF via llama.cpp so weights are ~5 GB and leave room for KV cache and the OS on 16 GB unified memory.”

### Baseline model

- **Default:** `llama3.2-8b-q4_k_m` from `models/manifest.json`
- **Benchmark compare:** `llama3.2-8b-q5_k_m`

---

## 2. Metal GPU: why the API runs on the host for GPU

| Placement | Metal / GPU on M2? | Notes |
|-----------|--------------------|--------|
| **llama.cpp in host Python** (`GGML_METAL=on`) | **Yes** | Recommended for benchmarks / latency. |
| llama.cpp inside Docker Desktop | Effectively **CPU** | Set `LLAMACPP_N_GPU_LAYERS=0` in Compose. |

**Compose role:** `redis` (+ optional CPU `backend` / `frontend`). For Metal, run uvicorn on the Mac host against `./models/*.gguf`.

---

## 3. LangChain — useful here or not?

| If you want… | LangChain? |
|--------------|------------|
| Agent picks tools (`next_segment`, `zoom`) | Optional; other project already covers depth |
| Progressive scan + early exit | **No** — deterministic loop in FastAPI is enough |
| Embed similarity classification | **No** — Chroma/cosine + thin Python |
| Lower dependencies / clearer latency | **Skip LangChain in this repo** |

**Decision (current):** no LangChain here. Avoids VLM+LLM+framework stack. Orchestration = our pipeline.

---

## 4. Architecture options (one generative model or none)

Goal: avoid pulling **both** a VLM and a separate chat LLM for every video.

### Option A — Whisper + text LLM (generative)

```text
video → Whisper (segmented) → transcript chunks
      → [system task prompt + policy RAG + chunk]
      → Llama 3.2 8B → JSON risk
      → early exit if High
```

- One LLM. No VLM.
- Weak on silent visual-only violations.

### Option B — Embedding similarity classifier (no LLM for classify)

```text
video → Whisper (and/or OCR / frame captions later)
      → embed transcript / chunk (local embed model, e.g. nomic-embed-text)
      → cosine similarity vs embedded policy rules + labeled violation exemplars in Chroma
      → score → Low / Medium / High (+ nearest policy cites)
```

| Pros | Cons |
|------|------|
| Fast, cheap, small memory vs 8B | Weak on novel / nuanced cases |
| No JSON generation failures | Explanations are “nearest neighbors,” not free-form reasoning |
| Natural fit with existing Chroma | Need good exemplar set and thresholds |
| Great on-device / AML story | May still want LLM only for appeals / hard cases later |

**Hybrid (practical):** embed similarity as **first gate**; escalate to Llama 8B only if score is in a gray band. Still usually one embed model loaded; LLM warm only on escalate.

### Option C — Single VLM on keyframes

One vision model judges frames (+ optional transcript in the same prompt). No second LLM. Heavier download; skip until A/B are measured.

### Current lean for baseline

1. **Baseline latency:** Llama 3.2 8B + **fixed task system prompt** + transcript/fixture (or Whisper later).  
2. **Parallel experiment track:** embed-similarity path for classification (Option B).  
3. Progressive windows + early exit on top of either path.

---

## 5. “Store the task prompt in KV cache” — precise meaning

Two different things people mix up:

| Thing | What it is | Where it lives |
|-------|------------|----------------|
| **Task prompt file** | The moderation system instructions (formerly Gemini prompt) | Repo, e.g. `backend/app/prompts/compliance_system.txt` |
| **Transformer KV cache** | Keys/Values for tokens already processed in a generation / session | Inside llama.cpp while the model is loaded |
| **Redis response cache** | Full analyze JSON for content hash | Redis — skips inference entirely |

**Storing the prompt in git ≠ putting it in the KV cache.**

What we *can* do for KV / prefill optimization with llama.cpp:

1. Keep the `Llama` instance warm in-process (singleton via `get_llm_backend()`).  
2. Reuse a **chat history** where the **system message is the long task prompt** once, then send only new user chunks — prefix/KV behavior within that conversation.  
3. Benchmark **full system each call** vs **prefix_reuse** (`scripts/benchmark_inference.py`).  
4. Separately benchmark Redis hit (no model).

**Benchmark plan (write numbers here later):**

| Run | Setup | Measure |
|-----|--------|---------|
| B0 | Cold model load + full system + short user | TTFT / total ms |
| B1 | Warm model, new chat, full system + short user each time | total ms (prefill every time) |
| B2 | Warm model, **one** chat: system once, N user chunks | ms per chunk after first |
| B3 | Redis cache hit | ms (should be << B2) |
| B4 (optional) | Embed-only classify, no LLM | ms |

Hypothesis: **B2 < B1** for multi-chunk progressive scan if prefix KV is reused; **B3** wins on duplicate videos.

---

## 6. Target system sketch (host llama.cpp + Metal)

```text
                    Metal (M2)
                 ┌──────────────────┐
                 │ host uvicorn     │
                 │ llama-cpp-python │
                 │ models/*.gguf    │
                 └────────▲─────────┘
                          │
┌───────────┐    ┌────────┴────────┐    ┌───────┐
│ frontend  │───▶│  FastAPI        │───▶│ Redis │
│   :8080   │    │  prompts/*      │    │ cache │
└───────────┘    │  Chroma (RAG)   │    └───────┘
                 └─────────────────┘
```

**Flow (baseline generative):**

1. Upload → hash → Redis hit? return.  
2. Load **task prompt** from file (stable string).  
3. Build user payload: transcript (+ later Whisper) + optional RAG policy snippets.  
4. Call llama.cpp chat (system = task prompt).  
5. Parse JSON → `AnalyzeResponse`; store Redis.

**Flow (embed classify experiment):**

1–2 same (hash / Redis).  
3. Embed query text; knn vs policy/exemplar collection.  
4. Map similarity → risk; cite top matches.  
5. Optional escalate to Llama if gray zone.

---

## 7. What Compose owns vs what you own on the Mac

**You (host):**

```bash
python scripts/download_models.py --ids llama3.2-8b-q4_k_m,llama3.2-8b-q5_k_m
CMAKE_ARGS="-DGGML_METAL=on" pip install llama-cpp-python
python scripts/benchmark_inference.py
```

**Compose:** `redis` (+ CPU `backend` / `frontend`) with `LLM_BACKEND=llamacpp` and `LLAMACPP_MODELS_DIR=/models`.

---

## 8. Decision log (update as you go)

| Date | Decision | Why |
|------|----------|-----|
| 2026-11-28 | **Primary runtime = llama.cpp** + pinned GGUF | Industry local path; **no Ollama** |
| 2026-11-28 | Pre-quantized Q4_K_M (default) + Q5_K_M (benchmark) | Compare latency/quality |
| 2026-11-28 | Metal = host API + `GGML_METAL`; Docker backend = CPU | Docker Desktop ≠ Metal |
| 2026-11-27 | No LangChain in this repo for v1 | Deps; pipeline enough; agents elsewhere |
| 2026-11-27 | Task prompt → **file on disk**; prefix reuse benchmarked | Clarify prompt storage vs KV |
| TBD | Embed-similarity vs LLM-first for classify | Compare latency/quality on same fixtures |
| TBD | Whisper / progressive scan | After baseline benchmarks |

---

## 9. Open questions

- M2 RAM size (8 / 16 / 24)? Affects whether 8B Q4 + browser + Docker is comfortable.  
- First ship: generative baseline only, or embed classifier stub in parallel?  
- Progressive segment early-exit in v1 or after single-shot baseline?

---

## 10. Next build steps (ordered)

1. ~~llama.cpp platform scaffold + manifest + download/benchmark scripts~~  
2. `CMAKE_ARGS="-DGGML_METAL=on" pip install llama-cpp-python` on host  
3. `python scripts/download_models.py --ids llama3.2-8b-q4_k_m,llama3.2-8b-q5_k_m`  
4. Run `python scripts/benchmark_inference.py` → paste into §5 / `benchmarks/latest.json`  
5. Wire `/analyze` text path to `get_llm_backend()` + `build_compliance_system_prompt`  
6. Fixture transcript analyze path (TDD)  
7. Optional: local embed similarity classify prototype
