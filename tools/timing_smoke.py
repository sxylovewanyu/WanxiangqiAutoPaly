import glob, importlib.util, os, sys
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

spec = importlib.util.spec_from_file_location('bench_identify', os.path.join(ROOT, 'tools', 'bench_identify.py'))
bi = importlib.util.module_from_spec(spec); spec.loader.exec_module(bi)
imgs = []
for d in ('2026-12-13', '2026-12-12', '2026-12-11'):
    imgs = sorted(glob.glob(os.path.join(ROOT, '日志', '动作截图', d, '*.jpg')))
    if len(imgs) > 10:
        break
img = imgs[10]
bi.identify_pil(Image.open(img), img)

spec2 = importlib.util.spec_from_file_location('shop_card', os.path.join(ROOT, '图鉴', '拟合用', '商店拟合用', '商店卡识别.py'))
mod = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(mod)
rec = mod.ShopCardRecognizer()
rec.recognize(Image.open(img).convert('RGB'), with_price=False)

log = os.path.join(ROOT, '日志', '识别耗时.log')
print('--- 识别耗时.log 尾部 ---')
print(''.join(open(log, encoding='utf-8').readlines()[-5:]))
