"""Check only the expected shop name in a fresh capture; no OCR or gallery search."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
import json

import cv2
import numpy as np
from PIL import Image

from wanxiangqi.paths import ROOT
TEMPLATE_DIR = ROOT / "图鉴" / "识别模板"
CALIBRATION = ROOT / "config" / "shop_name_verification.json"
SIZE = (262, 364)
NAME_BOX = (47, 193, 215, 228)
PRICE_BOX = (203, 9, 257, 65)
STRIP_SIZE = (168, 35)
SCALES = ((1, 1), (.92, .92), (.92, 1), (.98, .90),
          (.86, .90), (.86, .98), (.97, .84), (1, .84))
DEFAULT_THRESHOLD = 72.0
_CATALOG_VERSION = 1


def subbox(box, local):
    l, t, r, b = box
    u, v, U, V = local
    return (l+(r-l)*u/SIZE[0], t+(b-t)*v/SIZE[1],
            l+(r-l)*U/SIZE[0], t+(b-t)*V/SIZE[1])


def _name_features(gray):
    gray = cv2.resize(gray, STRIP_SIZE, interpolation=cv2.INTER_AREA).astype(np.float32)
    # Keep small bright strokes and their edges; remove slow changes in lighting.
    return (cv2.GaussianBlur(gray, (0, 0), .7) - cv2.GaussianBlur(gray, (0, 0), 2.1)
            ) * np.clip((gray-70)/105, 0, 1)


def _gallery(manifest):
    names = defaultdict(list)
    for template_id in manifest["scenes"]["商店"]:
        item = manifest["templates"][template_id]
        if item["kind"] != "卡名":
            continue
        asset = manifest["assets"][item["asset"]]
        with Image.open(TEMPLATE_DIR / asset["path"]) as image:
            # Existing name-strip origin (24, 296) in the 404 x 564 card asset.
            strip = image.crop((48, 3, 308, 57)).convert("L")
            names[item["name"]].append(_name_features(np.asarray(strip)))
    return names


def _templates(gallery):
    out = {}
    for name, examples in gallery.items():
        half = min(80, round(len(name)*19/2+3))
        variants = []
        for array in examples:
            tight = array[4:31, 84-half:84+half]
            if np.linalg.norm(tight) < 1e-6:
                continue
            variants.extend(cv2.resize(tight, None, fx=fx, fy=fy, interpolation=cv2.INTER_AREA)
                            for fx, fy in SCALES)
        if variants:
            out[name] = (half, tuple(variants))
    return out


def _score(features, template):
    half, variants = template
    sample = features[:, max(0, 84-half-3):min(168, 84+half+3)]
    best = 0.
    for patch in variants:
        response = cv2.matchTemplate(sample, patch, cv2.TM_CCORR_NORMED)
        cy, cx = (n//2 for n in response.shape)
        centered = response[max(0,cy-2):cy+3, max(0,cx-2):cx+3]
        best = max(best, float(centered.max()))
    return min(100., 100*best)


@lru_cache(maxsize=1)
def warm_templates():
    """Read the bundled templates and offline calibrated cutoffs once at startup."""
    try:
        raw = (TEMPLATE_DIR / "manifest.json").read_bytes()
        config = json.loads(CALIBRATION.read_text(encoding="utf-8"))
        if config["version"] != _CATALOG_VERSION or config["manifest_sha256"] != sha256(raw).hexdigest():
            return {}, {}
        return _templates(_gallery(json.loads(raw))), config["thresholds"]
    except (OSError, KeyError, TypeError, ValueError, cv2.error):
        return {}, {}


def template_for(name):
    templates, thresholds = warm_templates()
    threshold = thresholds.get(name)
    if name not in templates or threshold is None or not DEFAULT_THRESHOLD <= threshold < 100:
        return None
    return templates[name], threshold


def score_fresh(raw, bounds, template):
    """Score new slot only, extracting its calibrated name strip from RGB bytes."""
    l,t,r,b = bounds
    w,h = r-l,b-t
    if w<90 or h<120 or len(raw)!=w*h*3:
        return 0.
    x,y,X,Y = NAME_BOX
    a,c,A,C = round(x*w/SIZE[0]),round(y*h/SIZE[1]),round(X*w/SIZE[0]),round(Y*h/SIZE[1])
    gray = cv2.cvtColor(np.frombuffer(raw,np.uint8).reshape(h,w,3)[c:C,a:A],cv2.COLOR_RGB2GRAY)
    return _score(_name_features(gray),template)


def calibrate():
    """Offline only: set each cutoff above its closest differently named asset."""
    raw = (TEMPLATE_DIR / "manifest.json").read_bytes()
    gallery = _gallery(json.loads(raw))
    templates = _templates(gallery)
    impostors = {name: 0. for name in templates}
    for actual, examples in gallery.items():
        for features in examples:
            for expected, template in templates.items():
                if actual != expected:
                    impostors[expected] = max(impostors[expected], _score(features, template))
    config = {"version":_CATALOG_VERSION, "manifest_sha256":sha256(raw).hexdigest(),
              "thresholds":{k:round(max(DEFAULT_THRESHOLD, v+3), 2)
                            for k,v in sorted(impostors.items())}}
    CALIBRATION.write_text(json.dumps(config,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"calibrated {len(templates)} names; {sum(v>=100 for v in config['thresholds'].values())} ambiguous names blocked")


if __name__ == "__main__":
    calibrate()
