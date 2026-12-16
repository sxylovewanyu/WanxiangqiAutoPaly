"""ADB 连接参数。启动和调试共用设备、显示屏及坐标基准。"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

VIEW_SIZE = (2206, 1380)


def find_adb() -> str:
    if os.environ.get("WANXIANQI_ADB"):
        return os.path.expanduser(os.environ["WANXIANQI_ADB"])
    # 保留原模拟器自带的 adb，版本目录随客户端更新变化。
    base = Path.home() / "Library/Application Support/com.tencent.yybmac/reshub"
    for path in sorted(base.glob("*/app/online/VMS_*/vms/tools/adb"), reverse=True):
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return shutil.which("adb") or "adb"


@dataclass(frozen=True)
class AdbSettings:
    executable: str
    serial: str
    display: int
    width: int
    height: int

    @classmethod
    def from_env(cls) -> AdbSettings:
        display = int(os.getenv("WANXIANQI_DISPLAY", "2"))
        width = int(os.getenv("WANXIANQI_WIDTH", "2560"))
        height = int(os.getenv("WANXIANQI_HEIGHT", "1600"))
        if display < 0 or min(width, height) <= 0:
            raise ValueError("ADB 显示屏编号须非负，画布宽高须为正数")
        return cls(find_adb(), os.getenv("WANXIANQI_DEVICE") or "emulator-5554",
                   display, width, height)
