#!/usr/bin/env python3
"""用运行日志核验识别模版：挖掘 备战席/拍卖/购买 识别事件，统计识别率并与旧模版基线对照。

用法：python3 tools/verify_from_logs.py [--date 2026-12-12] [--baseline 2026-12-11]
"""
import argparse
import collections
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOGS = os.getenv("WANXIANQI_CATALOGS") or os.path.join(ROOT, "data")
LOGS = [os.path.join(ROOT, "日志", "运行输出.log"), os.path.join(ROOT, "日志", "自动执行记录.log")]

BENCH_RE = re.compile(r"\d{2}:\d{2}:\d{2}\s+备战席[:：](.+)$")
AUCTION_RE = re.compile(r"\d{2}:\d{2}:\d{2}\s+拍卖卡牌[:：](.+)$")
BUY_RE = re.compile(r"购买记录[:：](\S+)\s+售价\s+(\d+)")


def catalog_names():
    cat = {}
    for fn, c in (("hero", "英雄"), ("equipment", "装备"), ("effect", "效果"), ("talent", "天赋")):
        p = os.path.join(CATALOGS, fn + ".json")
        try:
            d = json.load(open(p, encoding="utf-8"))
            for it in d.get("items", []):
                if it.get("name"):
                    cat[it["name"]] = c
        except Exception:
            pass
    return cat


def mine(date, before=None):
    bench_lines, auction_lines, buys = [], [], []
    for lp in LOGS:
        if not os.path.isfile(lp):
            continue
        with open(lp, encoding="utf-8", errors="replace") as f:
            for line in f:
                if date not in line:
                    continue
                if before:
                    m2 = re.search(r"\d{4}-\d{2}-\d{2} (\d{2}:\d{2}:\d{2})", line)
                    if m2 and m2.group(1) >= before:
                        continue
                m = BENCH_RE.search(line)
                if m:
                    bench_lines.append(m.group(1).strip())
                m = AUCTION_RE.search(line)
                if m and "空" not in m.group(1):
                    auction_lines.append(m.group(1).strip())
                m = BUY_RE.search(line)
                if m:
                    buys.append((m.group(1), int(m.group(2))))
    return bench_lines, auction_lines, buys


def stats(tag, bench_lines, auction_lines, buys, cat):
    bench_names = []
    unk = collections.Counter()
    for l in bench_lines:
        for n in re.split(r"[、,，]", l):
            n = n.strip()
            if not n:
                continue
            bench_names.append(n)
            if n != "未识别" and n not in cat:
                unk[n] += 1
    total = len(bench_names)
    miss = bench_names.count("未识别")
    auc = [n for l in auction_lines for n in re.split(r"[、,，]", l) if n.strip()]
    auc_miss = sum(1 for n in auc if n == "未识别")
    print(f"\n== {tag} ==")
    print(f"备战席: {total} 槽位 / {len(bench_lines)} 帧 | 未识别 {miss} ({miss/max(total,1)*100:.1f}%) | 唯一牌名 {len(set(bench_names)-{'未识别'})}")
    top = collections.Counter(n for n in bench_names if n != "未识别").most_common(10)
    print(f"  高频: {top}")
    print(f"拍卖: {len(auc)} 张 / {len(auction_lines)} 帧 | 未识别 {auc_miss}")
    if buys:
        print(f"购买: {len(buys)} 笔 | {buys[:8]}")
    if unk:
        print(f"  不在 S2 图鉴的识别名: {dict(unk)}")
    # 逐帧未识别分布
    frames = collections.Counter("全未识别" if set(re.split(r"[、,，]", l.strip())) == {"未识别"} else ("有未识别" if "未识别" in l else "全识别") for l in bench_lines)
    print(f"  帧分布: {dict(frames)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-12")
    ap.add_argument("--baseline", default="2026-12-11")
    args = ap.parse_args()
    cat = catalog_names()
    print(f"S2 图鉴: {len(cat)} 名称")
    b, a, u = mine(args.date)
    stats(f"{args.date}（S2 新模版）", b, a, u, cat)
    if args.baseline:
        b2, a2, u2 = mine(args.baseline, before="17:53:00")  # 只取换模版前的时段
        stats(f"{args.baseline}（S1 旧模版为主，全天）", b2, a2, u2, cat)


if __name__ == "__main__":
    main()
