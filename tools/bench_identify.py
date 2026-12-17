# -*- coding: utf-8 -*-
"""备战席单图全链识别管线
输入一张图：
  1) 归一 2048x1281 → 判定槽位数/秘技有无
  2) 按布局规则裁切每张卡牌（秘技盒151+间隙33+等宽148+右卡155；n>=10 折叠压缩）
  3) 每卡固定位置切名字区域：卡内固定盒 x[12,143] y[0.82h,0.98h]；若卡宽<盒终点(折叠)，终点钳到卡宽
  4) 名字模板拟合（top>=0.75 且 边距>=0.03 采信）
  5) 低分走专项实拍名条 + 卡图、精确 OCR，再回落原卡面识别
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
import wanxiangqi_special_cards as special
import wanxiangqi_card_hash as card_hash

W, H = 2048, 1281
SKILL_BOX, SKILL_GAP, PEEK, FULL = 151, 33, 148, 155
CEN = {'skill': 1024.5, 'plain': 1053.0}
CAP = {'skill': (1490, 307), 'plain': (1433, 367)}
YBAND = {'skill': (1137, 1281), 'plain': (1140, 1279)}

SHOP_DIR = PROJECT / '图鉴' / '拟合用' / '商店拟合用'
TEMPLATE_DIR = PROJECT / '图鉴' / '识别模板'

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
    # 实机复印机的名条与安琪拉近似，旧图鉴只有超级复印机。
    copier = PROJECT / "config/state_templates/bench_copier.png"
    if copier.is_file():
        with Image.open(copier) as image:
            rows.append(abin_vec(text_canvas(image)))
            names.append("复印机")
    return np.stack(rows).astype(np.float32), names


def _rank(scores, names):
    order = np.argsort(-scores)
    top = names[int(order[0])]
    second = next((float(scores[j]) for j in order[1:] if names[j] != top), 0.0)
    return top, float(scores[order[0]]), second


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
        for col, (i, _) in enumerate(usable):
            matches[i] = _rank(scores[:, col], names)
    return matches


@lru_cache(maxsize=1)
def _special_bench_bank():
    return special.bench_bank(text_canvas, abin_vec)


def _special_bench_match(im, boxes, y0, y1, strips, name_matches, skill):
    """Supplement weak legacy slots; keep strong unrelated cards unchanged."""
    needed = {}
    strong = {}
    name_hints = {}
    collision = {"古币", "破损古币", "精致古币", "古币多多", "镜像", "无穷镜像", "万镜"}
    for i, ((x0,x1), strip, match) in enumerate(zip(boxes,strips,name_matches)):
        is_special_slot = skill and i == 0
        legacy_name,legacy_score,_ = match
        # The dedicated skill slot is not proof of any particular chessmaster.
        if not is_special_slot and _confident_name(match) and legacy_name not in collision:
            continue
        if strip.width < 53:
            continue
        card=im.crop((x0,y0,x1,y1))
        a0 = y0+round((y1-y0)*.79)
        a1 = min(im.height,y1+2)
        alt=im.crop((x0+5,a0,x1-3,a1))
        if alt.width<=0 or alt.height<=0:continue
        picks=special.bench_scores(card,(strip,alt),_special_bench_bank(),text_canvas,abin_vec)
        if not picks:
            if is_special_slot or not _confident_name(match):
                needed[i]=alt
                name_hints[i]={}
            continue
        r, score, art_score, method=picks[0]
        if method=="实机名条+卡图" and (r["name"]!="无穷镜像" or is_special_slot):
            strong[i]=(r,score,method)
            continue
        if is_special_slot or (not _confident_name(match) and score>=.62) or (
            legacy_name in collision and r["name"]!=legacy_name and score>=max(.72,legacy_score+.035)
        ):
            needed[i]=alt
            name_hints[i]={q[0]["key"]:q[1] for q in picks}
    if needed:
        import wanxiangqi_actions as wa
        try:
            verified=special.localized_ocr(dict(list(needed.items())[:5]),wa.read_visible_texts)
        except (OSError,ValueError,KeyError,RuntimeError):
            verified={}
        for i,row in verified.items():
            has_real_reference = bool(row["bench"])
            if (row["key"] in name_hints[i] or has_real_reference
                    or row.get("exact_live_ocr_only")
                    or (skill and i==0 and row.get("player_id"))):
                if row["name"] == "无穷镜像" and not (skill and i==0):
                    continue
                strong[i]=(row, max(.80,name_hints[i].get(row["key"],0)), "专项精确OCR")
    return strong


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



def warm_reference_data(shared_recognizer=None):
    """Warm stable template banks off the round's critical path."""
    global _RECOG
    if shared_recognizer is not None:
        with _SIFT_LOCK:
            if _RECOG is None:
                _RECOG = shared_recognizer
    judge_mod()
    name_mat()
    _special_bench_bank()
    card_hash.warm()
    from tools import bench_dense_names
    widths = {name_box(r-l, 139)[2]-NAME_X0
              for skill in (False,True) for count in (13,14)
              for l,r in boxes_for(skill,count)}
    bench_dense_names.warm(bench_templates, widths)
    for width in (FULL, PEEK, SKILL_BOX):
        _art_mat(width)
    import wanxiangqi_art as art
    # 模板匹配失败才会走图鉴和装备回退，却最容易把首张帧卡住。
    art._atlas(include_talent=True)
    art._awakened_atlas()
    art._equipment_icons()
    with _SIFT_LOCK:
        # 后台等待同一个 SIFT 实例加载完；不让备战线程首次重建。
        rec()._ensure_sift()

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
    for key, indices in pending.items():
        i = indices[0]
        card = cards[i]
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


