from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from PIL import Image
from wanxiangqi.ali_opening import Opening, MAPLE
import wanxiangqi_strategy as w


def shop(*names):
    return {"state":"open","locked":False,"slots":[
        {"slot":i,"name":name,"state":"recognized" if name else "unknown",
         "kind":"英雄","price":2,"bbox_xyxy_norm":[.1*i,.1,.1*i+.08,.3]}
        for i,name in enumerate(names,1)],
        "refresh":{"kind":"free","remaining":1,"bbox_xyxy_norm":[.8,.3,.86,.4]}}


def test_round_one_purchase_refresh_and_deploy_sequence():
    p = Opening()
    a = shop("桑启","暃","妲己","狂铁")
    b = shop(None,"暃","妲己","狂铁")
    c = shop("盾山","曜","李元芳","桑启")
    c["refresh"] = {"kind":"paid","cost_energy":1}
    bench = {MAPLE:{"tag":"maple"}}
    board = set()
    stamp = 0
    def plan(s,energy=8,clean=True):
        nonlocal stamp
        stamp += 1
        return p.plan(shop=s,energy=energy,bench=bench,on_board=board,bench_clean=clean,stamp=stamp)
    move, _ = plan(a)
    assert (move.kind,move.name,move.row["slot"]) == ("buy","桑启",1)
    p.sent(move,stamp,shop=a,energy=8)
    assert plan(b) == (None,None)  # leaving shop alone does not prove purchase
    bench["桑启"]={"tag":"sang"}
    move, confirmed = plan(b,6)
    assert (move.kind,confirmed.name) == ("refresh","桑启")
    p.sent(move,stamp,shop=b,energy=6)
    assert plan(b,6)==(None,None)  # the old row cannot advance the flow
    move, confirmed = plan(c,6)
    assert (move.kind,move.name,move.row["slot"],confirmed.kind) == ("buy","李元芳",3,"refresh")
    p.sent(move,stamp,shop=c,energy=6)
    bench["李元芳"]={"tag":"yuan"}
    move, confirmed = plan(c,4)
    assert (move.kind,move.name,confirmed.name) == ("deploy","桑启","李元芳")
    p.sent(move,stamp)
    assert plan(c)==(None,None)
    del bench["桑启"]
    board.add("桑启")
    move, confirmed = plan(c)
    assert (move.kind,confirmed.kind) == ("maple","deploy")
    p.sent(move,stamp)
    del bench[MAPLE]
    assert plan(c,clean=False)==(None,None)
    move, confirmed = plan(c)
    assert (move.kind,move.name,confirmed.kind) == ("deploy","李元芳","maple")
    p.sent(move,stamp)
    del bench["李元芳"]
    board.add("李元芳")
    move, confirmed = plan(c)
    assert (move.kind,confirmed.kind) == ("fight","deploy")
    p.sent(move,stamp)
    assert plan(c)==(None,None)


def test_unknown_slot_does_not_trigger_refresh():
    p = Opening()
    a = shop("桑启",None,"妲己","狂铁")
    move, _ = p.plan(shop=a,energy=3,bench={"桑启":{}},on_board=set(),bench_clean=True,stamp=1)
    assert move is None


def test_refreshed_still_missing_uses_confirmed_hero_only():
    p = Opening(refreshed=True)
    a = shop("桑启","暃","妲己","狂铁")
    move,_ = p.plan(shop=a,energy=3,bench={"桑启":{}},on_board=set(),bench_clean=True,stamp=1)
    assert (move.kind,move.name)==("deploy","桑启")


@pytest.mark.parametrize("state,action",[(w.STATE_PREP,"prep_step"),(w.STATE_BATTLE,"prep_step"),
    (w.STATE_TALENT,"talent_step"),(w.STATE_AUCTION,"auction_step"),(w.STATE_LOBBY,"outside_step"),
    (w.scene_bridge.SCENE_WAIT,None)])
def test_dispatch_current_frame_after_scene_change(state,action):
    p=Mock()
    stale=NS(captured_at=1,data={"state":{"phase":"备战"}})
    p.heartbeat=stale
    frame=NS(state=state,view=Image.new("RGB",(32,20)))
    w._dispatch_current_scene(p,frame)
    if action is None:
        assert not p.method_calls
    elif state == w.STATE_BATTLE:
        getattr(p,action).assert_called_once_with(frame,allow_deploy=False)
    else:
        getattr(p,action).assert_called_once_with(frame)
    frame.scene_hold=True
    p.reset_mock()
    w._dispatch_current_scene(p,frame)
    assert not p.method_calls


