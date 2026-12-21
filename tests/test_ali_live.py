from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import wanxiangqi_strategy as ws


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(ws.lineups, "ali_mode", True)
    player = ws.Player(False, 1)
    player.rounds = 1
    player.buy = Mock(return_value=True)
    player.deploy_hero = Mock(return_value=True)
    player._ready_tail = Mock(return_value=False)
    player._equip_point_for_hero = Mock(return_value=None)
    monkeypatch.setattr(ws.wa, "player_region", Mock(return_value={}))
    monkeypatch.setattr(ws.wa, "read_upgrade_pill", Mock(return_value=(False, "6")))
    monkeypatch.setattr(ws, "frame_free_refresh", Mock(return_value=None))
    monkeypatch.setattr(ws, "frame_population", lambda frame: (len(player.board.heroes), 3))
    frame = SimpleNamespace(view=object())
    obs = SimpleNamespace(bench_readable=True, shop_open=True, shop_locked=None,
                          level=1, energy=5, shop_cards=[])
    return player, frame, obs


def hero(name):
    return dict(text=name, catalog_exact=True, bbox=[.4,.86,.08,.11],
                match={"category":"英雄","item":{"name":name}})


def test_ali_live_shop_slots(live):
    player, frame, obs = live
    assert ws.lineups.wanted_chessmaster() == "阿离"
    assert ws.deploy_cells()["武则天"] == (2,6)
    obs.shop_cards = [dict(slot=slot, name=name, match_name=name, score=.96,
                           bbox=[.2,.2,.1,.2])
                      for slot, name in [(1,"暃"), (4,"李元芳")]]
    player.shop_price = Mock(return_value=3)
    player._ali_prep(frame, obs, [])
    player.buy.assert_called_once_with(frame, 4, "李元芳", 3, 5)


@pytest.mark.parametrize("name,cell", [("公孙离",(4,6)), ("武则天",(2,6))])
def test_ali_live_deploy(live, name, cell):
    player, frame, obs = live
    obs.level = 2
    card = hero(name)
    player._ali_prep(frame, obs, [card])
    assert player.deploy_hero.call_args.args == (frame, card, name, cell)


def test_ali_live_tank_avoids_opener(live):
    player, frame, obs = live
    player.board.heroes["桑启"] = ws.BoardHero("桑启",1,6)
    obs.level = 2
    player._ali_prep(frame, obs, [hero("盾山")])
    preferred = player.deploy_hero.call_args.args[-1]
    assert player._next_deploy_cell("盾山", preferred) != (1,6)


def test_ali_unreadable_bench_blocks_buy(live):
    player, frame, obs = live
    obs.bench_readable = False
    assert not player._ali_prep(frame, obs, [])
    player.buy.assert_not_called()


def test_ali_upgrade_only_after_four_purchases_and_affordable(live, monkeypatch):
    player, frame, obs = live
    player.board.heroes["李元芳"] = ws.BoardHero("李元芳",4,4,awaken=4)
    player.key = Mock(return_value=True)
    monkeypatch.setattr(ws.wa, "player_region", Mock(return_value={}))
    monkeypatch.setattr(ws.wa, "read_upgrade_pill", Mock(return_value=(True, "6")))
    player._ali_prep(frame, obs, [])
    player.key.assert_not_called()
    player._ali_counted_purchases = set(range(4))
    player._ali_prep(frame, obs, [])
    player.key.assert_not_called()
    obs.energy = 6
    player._ali_prep(frame, obs, [])
    assert player.key.call_args.args[1] == "upgrade"


def test_ali_opener_gets_maple_and_equipment(live, monkeypatch):
    player, frame, obs = live
    player.board.heroes["桑启"] = ws.BoardHero("桑启", 1, 6)
    player._equip_point_for_hero = Mock(return_value=(.4, .4))
    player.use_bench_card = Mock(return_value=True)
    player.equip_card = Mock(return_value=True)
    monkeypatch.setattr(ws.wa, "cell_center", Mock(return_value=(.4, .4)))
    maple = dict(effect("枫叶舞"), ali_maple_verified=True)
    gear = hero("大棒")
    gear["match"]["category"] = "装备"
    assert player._ali_prep(frame, obs, [maple, gear])
    player.use_bench_card.assert_called_once_with(frame, maple, "枫叶舞", (.4, .4))
    assert player._ali_prep(frame, obs, [gear])
    assert player.equip_card.call_args.args[1:4] == ("大棒", "桑启", gear)


def test_ali_confirmed_purchase_count_is_deduplicated(live):
    player, _, _ = live
    pending = {"name": "李元芳", "started_at": 123.0}
    player._note_ali_purchase(pending)
    player._note_ali_purchase(pending)
    assert len(player._ali_counted_purchases) == 1


def test_ali_auction_is_advice_only(live, monkeypatch):
    player, frame, _ = live
    monkeypatch.setattr(ws.wa, "read_auction_cards", lambda *args: [{"name": "公孙离"}])
    monkeypatch.setattr(ws.act, "place_bid", Mock())
    player.auction_step(frame)
    ws.act.place_bid.assert_not_called()


def test_ali_shops_without_calling_population_ocr(live, monkeypatch):
    player, frame, obs = live
    def forbidden(*args):
        pytest.fail("population OCR was removed from Ali")
    monkeypatch.setattr(ws, "frame_population", forbidden)
    monkeypatch.setattr(ws, "read_deployed_count", forbidden)
    obs.shop_cards = [dict(slot=1,name="李元芳",match_name="李元芳",score=.96,bbox=[.2,.2,.1,.2])]
    player.shop_price = Mock(return_value=3)
    player._ali_prep(frame,obs,[])
    player.buy.assert_called_once_with(frame,1,"李元芳",3,5)


def test_ali_does_not_clear_unconfirmed_board(live, monkeypatch):
    player, frame, obs = live
    player.board.heroes["李元芳"] = ws.BoardHero("李元芳",4,4)
    monkeypatch.setattr(ws, "frame_population", lambda frame: None)
    monkeypatch.setattr(ws, "read_deployed_count", lambda view: None)
    player._ali_prep(frame, obs, [])
    assert "李元芳" in player.board.heroes
    player.buy.assert_not_called()


def test_ali_uses_recorded_level_when_ocr_missing(live):
    player, frame, obs = live
    player.level = 2
    obs.level = None
    obs.shop_cards = [dict(slot=1, name="公孙离", match_name="公孙离",
                           score=.96, bbox=[.2,.2,.1,.2])]
    player.shop_price = Mock(return_value=3)
    player._ali_prep(frame, obs, [])
    player.buy.assert_called_once_with(frame, 1, "公孙离", 3, 5)
    assert player.level == 2


def effect(name):
    card = hero(name)
    card["match"]["category"] = "效果牌"
    return card


