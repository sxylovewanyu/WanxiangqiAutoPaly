"""Small opt-in timing wrappers for the game's slow paths."""

from __future__ import annotations

import sys
import re
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import count
from threading import local
import time
from pathlib import Path
from wanxiangqi.paths import ROOT as PROJECT_ROOT
from functools import wraps
from typing import Any, Callable


TIMING_LOG_MODE = 1
_LOG_PATH = PROJECT_ROOT / "日志" / "运行输出.log"


_ACTION_IDS = count(1)
_LOCAL = local()
_WAIT_MARKERS = ("等待", "待确认", "否决", "跳过", "取消", "未确认", "未识别", "未处理")
# Existing low-level wrappers already report these spans, including dispatch and native input.
_LEGACY_STAGE = re.compile(r"^(耗时\[[^\]]+\]|动作执行耗时\[[^\]]+\]|动作接口耗时):.*?([0-9]+(?:\.[0-9]+)?)秒$")


@dataclass
class _ActionTrace:
    action_id: int
    stages: dict[str, float] = field(default_factory=dict)
    outcome: str = "未返回"

    def result(self, value: Any) -> Any:
        self.outcome = ("跳过/未执行" if value is False else
                        "已返回成功" if value is True else "已返回")
        return value


@dataclass
class _TraceState:
    active: _ActionTrace | None = None
    previous: tuple[int, float] | None = None
    frame: Any = None
    frame_scene: str = "未知"
    frame_round: Any = None
    frame_duration: float = 0.0
    frame_at: float | None = None
    frame_captured_at: float | None = None
    capture_total: float = 0.0
    capture_count: int = 0
    waits: Counter[str] = field(default_factory=Counter)


def _trace_state() -> _TraceState:
    if not hasattr(_LOCAL, "trace"):
        _LOCAL.trace = _TraceState()
    return _LOCAL.trace


def note_frame(frame: Any, elapsed_s: float) -> None:
    """Measure each frame obtained by the main loop, not action-side screenshot checks."""
    if not TIMING_LOG_MODE:
        return
    state = _trace_state()
    # Store the identity, not an image-bearing frame; the main loop owns frame lifetime.
    state.frame = id(frame)
    state.frame_scene = str(getattr(frame, "state", "未知"))
    state.frame_round = getattr(frame, "round", None)
    state.frame_duration = elapsed_s
    state.frame_at = time.perf_counter()
    state.frame_captured_at = getattr(frame, "captured_at", None)
    state.capture_total += elapsed_s
    state.capture_count += 1


def note_wait(reason: str) -> None:
    """Count wait/skip hints since the last attempted action without adding per-frame I/O."""
    if TIMING_LOG_MODE and any(marker in reason for marker in _WAIT_MARKERS):
        counts = _trace_state().waits
        reason = " ".join(reason.split())[:160]
        if reason not in counts and len(counts) >= 12:
            reason = "其他等待或跳过"
        counts[reason] += 1


@contextmanager
def trace_stage(label: str):
    """Record an explicitly measured substep on the current thread's action, if any."""
    active = _trace_state().active if TIMING_LOG_MODE else None
    if active is None:
        yield
        return
    started = time.perf_counter()
    try:
        yield
    finally:
        active.stages[label] = active.stages.get(label, 0.0) + time.perf_counter() - started


@contextmanager
def trace_action(label: str, *, execute: bool, frame: Any = None, kind: str | None = None):
    """Correlate action start/end, prior idle time and measured inner spans.

    Nested wrappers share the outer action ID. Report a successful wrapper return
    separately from the game's verified state change.
    """
    state = _trace_state() if TIMING_LOG_MODE else None
    if state is None or state.active is not None:
        # Nested calls must not overwrite the parent's result.
        yield _ActionTrace(0)
        return
    label = " ".join(str(label).split())
    started = time.perf_counter()
    trace = _ActionTrace(next(_ACTION_IDS))
    previous_id, previous_at = state.previous or (None, started)
    previous = str(previous_id) if previous_id is not None else "-"
    idle = f"{max(0.0, (started - previous_at) * 1000):.1f}" if previous_id is not None else "-"
    current_frame = frame is None or id(frame) == state.frame
    if current_frame and state.frame_at is not None:
        frame_ms = f"{state.frame_duration * 1000:.1f}"
        decision_since_frame_ms = f"{max(0.0, (started - state.frame_at) * 1000):.1f}"
    else:
        frame_ms = decision_since_frame_ms = "-"
    captured_at = getattr(frame, "captured_at", state.frame_captured_at if current_frame else None)
    capture_age_ms = (f"{max(0.0, (time.time() - captured_at)*1000):.1f}"
                      if isinstance(captured_at, (float, int)) and captured_at > 0 else "-")
    scene = getattr(frame, "state", state.frame_scene)
    round_no = getattr(frame, "round", state.frame_round)
    waits, state.waits = state.waits, Counter()
    wait_text = " / ".join(f"{key}×{n}" for key, n in waits.most_common(4)) or "-"
    capture_count, capture_total = state.capture_count, state.capture_total
    state.capture_count, state.capture_total = 0, 0.0
    prefix = f"动作跟踪#{trace.action_id} {kind or '动作'}「{label}」"
    log_timing(
        f"{prefix} 开始 模式={'执行' if execute else '演练'} 场景={scene} 回合={round_no or '-'} "
        f"前一尝试=#{previous} 动作间隔ms={idle} 间隔内主帧数={capture_count} "
        f"间隔内采集识别ms={capture_total * 1000:.1f} 当前帧采集识别ms={frame_ms} "
        f"当前截图年龄ms={capture_age_ms} 当前帧就绪后至动作ms={decision_since_frame_ms} 等待提示={wait_text}"
    )
    # Start action-body timing after emitting the begin line.
    body_started = time.perf_counter()
    state.active = trace
    try:
        yield trace
    except BaseException as exc:
        trace.outcome = f"异常:{type(exc).__name__}"
        raise
    finally:
        ended = time.perf_counter()
        state.active = None
        state.previous = trace.action_id, ended
        stages = " / ".join(f"{name}={value * 1000:.1f}"
                            for name, value in trace.stages.items()) or "-"
        action_waits, state.waits = state.waits, Counter()
        reason = " / ".join(f"{key}×{n}" for key, n in action_waits.most_common(4)) or "-"
        log_timing(
            f"{prefix} 结束 结果={trace.outcome} 动作全程ms={(ended-body_started)*1000:.1f} "
            f"子段ms(可重叠)={stages} 提示={reason}"
        )


def log_timing(message: str, *, path: Path = _LOG_PATH) -> None:
    """Route timing messages independently of normal console output."""
    mode = TIMING_LOG_MODE
    if mode:
        active = _trace_state().active
        if active is not None and (stage := _LEGACY_STAGE.match(message)):
            name = stage[1]
            active.stages[name] = active.stages.get(name, 0.0) + float(stage[2])
            message = f"动作跟踪#{active.action_id} {message}"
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
