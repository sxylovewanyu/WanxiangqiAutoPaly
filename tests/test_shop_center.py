from wanxiangqi_shop_center import accepts_fused

def test_center_fusion_needs_same_name_and_strictly_greater_than_one():
    assert accepts_fused("弈星", .47, "弈星", .79)
    assert not accepts_fused("弈星", .5, "弈星", .5)
    assert not accepts_fused("弈星", .65, "曜", .65)
    assert not accepts_fused(None, .8, None, .8)


def test_dual_face_check_rejects_wrong_art_and_blank():
    from PIL import Image
    from wanxiangqi_shop_center import _face_assets, _face_verified
    with Image.open(_face_assets()["弈星"][0]) as card:
        assert _face_verified(card,"弈星")
        assert not _face_verified(card,"王昭君")
    assert not _face_verified(Image.new("RGB",(262,364)),"弈星")


def test_back_cannot_be_overridden_without_independent_evidence(monkeypatch):
    import wanxiangqi_shop_center as c
    monkeypatch.setattr(c,"_checked_name",lambda *_:False)
    monkeypatch.setattr(c,"_face_verified",lambda *_:False)
    assert c._back_route(None,None,"弈星","固定",True) is None
    monkeypatch.setattr(c,"_face_verified",lambda *_:True)
    assert c._back_route(None,None,"弈星","固定",True)=="固定+双区卡面"


def test_joint_face_match_prefers_common_offset_not_independent_peaks():
    import numpy as np
    from wanxiangqi_shop_center import _best_common_face_offset,FACE_LIMIT
    left=np.array([[.42,.81,.76,.25]], dtype=np.float32)
    right=np.array([[.17,.40,.97,.60]], dtype=np.float32)
    score,point=_best_common_face_offset(left,right)
    assert point==(2,0)
    assert score>=FACE_LIMIT
    score,_=_best_common_face_offset(left,np.array([[.97,.45,.52,.60]],dtype=np.float32))
    assert score<FACE_LIMIT


def test_fixed_center_win_skips_sift_in_single_and_batch(monkeypatch):
    from collections import OrderedDict

    from PIL import Image
    from tools import bench_identify
    import wanxiangqi_shop_center as c

    rec = bench_identify.rec()
    card = Image.new("RGB", (262, 364), "gray")
    monkeypatch.setenv("WXQ_SHOP_CENTER_RECOVERY", "1")
    monkeypatch.setattr(rec, "_match_cache", OrderedDict())
    monkeypatch.setattr(rec, "_name_fit", lambda _: ("英雄", "候选", .2))
    monkeypatch.setattr(type(rec.guarded_art), "match", lambda *_: None)
    monkeypatch.setitem(type(rec)._match_before_sift.__globals__, "NAME_TH", 1.01)
    def fixed(*args, **kwargs):
        assert kwargs.get("fixed_only") is True
        return "弈星", "英雄", .88, "居中固定补读"
    def forbidden(*args):
        raise AssertionError("fixed center hit must not run SIFT")
    monkeypatch.setattr(c, "match", fixed)
    monkeypatch.setattr(rec, "_sift_verify", forbidden)
    monkeypatch.setattr(rec, "_sift_features", forbidden)
    for line, meta in [rec.recognize(card, with_price=False), *rec.recognize_many(
            [card, Image.new("RGB", (262, 364), "blue")], with_price=False)]:
        assert line.startswith("hero:弈星")
        assert meta["来源"] == "居中固定补读"

    monkeypatch.setattr(c, "match", lambda *args, **kwargs: None)
    monkeypatch.setattr(rec, "_sift_verify", lambda im: (("英雄牌", "赵云"), 3))
    line, meta = rec.recognize(card, with_price=False)
    assert line.startswith("hero:赵云")
    assert meta["来源"] == "sift"


def test_left_right_crops_cover_requested_thirds():
    from wanxiangqi_shop_center import SIDE_RECTS
    assert SIDE_RECTS == ((0, 188, 135, 329), (269, 188, 404, 329))


