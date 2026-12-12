import glob, os, sys, time
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import wanxiangqi_state_rules as wsr

fs = sorted(glob.glob('/Users/sun/workspace/AotolayWanxiangqi/日志/动作截图/2026-12-12/*.jpg'))[::300][:10]
t0 = time.time()
for f in fs:
    im = Image.open(f).convert('RGB')
    t1 = time.time()
    r = wsr.judge(im)
    print(f'{os.path.basename(f)} -> {r.label} (score={r.score:.1f}, state={r.state}, shop={r.shop_open}) {time.time()-t1:.3f}s')
print(f'avg {(time.time()-t0)/len(fs):.3f}s/帧')
