#!/usr/bin/env python3
"""Compare S1 atlas templates with S2 export images (md5), report changes."""
import glob, hashlib, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S1 = os.path.join(ROOT, "图鉴")
S2 = os.path.join(ROOT, "图鉴S2", "拟合用", "备战席拟合用")
FIELD = {"主卡图": "image", "缩略图": "thumbnail", "觉醒卡": "awakeImage"}


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


for cat in ("英雄牌", "效果牌", "装备牌", "天赋牌"):
    s2dir = os.path.join(S2, cat)
    if not os.path.isdir(s2dir):
        s2dir = os.path.join(ROOT, "图鉴S2", cat)  # talent lives at top level
    s2 = {}
    for p in glob.glob(os.path.join(s2dir, "*")):
        m = re.match(r"(.+?)_(\d+)_(image|thumbnail|awakeImage)\.webp$", os.path.basename(p))
        if m:
            s2[(m.group(2), m.group(3))] = p
    same = diff = missing = 0
    changed = []
    for p in glob.glob(os.path.join(S1, cat, "*")):
        m = re.match(r".+?_(.+?)_(\d+)_(主卡图|缩略图|觉醒卡)\.webp$", os.path.basename(p))
        if not m:
            continue
        key = (m.group(2), FIELD[m.group(3)])
        q = s2.get(key)
        if not q:
            missing += 1
        elif md5(p) == md5(q):
            same += 1
        else:
            diff += 1
            changed.append(os.path.basename(p))
    print(f"{cat}: same={same} changed={diff} s1_only={missing} s2_files={len(s2)}")
    for c in changed[:8]:
        print("   ~", c)
