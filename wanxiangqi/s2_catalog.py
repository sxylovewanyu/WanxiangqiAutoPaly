"""Current S2 ordinary-card identity, compatibility aliases, and own keyword rules.

The official base catalogue is retained byte-for-byte; aliases refer to current
raw IDs and never add a retired ordinary card. Related/derived cards belong to
separate recognition/selection paths, not the ordinary shop identity set.
"""
from functools import lru_cache
import json
import re
from .paths import ROOT
from .text import normalize

DATASET = "s2-live-20261210"
HERO_ALIASES = {
    "武则天": "真假女帝·武则天", "牛魔": "叛誓者·牛魔", "梦奇": "初遇神明·梦奇",
    "猪八戒": "无忧猛士·猪八戒", "云中君": "神巫·云中神君", "百里守约": "永不失约·百里守约",
    "太乙真人": "赎罪之焰·太乙真人", "姜子牙": "最初的神职者·姜子牙", "孙悟空": "齐天大圣·孙悟空",
}
STRATEGY_ALIASES = {normalize(v): k for k, v in HERO_ALIASES.items()}
CANONICAL_ALIASES = {normalize(k): v for k, v in HERO_ALIASES.items()}
OWN_KEYWORDS = ("登场", "退场", "整备", "开团", "牺牲", "闪现", "夺取", "复生",
                "合成", "败阵", "凯旋", "转瞬", "神性")


@lru_cache(maxsize=4)
def ordinary_items(kind):
    payload = json.loads((ROOT / "data" / (kind + ".json")).read_text())
    rows = payload["items"]
    # Do not accidentally boot with an S1 snapshot or promote a derived record.
    if any(row.get("datasetId") != DATASET or not row.get("rawId") for row in rows):
        raise ValueError(f"{kind} 不是 S2 正式服基础目录: {DATASET}")
    if len({row["rawId"] for row in rows}) != len(rows):
        raise ValueError(f"{kind} S2 目录有重复正式 ID")
    return rows


@lru_cache(maxsize=3)
def name_index(kind):
    return {normalize(row["name"]): row for row in ordinary_items(kind)}


def hero_card(label):
    key = normalize(str(label or ""))
    formal = CANONICAL_ALIASES.get(key)
    return name_index("hero").get(normalize(formal)) if formal else name_index("hero").get(key)


def hero_strategy_name(label):
    """Retain the configured short name for position/count keys only."""
    return STRATEGY_ALIASES.get(normalize(str(label or "")), label)


def exact_hero_alias(label, item):
    """Alias must lead to the exact current official hero raw ID."""
    formal = CANONICAL_ALIASES.get(normalize(str(label or "")))
    return (formal is not None and normalize(formal) == normalize(str(item.get("name") or ""))
            and hero_card(formal)["rawId"] == item.get("rawId"))


def hero_tags(label):
    """Own clauses only, not keyword mentions in other heroes' trigger effects."""
    card = hero_card(label)
    if not card:
        return ()
    text = str(card.get("original") or "")
    return tuple(tag for tag in OWN_KEYWORDS if re.search(
        r"(?:^|\n)\s*" + re.escape(tag) + r"\s*(?:[:：]|\n|$)", text))


def current_shop_identity(label):
    """A related reward or an S1-only card is not an ordinary shop identity."""
    key = normalize(str(label or ""))
    if hero_card(label):
        return True
    for kind in ("effect", "equipment"):
        card = name_index(kind).get(key)
        if card and "商店购买" in str(card.get("acquisition") or ""):
            return True
    return False