def test_side_match_needs_common_offset_or_irrefutable_name(monkeypatch):
    import numpy as np
    from PIL import Image
    import wanxiangqi_shop_center as c
    monkeypatch.setattr(c, "_side_templates", lambda: ([("弈星", "英雄"), ("曜", "英雄")], None))
    left = np.zeros((2, len(c.SHIFTS)), dtype=float)
    right = left.copy()
    left[0, 0] = .95
    right[0, 1] = .96
    allowed = np.ones_like(left, dtype=bool)
    monkeypatch.setattr(c, "_side_signals", lambda *args: ([left, right], [allowed, allowed]))
    card = Image.new("RGB", c.SIZE)
    assert c._side_match(card) is None
    monkeypatch.setattr(c, "_checked_name", lambda *args: False)
    assert c._side_match(card, lambda: ("英雄", "弈星", .6)) is None
    monkeypatch.setattr(c, "_checked_name", lambda *args: True)
    assert c._side_match(card, lambda: ("英雄", "弈星", .6))[3] == "左侧固定补读+牌名"
    right[0, 0] = .93
    assert c._side_match(card) == ("弈星", "英雄", .94, "左右固定补读")


def test_existing_center_match_never_uses_side_templates(monkeypatch):
    from PIL import Image
    import wanxiangqi_shop_center as c
    def forbidden(*args):
        raise AssertionError("already-recognized center must short-circuit")
    monkeypatch.setattr(c, "_side_match", forbidden)
    with Image.open(c._face_assets()["弈星"][0]) as card:
        assert c.match(card, fixed_only=True)[0] == "弈星"


def test_same_name_pair_strict_threshold_and_quality():
    from wanxiangqi_shop_center import _pair_hit

    assert _pair_hit(("弈星", "英雄", .60), ("弈星", "英雄", .40), "合分") is None
    assert _pair_hit(("弈星", "英雄", .60), ("曜", "英雄", .90), "合分") is None
    assert _pair_hit(("弈星", "英雄", .60), None, "合分") is None
    assert _pair_hit(("弈星", "英雄", .60), ("弈星", "英雄", .4001), "合分") == (
        "弈星", "英雄", .60, "合分"
    )


def test_first_name_and_fixed_fuse_but_cannot_bypass_back_guard(monkeypatch):
    from PIL import Image
    import wanxiangqi_shop_center as c
    monkeypatch.setattr(c, "warm_templates", lambda: ([("弈星", "英雄")], (), ()))
    monkeypatch.setattr(c, "_fixed_evidence", lambda *a: ("弈星", "英雄", .58, .4, False))
    monkeypatch.setattr(c, "_side_match", lambda *a: None)
    image = Image.new("RGB", c.SIZE)
    probe = lambda: ("英雄", "弈星", .43)
    assert c.match(image, probe, fixed_only=True)[3] == "居中固定+首次牌名合分"
    assert c.match(image, probe, fixed_only=True, possible_back=True) is None

def test_top3_deduplicates_assets_and_can_fuse_lower_ranked_name():
    from wanxiangqi_shop_center import _top_distinct, _best_ranked_pair

    first = _top_distinct([
        ("曜", "英雄", .62), ("曜", "英雄", .61), ("弈星", "英雄", .59),
        ("王昭君", "英雄", .47), ("牛魔", "英雄", .45),
    ])
    assert [item[0] for item in first] == ["曜", "弈星", "王昭君"]
    fixed = (("桑启", "英雄", .68), ("盾山", "英雄", .58), ("弈星", "英雄", .56))
    slide = (("桑启", "英雄", .54), ("弈星", "英雄", .49), ("王昭君", "英雄", .46))
    assert _best_ranked_pair(((first,fixed,"首次+固定"),)) == (
        "弈星", "英雄", .59, "首次+固定"
    )
    assert _best_ranked_pair(((first,fixed,"首次+固定"),(fixed,slide,"固定+纵滑"))) == (
        "桑启", "英雄", .68, "固定+纵滑"
    )


def test_top3_rejects_two_equally_scored_different_names():
    from wanxiangqi_shop_center import _best_ranked_pair
    left = (("曜", "英雄", .61), ("弈星", "英雄", .60))
    right = (("弈星", "英雄", .52), ("曜", "英雄", .51))
    assert _best_ranked_pair(((left,right,"合分"),)) is None