def setup_confirm(live, tmp_path, monkeypatch, action, **extra):
    player, frame, obs = live
    obs.level = 2
    player.ali_confirm_path = tmp_path / "confirm.json"
    player.ali_confirm_after = 0
    player.ali_confirm_path.write_text(ws.json.dumps(dict(
        round=1, tier=2, action=action, umbrella="bound_carry", yuanfang_target="武则天",
        carry_unique_max_equipment=True, **extra)))
    for i, name in enumerate(("公孙离", "武则天", "李元芳", "盾山")):
        player.board.heroes[name] = ws.BoardHero(name, 2, i+1, awaken=4)
    player.board.heroes["公孙离"].equipment = ["日渊"]
    monkeypatch.setattr(ws, "frame_population", lambda f: (4,4))
    player._equip_point_for_hero = Mock(return_value=(.4,.4))
    player.use_bench_card = Mock(return_value=True)
    player.key = Mock(return_value=True)
    return player, frame, obs


@pytest.mark.parametrize("card", ["神明垂佑", "枫叶舞"])
def test_ali_targeted_effect(live, tmp_path, monkeypatch, card):
    p,f,o = setup_confirm(live,tmp_path,monkeypatch,"coin",card=card)
    if card == "枫叶舞":
        p.ali_confirm_path.write_text(ws.json.dumps(dict(round=1,tier=2,action="bind_umbrella",
                                                         umbrella="unbound",card=card)))
    if card == "神明垂佑":
        p.ali_confirm_path = None
    assert p._ali_prep(f,o,[effect(card)])
    assert p._equip_point_for_hero.call_args.args[1] == "公孙离"
    if card != "神明垂佑":
        p._blocked = Mock(return_value=False)
        p._ali_prep(f,o,[effect(card)])
        p.use_bench_card.assert_called_once()


def test_legacy_ali_uses_coin_without_manual_confirmation(live):
    p,f,o=live
    f.state,f.capture_stamp=ws.STATE_PREP,101.
    p.execute=True
    p.ali_confirm_path=None
    p.board.heroes["武则天"]=ws.BoardHero("武则天",2,6)
    p._ali_bounded_hero_drop=Mock(return_value=(.52,.49))
    p.use_bench_card=Mock(return_value=True)
    p._ali_prep(f,o,[effect("古币")])
    assert p.use_bench_card.call_args.args[2:]==("古币",(.52,.49))


def test_ali_second_upgrade(live,tmp_path,monkeypatch):
    p,f,o = setup_confirm(live,tmp_path,monkeypatch,"level_up",stable=True,can_fill_next_slot=True)
    monkeypatch.setattr(ws.wa,"player_region",Mock(return_value={}))
    monkeypatch.setattr(ws.wa,"read_upgrade_pill",Mock(return_value=(True,"5")))
    assert p._ali_prep(f,o,[hero("钟馗")])
    p.deploy_hero.assert_called_once()
    p.key.assert_not_called()
    p.deploy_position_skipped_rounds.add((p.rounds,"钟馗"))
    assert p._ali_prep(f,o,[hero("钟馗")])
    p.key.assert_called_once()


@pytest.mark.parametrize("energy,clicks", [(4,0),(5,1)])
def test_ali_paid_refresh(live,tmp_path,monkeypatch,energy,clicks):
    p,f,o = setup_confirm(live,tmp_path,monkeypatch,"refresh",refresh_price=2,
                         refresh_target_cost=3,refresh_energy_reserve=3)
    del p.board.heroes["盾山"]
    monkeypatch.setattr(ws,"frame_population",lambda f:(3,3))
    o.energy, o.shop_locked = energy, False
    o.shop_cards = [dict(slot=i+1,name="暃",match_name="暃",score=.96,bbox=[.2,.2,.1,.2])
                    for i in range(len(p.shop_slots()))]
    p.shop_price = Mock(return_value=3)
    p.begin_refresh = Mock()
    p.click = Mock(return_value=True)
    p._ready_tail = Mock()
    monkeypatch.setattr(ws,"frame_free_refresh",lambda *a:0)
    monkeypatch.setattr(ws.art,"shop_reading_reliable",lambda *a:True)
    monkeypatch.setattr(ws.wa,"refresh_center",lambda *a:(.5,.5))
    p._ali_prep(f,o,[])
    assert p.click.call_count == clicks


def test_ali_skip_duplicate_when_merge_pending():
    result = ws.ali.choose(dict(round=5,phase="prep",tier=2,free_slots=0,
        board=[dict(name="公孙离",awakened=False)],bench=["公孙离"],shop_open=True,
        energy=5,shop=[dict(name="公孙离",cost=3),dict(name="盾山",cost=3)]))
    assert result["card"] == "盾山"


def test_ali_replay_auction_selects_with_card_specific_limit(live, monkeypatch):
    player, frame, _ = live
    player.execute = True
    player.rounds = 7
    frame.round = 7
    card = {"name": "杨玉环", "slot": 5, "bbox_xyxy_normalized": (.65,.2,.8,.45)}
    monkeypatch.setattr(ws.wa, "read_auction_cards", lambda *args: [card])
    select = Mock()
    monkeypatch.setattr(player, "_select_auction_target", select)
    player.auction_step(frame)
    select.assert_called_once_with(frame, card, priority=True, limit=4)


def test_maple_real_slot_and_exclusions():
    from PIL import Image
    vision = ws.ali_observation
    view = Image.new("L", (2462,1538))
    view.paste(Image.fromarray(vision._live_refs()["skill"]), (1024,1363))
    item = dict(index=1,name="未识别",display_ratio=1,
                bbox_xyxy_normalized=[1024/2462,1363/1538,1214/2462,1])
    assert vision.maple_hand(view,item)
    for changes in (dict(index=2),dict(occluded=True),dict(name="古币"),dict(disabled=True)):
        assert not vision.maple_hand(view,dict(item,**changes))
    view.paste(0,(1024,1490,1214,1538))
    assert not vision.maple_hand(view,item)


def test_ali_heluo_ban_allows_free_refresh_for_opener(live,monkeypatch):
    p,f,o = live
    monkeypatch.setattr(ws.ali_observation,"heluo_banned",lambda v:True)
    o.shop_locked = False
    o.shop_cards = [dict(slot=i+1,name="暃",match_name="暃",score=.96,bbox=[.2,.2,.1,.2])
                    for i in range(len(p.shop_slots()))]
    monkeypatch.setattr(ws,"frame_free_refresh",lambda *a:2)
    p.shop_price = Mock(return_value=3)
    p.begin_refresh = Mock()
    p.click = Mock(return_value=True)
    monkeypatch.setattr(ws.wa, "refresh_center", Mock(return_value=(.5,.5)))
    p._ali_prep(f,o,[])
    assert p._ali_heluo_banned
    p.begin_refresh.assert_called_once()


def test_maple_per_target_per_match_and_midmatch_restart(live, monkeypatch):
    p,frame,_=live
    p.use_bench_card=Mock(return_value=True)
    p.talk=Mock()
    card=effect("枫叶舞")
    assert p._ali_give_maple(frame,card,"桑启",(.5,.5))
    p.rounds+=1
    assert not p._ali_give_maple(frame,card,"桑启",(.6,.6))
    assert p._ali_give_maple(frame,card,"公孙离",(.4,.6))
    assert p.use_bench_card.call_count==2
    p._ali_maple_history_known=False
    assert p._ali_count_known  # purchase counting is separate
    assert not p._ali_give_maple(frame,card,"李元芳",(.5,.5))
    p._ali_maple_history_known=True
    p._ali_maple_targets.clear()
    assert p._ali_give_maple(frame,card,"桑启",(.5,.5))


