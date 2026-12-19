# -*- coding: utf-8 -*-
"""备战席单图全链识别管线
输入一张游戏区域图：
  1) 在原图检测每张卡的可见边界与牌名区域，不均分槽位。
  2) 使用现有名条、专项卡、密集名条和卡面识别对检测到的卡片命名。
  3) 无可靠边界返回未确认，不对推测位置进行名称识别。
输出包括 geometry_state、原图宽度比例、卡框与牌名框的归一化坐标。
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
from wanxiangqi import bench_geometry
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


def _special_bench_match(im, boxes, alt_boxes, strips, name_matches, skill):
    """Supplement weak legacy slots; keep strong unrelated cards unchanged."""
    needed = {}
    strong = {}
    name_hints = {}
    collision = {"古币", "破损古币", "精致古币", "古币多多", "镜像", "无穷镜像", "万镜"}
    for i, (box, alt_box, strip, match) in enumerate(zip(boxes,alt_boxes,strips,name_matches)):
        is_special_slot = skill and i == 0
        legacy_name,legacy_score,_ = match
        # The dedicated skill slot is not proof of any particular chessmaster.
        if not is_special_slot and _confident_name(match) and legacy_name not in collision:
            continue
        if strip.width < 53:
            continue
        card=im.crop(box)
        alt=im.crop(alt_box)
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


def _matcher_title_boxes(boxes, detected_titles, skill):
    """Align existing name templates inside measured cards, never predict a slot."""
    n = len(boxes)
    kind = 'skill' if skill else 'plain'
    calibrated_y, calibrated_bottom = YBAND[kind]
    calibrated_height = calibrated_bottom - calibrated_y
    baseline = boxes_for(skill, n)
    result, alternatives = [], []
    for i, ((x, y, right, bottom), title) in enumerate(zip(boxes, detected_titles)):
        # Older name templates assume a small horizontal inset. Reuse their
        # alignment only when BOTH old edges are close to the actual card.
        expected_x, expected_right = baseline[i]
        aligned = abs(expected_x-x) <= 8 and abs(expected_right-right) <= 8
        if bottom-y > 164:
            result.append(title)
            alternatives.append(title)
            continue
        anchor = expected_x if aligned else x
        cap = min(right, expected_right) if aligned else right
        nx0, ny0, nx1, ny1 = name_box(cap-anchor, calibrated_height)
        shift = -3 if skill and i and n > 12 else 0
        result.append((
            max(x, anchor+nx0),
            max(y, bottom-H+calibrated_y+ny0+shift),
            max(x+1, min(right, anchor+nx1)),
            min(bottom, bottom-H+calibrated_y+ny1+shift),
        ))
        alternatives.append((
            max(x, anchor+5),
            max(y, bottom-H+calibrated_y+round(calibrated_height*.79)),
            min(right, cap-3),
            min(bottom, bottom-H+calibrated_bottom+2),
        ))
    def inside(candidates):
        return [b if b[0] < b[2] and b[1] < b[3] else original
                for b, original in zip(candidates, detected_titles)]
    return inside(result), inside(alternatives)


def identify_pil(im, image_name='', *, action_epoch=None, board_confirmed=False):
    """在输入帧上定位，原图坐标归一化后供现有识别和棋盘读取使用。"""
    _t0 = time.perf_counter()
    global _LAST_BENCH
    if im.mode != 'RGB':
        im = im.convert('RGB')
    width, height = im.size
    key = None
    if action_epoch is not None:
        # 新几何会检查放大手牌；旧缓存从 .88 开始会漏掉这些牌顶。
        key = (action_epoch, board_confirmed, im.size,
               im.crop((0, int(height * .785), width, height)).tobytes())
        cached = _LAST_BENCH
        if cached is not None and cached[0] == key:
            return dict(cached[1], image=str(image_name))

    if min(width, height) < 64 or not 1.53 <= width / height <= 1.65:
        verdict = {"state": "unconfirmed", "cards": [], "has_secret": None,
                   "reason": "截图不在已校验的游戏区域尺寸或比例内"}
    else:
        verdict = bench_geometry.detect(im, board_confirmed=board_confirmed)
    geometry_state = verdict["state"]
    detected = verdict['cards'] if geometry_state == 'confirmed' else []
    n = len(detected)
    skill = verdict['has_secret']
    if not n:
        meta = {'image': str(image_name), 'slot_count': 0 if geometry_state == 'empty' else None,
                'skill_present': skill, 'cards': [], 'geometry_state': geometry_state}
        if verdict.get('reason'):
            meta['geometry_reason'] = verdict['reason']
        if key is not None:
            _LAST_BENCH = key, meta
        return meta

    # Only the name/card-art readers need their existing 2048×1281 scale.
    # Use the source geometry for exported coordinates, not the rescaled crop.
    def matcher_box(box):
        x0, y0, x1, y1 = box
        return (round(x0 * W / width), round(y0 * H / height),
                round(x1 * W / width), round(y1 * H / height))

    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    boxes = [matcher_box(card['bbox']) for card in detected]
    name_boxes = [matcher_box(card['title_bbox']) for card in detected]
    template_boxes, alt_boxes = _matcher_title_boxes(boxes, name_boxes, skill)
    strips = [im.crop(box) for box in template_boxes]
    dense = n > 12
    if dense:
        from tools import bench_dense_names
        dense_matches = [bench_dense_names.match(strip, bench_templates, skill_layout=skill)
                         if not (skill and i==0) else (None,0.0,"无")
                         for i,strip in enumerate(strips)]
        # Confirmed normal names need no legacy art fallback. Preserve the dedicated
        # secret slot and the existing special-card name+art / exact-OCR paths.
        name_matches = [(name,max(score,.75),0.0) if name else (None,0.0,0.0)
                        for name,score,_ in dense_matches]
    else:
        name_matches = name_fit_many(strips)
    specialized = _special_bench_match(im, boxes, alt_boxes, strips, name_matches, skill)
    fallback = {}
    conflicting = set()
    out = []
    for i, ((x0, y0, x1, y1), shape, (name, score, score2)) in enumerate(
        zip(boxes, detected, name_matches), 1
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
        l, t, r, b = shape['bbox']
        nl, nt, nr, nb = shape['title_bbox']
        out.append({
            'index': i,
            'name': name,
            'score': round(score, 3),
            'method': method,
            'special_card': special.public_meta(row) if row else None,
            'bbox_xyxy_normalized': [round(l / width, 6), round(t / height, 6),
                                     round(r / width, 6), round(b / height, 6)],
            'bbox_xywh_normalized': [round(l / width, 6), round(t / height, 6),
                                     round((r - l) / width, 6), round((b - t) / height, 6)],
            'name_bbox_xyxy_normalized': [round(nl / width, 6), round(nt / height, 6),
                                          round(nr / width, 6), round(nb / height, 6)],
            'geometry_kind': shape['kind'],
            'visible_width_px': shape['visible_width_px'],
            'full_width_px': shape['full_width_px'],
            'display_ratio': shape['display_ratio'],
        })
    fallback_matches = card_fit_many(list(fallback.values())) if fallback else ()
    for index, (name, score, method) in zip(fallback, fallback_matches):
        row = special.exact(name,'bench')
        out[index].update(name=name, score=round(score, 3), method=method,
                          special_card=special.public_meta(row) if row else None)
    for item, box in zip(out, boxes):
        if item["geometry_kind"] != "secret" and _disabled_mirror(im, box):
            row = special.exact("镜像","bench")
            item.update(name="镜像", method="禁用镜像", disabled=True,
                        special_card=special.public_meta(row) if row else None)
        elif item['index'] not in conflicting and not (skill and item['index'] == 1):
            hit = None
            if item['name'] in ('庄周', '未识别') and card_hash.enabled():
                crop = im.crop(box)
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
    meta = {'image': str(image_name), 'slot_count': n, 'skill_present': skill, 'cards': out,
            'geometry_state': geometry_state}
    if recog_log is not None:
        recog_log.log('bench_identify', time.perf_counter() - _t0,
                      'slots=%s names=%s image=%s' % (n, ','.join(str(c['name']) for c in out), image_name))
    if key is not None:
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
