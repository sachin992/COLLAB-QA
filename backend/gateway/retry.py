import asyncio
from collections.abc import Awaitable, Callable

import httpx


def _default_should_retry(exc: Exception) -> bool:
    # Retry only transient transport/server failures.
    if isinstance(exc, httpx.TimeoutException | httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code if exc.response is not None else 0
        return status == 429 or status >= 500
    return False


async def with_exponential_backoff(
    operation: Callable[[], Awaitable[dict]],
    max_retries: int = 3,
    base_delay_seconds: float = 1.0,
    should_retry: Callable[[Exception], bool] | None = None,
) -> dict:
    retry_predicate = should_retry or _default_should_retry
    last_error: Exception | None = None
    attempts_made = 0
    for attempt in range(max_retries):
        try:
            return await operation()
        except Exception as exc:  # noqa: BLE001
            attempts_made = attempt + 1
            if not retry_predicate(exc):
                raise exc
            last_error = exc
            if attempt == max_retries - 1:
                break
            await asyncio.sleep(base_delay_seconds * (2**attempt))

    raise RuntimeError(f"Operation failed after {attempts_made} attempt(s): {last_error}")