def test_recognized_maple_persists_without_retrying_opener(live,monkeypatch):
    p,f,o=live
    p.board.heroes["桑启"]=ws.BoardHero("桑启",1,6)
    p.use_bench_card=Mock(return_value=True)
    p._equip_point_for_hero=Mock(return_value=(.4,.4))
    maple=dict(effect("枫叶舞"),ali_maple_verified=True)
    assert p._ali_prep(f,o,[maple])
    p.rounds+=1
    p._ali_prep(f,o,[maple])
    p.use_bench_card.assert_called_once_with(f,maple,"枫叶舞",(.4,.4))


def test_mandatory_priority_and_independent_caps(live,monkeypatch):
    p,f,o=live
    p.execute=True
    p.click=Mock(return_value=True)
    full=[.2,.1,.3,.3]
    title=[.22,.16,.28,.19]
    def row(name,slot):
        return {"slot":slot,"name":name,"state":"recognized","kind":"英雄","price":3,
                "bbox_xyxy_norm":full,"title_bbox_xyxy_norm":title}
    r1,r2,r3,r4=(row(n,i) for i,n in enumerate(("盾山","程咬金","李元芳","公孙离"),1))
    assert p._ali_pick_shop([r1,r2,r3,r4],12,returned=True)==r4
    for r in (r1,r2,r3):
        for i in range(4):
            assert p._ali_click_returned_shop_card(f,r,r["name"])
        assert not p._ali_click_returned_shop_card(f,r,r["name"])
    assert p._ali_shop_claims=={"盾山":4,"程咬金":4,"李元芳":4}
    for i in range(5):
        assert p._ali_click_returned_shop_card(f,r4,r4["name"])


def test_pending_placement_does_not_block_independent_buy(live):
    p,f,o=live
    p.watch_deploy[("桑启",(1,6))]=object()
    p._settle_ali_deploy=Mock()
    o.shop_cards=[dict(slot=1,name="公孙离",match_name="公孙离",score=.96,bbox=[.2,.2,.1,.2])]
    p.shop_price=Mock(return_value=3)
    assert p._ali_prep(f,o,[])
    p.buy.assert_called_once_with(f,1,"公孙离",3,5)


def test_ready_cannot_outrank_exact_wuzetian_at_stale_level_one(live):
    p,f,o=live
    p._ali_counted_purchases=set(range(4))
    p.rounds=6
    p._ready_tail=Mock()
    o.level=1
    o.shop_cards=[dict(slot=3,name="真假女帝·武则天",match_name="真假女帝·武则天",
                       score=.824,bbox=[.5029,.0578,.1187,.2639])]
    p.shop_price=Mock(return_value=3)
    assert p._ali_prep(f,o,[])
    p.buy.assert_called_once_with(f,3,"真假女帝·武则天",3,5)
    p._ready_tail.assert_not_called()


def test_free_refresh_can_find_other_musts_after_yuanfang_capped(live,monkeypatch):
    import sys
    p,f,o=live
    p._ali_counted_purchases=set(range(4))
    p.rounds=6
    p.ali_battlefield_reader=Mock()
    p.click=Mock(return_value=True)
    p.begin_refresh=Mock()
    p._ready_tail=Mock()
    o.level=1
    o.shop_locked=False
    o.shop_cards=[dict(slot=i,name=n,match_name=n,score=.95,bbox=[.2,.2,.1,.2])
                  for i,n in enumerate(("赵云","韩信","李白","暃"),1)]
    p.shop_price=Mock(return_value=3)
    monkeypatch.setattr(ws.wa,"refresh_center",lambda _: (.8,.2))
    monkeypatch.setitem(sys.modules,"fast_refresh",
                        SimpleNamespace(match_refresh_fast=lambda _:SimpleNamespace(kind="free",count=2)))
    assert p._ali_prep(f,o,[])
    p.click.assert_called_once_with(f,(.8,.2),"刷新商店",verify=False)
    p._ready_tail.assert_not_called()


def test_sangqi_count_is_shared_across_shop_paths_and_rounds(live):
    p,f,_ = live
    p.execute=True
    p.click=Mock(return_value=True)
    box=[.2,.1,.3,.3]
    r={"slot":1,"name":"桑启","kind":"英雄","state":"recognized","price":3,
       "bbox_xyxy_norm":box,"title_bbox_xyxy_norm":[.22,.16,.28,.19]}
    assert p._ali_click_returned_shop_card(f,r,"桑启")
    p.rounds=5
    assert not p._ali_shop_allowed("桑启")
    assert not ws.Player.buy(p,f,1,"桑启",3,10)
    assert not p._ali_click_returned_shop_card(f,r,"桑启")
    assert p._ali_shop_claims["桑启"]==1


def test_ali_ready_requires_all_three_clear(live, monkeypatch):
    p,f,o = live
    p.rounds=5
    p.board.heroes["桑启"]=ws.BoardHero("桑启",1,6)
    p.shop_price=Mock(return_value=3)
    p._ready_tail=Mock(return_value=True)
    p.equip_card=Mock(return_value=True)
    o.shop_cards=[dict(slot=i,name=n,match_name=n,score=.95,bbox=[.2,.2,.1,.2])
                  for i,n in enumerate(("赵云","韩信","李白","暃"),1)]
    o.shop_cards[-1].update(kind="效果牌",name=None,match_name="烽火令")
    assert p._ali_prep(f,o,[])
    p._ready_tail.assert_called_once()
    p._ready_tail.reset_mock()
    o.shop_cards[-1].update(kind="",match_name=None)
    assert p._ali_prep(f,o,[])
    p._ready_tail.assert_called_once()
    p._ready_tail.reset_mock()
    o.shop_cards[-1].update(kind="效果牌",match_name="烽火令")
    assert p._ali_prep(f,o,[hero("盾山")])
    p.deploy_hero.assert_called_once()
    gear=hero("大棒")
    gear["match"]["category"]="装备"
    p._equip_point_for_hero.return_value=(.4,.4)
    monkeypatch.setattr(ws.wa,"cell_center",lambda *a:(.4,.4))
    assert p._ali_prep(f,o,[gear])
    p.equip_card.assert_called_once()
    p._ready_tail.assert_not_called()


def test_ali_deploy_confirmation_accepts_target_and_slot_drop_with_other_unknowns(live, monkeypatch):
    p,f,_ = live
    p.rounds=5
    f.state=ws.STATE_PREP
    f.capture_stamp=2.
    key=("狂铁",(2,1))
    p.watch_deploy[key]=(None,ws.time.time(),None,("桑启","桑启","狂铁"),None)
    p._ali_deploy_source[key]=(1.,1)
    p.board.heroes["狂铁"]=ws.BoardHero("狂铁",2,1)
    p.board.save=Mock()
    monkeypatch.setattr(ws.wa,"record_action_result",Mock())
    unread=dict(text="",bbox=[.4,.86,.08,.11])
    p._settle_ali_deploy(f,[hero("桑启"),unread,unread])
    assert key in p.watch_deploy  # unread target with unchanged geometry is not success
    p._settle_ali_deploy(f,[hero("桑启"),unread])
    assert key not in p.watch_deploy
    assert "狂铁" in p.board.heroes
    assert ws.wa.record_action_result.call_args.args[1] is True


