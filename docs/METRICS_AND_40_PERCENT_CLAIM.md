# Proving the “~40% throughput and cost optimization” claim

Content Shield reduces API cost and improves throughput using **caching**, **rate limiting**, and **persistent storage**. This doc describes how to back the “~40%” claim with data.

## What we measure

- **Cache**: Redis caches analysis results by `platform` + content hash. A cache hit avoids calling Gemini.
- **Rate limiting**: Caps concurrent load and duplicate bursts (reduces redundant calls).
- **Persistent storage**: ChromaDB stores policy embeddings once; RAG runs without re-embedding on every request.

The main metric we expose is **cache hit rate**, which directly corresponds to **API cost and throughput savings** (each hit is one Gemini call avoided).

## Getting the numbers

### 1. Cache and cost metrics (live)

Call the metrics endpoint:

```bash
curl -s https://YOUR_API_URL/metrics
```

Example response:

```json
{
  "cache_hits": 42,
  "cache_misses": 58,
  "total_analyze_requests": 100,
  "cache_hit_rate_percent": 42.0,
  "estimated_api_cost_savings_percent": 42.0
}
```

- **cache_hit_rate_percent** = `100 * cache_hits / total_analyze_requests`
- **estimated_api_cost_savings_percent** ≈ cache hit rate, because each hit avoids one Gemini API call.

Counters are in-memory and reset on deploy. For a stable “40%” claim, use a period when traffic is representative (e.g. after a few days or a fixed number of requests).

### 2. How to report “~40%”

- **Cost**:  
  - “We see a **cache hit rate of X%**, so we avoid **X%** of Gemini API calls compared to running every analysis through the API.”  
  - If X is around 40, you can say: “Optimized API costs by ~40% through caching.”

- **Throughput**:  
  - Cached responses are served from Redis (much faster than Gemini).  
  - So “~40% of requests are served from cache” implies “~40% of traffic has higher throughput and lower latency.”

- **Rate limiting**:  
  - Reduces duplicate or abusive traffic, which would otherwise increase cost and load.  
  - You can describe it as: “Rate limiting and caching together reduce redundant API usage and improve effective throughput by ~40%.”

### 3. Making the 40% claim defensible

1. **Run with real usage**  
   After deploy, let traffic run (e.g. 100+ analyze requests) so cache has a chance to warm.

2. **Record metrics**  
   Periodically call `GET /metrics` and store:
   - `cache_hits`, `cache_misses`, `total_analyze_requests`, `cache_hit_rate_percent`.

3. **Use a representative window**  
   Report the hit rate (and thus “~40%”) for a stated period, e.g. “Over the last 7 days, cache hit rate was 38%” or “Over 500 requests, cache hit rate was 42%.”

4. **Optional: A/B comparison**  
   If you have logs or estimates of “requests without cache” vs “with cache,” you can compare:
   - Cost without cache: `total_requests * cost_per_gemini_call`
   - Cost with cache: `cache_misses * cost_per_gemini_call`  
   Savings = `cache_hits * cost_per_gemini_call` → savings % = cache hit rate.

## Formula summary

- **Cache hit rate** = `cache_hits / (cache_hits + cache_misses)` (also in `GET /metrics` as `cache_hit_rate_percent`).
- **Estimated cost savings** ≈ cache hit rate (same as above).
- **“~40%”** = use the measured cache hit rate when it’s in the 35–45% range (or your actual number), and state the time window or request count.

## Optional: persisting metrics

For long-term proof (e.g. for stakeholders or resumes):

- Log or export `/metrics` to a spreadsheet or DB (e.g. daily).
- Or add a small job that appends a row: date, `cache_hits`, `cache_misses`, `cache_hit_rate_percent`.

That gives you a clear, auditable basis for “Optimized throughput and costs by ~40% through caching, rate limiting, and persistent storage.”
