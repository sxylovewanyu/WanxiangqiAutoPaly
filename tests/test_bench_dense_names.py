from pathlib import Path

import pytest
from PIL import Image

from tools import bench_dense_names, bench_identify

ROOT=Path(__file__).resolve().parents[1]
HISTORY=ROOT/"主要画面截图/新小图标画面/画面变更/备战席位/左侧秘技卡无"
LABELS="苍 明世隐 猪八戒 梦奇 曹操 安琪拉 朵莉亚 老夫子 芈月 张良 扁鹊 马可波罗 镜 亚连".split()


def _reference(count):
    file=HISTORY/f"{count}.png"
    if not file.is_file():
        pytest.skip("local dense-bench screenshot")
    with Image.open(file) as im:
        return im.crop((298,212,2504,1592)).convert("RGB")


@pytest.mark.parametrize("count",[13,14])
def test_dense_real_crops_resolve_names_without_art_fallback(count,monkeypatch):
    monkeypatch.setattr(bench_identify,"crop_archive",None)
    monkeypatch.setattr(bench_identify,"recog_log",None)
    def rejected(*args):
        raise AssertionError("Dense slots must never invoke the legacy art fallback")
    monkeypatch.setattr(bench_identify,"card_fit_many",rejected)
    result=bench_identify.identify_pil(_reference(count),str(count))
    assert result["slot_count"]==count
    # These historical frames show the retired "猪八戒"/"梦奇" faces,
    # not the distinct S2 variants. Reject those two instead of guessing.
    expected=[name if name not in {"猪八戒","梦奇"} else "未识别" for name in LABELS[:count]]
    assert [card["name"] for card in result["cards"]]==expected
    assert all(c["method"].startswith("可见名条")
               for c in result["cards"] if c["name"]!="未识别")
    from wanxiangqi import bench_geometry

    original = _reference(count)
    expected = bench_geometry.detect(original)["cards"][-1]
    assert result["cards"][-1]["bbox_xywh_normalized"][2] == round(
        expected["visible_width_px"] / original.width, 6
    )


def test_scaled_match_handles_secret_layout_height_and_rejects_hidden_or_blank_titles():
    im=_reference(14).resize((bench_identify.W,bench_identify.H),Image.Resampling.LANCZOS)
    slot=bench_identify.boxes_for(False,14)[-1]
    left,right=slot
    x,y,r,z=bench_identify.name_box(right-left,139)
    crop=im.crop((left+x,1140+y,left+r,1140+z))
    assert crop.size==(131,22)
    for candidate in (crop,crop.resize((131,23),Image.Resampling.BILINEAR)):
        name, score, method=bench_dense_names.match(candidate,bench_identify.bench_templates)
        assert name=="亚连" and score>=.72 and method.startswith("可见名条")
    for bad in (crop.crop((0,0,55,22)), Image.new("RGB",(131,22),"white")):
        assert bench_dense_names.match(bad,bench_identify.bench_templates)[0] is None

def test_dense_secret_sample_keeps_safe_reads_and_recovers_clear_full_width_card(monkeypatch):
    folder=ROOT/"日志/动作截图/2026-12-16"
    frame=next(folder.glob("043719_0281*.jpg"),None)
    if frame is None:
        pytest.skip("local dense-bench screenshot with a secret slot")
    monkeypatch.setattr(bench_identify,"crop_archive",None)
    monkeypatch.setattr(bench_identify,"recog_log",None)
    with Image.open(frame) as im:
        old=bench_identify.identify_pil(im,"dense-secret",allow_full_width_recheck=False)
        d=bench_identify.identify_pil(im,"dense-secret")
    assert d["skill_present"] and d["slot_count"]==13
    names=[c["name"] for c in d["cards"]]
    # Held-out render: real template reads the independent skill without OCR.
    assert names[0]=="无穷镜像" and d["cards"][0]["geometry_kind"]=="secret"
    assert d["cards"][0]["disabled"] and d["cards"][0]["method"]=="棋手特技实机模板"
    assert names[2]=="速击之枪"
    assert names[8:11]==["招募战术","招募战术","庄周"]
    # The backup title is only 0.801; it must not bypass the 0.90 gate.
    assert old["cards"][-1]["name"]=="未识别"
    assert names[-1]=="甄姬"
    assert d["cards"][-1]["method"]=="左1/2中1/4卡图"


def test_proportional_template_crop_matches_explicit_rows():
    import numpy as np
    from tools import bench_dense_names as dense

    def records():
        return bench_identify.bench_templates()[:35]

    for mode in (0,1):
        bases = dense._bank(records,mode)
        for width in (76,77,78,79,93,131):
            for left,right,names,matrix in dense._visible_bank(records,mode,width):
                template_names, rows = bases[dense.CENTRE - left]
                expected = dense._unit_rows(np.stack(
                    [strip[:,left:right].reshape(-1) for strip in rows]))
                assert names == template_names
                np.testing.assert_array_equal(matrix, expected)


def test_warm_covers_15_card_rounding_without_evicting_primary_cache():
    from tools import bench_dense_names as dense
    widths = bench_identify._dense_warm_widths()
    assert {76,77,78,79,131} <= set(widths)
    assert sum(dense.CENTRE+3 <= w <= dense.WIDTH for w in widths) <= dense._visible_bank.cache_info().maxsize
