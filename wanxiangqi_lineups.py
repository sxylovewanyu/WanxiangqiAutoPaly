"""按对局锁定阵容；不改动主阵容配置文件。"""
from functools import lru_cache
import json
import os
from wanxiangqi.paths import ROOT as PROJECT_ROOT
from wanxiangqi_frame_guard import LocatedPoint
import re

PATH = PROJECT_ROOT / "策略" / "备选阵容.json"
FACTIONS = ("三分之地", "日落海", "大河流域", "河洛", "逐鹿", "玄雍", "建木")
CHESSMASTER_LABELS = {"瑶": {"瑶", "瑶妹"}, "瑶妹": {"瑶", "瑶妹"},
                       "香香": {"香香", "孙尚香"}}
ALIASES = {"三分": "三分之地", "三分登场": "三分之地", "大河": "大河流域"}
BANS = re.compile("|".join(sorted((*FACTIONS, *ALIASES), key=len, reverse=True)))
HEADER = re.compile(r"本局禁(?:用)?|禁用|禁[:：]?")

@lru_cache(maxsize=1)
def configuration():
    return json.loads(PATH.read_text(encoding="utf-8"))

ali_mode = False
_active = False

def reset():
    global _active
    _active = False

def apply(factions):
    """仅当已配置的主阵营被禁才切；同局不会因后续 OCR 漏读切回。"""
    global _active
    if not _active:
        trigger = configuration().get("触发禁用")
        _active = bool(trigger and trigger in factions)
    return _active

def active():
    return _active

def roster():
    if ali_mode:
        from wanxiangqi.ali_strategy import FINAL, OPENER, ENGINE
        return tuple("武则天" if n == ENGINE else n for n in (*FINAL, OPENER))
    return tuple(configuration()["必拿英雄"]) if _active else ()

def wanted_chessmaster():
    """每套阵容单独指定；名称为空则只保留手动操作。"""
    if ali_mode:
        return "阿离"
    # Only a deliberately started test process receives this variable.
    # It does not rewrite either lineup's saved default.
    if os.getenv("WXQ_TEST_CHESSMASTER", "").strip() in {"瑶", "瑶妹"}:
        return "瑶"
    cfg = json.loads(PATH.with_name("棋手选择.json").read_text(encoding="utf-8"))
    profile = configuration()["名称"] if active() else "主阵容"
    return str(cfg.get(profile) or "").strip()


def chessmaster_point(view, name, ocr):
    """只认底部头像下的精确棋手名，禁止用相似字或默认位置代替。"""
    if not name:
        return None
    if ali_mode:
        if name != "阿离":
            return None
        import cv2
        import numpy as np
        from PIL import Image
        path = PROJECT_ROOT / "config/state_templates/ali_chessmaster_portrait.png"
        try:
            with Image.open(path) as image:
                ref = np.asarray(image.convert("RGB"))
        except OSError:
            return None
        work = np.asarray(view.convert("RGB").resize((1105,692), Image.Resampling.BOX))
        left, top, right, bottom = 185, 584, 862, 660
        scores = cv2.matchTemplate(work[top:bottom,left:right],ref,cv2.TM_CCOEFF_NORMED)
        _, score, _, (x,y) = cv2.minMaxLoc(scores)
        if score < .84:
            return None
        cx = (left+x+ref.shape[1]/2)/1105
        return LocatedPoint((cx,.887),(max(.0,cx-.038),.822,min(1.,cx+.038),.995))
    w, h = view.size
    x, y, right, bottom = .17, .940, .78, .993
    crop = view.crop((int(x*w), int(y*h), int(right*w), int(bottom*h)))
    scale = max(1.0, 120/crop.height)
    crop = crop.resize((round(crop.width*scale), round(crop.height*scale)))
    rows = ocr({"chessmasters": crop}, cjk_only=False, dedupe=False)["chessmasters"]
    labels = CHESSMASTER_LABELS.get(name, {name})
    hits = [(left + width/2) for text,left,width in rows
            if re.sub(r"\s+", "", text) in labels and width > 0]
    if len(hits) != 1:
        return None
    cx=x+(right-x)*hits[0]
    return LocatedPoint((cx,.887),(max(.0,cx-.038),.822,min(1.,cx+.038),.995))


def parse_banner(rows):
    """只读带「禁」锚点的同一窄条，不把待解锁或页面正文当禁用。"""
    rows = sorted(rows, key=lambda row: row[1])
    parts = []
    collecting = False
    for text, _, _ in rows:
        text = re.sub(r"\s+", "", text)
        if "待解锁" in text or "段位解锁" in text:
            collecting = False
            if not HEADER.search(text):
                continue
            text = text[HEADER.search(text).start():]
        m = HEADER.search(text)
        if m:
            collecting = True
            text = text[m.end():]
        if collecting:
            parts.append(text.split("待解锁", 1)[0].split("段位解锁", 1)[0])
    joined = "".join(parts)
    return tuple(dict.fromkeys(ALIASES.get(m.group(), m.group()) for m in BANS.finditer(joined)))

def read_bans(view, ocr, *, board=False):
    """选棋手优先读右上禁用条，兼容旧版左上与顶部横幅。"""
    if ali_mode:
        return ()  # 阿离阵容固定，不再使用 OCR 读取禁用条。
    w,h = view.size
    if not board:
        right_bands = {"right_full": ((.675, .005, .94, .115), (586, 152)),
                       "right_tight": ((.72, .005, .94, .085), (485, 110))}
        right_crops = {}
        for key, ((x,y,r,b), size) in right_bands.items():
            crop = view.crop((round(x*w), round(y*h), round(r*w), round(b*h)))
            right_crops[key] = crop if crop.size == size else crop.resize(size)
        readings = ocr(right_crops, cjk_only=False, dedupe=False)
        right = {ban for rows in readings.values() if (ban := parse_banner(rows))}
        if right:
            return next(iter(right)) if len(right) == 1 else ()
    if board:
        bands = {"board": (.56, .006, .76, .057)}
    else:
        bands = {"top_left": (.008, .004, .375, .110),
                 "top_banner": (.36, .009, .675, .085)}
    crops = {}
    for key, (x,y,r,b) in bands.items():
        crop = view.crop((int(x*w), int(y*h), int(r*w), int(b*h)))
        scale = max(1.0, 110/crop.height)
        crops[key] = crop.resize((round(crop.width*scale), round(crop.height*scale)))
    readings = ocr(crops, cjk_only=False, dedupe=False)
    return tuple(dict.fromkeys(faction for key in bands for faction in parse_banner(readings.get(key, ()))))
