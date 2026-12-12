import glob, importlib.util, os, sys
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

# bench 钩子
spec = importlib.util.spec_from_file_location('bench_identify', os.path.join(ROOT, 'tools', 'bench_identify.py'))
bi = importlib.util.module_from_spec(spec); spec.loader.exec_module(bi)
# 从 manifest 找一张有备战席槽位的帧
import csv
frame = None
with open(os.path.join(ROOT, '日志', '卡牌归类_1211-1212', 'manifest.csv'), encoding='utf-8-sig') as f:
    for r in csv.DictReader(f):
        if r['来源'] == 'b' and r['牌名'] != '未识别':
            frame = r['帧']; break
img = None
for date in ('2026-12-11', '2026-12-12'):
    p = os.path.join(ROOT, '日志', '动作截图', date, frame)
    if os.path.isfile(p):
        img = p; break
assert img, frame
meta = bi.identify_pil(Image.open(img), img)
print('bench slots:', meta['slot_count'], [c['name'] for c in meta['cards']])

# 商店钩子
spec2 = importlib.util.spec_from_file_location('shop_card', os.path.join(ROOT, '图鉴', '拟合用', '商店拟合用', '商店卡识别.py'))
mod = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(mod)
rec = mod.ShopCardRecognizer()
line, m = rec.recognize(Image.open(img).convert('RGB'), with_price=False)
print('shop recognize:', line)

day = __import__('time').strftime('%Y-%m-%d')
d = os.path.join(ROOT, '日志', '裁片归档', day)
files = os.listdir(d) if os.path.isdir(d) else []
print('归档目录:', d, '文件数:', len(files), 'b:', sum(f.startswith('b_') for f in files), 's:', sum(f.startswith('s_') for f in files))
