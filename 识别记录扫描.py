#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""商店/备战席识别记录（2026-12-10 用户要求）：扫今日对局内帧,明细落 CSV + 分布分析。"""
import sys, os, glob, random, csv, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
import wanxiangqi_strategy as ws
import wanxiangqi_actions as wa
import wanxiangqi_reader as wr

KEY = ('购买', '上阵', '出售', '拖拽', '拍卖', '刷新', '装备', '选择天赋', '使用', '出价')
frames = [f for f in sorted(glob.glob('日志/动作截图/2026-12-10/*.jpg')) if any(k in os.path.basename(f) for k in KEY)]
random.seed(42)
sample = random.sample(frames, min(40, len(frames)))
catalogs = wr.load_catalogs()
rows = []
bench_names = {}
shop_names = {}
scores = []
for fp in sample:
    base = os.path.basename(fp)[:15]
    img = Image.open(fp).convert('RGB').resize((2206, 1380))
    for c in ws.recognize_shop_cards(img):
        nm = c.get('name') or ''
        rows.append({'frame': base, 'type': '商店', 'slot': c.get('slot'), 'kind': c.get('kind', ''), 'name': nm, 'score': c.get('score')})
        if c.get('kind') == '牌背': shop_names['(牌背)'] = shop_names.get('(牌背)', 0) + 1
        elif nm:
            shop_names[nm] = shop_names.get(nm, 0) + 1
            if c.get('score'): scores.append(float(c['score']))
        else: shop_names('(空)') if False else shop_names.update({'(未认)': shop_names.get('(未认)', 0) + 1})
    for b in wa.read_hand_cards(img, wa.hand_band({}), catalogs):
        nm = b.get('text') or ''
        rows.append({'frame': base, 'type': '备战席', 'slot': '', 'kind': '', 'name': nm, 'score': ''})
        bench_names[nm] = bench_names.get(nm, 0) + 1
with open('日志/识别记录_1210.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['frame', 'type', 'slot', 'kind', 'name', 'score'])
    w.writeheader(); w.writerows(rows)
scores.sort()
avg = sum(scores) / len(scores) if scores else 0
low = sum(1 for s in scores if s < 0.65)
lines = [
 f'{datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")} ══════ 商店/备战席识别记录（{len(sample)} 帧样本）══════',
 f'[商店] 名称分布 TOP12: {sorted(shop_names.items(), key=lambda x: -x[1])[:12]}',
 f'[商店] 已认名槽分数: 均值 {avg:.3f} 中位 {scores[len(scores)//2] if scores else 0:.3f} 最低 {scores[0] if scores else 0:.3f}；<0.65 采信线占 {low}/{len(scores)}',
 f'[备战席] 卡名分布 TOP12: {sorted(bench_names.items(), key=lambda x: -x[1])[:12]}',
 f'明细已存 日志/识别记录_1210.csv（{len(rows)} 行）',
 '══════ 记录结束 ══════',
]
block = chr(10).join(lines)
open('日志/实时动作.log', 'a', encoding='utf-8').write(block + chr(10))
print(block)
