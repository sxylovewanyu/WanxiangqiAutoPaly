#!/usr/bin/env python3
"""S2 模版三级验证：图鉴加载 / 商店识别器自识别 / 备战席名字条匹配。"""
import importlib.util
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main():
    ok = True

    # 1) wanxiangqi_art 图鉴加载
    import wanxiangqi_art as wa
    for include in (False, True):
        entries, mat = wa._atlas(str(wa.ATLAS_DIR), include_talent=include)
        print(f"[atlas] include_talent={include}: {len(entries)} 条目, 矩阵 {mat.shape}")
        ok &= len(entries) > 250
    ent2, mat2 = wa._awakened_atlas(str(wa.ATLAS_DIR))
    print(f"[atlas] 觉醒卡: {len(ent2)} 条目")
    ok &= len(ent2) > 50

    # 2) 商店识别器自识别（把 S2 卡面缩到识别输入 262x364 自己认自己）
    spec = importlib.util.spec_from_file_location(
        "shop_card", os.path.join(ROOT, "图鉴", "拟合用", "商店拟合用", "商店卡识别.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rec = mod.ShopCardRecognizer()
    shop = os.path.join(ROOT, "图鉴", "拟合用", "商店拟合用")
    tests = [
        ("英雄牌/英雄牌_苏烈_1941_主卡图.webp", "苏烈"),
        ("效果牌/效果牌_一线生机_7115_主卡图.webp", "一线生机"),
        ("装备牌/装备牌_红莲炎甲_643504_主卡图.webp", "红莲炎甲"),
    ]
    for rel, name in tests:
        p = os.path.join(shop, rel)
        if not os.path.isfile(p):
            print(f"[shop] MISSING {rel}")
            ok = False
            continue
        line, meta = rec.recognize(Image.open(p).convert("RGB"), with_price=False)
        hit = name in line and "未识别" not in line
        print(f"[shop] {name}: {line} ({meta}) {'OK' if hit else 'FAIL'}")
        ok &= hit

    # 3) 备战席名字条匹配（bench_identify 的匹配函数直测）
    spec2 = importlib.util.spec_from_file_location(
        "bench_identify", os.path.join(ROOT, "tools", "bench_identify.py"))
    bi = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(bi)
    for rel, name in [("英雄牌/英雄牌_李信_5071_主卡图.webp", "李信"),
                      ("装备牌/装备牌_破妄之刃_644101_主卡图.webp", "破妄之刃")]:
        p = os.path.join(shop, rel)
        if not os.path.isfile(p):
            print(f"[bench] MISSING {rel}")
            ok = False
            continue
        im = Image.open(p).convert("RGB")
        strip = im.crop((24, 296, 379, 349))  # 卡名模板.json 规格框
        top, score, second = bi.name_fit(strip)
        hit = top == name and score >= 0.75
        print(f"[bench] {name}: top={top} score={score:.3f} second={second:.3f} {'OK' if hit else 'FAIL'}")
        ok &= hit

    print("VALIDATION", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
