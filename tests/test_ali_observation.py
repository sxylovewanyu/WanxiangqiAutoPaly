import pytest
from types import SimpleNamespace
from unittest.mock import Mock
from PIL import Image
import wanxiangqi_strategy as ws
from wanxiangqi import ali_observation as vision
from wanxiangqi.board_report import format_board_state

def board_with(boxes, prefix):
    canvas=Image.new("RGB", vision.REFERENCE_SIZE, (46,54,62))
    refs=vision._refs()
    for idx, box in enumerate(boxes):
        x,y,_,_=vision._rect(box, canvas.size)
        patch=Image.fromarray(refs[f"{prefix}{idx}"])
        if prefix == "maple":
            # The verifier requires realistic gold color as a quick prefilter.
            patch=Image.merge("RGB",(patch,patch,patch.point(lambda n: max(0,n-55))))
        canvas.paste(patch,(x,y))
    return canvas

def test_maple_overlay_separate_from_normal_talent(monkeypatch):
    monkeypatch.setattr(ws.lineups,"ali_mode",True)
    view=board_with(vision.MAPLE_PATCHES,"maple")
    assert vision.maple_choices(view)==vision.MAPLE_OPTIONS
    scene=ws._read_scene(view)
    assert scene.state==vision.MAPLE_STATE
    assert scene.screen is None and scene.vote["maple_choices"]==vision.MAPLE_OPTIONS
    x,y,X,Y=vision._rect(vision.MAPLE_PATCHES[1],view.size)
    view.paste((46,54,62),(x,y,X,Y))
    assert vision.maple_choices(view)==()

def test_ali_population_ocr_is_never_called(monkeypatch):
    monkeypatch.setattr(ws.lineups,"ali_mode",True)
    forbidden=Mock(side_effect=AssertionError("population OCR"))
    monkeypatch.setattr(ws,"_population_hud",forbidden)
    monkeypatch.setattr(ws.wa,"read_visible_texts",forbidden)
    assert ws.frame_population(SimpleNamespace(state=ws.STATE_PREP,view=object())) is None
    assert ws.read_deployed_count(object()) is None
    forbidden.assert_not_called()

def test_observed_count_does_not_mean_known_hero_labels():
    state=ws.BoardState(observed_population=(5,5))
    lines=format_board_state(state.as_dict(6))
    assert "5/5" in lines[0] and "已记名 0 人" in lines[0]
    assert "场上英雄身份未核实" in lines[-1]
    assert state.heroes=={}
    state.clear()
    assert state.observed_population is None

def test_live_coin_notice_without_population_ocr(monkeypatch):
    monkeypatch.setattr(ws.lineups,"ali_mode",True)
    monkeypatch.setattr(ws,"frame_population",lambda frame:(5,5))
    p=ws.Player(False,1)
    p.rounds=6
    p.talk=Mock()
    p.shop_settled=Mock(return_value=True)
    p._settle_deploy_watch=Mock()
    p.use_bench_card=Mock()
    coin={"text":"古币","catalog_exact":True,"match":{"category":"效果牌","item":{"name":"古币"}}}
    obs=SimpleNamespace(bench_readable=True,shop_open=False,energy=None,level=1,shop_locked=None)
    p.expand_shop=Mock(return_value=False)
    f=SimpleNamespace(view=object(),state=ws.STATE_PREP)
    p._ali_coin_notice(f,obs,[coin])
    p._ali_coin_notice(f,obs,[coin])
    notices=[c.args[0] for c in p.talk.call_args_list if "阿离古币" in c.args[0]]
    assert len(notices)==1
    assert "古币 → 真假女帝·武则天" in notices[0] and "女帝未确认上场" in notices[0]
    p.use_bench_card.assert_not_called()


