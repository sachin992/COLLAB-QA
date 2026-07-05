import asyncio
from collections.abc import Awaitable, Callable


async def with_exponential_backoff(
    operation: Callable[[], Awaitable[dict]],
    max_retries: int = 3,
    base_delay_seconds: float = 1.0,
) -> dict:
    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            return await operation()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt == max_retries - 1:
                break
            await asyncio.sleep(base_delay_seconds * (2**attempt))

    raise RuntimeError(f"Operation failed after {max_retries} retries: {last_error}")
