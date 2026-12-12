# -*- coding: utf-8 -*-
"""备战席单图全链识别管线
输入一张图：
  1) 归一 2048x1281 → 判定槽位数/秘技有无
  2) 按布局规则裁切每张卡牌（秘技盒151+间隙33+等宽148+右卡155；n>=10 折叠压缩）
  3) 每卡固定位置切名字区域：卡内固定盒 x[12,143] y[0.82h,0.98h]；若卡宽<盒终点(折叠)，终点钳到卡宽
  4) 名字模板拟合（top>=0.75 且 边距>=0.03 采信）
  5) 低分回落卡牌拟合（秘技模板 → 备战席卡面模板 → 兼容识别）
输出：识别出的卡牌数组 [{index, name, score, method, bbox_xyxy_normalized, bbox_xywh_normalized, name_bbox_xyxy_normalized}]
用法：python3 tools/bench_identify.py <图片> [--out out.json]
"""
import sys, json, argparse, time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from hashlib import blake2b
from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image

try:
    import crop_archive
except ImportError:
    crop_archive = None
try:
    import recog_log
except ImportError:
    recog_log = None

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

W, H = 2048, 1281
SKILL_BOX, SKILL_GAP, PEEK, FULL = 151, 33, 148, 155
CEN = {'skill': 1024.5, 'plain': 1053.0}
CAP = {'skill': (1490, 307), 'plain': (1433, 367)}
YBAND = {'skill': (1137, 1281), 'plain': (1140, 1279)}

SHOP_DIR = PROJECT / '图鉴' / '拟合用' / '商店拟合用'
TEMPLATE_DIR = Path(__file__).resolve().with_name('备战席模板')
SKILL_TPL_DIR = SHOP_DIR / '技能卡模板'
LEGACY_NAME_DIRS = ('英雄', '装备', '锦囊', '变体')

# ---------- 布局：卡牌盒 ----------
def boxes_for(skill, n, *, crop_left=None):
    kind = 'skill' if skill else 'plain'
    if n == 0:
        return []
    if skill:
        if n == 1:
            T = SKILL_BOX
        elif n <= 9:
            T = SKILL_BOX + SKILL_GAP + (n - 2) * PEEK + FULL
        else:
            T = CAP['skill'][0]
    else:
        if n <= 9:
            T = FULL + (n - 1) * PEEK
        else:
            T = CAP['plain'][0]
    if crop_left is not None:
        L = crop_left
    elif n >= 10:
        L = CAP[kind][1]
    else:
        L = round(CEN[kind] - T / 2)
    boxes = []
    if skill:
        boxes.append((L, L + SKILL_BOX))
        x = L + SKILL_BOX + SKILL_GAP
        k = n - 2
    else:
        x = L
        k = n - 1
    if k > 0:
        w = (L + T - x - FULL) / k
        for i in range(k):
            boxes.append((round(x), round(x + w)))
            x += w
        boxes.append((round(x), L + T))
    elif skill and n >= 2:
        boxes.append((x, L + T))
    elif not skill and n == 1:
        boxes.append((L, L + T))
    return boxes

# ---------- 名字区域（固定位置 + 折叠钳位）----------
NAME_X0, NAME_X1_FIXED = 12, 143

def name_box(card_w, card_h):
    x1 = min(card_w, NAME_X1_FIXED)   # 折叠：终点钳到卡牌终点
    y0 = round(card_h * 0.82)
    y1 = round(card_h * 0.98)
    return (NAME_X0, y0, x1, y1)

# ---------- 名字匹配（双向拉伸 + 自适应二值 + 模糊）----------
def _otsu(g):
    hist, _ = np.histogram(g, bins=64, range=(0, 256))
    tot = hist.sum()
    w0 = np.cumsum(hist) / tot
    w1 = 1 - w0
    centers = np.arange(64) * 4 + 2
    mu = np.cumsum(hist * centers) / tot
    mu_t = mu[-1]
    with np.errstate(divide='ignore', invalid='ignore'):
        sb = (mu_t * w0 - mu) ** 2 / (w0 * w1)
    sb = np.nan_to_num(sb)
    return min(205.0, max(110.0, float(centers[int(np.argmax(sb))])))

