"""入口脚本在加载视觉库前检查依赖，必要时切换到可用的 Python。

设置 WANXIANQI_NO_REEXEC=1 可禁用切换。只尝试一次，避免循环启动。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from wanxiangqi.paths import ROOT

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
    # 虚拟环境解释器可能是系统 Python 的符号链接，两者的依赖不同。
    seen = {os.path.normcase(os.path.abspath(sys.executable))}
    for path in (
        ROOT / ".venv" / "bin" / "python",
        ROOT / ".venv" / "Scripts" / "python.exe",
        shutil.which("python3"),
        shutil.which("python"),
        *(shutil.which(f"python3.{minor}") for minor in range(14, 8, -1)),
        "/usr/bin/python3",
        "/usr/local/bin/python3",
        "/opt/homebrew/bin/python3",
    ):
        if not path or not Path(path).is_file():
            continue
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            found.append(str(path))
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
        f'缺少 numpy/opencv/Pillow，请运行 "{sys.executable}" -m pip install '
        f'-r "{ROOT / "requirements.txt"}"',
        file=sys.stderr,
    )
    raise SystemExit(1)
