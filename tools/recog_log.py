"""识别调用耗时日志：每次调用记录一行到 日志/识别耗时.log。

行格式：<日期 时间> <标签> <秒>s <备注>
环境变量 WZXQ_RECOG_LOG=0 可关闭。
"""
import os
import threading
import time
from pathlib import Path

try:
    from wanxiangqi_timing import log_timing
except ModuleNotFoundError:
    log_timing = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "日志", "识别耗时.log")
_LOCK = threading.Lock()
_ENABLED = os.environ.get("WZXQ_RECOG_LOG", "1") != "0"


def log(tag, seconds, note=""):
    if not _ENABLED:
        return
    if log_timing is not None:
        log_timing(f"{tag} {seconds:.3f}s {note}".rstrip(), path=Path(LOG))
        return
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {tag} {seconds:.3f}s {note}".rstrip() + "\n"
    with _LOCK:
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass
