#!/usr/bin/env python3
"""11/12 日志动作截图 → 商店/备战席全卡分割识别 → 按牌名归档。

- 备战席：bench_identify 全链（judge 槽位 → 名条/卡图拟合）自判定，每卡按 bbox 裁整卡。
- 商店：用日志状态时间线（状态:XXX / [第N回合 XXX]）门控「商店展开」帧，
  按 目标商店裁切区域 4 槽裁整卡，ShopCardRecognizer 识别。
- 归档：
  1) 裁片/<日期>/<帧>_{b|s}<槽>.jpg   —— 逐帧全量裁片（不去重，每帧每槽一张）
  2) 按牌名/<牌名>/{b|s}_<md5>.jpg    —— 按牌名归档（内容 md5 去重）
  未识别入 未识别/；manifest.csv 记录每一帧每一槽的来源与识别结果。

用法：.venv/bin/python tools/crop_classify_logs.py [--limit N] [--workers K]
"""
import argparse
import bisect
import csv
import hashlib
import importlib.util
import json
import multiprocessing as mp
import os
import re
import sys
import time

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATES = ("2026-12-11", "2026-12-12")
OUT = os.path.join(ROOT, "日志", "卡牌归类_1211-1212")
LOGS = [os.path.join(ROOT, "日志", "运行输出.log"), os.path.join(ROOT, "日志", "自动执行记录.log")]
W, H = 2048, 1281

STATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2}) (\d{2}):(\d{2}):(\d{2}).*?(?:状态[:：]|\[第\d+回合 )([^\]]\u3000-\u9fff·A-Za-z0-9_＋+、，,：:\-—（）()【】\s]*?)(?:\]|$)")


def load_timeline():
    """[(ts, state)]，12-11/12-12 全部状态行。"""
    tl = []
    ts_re = re.compile(r"(\d{4}-\d{2}-\d{2}) (\d{2}):\d{2}:(\d{2})")
    st_re = re.compile(r"(?:状态[:：]|\[第\d+回合 )([^\]\n]+)")
    for lp in LOGS:
        if not os.path.isfile(lp):
            continue
        with open(lp, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not any(d in line for d in DATES):
                    continue
                m = ts_re.search(line)
                s = st_re.search(line)
                if m and s:
                    h = int(m.group(2))
                    # 自动执行记录的时间戳只到秒，取行首 HH:MM:SS
                    t = re.search(r"(\d{2}):(\d{2}):(\d{2})", line)
                    if not t:
                        continue
                    ts = (m.group(1), int(t.group(1)) * 3600 + int(t.group(2)) * 60 + int(t.group(3)))
                    tl.append((ts, s.group(1).strip()))
    tl.sort(key=lambda x: x[0])
    return tl


def state_at(tl, date, secs, window=20):
    """最近状态（|Δ|<=window 秒），没有则 None。"""
    # tl 已按 (date,secs) 排序；二分找同日期最近点（keys 在 worker 初始化缓存）
    import bisect as _b
    key = (date, secs)
    keys = _G.get("tl_keys")
    if keys is None:
        keys = [x[0] for x in tl]
    i = _b.bisect_left(keys, key)
    best = None
    for j in (i - 1, i, i + 1):
        if 0 <= j < len(tl):
            (d, t), s = tl[j]
            if d == date and abs(t - secs) <= window and (best is None or abs(t - secs) < best[0]):
                best = (abs(t - secs), s)
    return best[1] if best else None


def shop_slots():
    p = os.path.join(ROOT, "策略", "裁切规则", "目标商店裁切区域")
    txt = re.sub(r"^\s*//.*$", "", open(p, encoding="utf-8").read(), flags=re.M)
    d = json.loads(txt)
    out = []
    for s in d["shop"]["slots"]:
        x, y, w, h = s["x"], s["y"], s["w"], s["h"]
        out.append((round(x * W), round(y * H), round((x + w) * W), round((y + h) * H)))
    return out


_G = {}


def _init(timeline, slots):
    spec = importlib.util.spec_from_file_location("bench_identify", os.path.join(ROOT, "tools", "bench_identify.py"))
    bi = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bi)
    spec2 = importlib.util.spec_from_file_location(
        "shop_card", os.path.join(ROOT, "图鉴", "拟合用", "商店拟合用", "商店卡识别.py"))
    mod = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(mod)
    _G["bi"] = bi
    _G["rec"] = mod.ShopCardRecognizer()
    _G["tl"] = timeline
    _G["tl_keys"] = [x[0] for x in timeline]
    _G["slots"] = slots


