#!/usr/bin/env python3
"""S2 模版提取 —— 从 图鉴S2 的 S2 卡面重建备战席/商店识别模版。

源（用户提供的 S2 数据）：
  图鉴S2/拟合用/备战席拟合用/<类别>/<名称>_<ID>_{image,thumbnail,awakeImage}.webp
  图鉴S2/天赋牌/天赋牌_<名称>_<ID>_{主卡图,缩略图}.webp（已按模版命名）

产出（写入识别代码读取的位置；被替换的 S1 内容先移到 图鉴_S1备份/）：
  1. 图鉴/<类别>/<类别>_<名称>_<ID>_{主卡图,缩略图,觉醒卡}.webp   wanxiangqi_art 图鉴
  2. 商店拟合用/<类别>/<类别>_<名称>_<ID>_主卡图.webp            商店卡面/SIFT
  3. 商店拟合用/模板要素/{英雄名,效果装备名,位阶,商店价格}/        模板要素_ROI.json
  4. 商店拟合用/卡名模板/{英雄,锦囊,装备}/<名称>.png + .json      卡名模板.json 规格
  5. 商店拟合用/等级标识/<N点>/…（星徽裁片，框 8,11,105,135）
  6. 卡面特征库_{desc,labels,entries} 重建（SIFT，与识别器同参）
  7. 卡片主键清单.csv / 卡片主键.sqlite / 品阶固定表.json 更新

用法：python3 tools/extract_templates_s2.py [--dry-run]
"""
import argparse
import csv
import glob
import json
import os
import re
import shutil
import sqlite3
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "图鉴S2", "拟合用", "备战席拟合用")
SRC_TALENT = os.path.join(ROOT, "图鉴S2", "天赋牌")
CATALOGS = "/Users/sun/.openclaw/workspace/wzwxq_mirror/site/explorer-catalogs"
ATLAS = os.path.join(ROOT, "图鉴")
SHOP = os.path.join(ATLAS, "拟合用", "商店拟合用")
BACKUP = os.path.join(ROOT, "图鉴_S1备份")

CATS = ("英雄牌", "效果牌", "装备牌")
FIELD2TPL = {"image": "主卡图", "thumbnail": "缩略图", "awakeImage": "觉醒卡"}
SRC_RE = re.compile(r"(.+?)_(\d+)_(image|thumbnail|awakeImage)\.webp$")
TALENT_RE = re.compile(r"天赋牌_(.+?)_(\d+)_(主卡图|缩略图)\.webp$")

# 模板要素_ROI.json（(x0,y0,x1,y1)，卡面 404x564）
ROI = {
    "位阶": (9, 12, 88, 95),
    "英雄名": (80, 302, 324, 350),
    "效果装备名": (80, 271, 324, 319),
    "商店价格": (310, 11, 396, 98),
}
# 卡名模板.json 规格（bench 名条，整行 355x53）
KAMING_BOX = (24, 296, 379, 349)
KAMING_BACK_BOX = (16, 175, 251, 207)
# 星徽裁片（等级标识/，97x124，matchTemplate 反推）
STAR_BOX = (8, 11, 105, 135)
# 卡名模板 类别 ← 来源类别
KAMING_CAT = {"英雄牌": "英雄", "效果牌": "锦囊", "装备牌": "装备"}


def crop_save(src, box, dest):
    im = Image.open(src).convert("RGB")
    im.crop(box).save(dest)


def collect():
    cards = {c: {} for c in CATS}
    for cat in CATS:
        for p in sorted(glob.glob(os.path.join(SRC, cat, "*"))):
            m = SRC_RE.match(os.path.basename(p))
            if not m or m.group(1) == "item":  # 导出垃圾条目
                continue
            name, rid, field = m.groups()
            cards[cat].setdefault((name, rid), {})[field] = p
    talent = {}
    for p in sorted(glob.glob(os.path.join(SRC_TALENT, "*"))):
        m = TALENT_RE.match(os.path.basename(p))
        if m:
            talent.setdefault((m.group(1), m.group(2)), {})[m.group(3)] = p
    return cards, talent