def test_keeps_known_effect_slots_when_checking_temporary_refresh(live,monkeypatch):
    import sys
    p,f,o=live
    p.rounds=6
    p.ali_battlefield_reader=Mock()
    p.click=Mock(return_value=True)
    p.begin_refresh=Mock()
    o.shop_locked=False
    o.shop_cards=[dict(slot=i,name=n,match_name=n,score=.95,bbox=[.2,.2,.1,.2])
                  for i,n in enumerate(("赵云","韩信","李白",None),1)]
    o.shop_cards[-1].update(kind="效果牌",match_name="烽火令")
    p.shop_price=Mock(return_value=3)
    monkeypatch.setattr(ws.wa,"refresh_center",lambda _: (.8,.2))
    monkeypatch.setitem(sys.modules,"fast_refresh",
                        SimpleNamespace(match_refresh_fast=lambda _:SimpleNamespace(kind="temporary",count=2)))
    assert p._ali_prep(f,o,[])
    p.click.assert_called_once_with(f,(.8,.2),"刷新商店",verify=False)


def test_ali_takeover_counts_start_at_zero_but_maple_does_not_reset():
    p=ws.Player(True,1)
    assert p._ali_shop_allowed("李元芳") and p._ali_shop_allowed("桑启")
    assert not p._ali_maple_allowed("桑启")
    p._ali_claim_shop_purchase("桑启")
    for _ in range(4):
        p._ali_claim_shop_purchase("李元芳")
    p.rounds=5
    assert not p._ali_shop_allowed("桑启") and not p._ali_shop_allowed("李元芳")
    assert p._ali_shop_allowed("公孙离")


def test_verified_pregame_loading_can_initialize_without_previous_matchmaking():
    tracker=ws.MatchEntryTracker()
    f=SimpleNamespace(state=ws.STATE_PREGAME,round=None,
                      screen={"name":"对局准备·加载中"},
                      rule=SimpleNamespace(label="对局准备-加载中",loading_evidence="接近纯黑的转场"))
    assert not tracker.step(f)
    f.rule.loading_evidence="禁用提示与两排阵容卡边缘"
    assert tracker.step(f)
    assert not tracker.step(f)


@pytest.mark.parametrize("balance,locked,known,target,sends", [
    (4,False,True,False,True), (0,False,True,False,False),
    (4,True,True,False,False), (4,False,False,False,True),
    (1,False,True,True,False),  # known but unaffordable mandatory hero: do not erase it
])
def test_paid_refresh_ignores_unknown_slots_but_keeps_budget_and_lock(live,monkeypatch,balance,locked,known,target,sends):
    p,f,o=live
    p.rounds=3
    p.ali_battlefield_reader=Mock()
    p.click=Mock(return_value=True)
    p.begin_refresh=Mock()
    p.shop_price=Mock(return_value=3)
    o.shop_locked=locked
    o.energy=balance
    o.shop_cards=[dict(slot=i,name=n,match_name=n,score=.95,bbox=[.2,.2,.1,.2])
                  for i,n in enumerate(("公孙离" if target else "赵云","韩信","李白","暃" if known else None),1)]
    monkeypatch.setattr(ws.wa,"refresh_center",lambda _: (.8,.2))
    monkeypatch.setattr(ws,"frame_refresh_template",lambda _:SimpleNamespace(kind="paid",count=1))
    p._ali_prep(f,o,[])
    assert (p.click.call_count==1) is sends
    p.buy.assert_not_called()


def test_priority_deploy_equip_buy_then_refresh(live,monkeypatch):
    p,f,o=live
    p.rounds=3
    p.ali_battlefield_reader=Mock()
    p.click=Mock(return_value=True)
    p.begin_refresh=Mock()
    p.shop_price=Mock(return_value=3)
    p.board.heroes["桑启"]=ws.BoardHero("桑启",1,6)
    p._equip_point_for_hero.return_value=(.4,.4)
    p.equip_card=Mock(return_value=True)
    monkeypatch.setattr(ws.wa,"cell_center",lambda *a:(.4,.4))
    monkeypatch.setattr(ws.wa,"refresh_center",lambda _: (.8,.2))
    monkeypatch.setattr(ws,"frame_refresh_template",lambda _:SimpleNamespace(kind="paid",count=1))
    o.shop_locked=False
    o.shop_cards=[dict(slot=i,name=n,match_name=n,score=.95,bbox=[.2,.2,.1,.2])
                  for i,n in enumerate(("公孙离","韩信","李白","暃"),1)]
    gear=hero("大棒")
    gear["match"]["category"]="装备"
    assert p._ali_prep(f,o,[hero("盾山"),gear])
    p.deploy_hero.assert_called_once()
    p.equip_card.assert_not_called()
    p.buy.assert_not_called()
    p.click.assert_not_called()
    assert p._ali_prep(f,o,[gear])
    p.equip_card.assert_called_once()
    p.buy.assert_not_called()
    p.click.assert_not_called()
    assert p._ali_prep(f,o,[])
    p.buy.assert_called_once_with(f,1,"公孙离",3,5)
    p.click.assert_not_called()
    o.shop_cards[0].update(name="赵云",match_name="赵云")
    assert p._ali_prep(f,o,[])
    p.click.assert_called_once()


def test_one_book_upgrade_uses_confirmed_purchases_not_card_use(live,monkeypatch):
    p,_,o=live
    from PIL import Image
    f=SimpleNamespace(view=Image.new("RGB",(160,100)),round=1,state=ws.STATE_PREP,
                      screen=None,rule=SimpleNamespace(shop_open=True),
                      visual_vote={"ali_hud_verified":True},capture_stamp=5.)
    o.energy=12
    o.shop_locked=False
    p.click=Mock(return_value=True)
    p.ali_battlefield_reader=Mock(return_value={
        "state":{"phase":"备战"},"energy":12,"level":1,
        "upgrade":{"kind":"visible","cost_energy":12,"sufficient_energy":True,
                   "bbox_xyxy_norm":[.1,.7,.2,.8]}})
    p._ali_yuanfang_used.update(range(4))
    p._ali_counted_purchases.update(range(3))
    monkeypatch.setattr(ws.ali_observation,"heluo_banned",lambda _:False)
    monkeypatch.setattr(ws.ali_observation,"visible_coin_names",lambda *a:())
    assert not p._ali_prep(f,o,[])
    p.click.assert_not_called()
    p._ali_yuanfang_used.clear()
    p._ali_counted_purchases.add(3)
    assert p._ali_prep(f,o,[])
    assert p.click.call_args.args[2]=="升级"
    f.capture_stamp+=.1
    assert not p._ali_prep(f,o,[])
    p.click.assert_called_once()


