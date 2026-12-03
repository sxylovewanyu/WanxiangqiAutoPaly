"""选一个装好 numpy/opencv/Pillow 的 Python 解释器。

这台 Mac 上 `python3` 可能是 Homebrew 的 Python 3.14（受 PEP 668 保护、
没有 cv2/numpy），而系统自带的 `/usr/bin/python3` 已经装好了这些包。
入口脚本在 import cv2 之前调用 ``ensure_dependencies()``：当前解释器能
导入就不做事；不能导入就自动换到可用的解释器重新执行同一条命令。

设置 ``WANXIANQI_NO_REEXEC=1`` 可以关闭自动切换（排查环境问题时用）。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

_PROBE = "import cv2, numpy, PIL"
_ENV_FLAG = "WANXIANQI_REEXEC"


def _has_dependencies(python: str) -> bool:
    try:
        result = subprocess.run(
            [python, "-c", _PROBE],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _candidates() -> list[str]:
    found: list[str] = []
    for path in (
        "/usr/bin/python3",
        "/usr/local/bin/python3",
        "/opt/homebrew/bin/python3",
        shutil.which("python3.13"),
        shutil.which("python3.12"),
        shutil.which("python3.11"),
        shutil.which("python3.10"),
    ):
        if not path:
            continue
        resolved = os.path.realpath(path)
        if resolved == os.path.realpath(sys.executable):
            continue
        if resolved not in {os.path.realpath(item) for item in found}:
            found.append(path)
    return found


def ensure_dependencies() -> None:
    """确保当前解释器有 cv2/numpy/Pillow；没有就换一个可用的重跑。"""
    if os.environ.get("WANXIANQI_NO_REEXEC") == "1":
        return
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        pass
    else:
        return

    if os.environ.get(_ENV_FLAG) != "1":
        for python in _candidates():
            if not _has_dependencies(python):
                continue
            print(
                f"[环境] 当前 Python（{sys.executable}）缺少 numpy/opencv，"
                f"改用 {python} 重新运行。",
                file=sys.stderr,
            )
            env = dict(os.environ)
            env[_ENV_FLAG] = "1"
            argv = [python]
            if getattr(sys.flags, "unbuffered", 0):
                argv.append("-u")
            argv.extend(sys.argv)
            os.execve(python, argv, env)

    print(
        "缺少 numpy/opencv/Pillow。请运行：\n"
        "  /usr/bin/python3 -m pip install -r requirements.txt\n"
        "然后使用 /usr/bin/python3 运行本程序；"
        "或直接安装依赖到当前 Python。",
        file=sys.stderr,
    )
    raise SystemExit(1)
