#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""商店卡识别 —— Python 调用示例

其他 Python 程序（如 wanxiangqi_actions bot）这样调用：

    from 商店卡识别 import ShopCardRecognizer
    from PIL import Image

    rec = ShopCardRecognizer()          # 全局初始化一次（约15秒），之后一直复用
    line, meta = rec.recognize(Image.open('卡片.jpg').convert('RGB'))
    # line -> "hero:干将莫邪  price:3能量 1阶" 或 "未识别"

也可以直接把本文件当模块用：import 调用示例 里的 helper。
"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
from 商店卡识别 import ShopCardRecognizer

_rec = None


def get_recognizer():
    """懒加载单例：首次调用初始化，之后复用"""
    global _rec
    if _rec is None:
        _rec = ShopCardRecognizer()
    return _rec


def recognize_file(path):
    """输入：262x364 商店卡裁片路径；输出：(结果字符串, meta字典)"""
    rec = get_recognizer()
    return rec.recognize(Image.open(path).convert('RGB'))


def recognize_image(pil_image):
    """输入：PIL.Image（任意尺寸，内部自动缩到262x364）"""
    rec = get_recognizer()
    return rec.recognize(pil_image.convert('RGB'))


if __name__ == '__main__':
    # 演示：随便找两张裁片跑一下
    import glob
    sample = sorted(glob.glob('/Users/sun/Pictures/按规则归类/卡牌裁剪/一步到位1000/整卡/*.jpg'))[:2]
    for f in sample:
        line, meta = recognize_file(f)
        print(os.path.basename(f))
        print('  ->', line, '|', meta)
