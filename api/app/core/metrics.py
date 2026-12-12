"""Basic event counters: how many times each endpoint was used, by status class.

Counts live in process memory and reset on restart, which is enough for a free-tier
deployment. Nothing personal is recorded: only the route template and a status class.
"""

from collections import Counter
from threading import Lock

_lock = Lock()
_counts: Counter[str] = Counter()
_COUNTED_PREFIXES = (
    "/auth/signup",
    "/auth/login",
    "/resumes",
    "/fit/",
    "/tracker",
    "/internships",
    "/account",
    "/onboarding",
)


def record(method: str, route: str, status_code: int) -> None:
    if method == "GET" and not route.startswith(("/internships", "/account")):
        return
    if not route.startswith(_COUNTED_PREFIXES):
        return
    with _lock:
        _counts[f"{method} {route} {status_code // 100}xx"] += 1


def snapshot() -> dict[str, int]:
    with _lock:
        return dict(sorted(_counts.items()))


def reset() -> None:
    with _lock:
        _counts.clear()
