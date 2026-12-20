from unittest.mock import Mock
from PIL import Image
import numpy as np
import wanxiangqi_strategy as w


def textured():
    rng = np.random.default_rng(7)
    return Image.fromarray(rng.integers(0,255,(364,262,3),dtype=np.uint8))


def test_exact_two_renderings_recover_dark_effect_without_inventing_score(monkeypatch):
    row = {"kind": "牌背", "match_name": None, "score": 0.0, "bbox": (.1,.2,.3,.4)}
    monkeypatch.setattr(w.wa, "load_catalogs", lambda: {"效果牌": [{"name": "阵营祝福"}]})
    mock = Mock(return_value={"0_color": [("阵营祝福",.3,.4)], "0_ink": [("阵营祝福",.3,.4)]})
    monkeypatch.setattr(w.wa, "read_visible_texts", mock)
    w._recover_shop_titles([(0,textured())],[row])
    assert row["match_name"] == "阵营祝福" and row["name"] is None
    assert row["score"] == 0 and row["bbox"] == (.1,.2,.3,.4)


def test_unknown_and_ambiguous_text_unchanged(monkeypatch):
    row={"kind":"", "match_name": None}
    monkeypatch.setattr(w.wa, "load_catalogs", lambda: {"英雄": [{"name":"朵莉亚"}]})
    monkeypatch.setattr(w.wa, "read_visible_texts", Mock(return_value={
        "0_color":[("朵莉亚",.32,.3)], "0_ink":[("朵利亚",.32,.3)]
    }))
    w._recover_shop_titles([(0,textured())],[row])
    assert row["match_name"] is None


def test_blank_transition_never_calls_ocr(monkeypatch):
    mock=Mock()
    monkeypatch.setattr(w.wa,"read_visible_texts",mock)
    row={"kind":"牌背","match_name":None}
    w._recover_shop_titles([(0,Image.new("RGB",(262,364),(15,25,50)))],[row])
    mock.assert_not_called()
    assert row["kind"]=="牌背"


def paired_ocr(monkeypatch, color, ink, third, left=.15, width=.66):
    monkeypatch.setattr(w.wa, "load_catalogs", lambda: {"英雄": [{"name": "镜"}]})
    mock = Mock(side_effect=[
        {"0_color": [(color, left, width)], "0_ink": [(ink, left, width)]},
        {"0": [(third, left, width)]},
    ])
    monkeypatch.setattr(w.wa, "read_visible_texts", mock)
    row = {"match_name": None, "score": .25}
    w._recover_shop_titles([(0, textured())], [row])
    return row, mock


def test_known_ink_disagreement_requires_exact_gray_confirmation(monkeypatch):
    row, mock = paired_ocr(monkeypatch, "神巫•云中神君", "神巫，云中神看", "神巫：云中神君")
    assert row["match_name"] == "神巫·云中神君"
    assert row["identify_method"] == "限定灰度复核" and row["score"] == .25
    assert mock.call_count == 2


def test_gray_confirmation_must_not_accept_known_misread(monkeypatch):
    row, mock = paired_ocr(monkeypatch, "神巫·云中神君", "神巫·云中神看", "神巫·云中神看")
    assert row["match_name"] is None and mock.call_count == 2
    row, mock = paired_ocr(monkeypatch, "神巫·云中神君", "神巫·云中神官", "神巫·云中神君")
    assert row["match_name"] is None and mock.call_count == 1


def test_single_glyph_only_accepts_scoped_centered_yao(monkeypatch):
    row, mock = paired_ocr(monkeypatch, "曜", "曜", "曜", .44, .10)
    assert row["match_name"] == "曜" and mock.call_count == 2
    row, mock = paired_ocr(monkeypatch, "镜", "镜", "镜", .44, .10)
    assert row["match_name"] is None and mock.call_count == 1
    row, mock = paired_ocr(monkeypatch, "曜", "曜", "曜", .32, .10)
    assert row["match_name"] is None and mock.call_count == 1
    row, mock = paired_ocr(monkeypatch, "曜", "曜", "镜", .44, .10)
    assert row["match_name"] is None and mock.call_count == 2


def test_baili_variant_is_not_collapsed_to_regular_name(monkeypatch):
    row, mock = paired_ocr(monkeypatch, "永不失约，百里守约", "永不失约·百里守约", "")
    assert row["match_name"] == "永不失约·百里守约" and mock.call_count == 1


def test_musashi_exact_shop_name_not_in_base_catalog(monkeypatch):
    row, mock = paired_ocr(monkeypatch, "宫本武藏", "宫本武藏，", "")
    assert row["match_name"] == "宫本武藏" and mock.call_count == 1


