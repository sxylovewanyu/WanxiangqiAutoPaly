from PIL import Image
import pytest

import wanxiangqi_shop_back as back


@pytest.mark.parametrize("color", back.COLORS)
def test_embossed_back_crops_match_after_vertical_displacement(color):
    path = back.TEMPLATE_DIR / (color + ".png")
    with Image.open(path) as patch:
        card = Image.new("L", back.CARD_SIZE, 118)
        card.paste(patch, (14, 43))
    assert back.looks_like_card_back(card)


def test_blank_name_band_is_not_positive_back_evidence():
    card = Image.new("L", back.CARD_SIZE, 25)
    assert not back.looks_like_card_back(card)


def test_missing_templates_do_not_block_regular_recognition(monkeypatch):
    monkeypatch.setattr(back, "_templates", lambda: ())
    assert not back.looks_like_card_back(Image.new("L", back.CARD_SIZE, 25))
