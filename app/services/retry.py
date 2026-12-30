def retry_delay(attempt: int, base: int, cap: int = 900) -> int:
    """Exponential backoff in seconds: attempt 1 -> base, 2 -> 2*base, 3 -> 4*base ... capped."""
    attempt = max(1, attempt)
    return int(min(cap, base * (2 ** (attempt - 1))))
