# -*- coding: utf-8 -*-
"""判定备战席槽数 + 秘技有无（宽度优先决策管线，纯视觉，无 OCR）。

管线（用户方案）:
  ① 先定总宽 T：行左界（顶边亮线首列，三信号备援）+ 布局放置反解出 T
     —— 实测直接像素扫描行宽不可靠（顶边断档切碎行、右缘被场景/装备转盘污染，
        直接测宽版在训练集仅 12/27）；左界是唯一稳定观测量，与 (秘技,数量,T) 一一对应
  ② 由 T 反解秘技有无与数量：T 对模型表 T(skill,n) 取最近（±12）
       无秘技: 155+(n-1)×148 (n=1..9); n>=10 封顶 1433
       有秘技: 151 / 339+(n-2)×148 (n=2..9); n>=10 封顶 1490
     155/151 近对用首卡模板仲裁；封顶行对齐卡缝与两侧边界后定数
"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
from PIL import Image

W, H = 2048, 1281
SKILL_BOX, SKILL_GAP, PEEK, FULL = 151, 33, 148, 155
CEN = {'skill': 1024.5, 'plain': 1053.0}
CAP = {'skill': (1490, 307, range(10, 21)), 'plain': (1433, 367, range(10, 21))}
PROJECT = Path(__file__).resolve().parents[1]
SKILL_TEMPLATE_DIR = PROJECT / '图鉴' / '拟合用' / '商店拟合用' / '技能卡模板'
TPL_THR = 0.5

def _models(skill):
    m = {}
    if skill:
        m[1] = 151
        for n in range(2, 10): m[n] = 339 + (n-2)*148
    else:
        for n in range(1, 10): m[n] = 155 + (n-1)*148
    return m

def _left_candidates(gray):
    act = _top_active(gray)
    cands = []
    xs = np.where(act[280:1850])[0]
    if len(xs): cands.append(int(xs.min()) + 280)
    seg = gray[1248:1278, :]
    tex = np.convolve(seg.std(axis=0), np.ones(25)/25, 'same')
    xs = np.where(tex[280:1850] > 8)[0]
    if len(xs): cands.append(int(xs.min()) + 280)
    stars = np.convolve(gray[1138:1176, :].max(axis=0), np.ones(5)/5, 'same')
    xs = np.where(stars[280:1850] > 190)[0]
    if len(xs): cands.append(int(xs.min()) + 280)
    return sorted(set(cands))


def _top_active(gray):
    top = 1137
    below = gray[top+4:top+12, :].mean(axis=0)
    above = gray[top-10:top-2, :].mean(axis=0)
    act = np.convolve(((below - above) > 18).astype(float), np.ones(7)/7, 'same') > 0.5
    return act

def _pitch_count(gray, left, right, skill):
    seg = gray[1155:1230, left:right]
    e = np.abs(np.diff(seg, axis=1)).mean(axis=0)
    e = e - e.mean()
    if len(e) < 80: return None
    c = np.correlate(e, e, 'full')[len(e)-1:]
    if c[0] <= 0: return None
    c = c / c[0]
    cap_total = CAP['skill' if skill else 'plain'][0]
    ns = range(10, 13 if skill else 15)
    usable = cap_total - (SKILL_BOX + SKILL_GAP if skill else 0) - FULL
    best = None
    for n in ns:
        k = (n - 2) if skill else (n - 1)
        p = usable / k
        lo, hi = max(1, int(p)-5), min(len(c)-1, int(p)+6)
        s = float(c[lo:hi].max()) if hi > lo else -9
        if best is None or s > best[0]: best = (s, n)
    return best[1]

_TEMPLATES = None
def _skill_templates():
    global _TEMPLATES
    if _TEMPLATES is None:
        root = SKILL_TEMPLATE_DIR
        _TEMPLATES = []
        for p in sorted(root.glob('shot_*_card_01.png')):
            with Image.open(p) as image:
                a = np.asarray(image.convert('L').resize((32, 48)), dtype=np.float64)
            _TEMPLATES.append((a - a.mean()) / (a.std() + 1e-6))
    return _TEMPLATES

def _skill_fusion(im, gray, left):
    tpl = _tpl_score(im, left)
    a = np.asarray(im.crop((max(0, left), 1145, left + SKILL_BOX, 1235)), dtype=np.float64)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    purple = float(((b > 80) & (b > g + 20) & (r > g + 5)).mean())
    bprof = np.convolve(gray[1150:1235, :].mean(axis=0), np.ones(5)/5, 'same')
    seg = bprof[left + SKILL_BOX - 6:left + SKILL_BOX + SKILL_GAP + 8]
    gap = float((seg < 58).mean()) if len(seg) else 0.0
    S = 0.55 * max(tpl, 0) + 0.30 * min(purple / 0.45, 1.0) + 0.15 * min(gap / 0.6, 1.0)
    return S, tpl, purple, gap

def _span_at(act, left, gap=55, lo=280, hi=1860):
    """顶边亮线里包含 left 的簇跨度（软校验用，断档/污染都可能导致偏差）。"""
    clusters, start, last = [], None, None
    for x in range(lo, hi):
        if act[x]:
            if start is None: start = x
            last = x
        elif start is not None and x - last > gap:
            clusters.append((start, last+1))
            start = None
    if start is not None:
        clusters.append((start, last+1))
    for a, b in clusters:
        if a - 8 <= left <= b + 8:
            return b - a
    return None

def _tpl_score(im, left):
    templates = _skill_templates()
    if not templates:
        return 0.0
    best = -9.0
    for dx in (-6, -3, 0, 3, 6):
        box = im.crop((max(0, left + dx), 1137, left + dx + SKILL_BOX, 1281)).convert('L').resize((32, 48))
        a = np.asarray(box, dtype=np.float64)
        a = (a - a.mean()) / (a.std() + 1e-6)
        best = max(best, max(float((a * t).mean()) for t in templates))
    return best

def _seam_profile(im):
    rgb = np.asarray(im.crop((0, 1147, W, 1270)), dtype=np.int16)
    gradient = np.abs(np.diff(rgb, axis=1)).max(axis=2)
    edge = np.r_[0, np.minimum(gradient, 60).mean(axis=0)]
    padded = np.pad(edge, 4, mode='edge')
    peaks = np.lib.stride_tricks.sliding_window_view(padded, 9).max(axis=1)
    return peaks - np.convolve(edge, np.ones(31) / 31, mode='same')


def _cap_seams(profile, skill):
    total, left, counts = CAP['skill' if skill else 'plain']
    right = left + total
    first = left + SKILL_BOX + SKILL_GAP if skill else left
    shifts = np.arange(-6, 7, 3)
    outer = np.minimum(profile[left + shifts], profile[right + shifts])
    candidates = []
    for count in counts:
        steps = count - (2 if skill else 1)
        borders = np.rint(np.linspace(first, right - FULL, steps + 1)).astype(int)
        internal = borders if skill else borders[1:]
        support = np.median(profile[internal[:, None] + shifts], axis=0)
        scores = support + 0.55 * outer
        index = int(scores.argmax())
        if outer[index] >= 6 and support[index] >= 7:
            candidates.append((float(scores[index]), count))
    candidates.sort(reverse=True)
    if not candidates or (len(candidates) > 1 and candidates[0][0] - candidates[1][0] < 2):
        return None
    return candidates[0][1]


def _edge(profile, x):
    return float(profile[x - 3:x + 4].max())


def _visible_end(profile, left, width, count):
    # 拖拽或悬浮时行首可能保留原位置，右侧可见牌数会短暂变化。
    right = left + width
    current = _edge(profile, right)
    if _edge(profile, left) < 8:
        return count
    if current < 3 and _edge(profile, right - PEEK) >= 12:
        return count - 1
    if current < 7 and _edge(profile, right + PEEK) >= 12:
        return count + 1
    return count


def _row_has_seams(profile, left, width, count):
    offsets = np.arange(-27, 28, 3)
    internal = np.rint(np.linspace(left, left + width - FULL, count)[1:]).astype(int)
    support = np.median(profile[internal[:, None] + offsets], axis=0)
    outer = np.minimum(profile[left + offsets], profile[left + width + offsets])
    return bool(np.any((support >= 3.5) & (outer >= 2)))


def _confirm_shifted_skill(im, left):
    templates = _skill_templates()
    if not templates:
        return None
    best = (0.78, None)
    for count, total in _models(True).items():
        anchor = round(CEN['skill'] - total / 2)
        if abs(left - anchor) > 110:
            continue
        for dx in (0, -6, 6):
            for dy in (0, 7, 14):
                x = anchor + dx
                box = im.crop((x, 1137 + dy, x + SKILL_BOX, 1281 + dy))
                gray = np.asarray(box.convert('L').resize((32, 48)), dtype=np.float64)
                normalized = (gray - gray.mean()) / (gray.std() + 1e-6)
                score = max(float((normalized * template).mean()) for template in templates)
                if score > best[0]:
                    best = (score, (count, total, x, score))
    return best[1]


def judge_image(im, image_name=''):
    """对一张 PIL 图片判槽数；``judge(path)`` 的常驻版入口。"""
    if im.mode != 'RGB':
        im = im.convert('RGB')
    if im.size != (W, H):
        im = im.resize((W, H))
    gray = np.asarray(im.convert('L'), dtype=np.float64)
    cands = _left_candidates(gray)
    fusions = {c: _skill_fusion(im, gray, c) for c in cands}
    tpls = {c: fusions[c][1] for c in cands}
    skill = any(fusions[c][0] > TPL_THR for c in cands)
    kind = 'skill' if skill else 'plain'
    cap_total, cap_left, _ = CAP[kind]
    best = None
    for left in cands:
        tpl = tpls[left]
        if skill and fusions[left][0] < TPL_THR - 0.15:
            continue
        if abs(left - cap_left) <= 10:
            T = cap_total
            n = _pitch_count(gray, left, cap_left + cap_total, skill)
            if n is None:
                continue
            cand = (30, left, T, n, 'cap+pitch', tpl)
        else:
            fit = None
            for n, T in _models(skill).items():
                pred = CEN[kind] - T / 2
                d = abs(left - pred)
                if fit is None or d < fit[0]:
                    fit = (d, n, T)
            cand = (-fit[0], left, fit[2], fit[1], 'centred', tpl)
        if best is None or cand[0] > best[0]:
            best = cand
    profile = _seam_profile(im)
    capped = _cap_seams(profile, skill)
    if capped is not None:
        left = cap_left
        best = (30, left, cap_total, capped, 'cap+seams', _tpl_score(im, left))
        if left not in fusions:
            fusions[left] = _skill_fusion(im, gray, left)

    empty = {'image': Path(image_name).name if image_name else '', 'slot_count': 0,
             'skill_present': False, 'T': 0, 'low_confidence': True}
    if best is None or best[0] < -35:
        return empty
    fit_score, left, T, n, mode, tpl = best
    crop_left = None
    if not skill and mode == 'centred' and n < 9:
        confirmed = _confirm_shifted_skill(im, left)
        if confirmed is not None:
            n, T, crop_left, tpl = confirmed
            if n == 2 and _edge(profile, crop_left + SKILL_BOX) >= 12 and _edge(profile, crop_left + T) < 3:
                n, T = 1, SKILL_BOX
            skill = True
            kind = 'skill'
            mode = 'skill-template'
    if not skill and mode == 'centred' and 2 <= n <= 8:
        anchor = round(CEN['plain'] - T / 2)
        visible = _visible_end(profile, anchor, T, n)
        if visible != n:
            T += (visible - n) * PEEK
            n = visible
            crop_left = anchor
            mode = 'visible-end'
    if not skill and n >= 8 and mode in ('centred', 'cap+pitch'):
        anchor = round(CEN['plain'] - T / 2) if mode == 'centred' else cap_left
        if not _row_has_seams(profile, anchor, T, n):
            return empty
    # 软校验：直接测宽的顶边跨度 vs 模型 T
    act = _top_active(gray)
    span = _span_at(act, left)
    span_diff = abs(span - T) if span is not None else None
    reasons = []
    # 模板边缘：秘技判定最危险区（训练集 0.48 翻车点）
    if mode != 'skill-template' and abs(fusions[left][0] - TPL_THR) < 0.10:
        reasons.append('秘技融合分边缘')
    # 次优模型间距：卡数判定歧义
    model_list = sorted(abs(left - (CEN[kind] - total / 2)) for total in _models(skill).values())
    if len(model_list) > 1 and model_list[1] - model_list[0] < 12:
        reasons.append('卡数拟合歧义')
    if mode == 'cap+pitch':
        reasons.append('封顶卡距弱')
    return {'image': Path(image_name).name if image_name else '', 'slot_count': n, 'skill_present': skill,
            'T': T, 'span': span, 'span_diff': span_diff, 'tpl': round(tpl, 2), 'fusion': round(fusions[left][0], 2),
            'row_left': left, 'crop_left': crop_left, 'mode': mode, 'low_confidence': bool(reasons), 'reasons': reasons}


def judge(img_path):
    return judge_image(Image.open(img_path), str(img_path))


if __name__ == '__main__':
    ok_n = ok_s = total = 0
    for p in sys.argv[1:]:
        r = judge(p)
        stem = Path(p).stem
        expect_n = int(stem) if stem.isdigit() else None
        expect_s = 'bench_crop_skill' in str(p)
        if expect_n is not None:
            total += 1
            gn = r['slot_count'] == expect_n
            gs = r['skill_present'] == expect_s
            ok_n += gn
            ok_s += gs
            print(json.dumps(r, ensure_ascii=False), ('数✓' if gn else f'数✗({expect_n})'), ('技✓' if gs else '技✗'))
        else:
            print(json.dumps(r, ensure_ascii=False))
    print(f'槽数 {ok_n}/{total}  秘技 {ok_s}/{total}')