def text_canvas(img):
    gray = img.convert('L')
    g = np.asarray(gray, dtype=np.float64)
    m = g > _otsu(g)
    ys, xs = np.where(m)
    if len(ys) < 8:
        return None
    rowp = m.sum(axis=1)
    keep = rowp >= max(2.0, 0.3 * rowp.max())
    ys2 = np.where(keep)[0]
    if len(ys2) < 4:
        return None
    ty0, ty1 = ys2.min(), ys2.max()
    band = m[ty0:ty1 + 1]
    colp = band.sum(axis=0)
    cols = np.where(colp >= max(1.0, 0.18 * colp.max()))[0]
    if len(cols) < 4:
        return None
    tx0, tx1 = cols.min(), cols.max()
    text = gray.crop((tx0, ty0, tx1 + 1, ty1 + 1)).resize((300, 33))
    canvas = Image.new('L', (355, 53), 0)
    canvas.paste(text, ((355 - 300) // 2, 10))
    return canvas

def abin_vec(canvas):
    from PIL import ImageFilter
    a = np.asarray(canvas, dtype=np.float64)
    nz = a[a > 0]
    th = (nz.max() + nz.min()) / 2 if len(nz) else 128.0
    b = ((a > th) * 255.0).astype(np.uint8)
    b = np.asarray(Image.fromarray(b).filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float64)
    v = b.ravel()
    n = float(np.linalg.norm(v))
    v = v / n if n > 1e-6 else v
    return np.nan_to_num(v)

@lru_cache(maxsize=1)
def bench_templates():
    manifest = json.loads((TEMPLATE_DIR / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['schema_version'] != 2:
        raise ValueError('备战席识别模板需要 v2 索引')
    return [
        (entry['name'], entry['kind'], TEMPLATE_DIR / manifest['assets'][entry['asset']]['path'])
        for key in manifest['scenes']['备战席位']
        for entry in (manifest['templates'][key],)
    ]


@lru_cache(maxsize=1)
def name_mat():
    rows, names = [], []
    for name, kind, path in bench_templates():
        if kind != '卡名':
            continue
        with Image.open(path) as image:
            canvas = text_canvas(image)
        if canvas is not None:
            rows.append(abin_vec(canvas))
            names.append(name)
    return np.stack(rows).astype(np.float32), names


def _rank(scores, names):
    order = np.argsort(-scores)
    top = names[int(order[0])]
    second = next((float(scores[j]) for j in order[1:] if names[j] != top), 0.0)
    return top, float(scores[order[0]]), second


@lru_cache(maxsize=1)
def _legacy_name_mat():
    names, vectors = [], []
    for category in LEGACY_NAME_DIRS:
        for path in sorted((SHOP_DIR / '卡名模板' / category).glob('*.png')):
            with Image.open(path) as image:
                canvas = text_canvas(image)
            if canvas is not None:
                names.append(path.stem.split('__')[0])
                vectors.append(abin_vec(canvas))
    return (np.stack(vectors).astype(np.float32), names) if vectors else (None, [])


def _confident_name(match):
    name, score, runner = match
    return bool(name and score >= NAME_TH and score - runner >= NAME_MARGIN)


def name_fit_many(strips):
    matches = [(None, 0.0, 0.0)] * len(strips)
    usable = []
    for i, strip in enumerate(strips):
        canvas = text_canvas(strip)
        if canvas is not None:
            usable.append((i, abin_vec(canvas)))
    if usable:
        matrix, names = name_mat()
        queries = np.stack([vec for _, vec in usable]).astype(np.float32).T
        scores = matrix @ queries
        legacy, legacy_names = _legacy_name_mat()
        legacy_scores = legacy @ queries if legacy is not None else None
        for col, (i, _) in enumerate(usable):
            match = _rank(scores[:, col], names)
            if legacy_scores is not None:
                previous = _rank(legacy_scores[:, col], legacy_names)
                if _confident_name(previous) and (
                    not _confident_name(match) or previous[0] != match[0]
                ):
                    match = previous
            matches[i] = match
    return matches


def name_fit(strip):
    return name_fit_many([strip])[0]


NAME_TH, NAME_MARGIN = 0.75, 0.03
ART_TH, ART_MARGIN = 0.90, 0.14


_RECOG = None
_SIFT_LOCK = Lock()
def rec():
    global _RECOG
    if _RECOG is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location('wq_shop_card_recognizer', SHOP_DIR / '商店卡识别.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _RECOG = mod.ShopCardRecognizer()
    return _RECOG

_SKILL = None
def skill_tpls():
    global _SKILL
    if _SKILL is None:
        _SKILL = []
        for p in sorted(SKILL_TPL_DIR.glob('*.png')):
            a = np.asarray(Image.open(p).convert('L').resize((32, 48)), dtype=np.float64)
            _SKILL.append((a - a.mean()) / (a.std() + 1e-6))
    return _SKILL

def _art_vec(image):
    rgb = image.convert('RGB')
    w, h = rgb.size
    roi = rgb.crop((round(w * .08), round(h * .12), round(w * .92), round(h * .76)))
    values = np.asarray(roi.resize((24, 24), Image.BILINEAR), dtype=np.float32)
    values -= values.mean()
    return (values / max(float(np.linalg.norm(values)), 1e-6)).ravel()


@lru_cache(maxsize=1)
def _card_images():
    names, images = [], []
    for name, kind, path in bench_templates():
        if kind == '卡名':
            continue
        with Image.open(path) as image:
            images.append(image.convert('RGB').resize((FULL, 144), Image.LANCZOS))
        names.append(name)
    return names, images


@lru_cache(maxsize=16)
def _art_mat(width):
    names, images = _card_images()
    width = min(width, FULL)
    matrix = np.stack([_art_vec(img.crop((0, 0, width, 144))) for img in images])
    return matrix, names


_CARD_MATCHES = OrderedDict()
_CARD_MATCHES_LOCK = Lock()
_FALLBACK_WORKERS = ThreadPoolExecutor(max_workers=4)


def card_fit_many(cards):
    matches = [None] * len(cards)
    pending = {}
    for i, card in enumerate(cards):
        key = (card.mode, card.size, blake2b(card.tobytes(), digest_size=16).digest())
        with _CARD_MATCHES_LOCK:
            cached = _CARD_MATCHES.get(key)
            if cached is not None:
                _CARD_MATCHES.move_to_end(key)
        if cached is None:
            pending.setdefault(key, []).append(i)
        else:
            matches[i] = cached

    by_width = {}
    skill = skill_tpls()
    for key, indices in pending.items():
        i = indices[0]
        card = cards[i]
        if skill:
            gray = np.asarray(card.convert('L').resize((32, 48)), dtype=np.float64)
            normalized = (gray - gray.mean()) / (gray.std() + 1e-6)
            if max(float((normalized * tpl).mean()) for tpl in skill) > 0.5:
                matches[i] = ('无穷镜像', 1.0, '秘技模板')
                continue
        by_width.setdefault(card.width, []).append((i, _art_vec(card)))
    for width, queries in by_width.items():
        matrix, names = _art_mat(width)
        scores = matrix @ np.stack([vec for _, vec in queries]).T
        for col, (i, _) in enumerate(queries):
            name, top, runner = _rank(scores[:, col], names)
            if top >= ART_TH and top - runner >= ART_MARGIN:
                matches[i] = name, top, '卡图'

    unresolved = [indices[0] for indices in pending.values() if matches[indices[0]] is None]
    if len(unresolved) > 1:
        jobs = [_FALLBACK_WORKERS.submit(_compat_card_fit, cards[i]) for i in unresolved]
        for i, job in zip(unresolved, jobs):
            matches[i] = job.result()
    elif unresolved:
        i = unresolved[0]
        matches[i] = _compat_card_fit(cards[i])

    for key, indices in pending.items():
        result = matches[indices[0]]
        for index in indices:
            matches[index] = result
        with _CARD_MATCHES_LOCK:
            _CARD_MATCHES[key] = result
            _CARD_MATCHES.move_to_end(key)
            if len(_CARD_MATCHES) > 512:
                _CARD_MATCHES.popitem(last=False)
    return matches


def card_fit(card_img):
    return card_fit_many([card_img])[0]

def _compat_card_fit(card_img):
    """沿用低信心卡的 SIFT、特殊卡面和装备图标回退。"""
    try:
        with _SIFT_LOCK:
            e, votes = rec()._sift_verify(card_img)
        if e is not None and e[0] != '牌背' and votes >= 3:
            return str(e[1]), float(votes), 'SIFT'
    except Exception:
        pass
    try:
        import wanxiangqi_art as art
        art_img = art.card_art(card_img, {'xywh': [0, 0, 1, 1]}, window=art.BENCH_ART_WINDOW)
        m = art.match_art(art_img, include_talent=True)
        score = float(m.get('score') or 0)
        name = m.get('name')
        if (m.get('kind') == '装备牌') or not name:
            icon = art.match_equipment_icon(card_img, (0, 0, card_img.width, card_img.height),
                                            sizes=(0.22, 0.28, 0.34, 0.40, 0.46, 0.52, 0.58),
                                            threshold=0.55, margin=0.05)
            if icon:
                return str(icon.get('name')), float(icon.get('score') or 0), '图标'
        runner = float(m.get('runner_score') or 0)
        if name and score >= 0.55 and score - runner >= 0.08:
            return str(name), score, '卡图'
        mn = m.get('match_name')
        if mn and score >= 0.55 and score - runner >= 0.08:
            return str(mn), score, '近似'
    except Exception:
        pass
    return '未识别', 0.0, '无'

# ---------- 主流程 ----------
_JUDGE = None
def judge_mod():
    global _JUDGE
    if _JUDGE is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location('judge_slots', PROJECT / 'tools' / 'judge_slots.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _JUDGE = mod
    return _JUDGE

_LAST_BENCH = None


def identify_pil(im, image_name='', *, action_epoch=None):
    """直接吃 PIL 图片的常驻入口（不走临时文件）。"""
    _t0 = time.perf_counter()
    global _LAST_BENCH
    if im.mode != 'RGB':
        im = im.convert('RGB')
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    if action_epoch is not None:
        # 槽位检测的顶边采样从 1127 行开始，卡面读到最后一行。
        key = (action_epoch, im.crop((0, 1127, W, H)).tobytes())
        cached = _LAST_BENCH
        if cached is not None and cached[0] == key:
            return dict(cached[1], image=str(image_name))
    verdict = judge_mod().judge_image(im, image_name)
    n = int(verdict.get('slot_count') or 0)
    skill = bool(verdict.get('skill_present'))
    kind = 'skill' if skill else 'plain'
    y0, y1 = YBAND[kind]
    ch = y1 - y0
    boxes = boxes_for(skill, n, crop_left=verdict.get('crop_left'))
    name_boxes = [name_box(x1 - x0, ch) for x0, x1 in boxes]
    strips = [
        im.crop((x0 + nx0, y0 + ny0, min(x0 + nx1, x1), y0 + ny1))
        for (x0, x1), (nx0, ny0, nx1, ny1) in zip(boxes, name_boxes)
    ]
    name_matches = name_fit_many(strips)
    fallback = {}
    out = []
    for i, ((x0, x1), (nx0, ny0, nx1, ny1), (name, score, score2)) in enumerate(
        zip(boxes, name_boxes, name_matches), 1
    ):
        confident = _confident_name((name, score, score2))
        if crop_archive is not None or not confident:
            card = im.crop((x0, y0, x1, y1))
            if crop_archive is not None:
                crop_archive.save(card, 'b', name)
            if not confident:
                fallback[i - 1] = card
        method = '名条' if confident else '无'
        out.append({
            'index': i,
            'name': name,
            'score': round(score, 3),
            'method': method,
            'bbox_xyxy_normalized': [round(x0 / W, 6), round(y0 / H, 6), round(x1 / W, 6), round(y1 / H, 6)],
            'bbox_xywh_normalized': [round(x0 / W, 6), round(y0 / H, 6), round((x1 - x0) / W, 6), round((y1 - y0) / H, 6)],
            'name_bbox_xyxy_normalized': [round((x0 + nx0) / W, 6), round((y0 + ny0) / H, 6),
                                          round(min(x0 + nx1, x1) / W, 6), round((y0 + ny1) / H, 6)],
        })
    for index, (name, score, method) in zip(fallback, card_fit_many(list(fallback.values()))):
        out[index].update(name=name, score=round(score, 3), method=method)
    meta = {'image': str(image_name), 'slot_count': n, 'skill_present': skill, 'cards': out}
    if recog_log is not None:
        recog_log.log('bench_identify', time.perf_counter() - _t0,
                      'slots=%s names=%s image=%s' % (n, ','.join(str(c['name']) for c in out), image_name))
    if action_epoch is not None:
        _LAST_BENCH = key, meta
    return meta


def identify_image(img_path):
    """文件路径入口（命令行/调用示例用）。"""
    return identify_pil(Image.open(img_path), str(img_path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    result = identify_image(args.image)
    js = json.dumps(result, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(js, encoding='utf-8')
        print('已写入', args.out)
    print(js)

if __name__ == '__main__':
    main()
