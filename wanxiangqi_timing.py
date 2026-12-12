"""Small opt-in timing wrappers for the game's slow paths."""

from __future__ import annotations

import time
from functools import wraps
from typing import Any, Callable


def timed(label: str, *, threshold: float = 0.02) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Print the duration of an operation when it exceeds ``threshold``."""
    def decorate(function: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(function)
        def wrapped(*args: Any, **kwargs: Any) -> Any:
            started = time.perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                elapsed = time.perf_counter() - started
                if elapsed >= threshold:
                    print(f"耗时[{label}]:{elapsed:.3f}秒", flush=True)
        return wrapped
    return decorate


def time_methods(cls: type, methods: dict[str, str], *, threshold: float = 0.02) -> None:
    """Wrap selected class methods in place, preserving their public signatures."""
    for method_name, label in methods.items():
        method = getattr(cls, method_name, None)
        if callable(method):
            setattr(cls, method_name, timed(label, threshold=threshold)(method))