def test_live_coin_stale_proof_is_not_current():
    p=ws.Player(False,1)
    p.rounds=6
    p.talk=Mock()
    p.board.heroes["武则天"]=ws.BoardHero("武则天",2,6)
    coin={"text":"古币","catalog_exact":True,"match":{"category":"效果牌","item":{"name":"古币"}}}
    obs=SimpleNamespace(bench_readable=True)
    f=SimpleNamespace(capture_stamp=12,ali_coin_evidence={
        "capture_stamp":11,"umbrella":"bound_carry","yuanfang_target":"武则天",
        "carry_unique_max_equipment":True})
    p._ali_coin_notice(f,obs,[coin])
    assert "枫叶伞绑定未核实" in p.talk.call_args.args[0]
    f.ali_coin_evidence["capture_stamp"]=12
    p._ali_coin_notice(f,obs,[coin])
    assert "先手动给女帝一枚" in p.talk.call_args.args[0]


def test_maple_exact_right_click_once(monkeypatch):
    monkeypatch.setattr(ws.lineups,"ali_mode",True)
    p=ws.Player(False,1)
    p.execute=True
    p.click=Mock(return_value=True)
    view=board_with(vision.MAPLE_PATCHES,"maple")
    old=SimpleNamespace(view=view,state=vision.MAPLE_STATE,capture_stamp=1.0)
    fresh=SimpleNamespace(view=view,capture_stamp=1.2)
    monkeypatch.setattr(ws,"Frame",Mock(return_value=fresh))
    monkeypatch.setattr(ws.wa,"read_visible_texts",lambda *a,**k:{"maple_right":[("踏叶摘星",0,1)]})
    p.ali_maple_choice_step(old,enabled=True)
    p.ali_maple_choice_step(old,enabled=True)
    p.click.assert_called_once_with(fresh,vision.MAPLE_RIGHT_POINT,"阿离枫舞强化 踏叶摘星",
                                   target_bbox=vision.MAPLE_RIGHT_TITLE)


def test_maple_default_stale_and_wrong_name_do_not_click(monkeypatch):
    monkeypatch.setattr(ws.lineups,"ali_mode",True)
    p=ws.Player(False,1)
    p.execute=True
    p.click=Mock()
    view=board_with(vision.MAPLE_PATCHES,"maple")
    old=SimpleNamespace(view=view,state=vision.MAPLE_STATE,capture_stamp=1.0)
    grab=Mock(return_value=old)
    monkeypatch.setattr(ws,"Frame",grab)
    p.ali_maple_choice_step(old)
    grab.assert_not_called()
    p._ali_maple_latched=False
    p.ali_maple_choice_step(old,enabled=True)
    p.click.assert_not_called()
    p._ali_maple_latched=False
    grab.return_value=SimpleNamespace(view=view,capture_stamp=1.2)
    monkeypatch.setattr(ws.wa,"read_visible_texts",lambda *a,**k:{"maple_right":[("瞬步无影",0,1)]})
    p.ali_maple_choice_step(old,enabled=True)
    p.click.assert_not_called()


def test_coin_hint_visible_titles_even_when_slot_detector_empty(monkeypatch):
    p=ws.Player(False,1)
    p.rounds=6
    p.talk=Mock()
    p.use_bench_card=Mock()
    obs=SimpleNamespace(bench_readable=True)
    f=SimpleNamespace(view=Image.new("RGB",vision.REFERENCE_SIZE),state=ws.STATE_PREP)
    same=lambda *a,**kw:{"0":[("古币",.5,.02)],"1":[("古币",.5,.02)]}
    monkeypatch.setattr(ws.wa,"read_visible_texts",same)
    p._ali_coin_notice(f,obs,[])
    assert "古币 → 真假女帝·武则天" in p.talk.call_args.args[0]
    p.use_bench_card.assert_not_called()
    bad=lambda *a,**kw:{"0":[("古币",.5,.02)],"1":[("硬币",.5,.02)]}
    assert vision.visible_coin_names(f.view,bad)==()