def two_book_shop(live,monkeypatch,names,energy=12,refresh="paid"):
    p,f,o=live
    from PIL import Image
    f.view=Image.new("RGB",(160,100))
    f.round,f.state,f.screen,f.capture_stamp=2,ws.STATE_PREP,None,10.
    f.rule=SimpleNamespace(shop_open=True)
    f.visual_vote={"ali_hud_verified":True}
    p.rounds=2
    p.ali_battlefield_reader=Mock(return_value={"state":{"phase":"备战"},"level":2,"energy":12,
                         "upgrade":{"kind":"visible","cost_energy":9,"sufficient_energy":True,
                                    "bbox_xyxy_norm":[.10,.70,.20,.80]}})
    p.click=Mock(return_value=True)
    p.begin_refresh=Mock()
    p.shop_price=Mock(return_value=3)
    o.level,o.energy,o.shop_locked=2,energy,False
    o.shop_cards=[dict(slot=i,name=n,match_name=n,score=.95,bbox=[.2,.2,.1,.2])
                  for i,n in enumerate(names,1)]
    monkeypatch.setattr(ws.ali_observation,"heluo_banned",lambda _:False)
    monkeypatch.setattr(ws.ali_observation,"visible_coin_names",lambda *a:())
    monkeypatch.setattr(ws.wa,"refresh_center",lambda _: (.8,.2))
    monkeypatch.setattr(ws,"frame_refresh_template",lambda _:SimpleNamespace(kind=refresh,count=1))
    return p,f,o


def test_two_book_carry_global_first_and_no_cap(live,monkeypatch):
    p,f,o=two_book_shop(live,monkeypatch,("武则天","盾山","公孙离","李元芳"))
    p._ali_shop_claims["公孙离"]=8
    assert p._ali_prep(f,o,[])
    p.buy.assert_called_once_with(f,3,"公孙离",3,12)
    p.click.assert_not_called()
    p.buy.reset_mock()
    o.shop_cards[2].update(name="赵云",match_name="赵云")
    p._ali_two_book_purchases[ws.ali.ENGINE].update(range(4))
    assert p._ali_prep(f,o,[])
    p.buy.assert_called_once_with(f,2,"盾山",3,12)


@pytest.mark.parametrize("energy,refresh,wanted",[(4,"paid",True),(3,"paid",False),(3,"free",False)])
def test_two_book_refresh_threshold_including_free(live,monkeypatch,energy,refresh,wanted):
    p,f,o=two_book_shop(live,monkeypatch,("李元芳","曜","嬴政","桑启"),energy,refresh)
    p._ali_prep(f,o,[])
    assert (p.click.call_count==1) is wanted
    p.buy.assert_not_called()


def test_two_book_upgrades_after_four_each_and_not_from_click_reservations(live,monkeypatch):
    p,f,o=two_book_shop(live,monkeypatch,("韩信","曜","嬴政","桑启"))
    p._ali_shop_claims.update({ws.ali.ENGINE:4,ws.ali.TANK:4})
    p._ali_two_book_purchases[ws.ali.ENGINE].update(range(4))
    p._ali_two_book_purchases[ws.ali.TANK].update(range(3))
    assert not p._ali_prep(f,o,[])
    p.click.assert_not_called()
    p._ali_two_book_purchases[ws.ali.TANK].add(3)
    assert p._ali_prep(f,o,[])
    assert p.click.call_args.args[2]=="升级"
    f.capture_stamp+=.1
    p._ali_prep(f,o,[])
    p.click.assert_called_once()


def test_first_round_wall_at_0713_non_target_does_not_block_free_refresh(live,monkeypatch):
    p,f,o=live
    p.ali_battlefield_reader=Mock()
    p.click=Mock(return_value=True)
    p.begin_refresh=Mock()
    p.shop_price=Mock(return_value=3)
    o.shop_locked=False
    o.shop_cards=[dict(slot=i,name=n,match_name=n,kind="英雄",score=sc,bbox=[.2,.2,.1,.2])
                  for i,(n,sc) in enumerate((("曜",.713),("孙膑",.958),("干将莫邪",.957),
                                              (None,.867)),1)]
    o.shop_cards[-1].update(kind="效果牌",match_name="烽火令")
    monkeypatch.setattr(ws.wa,"refresh_center",lambda _: (.8,.2))
    monkeypatch.setattr(ws,"frame_refresh_template",lambda _:SimpleNamespace(kind="free",count=1))
    assert p._ali_prep(f,o,[])
    p.click.assert_called_once_with(f,(.8,.2),"刷新商店",verify=False)
    p.buy.assert_not_called()
    p.click.reset_mock()
    o.shop_cards[0].update(name="公孙离",match_name="公孙离",score=.700)
    assert p._ali_prep(f,o,[])
    p.click.assert_not_called()
    p.buy.assert_called_once_with(f,1,"公孙离",3,5)
    p.buy.reset_mock()
    o.shop_cards[0]["score"]=.699
    assert p._ali_prep(f,o,[])
    p.click.assert_called_once()
    p.buy.assert_not_called()


@pytest.mark.parametrize("budget,already,expected", [(6,2,2),(5,2,1),(6,3,1)])
def test_buy_pair_caps_budget_and_distinct_confirmations(live,monkeypatch,budget,already,expected):
    from PIL import Image
    p,_,_=live
    p.execute=True
    p.rounds=2
    p.buy=ws.Player.buy.__get__(p)
    p._ali_shop_claims[ws.ali.COINER]=already
    slots=[dict(slot=i+1,name="李元芳",match_name="李元芳",price=3,score=.94,
                bbox=[.24+i*.20,.1,.14,.2]) for i in range(2)]
    f=SimpleNamespace(view=Image.new("RGB",(160,100)), round=2,state=ws.STATE_PREP,
                      rect=(0,0,160,100),shop_cards=slots,shop_is_open=True,_buy_bench_cards=[])
    ws.action_regions.publish_cards(f,"shop",slots)  # no separate name crop required
    sends=[]
    def backend(rect,point,label,execute,owner,**_):
        def pixels(intent,boxes):
            pytest.fail("阿离购买不应截取额外的牌名裁片")
        ws.frame_guard.send((point,),pixels,lambda:sends.append(point) or True,audit={"label":label})
    monkeypatch.setattr(ws.wa,"click_action",backend)
    monkeypatch.setattr(ws.wa,"log_action_verified",Mock())
    monkeypatch.setattr(ws.frame_guard,"template_for",lambda _:("template",70))
    monkeypatch.setattr(ws.frame_guard,"score_fresh",lambda *_:95)
    monkeypatch.setattr(ws.frame_guard.archive,"enabled",lambda:False)
    monkeypatch.setattr(ws.frame_guard.archive,"planned_enabled",lambda:False)
    monkeypatch.setattr(ws.art,"row_signature",lambda *_:None)
    p.talk=Mock()
    assert p._ali_purchase_pair(f,slots[0],slots,budget,[],None), p.talk.call_args_list
    assert len(sends)==expected and len(set(sends))==expected
    assert len(p.pending_buys)==expected and p._ali_shop_claims[ws.ali.COINER]==already+expected
    assert [item["energy"] for item in p.pending_buys]==[budget-3*i for i in range(expected)]
    assert not p.click(f,sends[0],"刷新商店")  # not a third input on the same frame
    if expected==2:
        p.settle_pending_buy([hero("李元芳")])
        assert len(p._ali_counted_purchases)==1 and len(p.pending_buys)==1


