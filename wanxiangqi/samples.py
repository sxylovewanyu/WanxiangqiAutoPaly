"""离线识别工具共用的样本选择、图像读取和日志输出。"""
from __future__ import annotations

import argparse
import random
from pathlib import Path

from .adb import VIEW_SIZE
from .paths import ACTION_SHOTS, LOG_DIR

ACTIONS = ("购买", "上阵", "出售", "拖拽", "拍卖", "刷新", "装备", "选择天赋", "使用")


def find_frames(directory: Path | None, keywords: tuple[str, ...]) -> tuple[Path, list[Path]]:
    """未指定目录时，跳过空目录和没有匹配动作的日期。"""
    folders = [directory] if directory else sorted(ACTION_SHOTS.glob("????-??-??"), reverse=True)
    for folder in folders:
        frames = sorted(
            path for path in folder.glob("*.jpg")
            if path.is_file() and (not keywords or any(key in path.name for key in keywords))
        )
        if frames:
            return folder, frames
    raise FileNotFoundError(f"未找到匹配的 JPG 截图，请检查 {directory or ACTION_SHOTS}")


def input_frames(keywords: tuple[str, ...] = ACTIONS) -> tuple[Path, list[Path]]:
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, help="动作截图目录，默认使用最近可用日期")
    args = parser.parse_args()
    try:
        return find_frames(args.directory, keywords)
    except FileNotFoundError as exc:
        parser.error(str(exc))


def sample_frames(limit: int, seed: int, keywords: tuple[str, ...] = ACTIONS):
    """使用局部随机源，确保同一组输入可复现且不改变策略的随机状态。"""
    folder, frames = input_frames(keywords)
    return folder, random.Random(seed).sample(frames, min(limit, len(frames)))


def open_frame(source):
    from PIL import Image

    with Image.open(source) as image:
        return image.convert("RGB").resize(VIEW_SIZE)


def report(lines: list[str]) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    block = "\n".join(lines)
    with (LOG_DIR / "实时动作.log").open("a", encoding="utf-8") as stream:
        print(block, file=stream)
    print(block)
