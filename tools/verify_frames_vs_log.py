#!/usr/bin/env python3
"""日志逐帧核验：取今天的 备战席: 日志行，找时间最接近的动作截图，
用 bench_identify 完整管线识别，与日志中的机器人运行时识别对比。"""
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "日志", "运行输出.log")
SHOT_DIR = os.path.join(ROOT, "日志", "动作截图", "2026-12-12")
BENCH_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2}).+?备战席[:：](.+)$")
SHOT_RE = re.compile(r"(\d{2})(\d{2})(\d{2})_\d+_.*\.jpg$")


def main():
    # 1) 日志里的 备战席 行（今天）
    events = []
    with open(LOG, encoding="utf-8", errors="replace") as f:
        for line in f:
            if "2026-12-12" not in line:
                continue
            m = BENCH_RE.search(line)
            if m:
                t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
                names = [x.strip() for x in re.split(r"[、,，]", m.group(4)) if x.strip()]
                events.append((t, names))
    if not events:
        print("没有 备战席 日志行")
        return

    # 2) 动作截图时间索引
    shots = []
    for p in glob.glob(os.path.join(SHOT_DIR, "*.jpg")):
        m = SHOT_RE.search(os.path.basename(p))
        if m:
            t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            shots.append((t, p))
    shots.sort()

    # 3) 采样 25 帧（均匀），各取最近截图跑 bench_identify
    step = max(1, len(events) // 25)
    sample = events[::step][:25]
    agree = disagree = unid_log = unid_tool = 0
    details = []
    for t, log_names in sample:
        if not shots:
            break
        _, p = min(shots, key=lambda s: abs(s[0] - t))
        if abs(_ - t) > 30:
            continue
        out = p + ".bench.json"
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "bench_identify.py"), p, "--out", out],
                       capture_output=True, timeout=120)
        try:
            res = json.load(open(out))
        except Exception:
            continue
        tool_names = [c.get("name") or "未识别" for c in (res if isinstance(res, list) else res.get("cards", []))]
        n = min(len(log_names), len(tool_names))
        for i in range(n):
            a, b = log_names[i], tool_names[i]
            if a == "未识别":
                unid_log += 1
            if b == "未识别":
                unid_tool += 1
            if a == b:
                agree += 1
            else:
                disagree += 1
                details.append((os.path.basename(p), i, a, b))
    print(f"对比槽位 {agree+disagree} | 一致 {agree} | 不一致 {disagree}")
    print(f"日志未识别 {unid_log} | bench_identify 未识别 {unid_tool}")
    print("不一致明细（截图, 槽, 日志, 工具）前 20：")
    for d in details[:20]:
        print("  ", d)


if __name__ == "__main__":
    main()