def test_shop_pair_second_fresh_mismatch_sends_only_first(monkeypatch):
    from PIL import Image
    g=ws.frame_guard
    im=Image.new("RGB",(160,100))
    targets=(("公孙离",(.12,.1,.26,.3)),("盾山",(.38,.1,.52,.3)))
    scores=iter([95,55])
    monkeypatch.setattr(g,"template_for",lambda _:("template",70))
    monkeypatch.setattr(g,"score_fresh",lambda *_:next(scores))
    monkeypatch.setattr(g.archive,"enabled",lambda:False)
    monkeypatch.setattr(g.archive,"planned_enabled",lambda:False)
    sent=[]
    def grab(intent,boxes):
        return tuple(bytes((r-l)*(b-t)*3) for l,t,r,b in boxes)
    with g.shop_pair(im,targets):
        for i,(name,box) in enumerate(targets):
            point=ws.action_regions.target_center(box)
            with g.bind(im,(box,),(point,),shop_purchase=name):
                if i == 0:
                    g.send((point,),grab,lambda:sent.append(name) or True)
                else:
                    with pytest.raises(g.TargetChanged):
                        g.send((point,),grab,lambda:sent.append(name) or True)
    assert sent==["公孙离"]


def test_returned_open_shop_dispatches_on_first_open_frame(live,monkeypatch):
    from PIL import Image
    p,_,_=live
    p.rounds=2
    p.ali_battlefield_reader=Mock()
    p.shop_price=Mock(return_value=3)
    p._shop_toggle_pending=(True,8.,ws.time.monotonic())
    p._shop_toggle_inflight=Mock(side_effect=AssertionError("不要因展开确认额外等一帧"))
    p._ali_reward_prep=Mock(side_effect=AssertionError("不能再识别一遍战场"))
    p.refresh_board=Mock(side_effect=AssertionError("不能先写棋盘摘要再行动"))
    f=SimpleNamespace(view=Image.new("RGB",(160,100)),state=ws.STATE_PREP,screen=None,
                      round=2,rule=SimpleNamespace(shop_open=True),
                      visual_vote={"ali_hud_verified":True},captured_at=9.)
    item=dict(slot=2,name="公孙离",match_name="公孙离",score=.90,bbox=[.2,.2,.1,.2])
    obs=ws.BoardFrameData(ws.STATE_PREP,2,(),True,True,(item,),False,8,1)
    f.board_data=obs
    monkeypatch.setattr(ws.ali_observation,"heluo_banned",lambda _:False)
    assert p.prep_step(f)
    p.buy.assert_called_once_with(f,2,"公孙离",3,8)
    assert p._shop_toggle_pending is None
    p.ali_battlefield_reader.assert_not_called()


def test_returned_upgrade_button_does_not_reload_full_battlefield(live,monkeypatch):
    from PIL import Image
    p,_,_=live
    p._ali_counted_purchases.update(range(4))
    p.ali_battlefield_reader=Mock(side_effect=AssertionError("不能再次请求整帧识别"))
    p.click=Mock(return_value=True)
    f=SimpleNamespace(view=Image.new("RGB",(160,100)),state=ws.STATE_PREP,screen=None,
                      round=1,rule=SimpleNamespace(shop_open=True),
                      visual_vote={"ali_hud_verified":True},capture_stamp=10.)
    obs=ws.BoardFrameData(ws.STATE_PREP,1,(),True,True,(),False,12,1,
                          {"kind":"visible","cost_energy":12,"sufficient_energy":True,
                           "bbox_xyxy_norm":[.1,.7,.2,.8]})
    monkeypatch.setattr(ws.ali_observation,"heluo_banned",lambda _:False)
    assert p._ali_prep(f,obs,[])
    assert p.click.call_args.args[2]=="升级"
    p.ali_battlefield_reader.assert_not_called()


def test_changed_shop_slot_does_not_wait_for_other_animation(live,monkeypatch):
    p,f,o=live
    p._refresh_previous_names={1:"赵云",2:"李元芳"}
    p.refresh_pending=True
    p.shop_settled=Mock(return_value=False)
    p.ali_battlefield_reader=Mock()
    p.shop_price=Mock(return_value=3)
    o.shop_cards=[dict(slot=i,name=n,match_name=n,score=.91,bbox=[.2*i,.2,.1,.2])
                  for i,n in ((1,"公孙离"),(2,"李元芳"))]
    assert p._ali_prep(f,o,[])
    p.buy.assert_called_once_with(f,1,"公孙离",3,5)


def test_ali_carry_handoff_requires_bench_and_sells_before_deploy(live, monkeypatch):
    player, frame, obs = live
    frame.view = ws.Image.new("RGB", (2210, 1384))
    frame.state, frame.capture_stamp, frame.rect = ws.STATE_PREP, 100, (0,0,2210,1384)
    player.execute = True
    player._ali_maple_history_known = True
    player.board.heroes["桑启"] = ws.BoardHero("桑启",1,6)
    monkeypatch.setattr(player.board, "save", Mock())
    player._ali_bounded_hero_drop = Mock(side_effect=lambda frame, hero, point: point)
    player._ali_local_unit = Mock(return_value=False)
    player.use_bench_card = Mock(return_value=True)
    drag = Mock(return_value=True)
    monkeypatch.setattr(ws.act,"drag",drag)

    # A shop offer is not ownership.
    obs.shop_cards = [dict(slot=1, name="公孙离", match_name="公孙离", score=.97,
                           bbox=[.2,.2,.1,.2])]
    player.shop_price = Mock(return_value=3)
    player._ali_prep(frame, obs, [])
    drag.assert_not_called()
    assert "桑启" in player.board.heroes

    obs.shop_cards=[]
    carry=hero("公孙离")
    assert player._ali_prep(frame,obs,[carry])
    drag.assert_called_once()
    assert drag.call_args.args[-1]=="出售 桑启"
    assert len(drag.call_args.kwargs["target_boxes"])==2
    player.deploy_hero.assert_not_called()
    assert "桑启" in player.board.heroes

    # A sale dispatch is not a receipt, and the same frame cannot confirm it.
    obs.energy=6
    assert player._ali_prep(frame,obs,[carry])
    player.deploy_hero.assert_not_called()
    frame.capture_stamp+=1
    assert player._ali_prep(frame,obs,[carry])
    assert "桑启" not in player.board.heroes
    assert player.deploy_hero.call_args.args[2]=="公孙离"

    frame.capture_stamp+=1
    player.board.heroes["公孙离"]=ws.BoardHero("公孙离",4,6)
    maple=dict(effect("枫叶舞"),ali_maple_verified=True)
    assert player._ali_prep(frame,obs,[maple])
    assert player.use_bench_card.call_args.args[2]=="枫叶舞"
    assert player.use_bench_card.call_args.args[3]==ws.wa.cell_center(player.config,4,6)
    assert "公孙离" in player._ali_maple_targets
    player._ali_prep(frame,obs,[maple])
    player.use_bench_card.assert_called_once()