def backup(dry):
    os.makedirs(BACKUP, exist_ok=True)
    for cat in list(CATS) + ["天赋牌"]:
        src = os.path.join(ATLAS, cat)
        if os.path.isdir(src):
            dst = os.path.join(BACKUP, cat)
            print("backup", src, "->", dst)
            if not dry:
                if os.path.exists(dst):
                    shutil.rmtree(dst)
                shutil.move(src, dst)
    os.makedirs(os.path.join(BACKUP, "商店拟合用"), exist_ok=True)
    for name in ("英雄牌", "效果牌", "装备牌", "模板要素", "卡名模板", "等级标识",
                 "卡片主键清单.csv", "卡片主键.sqlite", "卡面特征库_desc.npy", "卡面特征库_labels.npy",
                 "卡面特征库_entries.json", "卡面特征库.npz"):
        src = os.path.join(SHOP, name)
        if os.path.exists(src):
            dst = os.path.join(BACKUP, "商店拟合用", name)
            print("backup", src, "->", dst)
            if not dry:
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                elif os.path.exists(dst):
                    os.remove(dst)
                shutil.move(src, dst)


def build_atlas(cards, talent, dry):
    n = 0
    for cat in CATS:
        out = os.path.join(ATLAS, cat)
        os.makedirs(out, exist_ok=True)
        for (name, rid), files in sorted(cards[cat].items()):
            for field, tpl in FIELD2TPL.items():
                if field in files:
                    dst = os.path.join(out, f"{cat}_{name}_{rid}_{tpl}.webp")
                    if not dry:
                        shutil.copy2(files[field], dst)
                    n += 1
    out = os.path.join(ATLAS, "天赋牌")
    os.makedirs(out, exist_ok=True)
    for (name, rid), files in sorted(talent.items()):
        for tpl, src in files.items():
            dst = os.path.join(out, f"天赋牌_{name}_{rid}_{tpl}.webp")
            if not dry:
                shutil.copy2(src, dst)
            n += 1
    return n


def build_shop(cards, dry):
    """商店卡面 + 模板要素 + 卡名模板 + 星徽裁片。"""
    counts = {"face": 0, "elem": 0, "kaming": 0, "star": 0}
    # 品阶表：图鉴 quality 优先、S1 兜底（星徽裁片分目录用）
    tab = load_tier_from_catalogs()
    old_path = os.path.join(BACKUP, "商店拟合用", "品阶固定表.json")
    if not os.path.isfile(old_path):
        old_path = os.path.join(SHOP, "品阶固定表.json")
    if os.path.isfile(old_path):
        old = json.load(open(old_path, encoding="utf-8"))
        for cat, sub in old.get("表", {}).items():
            for k, v in sub.items():
                tab.setdefault(cat, {}).setdefault(k, v)

    for cat in CATS:
        fdir = os.path.join(SHOP, cat)
        os.makedirs(fdir, exist_ok=True)
        name_dir = "英雄名" if cat == "英雄牌" else "效果装备名"
        for sub in ("英雄名", "效果装备名", "位阶", "商店价格"):
            os.makedirs(os.path.join(SHOP, "模板要素", sub, cat), exist_ok=True)
        os.makedirs(os.path.join(SHOP, "卡名模板", KAMING_CAT[cat]), exist_ok=True)

        for (name, rid), files in sorted(cards[cat].items()):
            face = files.get("image")
            if not face:
                continue
            face_dst = os.path.join(fdir, f"{cat}_{name}_{rid}_主卡图.webp")
            if not dry:
                shutil.copy2(face, face_dst)
            counts["face"] += 1

            # 模板要素（命名 <类别>__<名称>.png）
            elems = [("英雄名" if cat == "英雄牌" else "效果装备名", name_dir), ("位阶", cat), ("商店价格", cat)]
            for sub, _ in elems:
                dst = os.path.join(SHOP, "模板要素", sub, cat, f"{cat}__{name}.png")
                if not dry:
                    crop_save(face, ROI[sub], dst)
                counts["elem"] += 1

            # 卡名模板（bench 名条，<类别>/<名称>.png）
            dst = os.path.join(SHOP, "卡名模板", KAMING_CAT[cat], f"{name}.png")
            if not dry:
                crop_save(face, KAMING_BOX, dst)
            counts["kaming"] += 1

            # 星徽裁片 → 等级标识/<N点>/（N 来自品阶表，未知跳过）
            t = tab.get(cat.replace("牌", ""), {}).get(name)
            if t:
                sdir = os.path.join(SHOP, "等级标识", f"{t}点")
                os.makedirs(sdir, exist_ok=True)
                dst = os.path.join(sdir, f"{cat}_{name}_{rid}_主卡图.webp")
                if not dry:
                    crop_save(face, STAR_BOX, dst)
                counts["star"] += 1
    return counts


