import json
from app.core.security import get_redis_client
import logging

logger = logging.getLogger(__name__)

class RedisService:
    def __init__(self):
        try:
            self.client = get_redis_client()
            # Removed module-level ping to prevent startup delays
        except Exception:
            self.client = None
        self.ttl = 3600 * 24  # Cache for 24 hours
        self._cache_hits = 0
        self._cache_misses = 0

    def get_cached_analysis(self, key: str):
        if not self.client:
            self._cache_misses += 1
            return None
        try:
            data = self.client.get(key)
            if data:
                self._cache_hits += 1
                logger.info(f"Cache hit for key: {key}")
                return json.loads(data)
        except Exception as e:
            logger.error(f"Redis get error: {e}")
        self._cache_misses += 1
        return None

    def set_cached_analysis(self, key: str, data: dict):
        if not self.client:
            return
        try:
            self.client.setex(key, self.ttl, json.dumps(data))
        except Exception as e:
            logger.error(f"Redis set error: {e}")

    def get_cache_metrics(self):
        total = self._cache_hits + self._cache_misses
        hit_rate_pct = (100.0 * self._cache_hits / total) if total else 0.0
        return {
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "total_analyze_requests": total,
            "cache_hit_rate_percent": round(hit_rate_pct, 1),
            "estimated_api_cost_savings_percent": round(hit_rate_pct, 1),
        }

redis_service = RedisService()