@pytest.mark.parametrize("full,waiting", [(True,True),(False,True),(True,False)])
def test_ali_ordinary_sale_requires_full_field_and_waiting_mandatory(live, monkeypatch, full, waiting):
    player, frame, obs=live
    frame.view=ws.Image.new("RGB",(2210,1384))
    frame.state=ws.STATE_PREP
    player.execute=True
    player.board.heroes["桑启"]=ws.BoardHero("桑启",1,6)
    player.board.heroes["狂铁"]=ws.BoardHero("狂铁",2,4)
    player._ali_sell_tracked_hero=Mock(return_value=True)
    if full:
        for col,name in enumerate(("武则天","李元芳","钟馗"),1):
            player.board.heroes[name]=ws.BoardHero(name,3,col)
    player._ali_prep(frame,obs,[hero("盾山")] if waiting else [])
    if full and waiting:
        assert player._ali_sell_tracked_hero.call_args.args[1].name=="狂铁"
    else:
        player._ali_sell_tracked_hero.assert_not_called()


def test_ali_carry_swap_cleans_unwanted_before_deploy_even_without_full_field(live, monkeypatch):
    player,frame,obs=live
    player.execute=True
    frame.state=ws.STATE_PREP
    player.board.heroes["狂铁"]=ws.BoardHero("狂铁",2,4)
    player.board.heroes["武则天"]=ws.BoardHero("武则天",2,6)
    player._ali_sell_tracked_hero=Mock(return_value=True)
    monkeypatch.setattr(ws.ali_observation,"field_capacity_reached",lambda image:False)
    assert player._ali_prep(frame,obs,[hero("公孙离")])
    assert player._ali_sell_tracked_hero.call_args.args[1].name=="狂铁"
    player.deploy_hero.assert_not_called()
    player.board.remove("狂铁")
    assert player._ali_prep(frame,obs,[hero("公孙离")])
    assert player.deploy_hero.call_args.args[2]=="公孙离"
    player._ali_sell_tracked_hero.assert_called_once()


@pytest.mark.parametrize("name", ["古币","精致古币","破损古币"])
def test_ali_live_coins_only_target_empress_and_use_each_copy_once(live, monkeypatch, name):
    player,frame,obs=live
    frame.state,frame.capture_stamp=ws.STATE_PREP,100.
    player.execute=True
    player.board.heroes["公孙离"]=ws.BoardHero("公孙离",4,6)
    player._ali_bounded_hero_drop=Mock(return_value=(.42,.52))
    player.use_bench_card=Mock(return_value=True)
    monkeypatch.setattr(ws.wa,"record_action_result",Mock())
    card=effect(name)
    assert not player._ali_use_coin_on_empress(frame,[card],True)
    player.use_bench_card.assert_not_called()
    player.board.heroes["武则天"]=ws.BoardHero("武则天",2,6)
    assert player._ali_use_coin_on_empress(frame,[card,card],True)
    assert player._ali_bounded_hero_drop.call_args.args[1]=="武则天"
    assert not player._ali_use_coin_on_empress(frame,[card],True)
    player.use_bench_card.assert_called_once()
    frame.capture_stamp+=1
    assert player._ali_use_coin_on_empress(frame,[card],True)
    assert player.use_bench_card.call_count==2


def test_ali_live_coin_rejects_unverified_title(live):
    player,frame,_=live
    frame.state,frame.capture_stamp=ws.STATE_PREP,100.
    player.execute=True
    player.board.heroes["武则天"]=ws.BoardHero("武则天",2,6)
    player.use_bench_card=Mock()
    assert not player._ali_use_coin_on_empress(frame,[dict(effect("古币"),catalog_exact=False)],True)
    player.use_bench_card.assert_not_called()

@pytest.mark.parametrize("locked,energy,hero_name,should_lock", [
    (False,2,"公孙离",True),(True,2,"公孙离",False),
    (None,2,"公孙离",False),(False,3,"公孙离",False),
    (False,2,"狂铁",False),(False,None,"公孙离",False)])
def test_ali_locks_only_for_known_unaffordable_mandatory(live, monkeypatch, locked, energy, hero_name, should_lock):
    p,f,o=live
    f.state=ws.STATE_PREP
    o.shop_locked,o.energy=locked,energy
    o.shop_cards=[dict(slot=1,name=hero_name,match_name=hero_name,score=.94,bbox=[.2,.2,.1,.2])]
    p.shop_price=Mock(return_value=3)
    p.click=Mock(return_value=True)
    p.board.save=Mock()
    p._ali_prep(f,o,[])
    lock_calls=[c for c in p.click.call_args_list if "锁定商店" in c.args]
    assert len(lock_calls)==int(should_lock)
    if should_lock:
        p._ali_prep(f,o,[])  # same round, even if recognition has not caught up
        assert len([c for c in p.click.call_args_list if "锁定商店" in c.args])==1


def test_paid_refresh_budget_is_released_on_new_shop_even_after_low_hud_read(live,monkeypatch):
    p,f,o=live
    p.rounds=3
    p.execute=True
    f.state=ws.STATE_PREP
    p.refresh_pending=True
    p._ali_refresh_balance=(3,2)
    assert p._limit_purchase_energy(5)==2
    f.shop_cards=[dict(slot=i,name="李元芳",match_name="李元芳",score=.94,
                       bbox=[.1*i,.2,.08,.2]) for i in (2,3)]
    monkeypatch.setattr(ws.art,"row_signature",lambda *_: "new")
    monkeypatch.setattr(ws.art,"signature_distance",lambda *_: ws.REFRESH_SETTLE_DISTANCE+1)
    assert p.shop_settled(f)
    assert p._limit_purchase_energy(5)==5
    o.energy=5
    o.shop_cards=f.shop_cards
    p.shop_price=Mock(return_value=3)
    p._ali_counted_purchases={1,2}
    p._ali_prep(f,o,[])
    p.buy.assert_called_once_with(f,2,"李元芳",3,5)


def test_ali_empress_auction_fullwidth_dot_is_recognized_and_capped():
    decision=ws.ali.choose({"round":4,"phase":"auction","offers":["真假女帝．武则天"],"board":[]})
    assert decision["card"]==ws.ali.ENGINE
    assert decision["suggested_bid_cap"] == 3