SHOP_NAME_RE = re.compile(r"^(?:hero|effect|equip|back)[:：](.+?)\s\s|^(?:hero|effect|equip|back)[:：](.+)$")


def parse_shop_line(line):
    if "未识别" in line:
        return None
    m = SHOP_NAME_RE.match(line)
    if not m:
        return None
    return (m.group(1) or m.group(2)).strip()


def save_crop(im, name, src_tag, md5short, rows, frame, slot, extra):
    folder = os.path.join(OUT, "按牌名", name) if name else os.path.join(OUT, "未识别")
    os.makedirs(folder, exist_ok=True)
    fn = f"{src_tag}_{md5short}.jpg"
    p = os.path.join(folder, fn)
    if not os.path.exists(p):
        im.save(p, quality=92)
    rows.append([frame, src_tag, slot, name or "未识别", extra])


def save_raw(im, date, frame, src_tag, slot):
    """逐帧裁片全量保留（不去重）。"""
    d = os.path.join(OUT, "裁片", date)
    os.makedirs(d, exist_ok=True)
    stem = os.path.splitext(frame)[0]
    p = os.path.join(d, f"{stem}_{src_tag}{slot}.jpg")
    if not os.path.exists(p):
        im.save(p, quality=92)


def process(args):
    path, date = args
    try:
        im = Image.open(path).convert("RGB")
    except Exception:
        return []
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    frame = os.path.basename(path)
    m = re.match(r"(\d{2})(\d{2})(\d{2})_", frame)
    secs = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else -1
    state = state_at(_G["tl"], date, secs) if secs >= 0 else None
    rows = []

    # 备战席
    meta = _G["bi"].identify_pil(im)
    for c in meta.get("cards", []):
        x0, y0, x1, y1 = c["bbox_xyxy_normalized"]
        crop = im.crop((round(x0 * W), round(y0 * H), round(x1 * W), round(y1 * H)))
        h = hashlib.md5(crop.tobytes()).hexdigest()[:12]
        name = c.get("name") or None
        save_crop(crop, name, "b", h, rows, frame, c["index"],
                  f"{c.get('method','')}:{c.get('score','')}|{state or ''}")
        save_raw(crop, date, frame, "b", c["index"])

    # 商店（仅“商店展开”状态帧）
    if state and "商店展开" in state:
        for i, box in enumerate(_G["slots"], 1):
            crop = im.crop(box).resize((262, 364), Image.LANCZOS)
            line, meta2 = _G["rec"].recognize(crop, with_price=False)
            name = parse_shop_line(line)
            h = hashlib.md5(crop.tobytes()).hexdigest()[:12]
            save_crop(crop, name, "s", h, rows, frame, i, f"{meta2}|{state}")
            save_raw(crop, date, frame, "s", i)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    files = []
    for d in DATES:
        dd = os.path.join(ROOT, "日志", "动作截图", d)
        for fn in sorted(os.listdir(dd)):
            if fn.lower().endswith(".jpg"):
                files.append((os.path.join(dd, fn), d))
    if args.limit:
        step = max(1, len(files) // args.limit)
        files = files[::step][:args.limit]
    print(f"帧数 {len(files)}（12-11/12-12 动作截图）")

    timeline = load_timeline()
    print(f"日志状态时间线 {len(timeline)} 点")
    slots = shop_slots()

    t0 = time.time()
    all_rows = []
    with mp.Pool(args.workers, initializer=_init, initargs=(timeline, slots)) as pool:
        for i, rows in enumerate(pool.imap_unordered(process, files, chunksize=16), 1):
            all_rows.extend(rows)
            if i % 500 == 0:
                print(f"  {i}/{len(files)} 帧, {len(all_rows)} 裁片, {time.time()-t0:.0f}s", flush=True)

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "manifest.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["帧", "来源", "槽", "牌名", "方法/得分/状态"])
        w.writerows(all_rows)

    from collections import Counter
    named = Counter(r[3] for r in all_rows)
    print(f"完成: {len(all_rows)} 裁片行, {time.time()-t0:.0f}s")
    print(f"牌名目录 {len(named)} 个, TOP: {named.most_common(15)}")


if __name__ == "__main__":
    main()