def test_player_uses_first_round_identified_shop_center(monkeypatch):
    p=w.Player(False,1)
    view=Image.new("RGB",(160,100))
    scene=NS(round=1,state=w.STATE_PREP,screen=None,rule=NS(shop_open=True),
             visual_vote={"board_context":{"confirmed":True},"prep_controls_verified":True},view=view,capture_stamp=1.)
    mock_shop=shop("桑启","李元芳","暃","狂铁")
    card=mock_shop["slots"][0]
    card["title_bbox_xyxy_norm"]=list(w.action_regions.subbox(card["bbox_xyxy_norm"],
                                                            w.action_regions.NAME_BOX))
    p.ali_battlefield_reader=Mock(return_value={"state":{"phase":"备战","round":1},"energy":5,
                 "shop":mock_shop,"bench":{"state":"empty","slot_count":0,"slots":[]}})
    p.click=Mock(return_value=True)
    monkeypatch.setattr(w,"frame_population",lambda _: (0,2))
    monkeypatch.setattr(w,"cancel_ready_button",lambda _:None)
    assert p._ali_round_one(scene,NS(bench_readable=True),[])
    assert p.click.call_args.args[1]==pytest.approx((.14,.2))
    assert p.click.call_args.kwargs["exact_center"] is True
    assert p.click.call_args.args[2]=="购买 桑启"
    assert p._ali_opening.waiting[0].name=="桑启"
    assert not p._ali_round_one(scene,NS(bench_readable=True),[])
    p.click.assert_called_once()


def test_guard_verifies_before_exact_center_click(monkeypatch):
    import wanxiangqi_frame_guard as fg
    box,point,rect = (.1,.2,.3,.4),(.2,.3),(15,30,1010,630)
    im=Image.new("RGB",(1010,630))
    clicked=Mock()
    check=Mock(return_value=99.)
    monkeypatch.setattr(fg,"template_for",lambda name: (object(),75.))
    monkeypatch.setattr(fg,"score_fresh",check)
    def latest(intent,boxes):
        return fg.crop_targets(im,im.size,boxes)
    with fg.bind(im,(box,),(point,),geometry=rect,shop_purchase="桑启",exact_center=True):
        fg.send_click(point,latest,rect,clicked)
    clicked.assert_called_once_with(217,219)
    check.assert_called_once()
    im=im.copy()
    check.return_value=10.
    with fg.bind(im,(box,),(point,),geometry=rect,shop_purchase="桑启",exact_center=True):
        with pytest.raises(fg.TargetChanged):
            fg.send_click(point,latest,rect,clicked)
    clicked.assert_called_once()


def test_unaffordable_target_visible_is_not_a_reason_to_refresh():
    p=Opening()
    a=shop("桑启","李元芳","曜","盾山")
    move,_=p.plan(shop=a,energy=1,bench={},on_board=set(),bench_clean=True,stamp=1)
    assert move is None and not p.refreshed


def test_outside_body_drop_is_clamped_into_same_calibrated_cell(monkeypatch):
    player=w.Player(False,1)
    player.board.heroes["李元芳"]=w.BoardHero("李元芳",4,4)
    centre=w.wa.cell_center(player.config,4,4)
    frame=NS(view=Image.new("RGB",(160,100)))
    original=(.50566,.73851)
    assert w.action_regions.board_cell(player.config,original) is None
    monkeypatch.setattr(player,"_equip_point_for_hero",lambda *_:original)
    monkeypatch.setattr(player,"_bar_belongs_to_other_hero",lambda *_:None)
    target=player._ali_bounded_hero_drop(frame,"李元芳",centre)
    assert target is not None and target[0]==original[0]
    assert w.action_regions.board_cell(player.config,target)==w.action_regions.board_cell(player.config,centre)
    monkeypatch.setattr(player,"_equip_point_for_hero",lambda *_:(.50566,.790))
    assert player._ali_bounded_hero_drop(frame,"李元芳",centre) is None
    monkeypatch.setattr(player,"_equip_point_for_hero",lambda *_:original)
    monkeypatch.setattr(player,"_bar_belongs_to_other_hero",lambda *_:"张飞")
    assert player._ali_bounded_hero_drop(frame,"李元芳",centre) is None


def test_deploy_settles_on_next_bench_frame_without_any_population_or_health_bar(monkeypatch,tmp_path):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    forbidden=Mock(side_effect=AssertionError("population OCR must not run"))
    monkeypatch.setattr(w,"frame_population",forbidden)
    monkeypatch.setattr(w,"read_deployed_count",forbidden)
    monkeypatch.setattr(w,"BOARD_STATE_PATH",tmp_path/"board.json")
    monkeypatch.setattr(w.wa,"record_action_result",Mock())
    p=w.Player(False,1)
    p.execute=True
    p.rounds=1
    hero="李元芳"
    cell=(4,4)
    key=(hero,cell)
    p.board.heroes[hero]=w.BoardHero(hero,*cell)
    p._ali_deploy_source[key]=(10.,1)
    p.watch_deploy[key]=(None,w.time.time(),None,(hero,),None)
    monkeypatch.setattr(p,"_ali_local_unit",forbidden)
    f=NS(state=w.STATE_PREP,capture_stamp=10.,view=Image.new("RGB",(160,100)))
    p._settle_ali_deploy(f,[])
    assert key in p.watch_deploy and not p._ali_yuanfang_used
    f.capture_stamp=10.1
    p._settle_ali_deploy(f,[])
    assert key not in p.watch_deploy and len(p._ali_yuanfang_used)==1
    forbidden.assert_not_called()
