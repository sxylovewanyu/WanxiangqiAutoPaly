"""资源随源码定位，命令行传入的路径仍相对于调用者目录。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "日志"
ACTION_SHOTS = LOG_DIR / "动作截图"
BOARD_STATE_PATH = LOG_DIR / "棋盘状态.json"