def carry_over(dry):
    """从备份回迁不重新生成的部分（牌背/变体/规则等）。"""
    b = os.path.join(BACKUP, "商店拟合用")
    moves = [
        ("模板要素/位阶/牌背", "模板要素/位阶/牌背"),
        ("模板要素/商店价格/牌背", "模板要素/商店价格/牌背"),
        ("卡名模板/变体", "卡名模板/变体"),
        ("卡名模板/牌背", "卡名模板/牌背"),
        ("等级标识/规则", "等级标识/规则"),
    ]
    for s, d in moves:
        src = os.path.join(b, s)
        if os.path.isdir(src):
            print("carry", s)
            if not dry:
                shutil.copytree(src, os.path.join(SHOP, d), dirs_exist_ok=True)


def load_tier_from_catalogs():
    """品阶 = 图鉴 JSON 的 quality 字段（全部品类）。"""
    out = {"英雄": {}, "效果": {}, "装备": {}}
    key = {"hero": "英雄", "equipment": "装备", "effect": "效果"}
    for fn, cat in key.items():
        p = os.path.join(CATALOGS, fn + ".json")
        if not os.path.isfile(p):
            continue
        d = json.load(open(p, encoding="utf-8"))
        for it in d.get("items", []):
            q = it.get("quality")
            if q and it.get("name"):
                out[cat][it["name"]] = q
    return out


