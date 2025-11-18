"""
Retry decorator with exponential backoff for handling transient failures

Provides decorators for both synchronous and asynchronous functions
to automatically retry failed operations with configurable backoff.
"""
import asyncio
import functools
import time
from typing import Callable, Tuple, Type, Union
from .logger import get_logger

logger = get_logger(__name__)


def retry(
    max_attempts: int = 3,
    backoff: float = 2.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    on_retry: Callable = None,
):
    """
    Decorator for retrying a function with exponential backoff.

    Args:
        max_attempts: Maximum number of retry attempts
        backoff: Backoff multiplier (delay = backoff ^ attempt)
        exceptions: Tuple of exception types to catch and retry
        on_retry: Optional callback function called on each retry

    Usage:
        @retry(max_attempts=3, backoff=2.0, exceptions=(requests.RequestException,))
        def fetch_data():
            return requests.get("https://api.example.com")

    Returns:
        Decorated function that implements retry logic
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            """Wrapper for synchronous functions"""
            last_exception = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(
                            f"{func.__name__} failed after {max_attempts} attempts: {e}",
                            extra={
                                "function": func.__name__,
                                "attempts": max_attempts,
                                "error": str(e),
                            },
                        )
                        raise

                    # Calculate delay with exponential backoff
                    delay = backoff ** attempt

                    logger.warning(
                        f"{func.__name__} failed (attempt {attempt}/{max_attempts}), "
                        f"retrying in {delay:.1f}s: {e}",
                        extra={
                            "function": func.__name__,
                            "attempt": attempt,
                            "max_attempts": max_attempts,
                            "delay": delay,
                            "error": str(e),
                        },
                    )

                    # Call retry callback if provided
                    if on_retry:
                        on_retry(attempt, delay, e)

                    time.sleep(delay)

            # Should never reach here, but just in case
            raise last_exception

        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            """Wrapper for asynchronous functions"""
            last_exception = None

            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(
                            f"{func.__name__} failed after {max_attempts} attempts: {e}",
                            extra={
                                "function": func.__name__,
                                "attempts": max_attempts,
                                "error": str(e),
                            },
                        )
                        raise

                    # Calculate delay with exponential backoff
                    delay = backoff ** attempt

                    logger.warning(
                        f"{func.__name__} failed (attempt {attempt}/{max_attempts}), "
                        f"retrying in {delay:.1f}s: {e}",
                        extra={
                            "function": func.__name__,
                            "attempt": attempt,
                            "max_attempts": max_attempts,
                            "delay": delay,
                            "error": str(e),
                        },
                    )

                    # Call retry callback if provided
                    if on_retry:
                        on_retry(attempt, delay, e)

                    await asyncio.sleep(delay)

            # Should never reach here, but just in case
            raise last_exception

        # Return appropriate wrapper based on function type
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


def retry_on_exception(
    exception_type: Type[Exception],
    max_attempts: int = 3,
    backoff: float = 2.0,
):
    """
    Simplified retry decorator for a specific exception type.

    Args:
        exception_type: Exception type to catch and retry
        max_attempts: Maximum number of retry attempts
        backoff: Backoff multiplier

    Usage:
        @retry_on_exception(requests.RequestException, max_attempts=3)
        def fetch_data():
            return requests.get("https://api.example.com")
    """
    return retry(max_attempts=max_attempts, backoff=backoff, exceptions=(exception_type,))


class RetryContext:
    """
    Context manager for retry logic.

    Usage:
        retry_ctx = RetryContext(max_attempts=3, backoff=2.0)
        for attempt in retry_ctx:
            try:
                result = risky_operation()
                break
            except Exception as e:
                retry_ctx.handle_exception(e)
    """

    def __init__(
        self,
        max_attempts: int = 3,
        backoff: float = 2.0,
        exceptions: Tuple[Type[Exception], ...] = (Exception,),
    ):
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.exceptions = exceptions
        self.attempt = 0
        self.last_exception = None

    def __iter__(self):
        return self

    def __next__(self) -> int:
        self.attempt += 1
        if self.attempt > self.max_attempts:
            if self.last_exception:
                raise self.last_exception
            raise StopIteration
        return self.attempt

    def handle_exception(self, exception: Exception):
        """Handle an exception during retry"""
        if not isinstance(exception, self.exceptions):
            raise exception

        self.last_exception = exception

        if self.attempt < self.max_attempts:
            delay = self.backoff ** self.attempt
            logger.warning(
                f"Retry attempt {self.attempt}/{self.max_attempts}, "
                f"waiting {delay:.1f}s: {exception}"
            )
            time.sleep(delay)
        else:
            raise exception
