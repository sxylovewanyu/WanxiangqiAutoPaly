#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""识别调试（2026-12-10 用户要求）：把当前状态/商店/备战席三路识别的原始返回
输出到 日志/实时动作.log（可读摘要）和 日志/识别调试.json（完整结构）。"""
import sys, os, io, json, subprocess, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
import wanxiangqi_strategy as ws
import wanxiangqi_actions as wa
import wanxiangqi_reader as wr

ADB = '/Users/sun/Library/Application Support/com.tencent.yybmac/reshub/ff8e64f990/app/online/VMS_5000/vms/tools/adb'
out = subprocess.run([ADB, '-s', 'emulator-5554', 'exec-out', 'screencap', '-p', '-d', '2'], capture_output=True)
img = Image.open(io.BytesIO(out.stdout)).convert('RGB').resize((2206, 1380))

state, info = ws.detect_state(img)
shop = ws.recognize_shop_cards(img)
bench = wa.read_hand_cards(img, wa.hand_band({}), wr.load_catalogs())

now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
data = {'time': now, 'state': state, 'state_info': info, 'shop': shop, 'bench': bench}
with open('日志/识别调试.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=1, default=str)

def fmt(rows):
    return '; '.join(str({k: r.get(k) for k in ('slot', 'kind', 'text', 'name', 'score', 'star', 'price', 'centre') if k in r}) for r in rows) or '(空)'

lines = [
    f'{now} ══════ 识别调试（用户要求）══════',
    f'[状态识别] detect_state → state={state!r}  info={json.dumps(info, ensure_ascii=False, default=str)[:300]}',
    f'[商店识别] recognize_shop_cards → {fmt(shop)}',
    f'[备战席识别] read_hand_cards → {fmt(bench)}',
    '══════ 识别调试结束（完整数据见 日志/识别调试.json）══════',
]
block = chr(10).join(lines)
with open('日志/实时动作.log', 'a', encoding='utf-8') as f:
    f.write(block + chr(10))
print(block)
