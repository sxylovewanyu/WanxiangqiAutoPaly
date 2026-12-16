"""配置文件读取。格式校验和可选配置的回退由各业务模块负责。"""
import json
from pathlib import Path
from typing import Any


def read_json(path: Path, description: str = "") -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"无法读取{description} {path}: {exc}") from exc


def region_at(config: dict[str, Any], *keys: str) -> Any:
    """按坐标配置的层级取值。叶节点可能是单个区域、卡槽列表或棋盘矩阵。"""
    value = config["regions"]
    for key in keys:
        value = value[key]
    return value
