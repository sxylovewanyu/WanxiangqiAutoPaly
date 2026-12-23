from unittest.mock import Mock

from wanxiangqi.ali_image_replay import image_report, strategy_frame


def test_image_replay_consumes_same_frame_and_keeps_shop_slot_index():
    report = {
        "state": {"phase": "备战", "round": 4}, "is_preparation": True, "health": 28,
        "level": 2, "energy": 5,
        "shop": {"state": "open", "locked": False, "slots": [
            {"slot": 2, "state": "recognized", "name": "李元芳", "price": 2}],
            "refresh": {"kind": "temporary", "remaining": 2}},
        "bench": {"state": "confirmed", "slot_count": 2, "slots": [
            {"state": "recognized", "name": "桑启", "category": "hero"},
            {"state": "recognized", "name": "古币", "category": "effect"}]},
        "upgrade": {"kind": "visible", "sufficient_energy": True},
    }
    annotation = {"image": "frame.jpg", "round": 9, "shop": [], "board": [{"name": "盾山"}]}
    actual = strategy_frame(annotation, report)
    assert (actual["round"], actual["health"], actual["energy"], actual["tier"]) == (4,28,5,2)
    assert actual["bench"] == ["桑启"] and actual["hand"] == ["古币"]
    assert actual["shop"] == [None, {"name": "李元芳", "cost": 2}, None, None]
    assert actual["board"] == annotation["board"]
    assert actual["free_refresh"] is True and actual["can_level"] is True


def test_image_replay_does_not_guess_current_hand_from_partial_observation():
    got = strategy_frame({"image":"frame.jpg","bench":["李元芳"],"shop_open":True},
                         {"state":{"phase":"备战"}, "is_preparation":True,
                          "shop":{"state":"unconfirmed"},
                          "bench":{"state":"confirmed","slot_count":1,
                                   "slots":[{"state":"unknown","category":"unknown"}]}})
    assert got["bench"] is None and got["shop_open"] is None


def test_battle_still_reports_observation_but_not_action_advice():
    choose = Mock()
    o = {"is_preparation": True, "state":{"phase":"战斗","round":8}, "health":45}
    r = image_report({"image":"battle.jpg"},o,choose)
    assert r["advice"]["action"] == "hold" and r["observation"]["health"] == 45
    choose.assert_not_called()


def test_observation_logs_shop_positions_bench_and_zero_values():
    from wanxiangqi.ali_image_replay import format_observation
    payload = {"state":{"phase":"备战","round":9},"energy":0,"level":1,
               "shop":{"state":"open","slots":[{"slot":2,"name":"曜"},{"slot":4,"state":"empty"}],
                       "refresh":{"kind":"temporary","remaining":0}},
               "bench":{"slot_count":3,"slots":[{"slot":1,"name":"桑启"},{"slot":3,"state":"occluded"}]}}
    result = format_observation(payload,"策略")
    assert "1=未识别、2=曜、3=未识别、4=空位" in result
    assert "备战：1=桑启、2=未识别、3=遮挡" in result
    assert "能量 0 | 等级 1 | 刷新 临时×0" in result
    payload.update(shop={"state":"closed"},bench={"slot_count":0})
    closed = format_observation(payload,"战场")
    assert "1=折叠、2=折叠、3=折叠、4=折叠" in closed
    assert "备战：空" in closed and "刷新 折叠" in closed

def test_ali_combat_fast_path_requires_dual_cues_round_and_no_overlay(monkeypatch):
    import sys
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from PIL import Image
    from wanxiangqi.ali_image_replay import ali_current_board
    from wanxiangqi.scene_heartbeat import Scene

    hud=NS(health=30,clover=True)
    rules=NS(battle_stats_visible=Mock(return_value=True),
             heartbeat_shop_icon_visible=lambda _:False,
             paired_settlement=lambda _:None,
             _board_result=lambda *_:NS(shop_open=False))
    engine=NS(ws=NS(Scene=Scene,STATE_BATTLE="战斗",state_rules=rules,
                   live_foreground=None,protection_cancel_point=None),
              player_hud=lambda _:hud)
    fast=NS(_native_board_size=lambda _:True,_prep_shop_state=lambda *_:False,
            fast_scene=Mock(return_value=None),rank_round=Mock(return_value=(6,.95,.09)))
    foreground=NS(blocked=Mock(return_value=False))
    monkeypatch.setitem(sys.modules,"fast_scene",fast)
    monkeypatch.setitem(sys.modules,"fast_foreground",foreground)
    view=Image.new("RGB",(2210,1384))
    scene=ali_current_board(view,engine)
    assert (scene.round,scene.state,scene.rule.shop_open)==(6,"战斗",False)
    assert scene.vote["battle_stats_verified"]
    fast.rank_round.return_value=(None,.70,.03)
    assert ali_current_board(view,engine) is None
    fast.rank_round.return_value=(6,.95,.09)
    foreground.blocked.return_value=True
    assert ali_current_board(view,engine) is None
    hud.clover=False
    foreground.blocked.return_value=False
    assert ali_current_board(view,engine) is None
    fast.fast_scene.assert_not_called()



def test_direct_hud_prep_does_not_require_legacy_gate_or_known_shop(monkeypatch):
    import sys
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_strategy as w
    from wanxiangqi.ali_image_replay import ali_current_board
    import wanxiangqi_state_rules as rules
    import wanxiangqi_action_regions as regions
    view=Image.new("RGB",(2210,1384),(150,150,150))
    hud=NS(health=30,clover=False)
    engine=NS(ws=w,player_hud=lambda _:hud)
    fast=NS(_native_board_size=lambda _:True,_prep_shop_state=lambda *_:None,
            fast_scene=Mock(side_effect=AssertionError("legacy board gate")),
            rank_round=Mock(return_value=(None,.70,.03)))
    foreground=NS(blocked=Mock(return_value=False))
    monkeypatch.setitem(sys.modules,"fast_scene",fast)
    monkeypatch.setitem(sys.modules,"fast_foreground",foreground)
    for name,value in {"four_choice_foreground":False,"battle_stats_visible":False,
                       "paired_settlement":None,"talent_back_result":None,
                       "_has_single_talent_preview":False}.items():
        monkeypatch.setattr(rules,name,Mock(return_value=value))
    monkeypatch.setattr(w.ali_observation,"maple_choices",Mock(return_value=None))
    monkeypatch.setattr(w.scene_bridge,"positive_nonprep_warning",Mock(return_value=False))
    monkeypatch.setattr(regions,"choice_card_layout",Mock(return_value=None))
    scene=ali_current_board(view,engine,direct=True,last_round=6)
    assert scene.state==w.STATE_PREP and scene.round==6 and scene.rule.shop_open is None
    assert scene.vote["direct_hud_phase"] and w._heartbeat_board(scene)
    frame=NS(view=view,rule=scene.rule,rule_shop_open=None,rule_state=scene.state,state=scene.state,
             visual_vote=scene.vote,screen=None)
    monkeypatch.setattr(w,"_shop_page_visible",Mock(side_effect=AssertionError("legacy OCR")))
    assert w.shop_open(frame) is None
    assert regions.shop_toggle_target(frame,{},opened=False,ali_mode=True) is None
    fast.fast_scene.assert_not_called()
    # Explicit warning or foreground: do not treat combat / modal as prep.
    w.scene_bridge.positive_nonprep_warning.return_value=True
    assert ali_current_board(view,engine,direct=True,last_round=6) is None
    w.scene_bridge.positive_nonprep_warning.return_value=False
    foreground.blocked.return_value=True
    assert ali_current_board(view,engine,direct=True,last_round=6) is None
