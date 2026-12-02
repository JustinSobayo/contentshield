#!/usr/bin/env python3
"""
Benchmark llama.cpp GGUF variants for Content Shield.

Compares:
  - quantization (e.g. Q4_K_M vs Q5_K_M)
  - cold load vs warm generate
  - full system prompt every call vs chat prefix reuse (system once)

Requires: llama-cpp-python (+ Metal build on Mac), models downloaded.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

USER_FIXTURE = (
    "Transcript of a 15-second video:\n"
    "Creator says: 'This energy drink changed my life, doctors hate this hack.'\n"
    "On-screen text: 'CURE FOR EVERYTHING'.\n"
    "Return the compliance JSON only."
)


def run_one(model_id: str, models_dir: Path, n_gpu_layers: int, mode: str, runs: int) -> dict:
    from app.services.llm.base import ChatMessage
    from app.services.llm.llamacpp_backend import LlamaCppBackend
    from app.services.prompt_loader import build_compliance_system_prompt

    system = build_compliance_system_prompt(
        platform="TikTok",
        policy_context="No medical misinformation or unverified health claims.",
    )

    backend = LlamaCppBackend(
        model_id=model_id,
        models_dir=models_dir,
        n_gpu_layers=n_gpu_layers,
    )

    t_load0 = time.perf_counter()
    backend.ensure_loaded()
    load_ms = (time.perf_counter() - t_load0) * 1000

    samples_ms: list[float] = []
    prompt_tokens: list[int] = []
    completion_tokens: list[int] = []

    if mode == "full_system_each":
        for _ in range(runs):
            result = backend.generate(
                [
                    ChatMessage(role="system", content=system),
                    ChatMessage(role="user", content=USER_FIXTURE),
                ],
                max_tokens=256,
            )
            samples_ms.append(result.total_ms or 0)
            if result.prompt_tokens is not None:
                prompt_tokens.append(result.prompt_tokens)
            if result.completion_tokens is not None:
                completion_tokens.append(result.completion_tokens)

    elif mode == "prefix_reuse":
        # First call establishes system+user; subsequent calls continue with short user turns.
        # Approximates progressive-scan chunks reusing the long task prompt prefix/KV.
        first = backend.generate(
            [
                ChatMessage(role="system", content=system),
                ChatMessage(role="user", content=USER_FIXTURE),
            ],
            max_tokens=128,
        )
        history = [
            ChatMessage(role="system", content=system),
            ChatMessage(role="user", content=USER_FIXTURE),
            ChatMessage(role="assistant", content=first.text),
        ]
        samples_ms.append(first.total_ms or 0)
        for i in range(1, runs):
            history.append(
                ChatMessage(
                    role="user",
                    content=f"Next 10s chunk #{i}: more health-cure claims. Update JSON only.",
                )
            )
            result = backend.generate(history, max_tokens=128)
            history.append(ChatMessage(role="assistant", content=result.text))
            samples_ms.append(result.total_ms or 0)
            if result.prompt_tokens is not None:
                prompt_tokens.append(result.prompt_tokens)
            if result.completion_tokens is not None:
                completion_tokens.append(result.completion_tokens)
    else:
        raise ValueError(f"Unknown mode {mode}")

    backend.unload()

    def avg(xs: list[float | int]) -> float | None:
        return round(statistics.mean(xs), 2) if xs else None

    return {
        "model_id": model_id,
        "mode": mode,
        "n_gpu_layers": n_gpu_layers,
        "load_ms": round(load_ms, 2),
        "runs": runs,
        "generate_ms_mean": avg(samples_ms),
        "generate_ms_stdev": round(statistics.stdev(samples_ms), 2) if len(samples_ms) > 1 else 0.0,
        "generate_ms_min": round(min(samples_ms), 2) if samples_ms else None,
        "generate_ms_max": round(max(samples_ms), 2) if samples_ms else None,
        "prompt_tokens_mean": avg(prompt_tokens),
        "completion_tokens_mean": avg(completion_tokens),
        "samples_ms": [round(x, 2) for x in samples_ms],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ids",
        default="llama3.2-8b-q4_k_m,llama3.2-8b-q5_k_m",
        help="Comma-separated manifest ids to compare",
    )
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models")
    parser.add_argument("--n-gpu-layers", type=int, default=-1)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument(
        "--modes",
        default="full_system_each,prefix_reuse",
        help="Comma-separated: full_system_each,prefix_reuse",
    )
    parser.add_argument("--out", type=Path, default=ROOT / "benchmarks" / "latest.json")
    args = parser.parse_args()

    ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    modes = [x.strip() for x in args.modes.split(",") if x.strip()]
    results = []
    for mid in ids:
        for mode in modes:
            print(f"=== {mid} / {mode} ===")
            try:
                row = run_one(mid, args.models_dir, args.n_gpu_layers, mode, args.runs)
                results.append(row)
                print(json.dumps(row, indent=2))
            except Exception as e:
                err = {"model_id": mid, "mode": mode, "error": str(e)}
                results.append(err)
                print(f"ERROR: {e}", file=sys.stderr)

    payload = {
        "benchmark": "contentshield_llamacpp",
        "models_dir": str(args.models_dir),
        "results": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nWrote {args.out}")
    return 0 if all("error" not in r for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
