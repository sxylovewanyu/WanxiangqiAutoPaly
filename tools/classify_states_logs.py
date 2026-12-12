#!/usr/bin/env python3
"""用既有的阶段识别工程（wanxiangqi_state_rules.judge 状态模板判定）
对 12-11/12-12 日志画面做画面分类。

产出：日志/画面分类_1211-1212/
  manifest.csv            每帧：帧,状态名,状态类型,状态分类,置信度,商店展开
  按状态/<状态名>/<日期>_<帧>.jpg  符号链接（不复制原图）
  统计.md                 状态分布

用法：.venv/bin/python tools/classify_states_logs.py [--workers K]
"""
import argparse
import csv
import multiprocessing as mp
import os
import time
from collections import Counter

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATES = ("2026-12-11", "2026-12-12")
OUT = os.path.join(ROOT, "日志", "画面分类_1211-1212")

_G = {}


def _init():
    import sys
    sys.path.insert(0, ROOT)
    import wanxiangqi_state_rules as wsr
    _G["judge"] = wsr.judge


def _proc(item):
    path, date = item
    display = date + "_" + os.path.basename(path)
    try:
        im = Image.open(path).convert("RGB")
        r = _G["judge"](im)
        shop = "是" if r.shop_open else ("否" if r.shop_open is False else "")
        battle = "是" if r.battle else ("否" if r.battle is False else "")
        return (path, display, r.label, round(float(r.score), 1), r.state or "", shop, battle)
    except Exception as e:
        return (path, display, "ERROR", 0.0, "", "", str(e)[:40])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    files = []
    for d in DATES:
        dd = os.path.join(ROOT, "日志", "动作截图", d)
        for fn in sorted(os.listdir(dd)):
            if fn.lower().endswith(".jpg"):
                files.append((os.path.join(dd, fn), d))
    print(f"帧数 {len(files)}", flush=True)

    t0 = time.time()
    rows = []
    with mp.Pool(args.workers, initializer=_init) as pool:
        for i, row in enumerate(pool.imap_unordered(_proc, files, chunksize=32), 1):
            rows.append(row)
            if i % 1000 == 0:
                print(f"  {i}/{len(files)} {time.time()-t0:.0f}s", flush=True)

    linkdir = os.path.join(OUT, "按状态")
    os.makedirs(linkdir, exist_ok=True)
    cnt = Counter()
    with open(os.path.join(OUT, "manifest.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["帧", "状态模板", "分数", "内部状态", "商店展开", "战斗中", "备注"])
        for path, display, label, score, state, shop, battle in rows:
            w.writerow([display, label, score, state, shop, battle, ""])
            cnt[label] += 1
            d = os.path.join(linkdir, label)
            os.makedirs(d, exist_ok=True)
            link = os.path.join(d, display)
            if not os.path.exists(link):
                try:
                    os.symlink(path, link)
                except FileExistsError:
                    pass

    lines = ["# 画面分类统计（2026-12-11 / 2026-12-12 动作截图）", "", f"帧数 {len(rows)}", "",
             "| 状态 | 帧数 |", "|---|---|"]
    for s, n in cnt.most_common():
        lines.append(f"| {s} | {n} |")
    open(os.path.join(OUT, "统计.md"), "w", encoding="utf-8").write("\n".join(lines))
    print(f"完成 {len(rows)} 帧 {time.time()-t0:.0f}s")
    print("状态分布:", cnt.most_common(12))


if __name__ == "__main__":
    main()
