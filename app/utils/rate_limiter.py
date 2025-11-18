"""
Rate limiting utility for controlling API request rates

Implements token bucket algorithm for rate limiting to prevent
exceeding API quotas and avoiding rate limit errors.
"""
import asyncio
import time
from typing import Optional
from .logger import get_logger

logger = get_logger(__name__)


class RateLimiter:
    """
    Token bucket rate limiter for controlling request rates.

    The token bucket algorithm allows for burst traffic while maintaining
    an average rate limit over time.

    Usage:
        rate_limiter = RateLimiter(calls=100, period=60)  # 100 calls per minute

        async def make_request():
            await rate_limiter.acquire()
            return await api_call()
    """

    def __init__(self, calls: int, period: int):
        """
        Initialize rate limiter.

        Args:
            calls: Number of calls allowed per period
            period: Time period in seconds
        """
        self.calls = calls
        self.period = period
        self.tokens = calls
        self.last_update = time.time()
        self._lock = asyncio.Lock()

        logger.info(
            f"RateLimiter initialized: {calls} calls per {period}s",
            extra={"calls": calls, "period": period},
        )

    async def acquire(self, tokens: int = 1) -> None:
        """
        Acquire tokens from the bucket (blocks if not enough tokens).

        Args:
            tokens: Number of tokens to acquire (default: 1)
        """
        async with self._lock:
            while tokens > self.tokens:
                # Calculate how long to wait
                wait_time = self._calculate_wait_time(tokens)

                if wait_time > 0:
                    logger.debug(
                        f"Rate limit reached, waiting {wait_time:.2f}s",
                        extra={"wait_time": wait_time, "tokens_needed": tokens},
                    )
                    await asyncio.sleep(wait_time)

                # Refill tokens
                self._refill()

            # Consume tokens
            self.tokens -= tokens
            logger.debug(
                f"Acquired {tokens} token(s), {self.tokens:.2f} remaining",
                extra={"tokens_acquired": tokens, "tokens_remaining": self.tokens},
            )

    def _refill(self) -> None:
        """Refill tokens based on elapsed time"""
        now = time.time()
        elapsed = now - self.last_update

        # Calculate tokens to add based on elapsed time
        tokens_to_add = elapsed * (self.calls / self.period)

        self.tokens = min(self.calls, self.tokens + tokens_to_add)
        self.last_update = now

    def _calculate_wait_time(self, tokens_needed: int) -> float:
        """
        Calculate how long to wait for tokens to be available.

        Args:
            tokens_needed: Number of tokens needed

        Returns:
            Wait time in seconds
        """
        self._refill()

        if tokens_needed <= self.tokens:
            return 0

        # Calculate time needed to get enough tokens
        tokens_deficit = tokens_needed - self.tokens
        wait_time = tokens_deficit * (self.period / self.calls)

        return wait_time

    async def try_acquire(self, tokens: int = 1) -> bool:
        """
        Try to acquire tokens without blocking.

        Args:
            tokens: Number of tokens to acquire

        Returns:
            True if tokens were acquired, False otherwise
        """
        async with self._lock:
            self._refill()

            if tokens <= self.tokens:
                self.tokens -= tokens
                return True

            return False

    def get_available_tokens(self) -> float:
        """
        Get number of available tokens.

        Returns:
            Number of available tokens
        """
        self._refill()
        return self.tokens

    def reset(self) -> None:
        """Reset the rate limiter to full capacity"""
        with self._lock:
            self.tokens = self.calls
            self.last_update = time.time()
            logger.info("Rate limiter reset")


class SyncRateLimiter:
    """
    Synchronous version of RateLimiter for non-async code.

    Usage:
        rate_limiter = SyncRateLimiter(calls=100, period=60)

        def make_request():
            rate_limiter.acquire()
            return api_call()
    """

    def __init__(self, calls: int, period: int):
        """
        Initialize rate limiter.

        Args:
            calls: Number of calls allowed per period
            period: Time period in seconds
        """
        self.calls = calls
        self.period = period
        self.tokens = calls
        self.last_update = time.time()

    def acquire(self, tokens: int = 1) -> None:
        """
        Acquire tokens from the bucket (blocks if not enough tokens).

        Args:
            tokens: Number of tokens to acquire
        """
        while tokens > self.tokens:
            wait_time = self._calculate_wait_time(tokens)

            if wait_time > 0:
                logger.debug(f"Rate limit reached, waiting {wait_time:.2f}s")
                time.sleep(wait_time)

            self._refill()

        self.tokens -= tokens

    def _refill(self) -> None:
        """Refill tokens based on elapsed time"""
        now = time.time()
        elapsed = now - self.last_update

        tokens_to_add = elapsed * (self.calls / self.period)

        self.tokens = min(self.calls, self.tokens + tokens_to_add)
        self.last_update = now

    def _calculate_wait_time(self, tokens_needed: int) -> float:
        """Calculate wait time for tokens"""
        self._refill()

        if tokens_needed <= self.tokens:
            return 0

        tokens_deficit = tokens_needed - self.tokens
        wait_time = tokens_deficit * (self.period / self.calls)

        return wait_time

    def try_acquire(self, tokens: int = 1) -> bool:
        """Try to acquire tokens without blocking"""
        self._refill()

        if tokens <= self.tokens:
            self.tokens -= tokens
            return True

        return False


class MultiRateLimiter:
    """
    Manage multiple rate limiters for different rate limits.

    Useful when an API has multiple rate limits (e.g., per second, per minute, per day).

    Usage:
        limiter = MultiRateLimiter([
            RateLimiter(calls=10, period=1),    # 10 per second
            RateLimiter(calls=100, period=60),  # 100 per minute
        ])

        async def make_request():
            await limiter.acquire()
            return await api_call()
    """

    def __init__(self, limiters: list[RateLimiter]):
        """
        Initialize with multiple rate limiters.

        Args:
            limiters: List of RateLimiter instances
        """
        self.limiters = limiters

    async def acquire(self, tokens: int = 1) -> None:
        """Acquire tokens from all rate limiters"""
        for limiter in self.limiters:
            await limiter.acquire(tokens)

    async def try_acquire(self, tokens: int = 1) -> bool:
        """Try to acquire tokens from all rate limiters"""
        for limiter in self.limiters:
            if not await limiter.try_acquire(tokens):
                return False
        return True