def _disabled_mirror(image, box):
    """禁用镜像的插图黑白，左上保留红色禁用标记，不能按英雄卡图回退。"""
    x,y,r,b = box
    if r-x < 60 or b-y < 100:
        return False
    card = np.asarray(image.crop(box), dtype=np.int16)
    art = card[38:100,9:-8]
    badge = card[:36,:40]
    red = (badge[:,:,0] - badge[:,:,1] > 35) & (badge[:,:,0] - badge[:,:,2] > 25)
    return np.mean(np.ptp(art,axis=2) < 12) > .94 and red.sum() > 35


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
    dense = n > 12
    if dense:
        from tools import bench_dense_names
        dense_strips = strips
        if skill:
            # With a secret slot, live normal-card captions sit ~3 reference pixels higher.
            dense_strips = [im.crop((x0+nx0, y0+ny0-3, min(x0+nx1,x1), y0+ny1-3))
                           if i else strips[0]
                           for i,((x0,x1),(nx0,ny0,nx1,ny1)) in enumerate(zip(boxes,name_boxes))]
        dense_matches = [bench_dense_names.match(strip, bench_templates, skill_layout=skill)
                         if not (skill and i==0) else (None,0.0,"无")
                         for i,strip in enumerate(dense_strips)]
        # Confirmed normal names need no legacy art fallback. Preserve the dedicated
        # secret slot and the existing special-card name+art / exact-OCR paths.
        name_matches = [(name,max(score,.75),0.0) if name else (None,0.0,0.0)
                        for name,score,_ in dense_matches]
    else:
        name_matches = name_fit_many(strips)
    specialized = _special_bench_match(im, boxes, y0, y1, strips, name_matches, skill)
    fallback = {}
    conflicting = set()
    out = []
    for i, ((x0, x1), (nx0, ny0, nx1, ny1), (name, score, score2)) in enumerate(
        zip(boxes, name_boxes, name_matches), 1
    ):
        special_match = specialized.get(i-1)
        confirmed_skill = skill and i == 1
        if dense:
            name, score, dense_method = dense_matches[i-1]
            if special_match and name and special_match[0]["name"] != name:
                # Independent strong disagreement is not enough evidence for a live action.
                conflicting.add(i)
                special_match = None
                name = None
            confident = bool(special_match or name)
        else:
            confident = bool(special_match) or (not confirmed_skill and _confident_name((name, score, score2)))
        if special_match:
            row, score, special_method = special_match
            name = row['name']
        if crop_archive is not None or not confident:
            card = im.crop((x0, y0, x1, y1))
            if crop_archive is not None:
                crop_archive.save(card, 'b', name)
            if not confident and not confirmed_skill and not dense:
                fallback[i - 1] = card
        if not confident:
            name = '未识别'
        method = special_method if special_match else (dense_method if dense else '名条') if confident else '无'
        row = special_match[0] if special_match else special.exact(name, 'bench')
        name_shift = -3 if dense and skill and not confirmed_skill and not special_match else 0
        out.append({
            'index': i,
            'name': name,
            'score': round(score, 3),
            'method': method,
            'special_card': special.public_meta(row) if row else None,
            'bbox_xyxy_normalized': [round(x0 / W, 6), round(y0 / H, 6), round(x1 / W, 6), round(y1 / H, 6)],
            'bbox_xywh_normalized': [round(x0 / W, 6), round(y0 / H, 6), round((x1 - x0) / W, 6), round((y1 - y0) / H, 6)],
            'name_bbox_xyxy_normalized': [round((x0 + nx0) / W, 6), round((y0 + ny0 + name_shift) / H, 6),
                                          round(min(x0 + nx1, x1) / W, 6), round((y0 + ny1 + name_shift) / H, 6)],
        })
    fallback_matches = card_fit_many(list(fallback.values())) if fallback else ()
    for index, (name, score, method) in zip(fallback, fallback_matches):
        row = special.exact(name,'bench')
        out[index].update(name=name, score=round(score, 3), method=method,
                          special_card=special.public_meta(row) if row else None)
    for item,(left,right) in zip(out,boxes):
        if _disabled_mirror(im,(left,y0,right,y1)):
            row = special.exact("镜像","bench")
            item.update(name="镜像", method="禁用镜像", disabled=True,
                        special_card=special.public_meta(row) if row else None)
        elif item['index'] not in conflicting and not (skill and item['index'] == 1):
            hit = None
            if item['name'] in ('庄周', '未识别') and card_hash.enabled():
                crop = im.crop((left,y0,right,y1))
                # One audited collision is allowed to correct an existing name,
                # but only from the separate dark-title and portrait bank.
                audited = card_hash.lookup(crop, 'bench_dark')
                if audited and audited.name == '万镜':
                    hit = audited
                elif item['name'] == '未识别':
                    hit = card_hash.lookup(crop, 'bench')
            if hit is not None:
                row = special.exact(hit.name, 'bench')
                item.update(name=hit.name, score=round(hit.title_score, 3), method='双区哈希',
                            special_card=special.public_meta(row) if row else None)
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