def test_fei_visual_matching_requires_title_and_art(monkeypatch):
    import wanxiangqi_shop_visual as visual

    art, title = visual.fei_features(textured())
    rng = np.random.default_rng(19)
    wrong_art = rng.integers(0, 256, art.shape, dtype=np.uint8)
    wrong_title = rng.integers(0, 256, title.shape, dtype=np.uint8)
    for a, t, expected in ((art, title, True), (art, wrong_title, False),
                            (wrong_art, title, False)):
        monkeypatch.setattr(visual, "_fei_reference", lambda: (a, t))
        assert visual.is_shop_fei(textured()) is expected


def test_fei_visual_path_never_changes_original_name_or_calls_ocr(monkeypatch):
    mock = Mock()
    monkeypatch.setattr(w.wa, "read_visible_texts", mock)
    monkeypatch.setattr(w, "is_shop_fei", lambda _: True)
    rows = [{"match_name": None, "score": .48}, {"match_name": "镜"}]
    w._recover_shop_titles([(0, textured()), (1, textured())], rows)
    assert rows[0]["match_name"] == "暃" and rows[0]["score"] == .48
    assert rows[1]["match_name"] == "镜"
    mock.assert_not_called()


def test_new_shop_art_is_never_accepted_without_title(monkeypatch,tmp_path):
    import wanxiangqi_shop_visual as visual

    card = textured()
    path = tmp_path / "card.png"
    card.save(path)
    recognizer = visual.GuardedShopArt([("英雄牌", "宫本武藏", path)])
    monkeypatch.setattr(visual.title_verify, "template_for", lambda _: (object(), 72))
    score = Mock(return_value=71.99)
    monkeypatch.setattr(visual.title_verify, "score_fresh", score)
    assert recognizer.match(card) is None
    score.return_value = 82
    assert recognizer.match(card) == ("英雄牌", "宫本武藏", .82)
    score.reset_mock()
    assert recognizer.match(Image.new("RGB", (262, 364), "black")) is None
    score.assert_not_called()


def test_new_shop_art_with_two_tied_portraits_is_rejected(monkeypatch,tmp_path):
    import wanxiangqi_shop_visual as visual

    card = textured()
    path = tmp_path / "card.png"
    card.save(path)
    recognizer = visual.GuardedShopArt([("英雄牌", "甲", path), ("英雄牌", "乙", path)])
    tpl = Mock()
    monkeypatch.setattr(visual.title_verify, "template_for", tpl)
    assert recognizer.match(card) is None
    tpl.assert_not_called()


def test_shop_ocr_is_opt_in(monkeypatch):
    monkeypatch.delenv("WXQ_SHOP_OCR_RECOVERY", raising=False)
    assert not w._shop_ocr_recovery_enabled()
    monkeypatch.setenv("WXQ_SHOP_OCR_RECOVERY", "1")
    assert w._shop_ocr_recovery_enabled()


def test_disabled_ocr_keeps_visual_fei_fallback(monkeypatch):
    ocr = Mock(side_effect=AssertionError("disabled shop OCR must not be called"))
    monkeypatch.setattr(w.wa, "read_visible_texts", ocr)
    monkeypatch.setattr(w, "is_shop_fei", Mock(side_effect=[True, False]))
    rows = [{"match_name": None}, {"match_name": None}]
    w._recover_shop_titles([(0, textured()), (1, textured())], rows, allow_ocr=False)
    assert [r["match_name"] for r in rows] == ["暃", None]
    ocr.assert_not_called()


def test_yao_visual_match_needs_same_offset_and_exact_title(monkeypatch):
    import wanxiangqi_shop_visual as visual

    card = textured().resize((262, 364)).convert("RGB")
    array = np.asarray(card)
    crops = [array[t:b, l:r].copy() for l,t,r,b in visual._YAO_BOXES]
    monkeypatch.setattr(visual, "_yao_portrait_templates", lambda: tuple(crops))
    monkeypatch.setattr(visual.title_verify, "template_for", lambda name: (object(),75.36))
    exact_title = Mock(return_value=80)
    monkeypatch.setattr(visual.title_verify, "score_fresh", exact_title)
    assert visual.shop_yao_score(card) == .80
    exact_title.return_value = 75.0
    assert visual.shop_yao_score(card) is None
    exact_title.reset_mock()
    assert visual.shop_yao_score(Image.new("RGB", (262, 364))) is None
    exact_title.assert_not_called()
    l,t,r,b = visual._YAO_BOXES[1]
    crops[1] = array[t+7:b+7,l:r].copy()
    assert visual.shop_yao_score(card) is None
    exact_title.assert_not_called()
