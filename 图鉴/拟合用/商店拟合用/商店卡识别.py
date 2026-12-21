#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""商店卡识别器 —— 牌名拟合 + 全图特征核验 + 右上价格 + 左上星级

判定链：
  1) 名条拟合分 > 0.7 → 可靠，直接采信
  2) 否则整卡 SIFT 特征比较核验（票数>=3 → 核验通过）
  3) 仍不通过 → 未识别
输出格式：  hero:干将莫邪  price:3能量 1阶
用法：
    python3 商店卡识别.py 卡片.jpg            # 单张 262x364 裁片
    python3 商店卡识别.py 目录/ --csv out.csv # 批量
"""
import os, sys, glob, csv, json, argparse
from pathlib import Path
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from hashlib import blake2b
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_STORED, ZipFile

import numpy as np
import cv2
from PIL import Image, __version__ as PIL_VERSION

try:
    import os as _os
    import sys as _sys
    _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', '..', 'tools'))
    import crop_archive as _crop_archive
    import recog_log as _recog_log
    import time as _time
except Exception:
    _crop_archive = None
    _recog_log = None

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = Path(HERE).parent.parent / '识别模板'
sys.path.insert(0, str(Path(HERE).parent.parent.parent))   # 项目 OCR

import wanxiangqi_special_cards as special
from wanxiangqi_shop_visual import GuardedShopArt

CARD_W, CARD_H = 262, 364
NAME_TH = 0.7          # 名条拟合可靠阈值
SIFT_VOTES = 3         # 全图特征核验票数
STAR_TH = 60.0         # 星级规则阈值

# 卡内要素框（官方 spec 屏幕绝对坐标换算到卡内）
ROI_NAME  = (47, 193, 215, 228)   # 名条 168x35
# 原子卡名模板在 404×564 主卡上的裁片原点。
NAME_TEMPLATE_ORIGIN = (24, 296)
NAME_TEMPLATE_ROI = tuple(
    round(value * (404 if axis % 2 == 0 else 564) / (CARD_W if axis % 2 == 0 else CARD_H))
    - NAME_TEMPLATE_ORIGIN[axis % 2]
    for axis, value in enumerate(ROI_NAME)
)
ROI_PRICE = (203, 9, 257, 65)     # 右上价格 54x56
ROI_BADGE = (7, 9, 61, 65)        # 左上星级徽 54x56

CAT_MAP = {'英雄': 'hero', '英雄牌': 'hero', '效果': 'effect', '效果牌': 'effect', '装备': 'equip', '装备牌': 'equip', '牌背': 'back'}


_SIFT_FEATURES = 400
_SIFT_DESCRIPTOR_WIDTH = 128
_SIFT_CACHE = Path(HERE).parents[2] / '日志' / '识别缓存' / '商店SIFT描述子-v1.npz'
_SIFT_CACHE_VERSION = 1
_SIFT_CACHE_MAX_ROWS = 1_000_000
_SIFT_CACHE_KEYS = {'digest.npy', 'descriptors.npy', 'labels.npy', 'source_indices.npy'}


def _sift_digest(sources):
    """Exact identity of model inputs, including ordered asset contents and tool versions."""
    digest = blake2b(digest_size=32)
    settings = (_SIFT_CACHE_VERSION, _SIFT_FEATURES, _SIFT_DESCRIPTOR_WIDTH,
                cv2.__version__, cv2.getBuildInformation(), PIL_VERSION, np.__version__)
    digest.update(json.dumps(settings, ensure_ascii=False).encode())
    digest.update(Path(__file__).read_bytes())
    for category, name, path in sources:
        digest.update(json.dumps((category, name, str(path)), ensure_ascii=False).encode())
        with path.open('rb') as asset:
            asset_digest = blake2b(digest_size=32)
            for chunk in iter(lambda: asset.read(1024 * 1024), b''):
                asset_digest.update(chunk)
        digest.update(asset_digest.digest())
    return digest.digest()


def _sift_read_array(archive, key, dtype, shape_ok, max_size):
    # Read and check the NPY header before allocating data. Never allow pickle or
    # allocate from an unchecked shape, even if a local cache is damaged.
    info = archive.getinfo(key)
    if info.compress_type != ZIP_STORED or info.file_size > max_size + 1024:
        raise ValueError('SIFT cache entry too large')
    with archive.open(info) as handle:
        if np.lib.format.read_magic(handle) != (1, 0):
            raise ValueError('Unsupported SIFT NPY format')
        shape, fortran_order, actual_dtype = np.lib.format.read_array_header_1_0(handle, max_header_size=1024)
        dtype = np.dtype(dtype)
        if actual_dtype != dtype or fortran_order or not shape_ok(shape):
            raise ValueError('Invalid SIFT cache array header')
        size = int(np.prod(shape, dtype=np.int64)) * dtype.itemsize
        if size > max_size or handle.tell() + size != info.file_size:
            raise ValueError('Invalid SIFT cache array size')
        raw = handle.read(size)
        if len(raw) != size:
            raise ValueError('Truncated SIFT cache array')
    return np.frombuffer(raw, dtype=dtype).reshape(shape)


def _sift_load(path, digest, source_count):
    """Return cached descriptors, labels and included source indices, or None."""
    max_rows = min(_SIFT_CACHE_MAX_ROWS, source_count * _SIFT_FEATURES * 2)
    try:
        if path.stat().st_size > max_rows * 520 + 65_536:
            return None
        with ZipFile(path) as archive:
            members = archive.namelist()
            if len(members) != 4 or set(members) != _SIFT_CACHE_KEYS:
                return None
            got_digest = _sift_read_array(archive, 'digest.npy', np.uint8,
                                          lambda s: s == (32,), 32)
            if got_digest.tobytes() != digest:
                return None
            source_indices = _sift_read_array(
                archive, 'source_indices.npy', np.int64,
                lambda s: len(s) == 1 and 0 < s[0] <= source_count, source_count * 8)
            if (np.any(source_indices < 0) or np.any(source_indices >= source_count)
                    or np.any(source_indices[1:] <= source_indices[:-1])):
                return None
            descriptors = _sift_read_array(
                archive, 'descriptors.npy', np.float32,
                lambda s: len(s) == 2 and 10 <= s[0] <= max_rows and s[1] == _SIFT_DESCRIPTOR_WIDTH,
                max_rows * _SIFT_DESCRIPTOR_WIDTH * 4)
            labels = _sift_read_array(archive, 'labels.npy', np.int64,
                                      lambda s: s == (len(descriptors),), max_rows * 8)
            if (labels[0] != 0 or labels[-1] != len(source_indices) - 1
                    or np.any(labels < 0) or np.any(labels >= len(source_indices))
                    or np.any((labels[1:] != labels[:-1]) & (labels[1:] - labels[:-1] != 1))
                    or np.any(np.bincount(labels, minlength=len(source_indices)) < 10)
                    or not np.isfinite(descriptors).all()):
                return None
            return descriptors, labels, source_indices
    except (OSError, ValueError, TypeError, OverflowError, EOFError, BadZipFile,
            KeyError, RuntimeError, NotImplementedError):
        return None


def _sift_save(path, digest, descriptors, labels, source_indices):
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, prefix='shop-sift-', suffix='.tmp',
                                delete=False) as handle:
            temporary = Path(handle.name)
            np.savez(handle, digest=np.frombuffer(digest, dtype=np.uint8),
                     descriptors=descriptors, labels=labels, source_indices=source_indices)
        os.replace(temporary, path)
    except OSError:
        # Read-only project/running out of space does not disable SIFT recognition.
        pass
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def _vec(img160x32):
    v = np.asarray(img160x32.convert('L').resize((160, 32)), dtype=np.float32).ravel()
    v = v - v.mean()
    n = np.linalg.norm(v)
    v = v / n if n > 1e-6 else v
    return np.nan_to_num(v)


def _badge_vec(im):
    b = im.convert('L')
    scale = 80 / max(b.width, b.height)
    nb = b.resize((max(1, int(b.width * scale)), max(1, int(b.height * scale))))
    canvas = Image.new('L', (96, 96), 0)
    canvas.paste(nb, ((96 - nb.width) // 2, (96 - nb.height) // 2))
    return np.asarray(canvas, dtype=np.int16)


class ShopCardRecognizer:
    def __init__(self):
        # 品阶固定表（阶级=固定值，按牌名查表）
        self.tier_table = {'英雄': {}, '效果': {}, '装备': {}}
        self.tier_fallback = []
        tp = os.path.join(HERE, '品阶固定表.json')
        if os.path.isfile(tp):
            t = json.load(open(tp))
            self.tier_table = t.get('表', self.tier_table)
            self.tier_fallback = t.get('关键字兜底', [])
        # 价格固定表（价格=固定值，按牌名查表；OCR 仅兜底）
        self.price_table = {'英雄': {}, '效果': {}, '装备': {}}
        self.price_rules = {'铸造': 1, '机关匣': 2}
        pp = os.path.join(HERE, '价格固定表.json')
        if os.path.isfile(pp):
            p = json.load(open(pp))
            self.price_table = {'英雄': {}, '效果': p.get('效果牌', {}), '装备': p.get('装备牌', {})}
            self.price_rules = p.get('装备牌规则', self.price_rules)
        bundle = TEMPLATE_DIR
        with (bundle / 'manifest.json').open(encoding='utf-8') as file:
            manifest = json.load(file)
        if manifest['schema_version'] != 2:
            raise ValueError('商店识别模板需要 v2 索引')
        self.names = []
        self.faces = []
        guarded_faces = []
        for template_id in manifest['scenes']['商店']:
            template = manifest['templates'][template_id]
            asset = manifest['assets'][template['asset']]
            path = bundle / asset['path']
            category, name = template['category'], template['name']
            if template['kind'] == '卡名':
                with Image.open(path) as image:
                    strip = image.crop(NAME_TEMPLATE_ROI).convert('L')
                self.names.append((category, name, _vec(strip), np.asarray(strip)))
            elif template['kind'] == '主卡':
                if template.get('shop_art_enabled', True):
                    self.faces.append((category, name, path))
                else:
                    guarded_faces.append((category, name, path))
        self.guarded_art = GuardedShopArt(guarded_faces)
        self.NAME_MAT = np.stack([x[2] for x in self.names])
        # 星级规则（徽记点数=品阶）
        self.star = {}
        for lv in ('1点', '2点', '3点', '4点', '5点'):
            p = os.path.join(HERE, '等级标识', '规则', lv, '规则.npz')
            if os.path.isfile(p):
                z = np.load(p)
                self.star[int(lv[0])] = (z['med'].astype(np.int16), z['mask'])
        # 全图 SIFT 特征库：懒加载（首次需要核验时才建/载，初始化秒开）
        self.sift = None
        self.flann = None
        self.D = self.L = self.E = None
        self._match_cache = OrderedDict()
        self._sift_workers = None

    def _ensure_sift(self):
        special.shop_bank()  # share the existing background warm-up
        if self.flann is not None:
            return
        sift = cv2.SIFT_create(nfeatures=_SIFT_FEATURES)
        backs = [
            ('牌背', Path(path).stem, Path(path))
            for path in sorted(glob.glob(os.path.join(HERE, '牌背', '*.jpg')))
        ]
        sources = (*self.faces, *backs)
        cache_enabled = os.environ.get('WXQ_SHOP_SIFT_CACHE', '1') != '0'
        digest = None
        if cache_enabled:
            try:
                digest = _sift_digest(sources)
            except OSError:
                pass
        cached = _sift_load(_SIFT_CACHE, digest, len(sources)) if digest is not None else None
        if cached is None:
            descriptors, labels, source_indices = [], [], []
            for index, (_, _, path) in enumerate(sources):
                with Image.open(path) as image:
                    gray = np.asarray(image.convert('L'))
                _, features = sift.detectAndCompute(gray, None)
                if features is None or len(features) < 10:
                    continue
                labels.extend([len(source_indices)] * len(features))
                source_indices.append(index)
                descriptors.append(features)
            D = np.vstack(descriptors).astype(np.float32)
            L = np.array(labels, dtype=np.int64)
            source_indices = np.array(source_indices, dtype=np.int64)
            if digest is not None:
                try:
                    unchanged = _sift_digest(sources) == digest
                except OSError:
                    unchanged = False
                if unchanged:
                    _sift_save(_SIFT_CACHE, digest, D, L, source_indices)
        else:
            D, L, source_indices = cached
        E = [sources[index][:2] for index in source_indices]
        # Rebuild the native FLANN index from identical validated numeric data.
        # Publish only a fully trained index to keep interrupted preheat retryable.
        flann = cv2.FlannBasedMatcher({'algorithm': 1, 'trees': 5}, {'checks': 32})
        flann.add([np.ascontiguousarray(D, dtype=np.float32)])
        flann.train()
        self.sift, self.D, self.L, self.E = sift, D, L, E
        self.flann = flann

    def _name_fit(self, card):
        strip = card.crop(ROI_NAME)
        v = _vec(strip)
        sims = self.NAME_MAT @ v
        j = int(np.argmax(sims))
        return self.names[j][0], self.names[j][1], float(sims[j])

    def _rank_name_scores(self, scores):
        seen = set()
        ranked = []
        for i in np.argsort(-scores,kind="stable"):
            category,name=self.names[i][:2]
            if name not in seen:
                ranked.append((category,name,float(scores[i])))
                seen.add(name)
                if len(ranked)==3:
                    break
        return tuple(ranked)

    def _name_fit_top(self, card):
        return self._rank_name_scores(self.NAME_MAT @ _vec(card.crop(ROI_NAME)))

    def _sift_verify(self, card):
        self._ensure_sift()
        return self._sift_votes(self._sift_features(card, self.sift))

    @staticmethod
    def _sift_features(card, sift):
        gray = np.asarray(card.convert('L'))
        height = gray.shape[0]
        art = gray[int(height * 0.03):int(height * 0.58), :]
        return sift.detectAndCompute(art, None)[1]

    def _sift_votes(self, d):
        if d is None or len(d) < 6:
            return None, 0
        knn = self.flann.knnMatch(d, k=2)
        votes = {}
        for pair in knn:
            if len(pair) < 2:
                continue
            a, b = pair
            if a.distance < 0.72 * b.distance:
                i = int(self.L[a.trainIdx])
                votes[i] = votes.get(i, 0) + 1
        if not votes:
            return None, 0
        top = sorted(votes.items(), key=lambda kv: -kv[1])
        i, v = top[0]
        return self.E[i], v

    def _price(self, card, cat, name):
        # 价格=固定值：按 类别+牌名 查表；查不到再 OCR 兜底
        cat = cat.replace('牌', '')
        if cat == '英雄':
            return '3'
        tab = self.price_table.get(cat, {})
        if name in tab:
            return str(tab[name])
        for n, p in tab.items():
            if name in n or n in name:
                return str(p)
        if cat == '装备':
            for kw, p in self.price_rules.items():
                if isinstance(kw, str) and kw != '默认' and kw in name:
                    return str(p)
            return '0'
        try:
            import wanxiangqi_actions as wa
            roi = card.crop(ROI_PRICE).convert('RGB')
            roi = roi.resize((roi.width * 3, roi.height * 3))
            texts = wa.read_visible_texts({'t': roi}, cjk_only=False, dedupe=True)['t']
            for t, x, wd in texts:
                s = wa.normalize(t)
                digits = ''.join(ch for ch in s if ch.isdigit())
                if digits:
                    return digits
        except Exception:
            pass
        return None

    def _tier(self, card, cat, name):
        # 品阶=固定值：按 类别+牌名 查表；查不到用关键字兜底
        cat = cat.replace('牌', '')
        tab = self.tier_table.get(cat, {})
        if name in tab:
            return tab[name]
        for n, t in tab.items():
            if name in n or n in name:
                return t
        for kw, kc, t in self.tier_fallback:
            if kw in name and kc.replace('牌', '') == cat:
                return t
        return None

    center_fixed_first = True

    def recognize(self, card, with_price=True):
        """识别一张牌；``with_price=False`` 不查价格，输出 ``price:?``。

        策略层自己按“英雄固定 3 / 效果牌查目录 shopCost / 装备和未知牌
        再单独读徽章”决定价格，平时不需要这里重复解析价格。
        """
        card = card if card.size == (CARD_W, CARD_H) else card.resize((CARD_W, CARD_H))
        _t0 = _time.perf_counter() if _recog_log is not None else 0
        if _crop_archive is not None:
            _crop_archive.save(card, 's')
        match = self._match(card, self._name_fit(card))
        return self._finish(card, match, with_price, _t0)

    def recognize_many(self, cards, with_price=True):
        """按槽位顺序批量识别，复用相同像素的卡片匹配结果。"""
        cards = [
            card if card.size == (CARD_W, CARD_H) else card.resize((CARD_W, CARD_H))
            for card in cards
        ]
        if not cards:
            return []
        started = _time.perf_counter() if _recog_log is not None else None
        center_enabled = os.environ.get("WXQ_SHOP_CENTER_RECOVERY", "1") == "1"
        keys = [
            (center_enabled, card.mode, blake2b(card.tobytes(), digest_size=16).digest())
            for card in cards
        ]
        matches = {}
        pending = {}
        for key, card in zip(keys, cards):
            if key in self._match_cache:
                matches[key] = self._match_cache[key]
                self._match_cache.move_to_end(key)
            else:
                pending.setdefault(key, card)
        if pending:
            strips = np.stack([_vec(card.crop(ROI_NAME)) for card in pending.values()])
            scores = self.NAME_MAT @ strips.T
            name_matches = {
                key: (*self.names[j][:2], float(scores[j, column]))
                for column, (key, j) in enumerate(zip(pending, np.argmax(scores, axis=0)))
            }
            pre_sift = {
                key: self._match_before_sift(
                    card,name_matches[key],center_enabled,
                    lambda column=column: self._rank_name_scores(scores[:,column]),
                )
                for column,(key, card) in enumerate(pending.items())
            }
            fallback = {key: card for key, card in pending.items() if pre_sift[key] is None}
            sift_matches = {}
            if len(fallback) > 1:
                self._ensure_sift()
                if self._sift_workers is None:
                    self._sift_workers = ThreadPoolExecutor(max_workers=2)
                futures = {
                    key: self._sift_workers.submit(self._sift_features, card, cv2.SIFT_create(nfeatures=400))
                    for key, card in fallback.items()
                }
                sift_matches = {key: self._sift_votes(job.result()) for key, job in futures.items()}
            for key, card in pending.items():
                match = pre_sift[key]
                if match is None:
                    match = self._match_sift(card, name_matches[key][2], sift_matches.get(key))
                matches[key] = match
                self._match_cache[key] = match
                if len(self._match_cache) > 256:
                    self._match_cache.popitem(last=False)

        results = []
        for key, card in zip(keys, cards):
            if _crop_archive is not None:
                _crop_archive.save(card, 's')
            results.append(self._finish(card, matches[key], with_price))
        if started is not None:
            _recog_log.log(
                'shop_recognize_batch', _time.perf_counter() - started,
                f'槽位={len(cards)} 新匹配={len(pending)}',
            )
        return results

    def _match(self, card, name_match, sift_match=None):
        center_enabled = os.environ.get("WXQ_SHOP_CENTER_RECOVERY", "1") == "1"
        return (self._match_before_sift(card, name_match, center_enabled)
                or self._match_sift(card, name_match[2], sift_match))

    def _match_before_sift(self, card, name_match, center_enabled, ranked_probe=None):
        cat, name, score = name_match
        scoped = special.shop(card, name, score)
        if scoped is not None:
            row, name_score, _art_score = scoped
            return '效果牌', row['name'], name_score, '专项名条+卡图', 0
        if score >= NAME_TH:
            return cat, name, score, 'name', 0
        if guarded := self.guarded_art.match(card):
            category, name, guarded_score = guarded
            return category, name, guarded_score, '补采名条+卡图', 0
        if center_enabled:
            from wanxiangqi_shop_center import match as match_center
            hit = match_center(
                card,lambda: name_match,fixed_only=True,
                ranked_probe=ranked_probe or (lambda: self._name_fit_top(card)),
            )
            if hit is not None:
                label, category, quality, route = hit
                return category, label, quality, route, 0
        return None

    def _match_sift(self, card, score, sift_match=None):
        entry, votes = self._sift_verify(card) if sift_match is None else sift_match
        if entry is None or votes < SIFT_VOTES:
            return None, None, score, '无', votes
        folder, name = entry
        return folder.replace('牌', ''), name, score, 'sift', votes

    def _finish(self, card, match, with_price, started=None):
        cat, name, score, src, votes = match
        if cat is None:
            if _recog_log is not None and started is not None:
                _recog_log.log('shop_recognize', _time.perf_counter() - started, f'未识别 名条分={round(score, 3)}')
            return '未识别', {'来源': '无', '名条分': round(score, 3), 'SIFT票': votes}
        prefix = CAT_MAP.get(cat, cat)
        price = self._price(card, cat, name) if with_price else None
        row = special.exact(name, 'shop') if prefix == 'effect' else None
        tier = row.get('tier') if row and src == '专项名条+卡图' else self._tier(card, cat, name)
        line = f'{prefix}:{name}'
        line += f'  price:{price}能量' if price else '  price:?'
        line += f' {tier}阶' if tier else ' ?阶'
        if _recog_log is not None and started is not None:
            _recog_log.log('shop_recognize', _time.perf_counter() - started, f'{line} 来源={src}')
        meta = {'来源': src, '名条分': round(score, 3)}
        if row:
            meta['专项牌面'] = special.public_meta(row)
        return line, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('target')
    ap.add_argument('--csv', default=None)
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args()
    rec = ShopCardRecognizer()
    if os.path.isdir(args.target):
        files = sorted(f for f in glob.glob(os.path.join(args.target, '**', '*'), recursive=True)
                       if os.path.isfile(f) and f.lower().endswith(('.jpg', '.jpeg', '.png')))
    else:
        files = [args.target]
    rows = []
    for f in files:
        line, meta = rec.recognize(Image.open(f).convert('RGB'))
        rows.append([os.path.basename(f), line, meta.get('来源', ''), meta.get('名条分', ''), meta.get('SIFT票', '')])
        if not args.json:
            print(f'{os.path.basename(f)}\t{line}')
    if args.json:
        import json as _json
        out = []
        for name, line, src, sc, votes in rows:
            out.append({'file': name, 'result': line, 'source': src, 'name_score': sc, 'sift_votes': votes})
        print(_json.dumps(out, ensure_ascii=False))
    if args.csv:
        with open(args.csv, 'w', newline='') as fp:
            w = csv.writer(fp)
            w.writerow(['文件', '结果', '来源', '名条分', 'SIFT票'])
            w.writerows(rows)


if __name__ == '__main__':
    main()
