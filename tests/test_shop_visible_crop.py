import pytest
from PIL import Image
import wanxiangqi_strategy as strategy


@pytest.mark.parametrize("size,trims", [
    ((2168, 1356), (3, 3, 3, 3)),
    ((2206, 1380), (3, 3, 3, 4)),
    ((2210, 1384), (5, 5, 5, 6)),
    ((1105, 692), (2, 2, 2, 3)),
    ((4412, 2760), (6, 6, 6, 8)),
    ((1600, 1000), (2, 2, 2, 2)),
    ((1920, 1080), (0, 0, 0, 0)),
    ((2300, 1400), (0, 0, 0, 0)),
])
def test_shop_visible_crop(size, trims):
    w, h = size
    original = strategy.shop_crop_slots()
    visible = strategy.shop_crop_slots(size)
    view = Image.new("RGB", size)
    crops = strategy.shop_card_crops(view)
    assert len(original) == len(visible) == len(crops) == 4
    for a, b, crop, trim in zip(original, visible, crops, trims):
        for k in ("x", "y", "h", "rois"):
            assert a[k] == b[k]
        assert round((a["x"] + a["w"]) * w) - round((b["x"] + b["w"]) * w) == trim
        assert crop.size == (
            round((b["x"] + b["w"]) * w) - round(b["x"] * w),
            round((b["y"] + b["h"]) * h) - round(b["y"] * h),
        )


def test_shop_result_has_visible_crop_without_changing_verifier(monkeypatch):
    view = Image.new("RGB", (2210, 1384))
    monkeypatch.setattr(strategy, "_looks_like_card_back", lambda im: False)
    monkeypatch.setattr(strategy, "_recover_shop_titles", lambda *a, **kw: None)
    monkeypatch.setattr(strategy, "shop_yao_score", lambda im: None)

    class Recognizer:
        def recognize_many(self, cards, with_price):
            first = strategy.shop_crop_slots()[0]
            width = view.width
            assert cards[0].width == round((first["x"] + first["w"]) * width) - round(first["x"] * width)
            return [("英雄:弈星", {"名条分": 1})] * 4

    monkeypatch.setattr(strategy, "shop_card_recognizer", lambda: Recognizer())
    rows = strategy.recognize_shop_cards(view)
    assert len(rows) == 4
    for row in rows:
        assert row["bbox_xyxy_normalized"][2] > row["crop_bbox_xyxy_normalized"][2]
        assert row["name_bbox_xyxy_normalized"][2] < row["crop_bbox_xyxy_normalized"][2]
