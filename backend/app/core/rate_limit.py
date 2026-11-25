"""Fixed-window rate limiting for the OTP endpoints (production hardening,
docs/BUILD_ORDER.md Milestone 4).

Before a real SMS provider is wired up, an unlimited /auth/otp/request is
just noise. Once one is, it's a direct cost (and harassment) vector: nothing
stops a script from spamming OTP codes to arbitrary phone numbers. Likewise,
/auth/otp/verify with no attempt cap lets a 6-digit code be brute-forced
inside its 5-minute lifetime given enough request throughput.

Uses the same Redis instance already running as the Celery broker — not a
new piece of infrastructure, just a second use of one we already depend on.
Fixed-window (INCR + EXPIRE) rather than a sliding-window or token-bucket
algorithm: at this traffic scale the boundary imprecision a fixed window
allows doesn't matter, and the simpler implementation is one line of Redis
logic instead of a library dependency.
"""

import logging

import redis
from fastapi import HTTPException, status

from app.core.config import settings

logger = logging.getLogger(__name__)

_redis_client: redis.Redis | None = None


def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


def enforce_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    try:
        client = get_redis_client()
        count = client.incr(key)
        if count == 1:
            client.expire(key, window_seconds)
    except redis.RedisError as exc:
        # Redis being unreachable shouldn't take down the OTP flow entirely —
        # fail open rather than surface an unhandled 500 to the caller.
        logger.error("Rate limiter Redis call failed, failing open: %s", exc)
        return
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait and try again.",
        )
