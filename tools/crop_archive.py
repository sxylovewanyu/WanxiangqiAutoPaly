"""识别裁片归档：被识别管线调用时自动保留槽位裁片（内容 md5 去重）。

存放：日志/裁片归档/<日期>/<b|s>_<md5>.jpg
  b = 备战席槽位裁片（bench_identify.identify_pil 挂钩）
  s = 商店槽位裁片（ShopCardRecognizer.recognize 挂钩）

环境变量 WZXQ_CROP_ARCHIVE=0 可关闭。线程安全；同内容裁片只存一份。
"""
import hashlib
import os
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "日志", "裁片归档")
_ENABLED = os.environ.get("WZXQ_CROP_ARCHIVE", "1") != "0"
_LOCK = threading.Lock()
_SEEN = set()


def save(crop, tag, name=None):
    """保存一张裁片；同内容去重。返回路径或 None。"""
    if not _ENABLED:
        return None
    try:
        h = hashlib.md5(crop.tobytes()).hexdigest()[:12]
    except Exception:
        return None
    day = time.strftime("%Y-%m-%d")
    fn = f"{tag}_{h}.jpg"
    key = (day, fn)
    with _LOCK:
        if key in _SEEN:
            return None
        d = os.path.join(BASE, day)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, fn)
        if os.path.exists(p):
            _SEEN.add(key)
            return p
        try:
            crop.save(p, quality=92)
        except Exception:
            return None
        _SEEN.add(key)
        return p
