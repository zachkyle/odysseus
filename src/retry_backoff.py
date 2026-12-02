"""Bounded exponential backoff with jitter for retry loops.

Jitter prevents many clients that failed at the same time from retrying in
lockstep. The RNG is injectable so tests can assert exact delays.
"""

import random


def jittered_delay(attempt, base, cap=None, rng=None, jitter=0.25):
    """Return the delay in seconds before the next retry.

    ``attempt`` is one-based. ``jitter`` is a fractional range around the
    exponential delay, so 0.25 means +/-25 percent.
    """
    if attempt <= 0:
        return 0.0
    chooser = random.random if rng is None else rng
    delay = float(base) * (2 ** (int(attempt) - 1))
    factor = 1.0 + float(jitter) * (2.0 * chooser() - 1.0)
    result = max(0.0, delay * factor)
    if cap is not None:
        result = min(result, float(cap))
    return result