def test_ali_empress_auction_selects_real_slot_and_stops_above_cap(live,monkeypatch):
    p,f,_=live
    p.execute=True
    f.round=4
    f.captured_at=1.
    f.view=ws.Image.new("RGB",(2210,1384))
    card=dict(name="真假女帝．武则天",slot=2,centre=(.4,.4),bbox=[.34,.3,.14,.2])
    monkeypatch.setattr(ws.wa,"read_auction_cards",lambda *args:[card])
    monkeypatch.setattr(ws.act,"select_auction_card",Mock(return_value=True))
    place=Mock(return_value=True)
    monkeypatch.setattr(ws.act,"place_bid",place)
    monkeypatch.setattr(ws.wa,"save_auction_bid",Mock())
    monkeypatch.setattr(ws.wa,"load_auction_bid",lambda *args:None)
    monkeypatch.setattr(ws.wa,"read_bid_price",Mock(side_effect=[3,4]))
    p._ali_offer(f,auction=True)
    assert p._auction_target.name==ws.ali.ENGINE
    assert p._auction_target.slot==2 and p._auction_target.limit==3
    f.captured_at=p._auction_target.stamp+1
    p._advance_auction_target(f,[dict(card,name="真假女帝·武则天")])
    place.assert_called_once()
    f.captured_at=p._auction_target.stamp+1
    p._advance_auction_target(f,[card])
    place.assert_called_once()
    assert p._auction_target is None
    assert ws.ali.choose(dict(round=4,phase="auction",offers=[card["name"],"公孙离"]))["card"]=="公孙离"


@pytest.mark.parametrize("name,expected",[("真假女帝·武则天",True),("真假女帝．武则天",True),
                                           ("真假女帝武则天",True),("女帝武则天",False)])
def test_bench_empress_exact_alias_is_deployable(live,monkeypatch,name,expected):
    p,f,o=live
    f.view=ws.Image.new("RGB",(2210,1384))
    f.state=ws.STATE_PREP
    recognized=dict(name=name,method="备战上下区合分",geometry_kind="normal",
                    bbox_xywh_normalized=[.4,.86,.08,.11])
    pipeline=Mock()
    pipeline.identify_pil.return_value={"slot_count":1,"cards":[recognized]}
    monkeypatch.setattr(ws,"_bench_identify_module",lambda:pipeline)
    monkeypatch.setattr(ws.wa,"_option_match",lambda *a:{"category":"英雄","item":{"name":"武则天"}})
    cards=ws._bench_cards_from_pipeline(f)
    assert cards[0]["catalog_exact"] is expected
    p._ali_prep(f,o,cards)
    if expected:
        assert p.deploy_hero.call_args.args[2:]==("武则天",(2,6))
    else:
        p.deploy_hero.assert_not_called()


def test_ali_carry_prefers_adjacent_slot_to_yuanfang(live):
    p,f,o=live
    p.board.heroes["李元芳"]=ws.BoardHero("李元芳",4,4)
    assert p._ali_prep(f,o,[hero("公孙离")])
    assert p.deploy_hero.call_args.args[-1]==(4,5)
    p.board.heroes["盾山"]=ws.BoardHero("盾山",4,5)
    p._ali_prep(f,o,[hero("公孙离")])
    assert p.deploy_hero.call_args.args[-1]==(4,3)


def test_ali_field_carry_move_updates_position_only_after_fresh_evidence(live,monkeypatch):
    p,f,o=live
    p.execute=True
    f.state,f.capture_stamp,f.rect=ws.STATE_PREP,100.,(0,0,2210,1384)
    f.view=ws.Image.new("RGB",(2210,1384))
    p.board.heroes["李元芳"]=ws.BoardHero("李元芳",4,4)
    p.board.heroes["公孙离"]=ws.BoardHero("公孙离",4,6)
    p._ali_bounded_hero_drop=Mock(side_effect=lambda frame,hero,point:point)
    p._ali_local_unit=Mock(return_value=False)
    p.board.save=Mock()
    drag=Mock(return_value=True)
    monkeypatch.setattr(ws.act,"drag",drag)
    assert p._ali_carry_formation_step(f)
    assert p.board.heroes["公孙离"].cell==(4,6)
    f.capture_stamp+=1
    p._ali_local_unit.side_effect=lambda frame,cell: cell==(4,5)
    assert not p._ali_carry_formation_step(f)
    assert p.board.heroes["公孙离"].cell==(4,5)
    drag.assert_called_once()


def test_deploy_uses_central_ten_percent_without_changing_other_drops(live):
    p,_,_=live
    p.board.rng=Mock()
    p.board.rng.uniform.side_effect=lambda lo,hi:hi
    cell,point=p.deploy_point("武则天",(2,5))
    x,y,w,h=ws.wa.cell_rect(p.config,*cell)
    cx,cy=ws.wa.cell_center(p.config,*cell)
    assert point==(pytest.approx(cx+w*(.10**.5)/2),pytest.approx(cy+h*(.10**.5)/2))
    default=ws.wa.cell_random_point(p.config,*cell,rng=p.board.rng)
    assert default==(pytest.approx(cx+w*(.30**.5)/2),pytest.approx(cy+h*(.30**.5)/2))



def test_ali_full_field_does_not_deploy_nonessential_or_sell_a_mandatory_unit(live,monkeypatch):
    p,f,o=live
    f.state=ws.STATE_PREP
    f.view=ws.Image.new("RGB",(2210,1384))
    p.execute=True
    p.board.heroes["武则天"]=ws.BoardHero("武则天",2,6)
    p._ali_sell_tracked_hero=Mock()
    for col,name in enumerate(("盾山","李元芳","钟馗","程咬金"),1):
        p.board.heroes[name]=ws.BoardHero(name,3,col)
    p._ali_prep(f,o,[hero("狂铁"),hero("公孙离")])
    p._ali_sell_tracked_hero.assert_not_called()
    p.deploy_hero.assert_not_called()


def test_full_field_replaces_disposable_with_recognized_bench_extra_after_sale(live,monkeypatch):
    p,f,o=live
    f.state=ws.STATE_PREP
    f.view=ws.Image.new("RGB",(2210,1384))
    p.execute=True
    p.board.heroes["狂铁"]=ws.BoardHero("狂铁",2,4)
    p.board.heroes["武则天"]=ws.BoardHero("武则天",2,6)
    p._ali_sell_tracked_hero=Mock(return_value=True)
    for col,name in enumerate(("盾山","李元芳","钟馗"),1):
        p.board.heroes[name]=ws.BoardHero(name,3,col)
    assert p._ali_prep(f,o,[hero("苏烈")])
    assert p._ali_sell_tracked_hero.call_args.args[1].name=="狂铁"
    p.deploy_hero.assert_not_called()
    p.board.remove("狂铁")
    assert p._ali_prep(f,o,[hero("苏烈")])
    assert p.deploy_hero.call_args.args[2:]==("苏烈",(2,4))
    p._ali_sell_tracked_hero.assert_called_once()

@pytest.mark.parametrize("tier,cap",[(1,5),(2,5),(3,6),(4,6),(5,7),(6,7)])
def test_ali_fixed_population_limits(live,monkeypatch,tier,cap):
    p,_,_=live
    monkeypatch.setattr(ws.ali_observation,"field_capacity_reached",Mock(side_effect=AssertionError("不读取画面人数")))
    for col in range(1,cap):
        p.board.heroes[str(col)]=ws.BoardHero(str(col),1,col)
    assert not p._ali_field_at_capacity(tier)
    p.board.heroes[str(cap)]=ws.BoardHero(str(cap),1,cap)
    assert p._ali_field_at_capacity(tier)
