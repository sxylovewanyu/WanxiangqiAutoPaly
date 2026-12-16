"""Small opt-in timing wrappers for the game's slow paths."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from wanxiangqi.paths import ROOT as PROJECT_ROOT
from functools import wraps
from typing import Any, Callable


TIMING_LOG_MODE = 1
_LOG_PATH = PROJECT_ROOT / "日志" / "运行输出.log"


def log_timing(message: str, *, path: Path = _LOG_PATH) -> None:
    """Route timing messages independently of normal console output."""
    mode = TIMING_LOG_MODE
    if mode & 1:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as log:
                log.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
        except OSError:
            pass
    if mode & 2:
        writer = getattr(sys.stdout, "write_console", None)
        if writer is not None:
            writer(message + "\n")
        else:
            print(message, flush=True)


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
                    log_timing(f"耗时[{label}]:{elapsed:.3f}秒")
        return wrapped
    return decorate


def time_methods(cls: type, methods: dict[str, str], *, threshold: float = 0.02) -> None:
    """Wrap selected class methods in place, preserving their public signatures."""
    for method_name, label in methods.items():
        method = getattr(cls, method_name, None)
        if callable(method):
            setattr(cls, method_name, timed(label, threshold=threshold)(method))