def build_tables(cards, dry):
    """品阶固定表.json / 卡名模板.json / 卡片主键清单.csv / 卡片主键.sqlite。"""
    # 品阶固定表：图鉴 quality 优先，S1 表兜底
    tp = os.path.join(SHOP, "品阶固定表.json")
    old = json.load(open(tp, encoding="utf-8")) if os.path.isfile(tp) else {}
    tab = load_tier_from_catalogs()
    for cat, sub in (("英雄", "英雄"), ("效果", "效果"), ("装备", "装备")):
        for k, v in old.get("表", {}).get(cat, {}).items():
            sub_map = tab.setdefault(cat, {})
            sub_map.setdefault(k, v)
    new_tab = {"说明": old.get("说明", "") + "；S2 重提：quality 优先，S1 兜底", "表": tab,
               "关键字兜底": old.get("关键字兜底", [])}
    if not dry:
        json.dump(new_tab, open(tp, "w"), ensure_ascii=False, indent=1)

    # 卡名模板.json：新条目按规格重裁，牌背条目沿用
    kp = os.path.join(SHOP, "卡名模板", "卡名模板.json")
    oldk = json.load(open(os.path.join(BACKUP, "商店拟合用", "卡名模板", "卡名模板.json"), encoding="utf-8")) \
        if os.path.isfile(os.path.join(BACKUP, "商店拟合用", "卡名模板", "卡名模板.json")) else {}
    outk = {k: v for k, v in oldk.items() if v.get("类别") == "牌背"}
    for cat in CATS:
        for (name, rid), files in sorted(cards[cat].items()):
            if "image" not in files:
                continue
            face_rel = f"{cat}/{cat}_{name}_{rid}_主卡图.webp"
            outk[f"{KAMING_CAT[cat]}__{name}"] = {
                "src": face_rel, "box": list(KAMING_BOX), "size": [355, 53],
                "fixed": True, "content": "卡名", "类别": KAMING_CAT[cat]}
    if not dry:
        json.dump(outk, open(kp, "w"), ensure_ascii=False, indent=1)

    # 卡片主键清单.csv + sqlite
    rows = []
    for cat in CATS:
        c = cat.replace("牌", "")
        for (name, rid), files in sorted(cards[cat].items()):
            if "image" not in files:
                continue
            t = tab.get(c, {}).get(name)
            star = f"{t}点" if t else "?点"
            rows.append([c, name, t or "", f"{name}+{t}星" if t else name,
                         f"{cat}/{cat}_{name}_{rid}_主卡图.webp",
                         f"卡名模板/{KAMING_CAT[cat]}/{name}.png",
                         f"等级标识/{star}/{cat}_{name}_{rid}_主卡图.webp" if t else "",
                         f"等级标识/规则/{star}/规则.npz" if t else ""])
    if not dry:
        with open(os.path.join(SHOP, "卡片主键清单.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["类别", "名称", "星级", "主键", "卡面模板", "卡名模板", "徽记裁片", "徽记模板"])
            w.writerows(rows)
        db = sqlite3.connect(os.path.join(SHOP, "卡片主键.sqlite"))
        db.executescript("""
        CREATE TABLE IF NOT EXISTS 卡片主键 (名称 TEXT, 星级 INTEGER, 类别 TEXT, 主键 TEXT,
            卡面模板 TEXT, 卡名模板 TEXT, 徽记裁片 TEXT, 徽记模板 TEXT, PRIMARY KEY (名称, 星级));
        CREATE TABLE IF NOT EXISTS 品阶 (类别 TEXT, 名称 TEXT, 品阶 INTEGER, PRIMARY KEY (类别, 名称));
        CREATE TABLE IF NOT EXISTS 价格 (类别 TEXT, 名称 TEXT, 价格能量 INTEGER, PRIMARY KEY (类别, 名称));
        CREATE TABLE IF NOT EXISTS 说明 (键 TEXT, 值 TEXT);
        CREATE TABLE IF NOT EXISTS 品阶说明 (键 TEXT, 值 TEXT);
        """)
        for r in rows:
            c, name, t, key, face, kam, cut, tpl = r
            db.execute("INSERT OR REPLACE INTO 卡片主键 VALUES (?,?,?,?,?,?,?,?)",
                       (name, t or None, c, key, face, kam, cut, tpl))
        for c, sub in tab.items():
            for name, v in sub.items():
                db.execute("INSERT OR REPLACE INTO 品阶 VALUES (?,?,?)", (c, name, v))
        db.commit()
        db.close()
    return len(rows), {c: len(tab.get(c, {})) for c in ("英雄", "效果", "装备")}


def rebuild_sift(dry):
    """与 商店卡识别._ensure_sift 同参数重建 SIFT 特征库。"""
    if dry:
        return 0
    import cv2
    import numpy as np
    sift = cv2.SIFT_create(nfeatures=400)
    ds, labels, entries = [], [], []
    for folder in ("英雄牌", "效果牌", "装备牌", "牌背"):
        d = os.path.join(SHOP, folder)
        if not os.path.isdir(d):
            continue
        seen = set()
        for f in sorted(glob.glob(os.path.join(d, "*"))):
            b = os.path.basename(f)
            core = b.rsplit("_", 2)[0]
            nm = core.split("_", 1)[1] if "_" in core else b.rsplit(".", 1)[0]
            if nm in seen:
                continue
            try:
                im = np.asarray(Image.open(f).convert("L"))
            except Exception:
                continue
            seen.add(nm)
            k, dd = sift.detectAndCompute(im, None)
            if dd is None or len(dd) < 10:
                continue
            entries.append((folder, nm))
            ds.append(dd)
            labels += [len(entries) - 1] * len(dd)
    D = np.vstack(ds).astype(np.float32)
    L = np.array(labels)
    np.save(os.path.join(SHOP, "卡面特征库_desc.npy"), D)
    np.save(os.path.join(SHOP, "卡面特征库_labels.npy"), L)
    json.dump(entries, open(os.path.join(SHOP, "卡面特征库_entries.json"), "w"), ensure_ascii=False)
    return len(entries)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    dry = args.dry_run

    cards, talent = collect()
    for cat in CATS:
        n_img = sum(1 for v in cards[cat].values() if "image" in v)
        print(f"源 {cat}: {len(cards[cat])} 条目（主卡图 {n_img}）")
    print(f"源 天赋牌: {len(talent)} 条目")

    backup(dry)
    n = build_atlas(cards, talent, dry)
    counts = build_shop(cards, dry)
    carry_over(dry)
    n_rows, tier_counts = build_tables(cards, dry)
    n_sift = rebuild_sift(dry)
    print(f"图鉴文件 {n}；商店卡面 {counts['face']}；模板要素 {counts['elem']}；卡名模板 {counts['kaming']}；星徽裁片 {counts['star']}；SIFT 条目 {n_sift}")
    print(f"主键清单 {n_rows} 行；品阶覆盖 {tier_counts}")


if __name__ == "__main__":
    main()