def test_open_shop_ready_uses_positive_controls_and_never_overrides_veto():
    import wanxiangqi_scene_bridge as bridge
    rule=SimpleNamespace(label="备战-商店展开-备战中",shop_open=True)
    vote={"family":"preparation","screen_id":"board_folded_ready",
          "matched":["round","board_controls","shop_odds","shop_refresh"],
          "board_context":{"confirmed":False,"matched":["board_players"]},"vetoes":[]}
    args=dict(ready_visible=lambda:False,prep_exact_text=lambda:True,open_shop_ready=True)
    assert bridge.select_state(bridge.BOARD_WAIT,None,rule,dict(vote),**args)==("备战",None)
    assert bridge.select_state(bridge.BOARD_WAIT,None,rule,dict(vote,vetoes=["battle_warning"]),
                               **args)==(bridge.BOARD_WAIT,None)
    assert bridge.select_state(bridge.BOARD_WAIT,None,rule,dict(vote,transition="animation"),
                               **args)==(bridge.BOARD_WAIT,None)
    assert bridge.select_state(bridge.BOARD_WAIT,None,rule,dict(vote),
                               **dict(args,prep_exact_text=lambda:False))==(bridge.BOARD_WAIT,None)


def test_targetless_maple_reward_uses_no_hero_and_does_not_repeat(monkeypatch):
    p=ws.Player(False,2)
    p.use_bench_card=Mock(return_value=True)
    frame=SimpleNamespace(view=Image.new("RGB",(160,100)),state=ws.STATE_PREP,screen=None,capture_stamp=1.)
    box=[.3,.85,.4,.99]
    identity={"text":"枫叶舞","geometry_kind":"secret","bbox_xyxy_normalized":box}
    card={"text":"翩跹舞步•新生","bbox_xyxy_normalized":box}
    assert p._ali_use_targetless_special(frame,[identity,card])
    assert p._ali_use_targetless_special(frame,[identity,card])
    p.use_bench_card.assert_called_once_with(frame,card,"翩跹舞步·新生")


def test_maple_dark_icons_with_clear_title_from_live_archive():
    from pathlib import Path
    from PIL import Image
    paths=Path(__file__).resolve().parents[1]/"日志/动作截图/2026-12-21"
    import pytest
    found=list(paths.glob("233515_0006*"))
    if not found:
        pytest.skip("仅在有实战原图的本机执行")
    with Image.open(found[0]) as img:
        item=ws._bench_identify_module().identify_pil(img,board_confirmed=True)["cards"][0]
        assert vision.maple_identity(img,item)
        assert vision.maple_identity(img,dict(item,disabled=True))
        assert not vision.maple_hand(img,dict(item,disabled=True,special_card=None))
        assert not vision.maple_identity(img,dict(item,index=2))
        assert not vision.maple_identity(img,dict(item,occluded=True))


@pytest.mark.parametrize("green",[(85,150,108),(175,175,175)])
def test_capacity_template_requires_identical_glyphs_and_pawn(green):
    from PIL import Image, ImageDraw
    from wanxiangqi.ali_observation import field_capacity_reached
    image=Image.new("RGB",(2210,1384))
    pen=ImageDraw.Draw(image)
    # Two equal stylized digits and a pawn, inside the 2210x1384 HUD crop.
    for x in (1400,1466):
        pen.polygon([(x,492),(x+31,492),(x+31,498),(x+8,498),
                     (x+8,507),(x+29,507),(x+32,510),(x+32,526),
                     (x+27,529),(x,529),(x,523),(x+25,523),
                     (x+25,514),(x,514)],fill=green)
    pen.ellipse((1525,492,1549,518),fill=green)
    pen.polygon([(1535,512),(1539,512),(1559,529),(1515,529)],fill=green)
    assert field_capacity_reached(image)
    pen.rectangle((1466,492,1498,529),fill=(0,0,0))
    assert not field_capacity_reached(image)
