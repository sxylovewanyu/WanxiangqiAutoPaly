import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
import pytest

import wanxiangqi_special_cards as special
import wanxiangqi_strategy as strategy
from tools import bench_identify as bench

ROOT=Path(__file__).resolve().parents[1]
ATLAS=ROOT/"图鉴/牌面专项_S2_2.0.1.2"

def load_face(name):
    records=json.loads((ATLAS/"牌面索引.json").read_text())["cards"]
    row=next(q for q in records if q["name"]==name and q["kind"]!="player_ability_info")
    with Image.open(ATLAS/row["face"]["path"]) as im:
        return im.convert("RGB").resize(special.SHOP_SIZE,Image.LANCZOS)

@pytest.mark.parametrize("name", ["古币","精致古币","破损古币","登天","登云","推演战术","高阶推演战术"])
def test_full_shop_title_and_art_match(name):
    row, title_score, art_score = special.shop(load_face(name))
    assert row["name"]==name and row["fleeting"]
    assert title_score>.95 and art_score>.95

@pytest.mark.parametrize("name", ["万镜","镜像","神奇小鹿·双生"])
def test_other_chessmaster_cards_do_not_become_shop_effects(name):
    assert special.shop(load_face(name)) is None
    assert special.exact(name,"shop") is None

def test_mismatched_art_and_title_refuse_the_new_name():
    img=load_face("烽火令")
    img.paste(load_face("精致古币").crop(special.SHOP_NAME), special.SHOP_NAME[:2])
    assert special.shop(img) is None

def test_bench_special_pair_uses_strict_title_and_sum():
    assert special._bench_pair_passes(.81, .60, .065)
    assert special._bench_pair_passes(.9996, .7764, .2139)
    assert not special._bench_pair_passes(.80, .90, .12)
    assert not special._bench_pair_passes(.90, .50, .12)
    assert not special._bench_pair_passes(.90, .90, .0649)


def test_deer_candidates_not_bench():
    assert special.exact("神奇小鹿·共鸣", "bench") is None
    assert special.exact("神奇小鹿・共鸣", "candidate")["raw_id"]=="91113"


def test_weak_special_bench_card_never_invokes_ocr(monkeypatch):
    def unexpected(*_a, **_kw):
        pytest.fail("bench recognition must not invoke OCR")

    monkeypatch.setattr(strategy.wa, "read_visible_texts", unexpected)
    monkeypatch.setattr(bench, "_special_bench_bank", lambda: None)
    monkeypatch.setattr(special, "bench_scores", lambda *_a: [])
    image = Image.new("RGB", (150, 120))
    strip = image.crop((5, 85, 110, 110))
    assert bench._special_bench_match(
        image, [(0, 0, 150, 120)], [(5, 85, 110, 110)],
        [strip], [(None, 0.0, 0.0)], False) == {}


@pytest.mark.parametrize(("prefix","expected"), [
    ("085035",{"镜像":3,"古币":1}),  # not used by build_special_card_templates
    ("085123",{"镜像":3,"古币":1}),
    ("015428",{}),  # held-out independent skill render
])
def test_held_out_bench_frames(prefix,expected,monkeypatch):
    p=next((ROOT/"日志/动作截图/2026-12-16").glob(prefix+"*前*"),None)
    if not p:pytest.skip("local match screenshots")
    monkeypatch.setattr(bench,"crop_archive",None)
    monkeypatch.setattr(bench,"recog_log",None)
    # Disable only unrelated legacy SIFT to avoid a cold index build in this
    # focused test; the actual source templates and slot detection run normally.
    monkeypatch.setattr(bench,"_compat_card_fit", lambda _:("未识别",0.0,"无"))
    with Image.open(p) as im:
        cards=bench.identify_pil(im)["cards"]
    if prefix == "015428":
        assert cards[0]["geometry_kind"] == "secret"
        assert [c["name"] for c in cards] == ["无穷镜像", "守护者之铠"]
        assert cards[0]["disabled"] and cards[0]["method"] == "棋手特技实机模板"
        return
    for name,count in expected.items():
        found=[c for c in cards if c["name"]==name and c["special_card"] is not None]
        assert len(found)==count,[(c["name"],c["method"]) for c in cards]
        assert all(c["name_bbox_xyxy_normalized"][0]<c["name_bbox_xyxy_normalized"][2] for c in found)

def test_unconfirmed_skill_slot_does_not_inherit_jings_name(monkeypatch):
    slot = dict(kind="secret", bbox=(949,1137,1100,1281),
                title_bbox=(955,1247,1095,1275),
                visible_width_px=151, full_width_px=151, display_ratio=1.0)
    monkeypatch.setattr(bench.bench_geometry, "detect", lambda *_a, **_k: {
        "state":"confirmed", "has_secret":True, "cards":[slot],
    })
    monkeypatch.setattr(bench,"name_fit_many",lambda _:[("无穷镜像",.96,.40)])
    monkeypatch.setattr(bench,"_special_bench_match",lambda *_a:{})
    monkeypatch.setattr(bench,"crop_archive",None)
    monkeypatch.setattr(bench,"recog_log",None)
    card=bench.identify_pil(Image.new("RGB",(bench.W,bench.H)))["cards"][0]
    assert card["name"]=="未识别"

@pytest.mark.parametrize(("prefix","name","rid"), [("092231","唤醒","7074"),("093134","简易协作","7040")])
def test_shop_entry_reports_card_id_and_normalized_title_crop(prefix,name,rid,monkeypatch):
    img=next((ROOT/"日志/动作截图/2026-12-16").glob(prefix+"*前*"),None)
    if not img:pytest.skip("local match screenshots")
    spec=importlib.util.spec_from_file_location("special_shop_replay",strategy.SHOP_RECOGNIZER_FILE)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    monkeypatch.setattr(mod,"_crop_archive",None)
    monkeypatch.setattr(mod,"_recog_log",None)
    rec=mod.ShopCardRecognizer()
    monkeypatch.setattr(strategy,"shop_card_recognizer",lambda:rec)
    with Image.open(img) as im:
        cards=strategy.recognize_shop_cards(im)
    assert len(cards)==4
    row=next(c for c in cards if c["kind"]=="效果牌" and c["match_name"]==name)
    assert row["special_card"]["raw_id"]==rid and row["price"] is None
    x,y,w,h=row["name_bbox_xyxy_normalized"]
    assert 0<x<w<1 and 0<y<h<1

def test_bench_special_metadata_prevents_fuzzy_hero_action(monkeypatch):
    item={"name":"万镜","bbox_xywh_normalized":[.2,.86,.12,.14],"method":"实机名条+卡图",
          "special_card":{"key":"player-jing:card:92110"}}
    monkeypatch.setattr(strategy,"_bench_identify_module",lambda:SimpleNamespace(
        identify_pil=lambda *_a,**_k:{"slot_count":1,"cards":[item]}))
    monkeypatch.setattr(strategy.wa,"load_catalogs",lambda:{})
    monkeypatch.setattr(strategy.wa,"_option_match",lambda *_a:{"category":"英雄","item":{"name":"镜"}})
    card=strategy._bench_cards_from_pipeline(SimpleNamespace(view=Image.new("RGB",(800,500))))[0]
    assert card["match"] is None and card["special_card"]["key"]=="player-jing:card:92110"
