#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""识别率评测 v2：只统计对局内帧（购买/上阵/出售/拖拽/拍卖等动作帧）。"""
import sys, os, glob, random, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
import wanxiangqi_strategy as ws
import wanxiangqi_actions as wa
import wanxiangqi_reader as wr

KEY = ('购买', '上阵', '出售', '拖拽', '拍卖', '刷新', '装备', '选择天赋', '使用')
frames = [f for f in sorted(glob.glob('日志/动作截图/2026-12-10/*.jpg')) if any(k in os.path.basename(f) for k in KEY)]
random.seed(7)
sample = random.sample(frames, min(25, len(frames)))
catalogs = wr.load_catalogs()
st_ok = 0; st_names = {}; slots = 0; named = 0; back = 0; sc_sum = 0.0; sc_n = 0
bf = 0; bc = 0
for fp in sample:
    img = Image.open(fp).convert('RGB').resize((2206, 1380))
    st, _ = ws.detect_state(img)
    if st != '未识别':
        st_ok += 1; st_names[st] = st_names.get(st, 0) + 1
    for c in ws.recognize_shop_cards(img):
        slots += 1
        if c.get('kind') == '牌背': back += 1
        elif c.get('name'): named += 1
        sc = c.get('score')
        if sc and c.get('kind') != '牌背': sc_sum += float(sc); sc_n += 1
    bench = wa.read_hand_cards(img, wa.hand_band({}), catalogs)
    if bench: bf += 1; bc += len(bench)
n = len(sample)
avg = sc_sum / sc_n if sc_n else 0
lines = [
 f'{datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")} ══════ 识别率评测v2（对局内帧 {n} 张）══════',
 f'[状态识别] 命中 {st_ok}/{n} = {st_ok*100//n}%  分布:{st_names}',
 f'[商店识别] 槽位 {slots}：认名 {named}、牌背 {back}、空/未认 {slots-named-back}；非牌背槽均分 {avg:.3f}',
 f'[备战席] 含卡帧 {bf}/{n} = {bf*100//n}%  共 {bc} 张（{bc/n:.1f} 张/帧）',
 '══════ 评测结束 ══════',
]
block = chr(10).join(lines)
open('日志/实时动作.log', 'a', encoding='utf-8').write(block + chr(10))
print(block)
