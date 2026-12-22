"""只读棋盘快照并排版，离线查看无需加载设备或视觉模块。"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

from .paths import BOARD_STATE_PATH


def _display_width(text: str) -> int:
    """终端显示宽度：中文/全角字符占两格。"""
    return sum(
        2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        for char in text
    )


def _pad(text: str, width: int) -> str:
    return text + " " * max(0, width - _display_width(text))


def format_board_state(state: dict[str, Any]) -> list[str]:
    """把 `日志/棋盘状态.json` 的内容排成终端表格。

    列：英雄、位置、等级、品阶、阵营、装备。空状态也给出明确的一行，免得
    “没有输出”被当成程序坏了。
    """
    heroes = state.get("英雄") or []
    round_number = state.get("更新回合")
    title = "棋盘状态"
    if isinstance(round_number, int) and round_number > 0:
        title += f"（第{round_number}回合）"
    if "画面人口" in state:
        population = state.get("画面人口")
        visual = f"{population[0]}/{population[1]}" if isinstance(population, (tuple, list)) and len(population) == 2 else "未知"
        title += f"：画面人口 {visual}，已记名 {len(heroes)} 人"
    else:
        title += f"：{len(heroes)}名英雄"
    lines = [title]
    # 状态机的经济部分：剩余能量和商店锁定/解锁。老状态文件没有这两项，
    # 不显示；有但读不出来时明确写“未知”，不要假装是 0/未锁定。
    status: list[str] = []
    if "能量" in state:
        energy = state.get("能量")
        status.append(f"能量：{energy}" if isinstance(energy, int) else "能量：未知")
    if "商店锁定" in state:
        locked = state.get("商店锁定")
        status.append(
            "商店：未知"
            if not isinstance(locked, bool)
            else ("商店：已锁定" if locked else "商店：未锁定")
        )
    if status:
        lines.append("  " + "    ".join(status))
    talents = state.get("天赋") or []
    if talents:
        lines.append(
            "  本局天赋："
            + "、".join(
                f"{item.get('名称') or '?'}"
                + (
                    f"（第{item['回合']}回合）"
                    if isinstance(item.get("回合"), int)
                    else ""
                )
                for item in talents
                if isinstance(item, dict)
            )
        )
    detected = state.get("场上识别") or []
    if detected:
        parts: list[str] = []
        for unit in detected:
            if not isinstance(unit, dict):
                continue
            name = str(unit.get("英雄") or "未识别")
            level = unit.get("等级")
            point = unit.get("位置")
            where = ""
            if isinstance(point, (list, tuple)) and len(point) == 2:
                where = f"({float(point[0]):.2f},{float(point[1]):.2f})"
            parts.append(
                f"{name}{f' {level}级' if isinstance(level, int) else ''}{where}"
            )
        if parts:
            lines.append("  场上识别：" + "、".join(parts))
    if not heroes:
        population = state.get("画面人口")
        known_empty = isinstance(population, (tuple, list)) and len(population) == 2 and population[0] == 0
        lines.append("  场上英雄身份未核实" if "画面人口" in state and not known_empty else "  场上暂无英雄")
        return lines

    rows: list[tuple[str, ...]] = [
        ("英雄", "位置", "等级", "品阶", "阵营", "装备")
    ]
    for hero in heroes:
        level = hero.get("等级")
        quality = hero.get("品阶")
        equipment = hero.get("装备") or []
        rows.append(
            (
                str(hero.get("名称") or "未识别"),
                str(hero.get("位置") or "-"),
                f"{level}级" if level else "-",
                f"{quality}费" if quality else "-",
                str(hero.get("阵营") or "无阵营"),
                "、".join(str(item) for item in equipment) or "无",
            )
        )
    widths = [
        max(_display_width(row[column]) for row in rows)
        for column in range(len(rows[0]))
    ]
    for index, row in enumerate(rows):
        lines.append(
            (
                "  "
                + "  ".join(
                    _pad(value, widths[column])
                    for column, value in enumerate(row)
                )
            ).rstrip()
        )
        if index == 0:
            lines.append("  " + "  ".join("-" * width for width in widths))
    return lines


def board_state_lines(path: Path = BOARD_STATE_PATH) -> list[str]:
    """读取棋盘状态文件并排成表格；文件不存在/损坏时给一行说明。"""
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ["还没有棋盘状态：对局开始后每回合会写入日志/棋盘状态.json。"]
    except (OSError, json.JSONDecodeError) as exc:
        return [f"读不了棋盘状态 {path}: {exc}"]
    if not isinstance(state, dict):
        return [f"棋盘状态格式不对：{path}"]
    return format_board_state(state)
