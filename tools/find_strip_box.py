#!/usr/bin/env python3
"""反推名字条模版在整卡面里的裁切框：模版在卡面上滑窗像素全等/最近匹配。"""
import glob
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOP = os.path.join(ROOT, "图鉴", "拟合用", "商店拟合用")


def find_box(tpl_path, face_path):
    tpl = np.asarray(Image.open(tpl_path).convert("RGB"), dtype=np.int16)
    face = np.asarray(Image.open(face_path).convert("RGB"), dtype=np.int16)
    th, tw = tpl.shape[:2]
    fh, fw = face.shape[:2]
    best = None
    for y in range(0, fh - th + 1):
        for x in range(0, fw - tw + 1):
            d = np.abs(face[y : y + th, x : x + tw] - tpl).mean()
            if best is None or d < best[0]:
                best = (d, x, y)
    return best


def main():
    pairs = [
        ("模板要素/英雄名/英雄牌/英雄牌__大司命.png", "英雄牌/英雄牌_大司命_5171_主卡图.webp"),
        ("模板要素/英雄名/英雄牌/英雄牌__上官婉儿.png", "英雄牌/英雄牌_上官婉儿_5131_主卡图.webp"),
        ("模板要素/效果装备名/效果牌/效果牌__一线生机.png", "效果牌/效果牌__一线生机_7037_主卡图.webp"),
        ("卡名模板/英雄/李信.png", "英雄牌/英雄牌_李信_5071_主卡图.webp"),
    ]
    for tpl_rel, face_rel in pairs:
        tp = os.path.join(SHOP, tpl_rel)
        fp = os.path.join(SHOP, face_rel)
        if not (os.path.isfile(tp) and os.path.isfile(fp)):
            cand = glob.glob(os.path.join(SHOP, face_rel.split("/")[0], "*" + face_rel.split("/")[1].split("_")[1] + "*"))
            fp = cand[0] if cand else None
            if not fp:
                print("MISS", tpl_rel, "|", face_rel)
                continue
        d, x, y = find_box(tp, fp)
        im = Image.open(tp)
        print(f"{tpl_rel}  tpl={im.size}  box=({x},{y},{x+im.width},{y+im.height})  meandiff={d:.2f}  face={os.path.basename(fp)}")


if __name__ == "__main__":
    main()
