import time
from types import SimpleNamespace as NS
from unittest.mock import Mock
from PIL import Image
import pytest
import 启动bot_adb as boot
import wanxiangqi_strategy as ws
import wanxiangqi_frame_guard as fg
import wanxiangqi_actions as wa


def frame(im=None):
    im=im or Image.new("RGB",(240,150),(10,20,30))
    return NS(view=im,rect=(0,0,*im.size),state=ws.STATE_PREGAME,
              captured_at=time.time()+.05,rule=None,screen={
                  "name":"局内·左侧天赋详情","context_boxes":((.2,.4,.4,.55),)})


def test_once_after_half_second_and_never_on_board(monkeypatch):
    player=ws.Player(False,1)
    player.execute=True
    mock=Mock(return_value=True)
    monkeypatch.setattr(wa,"press_talent_space",mock)
    from types import SimpleNamespace
    clock=[100.]
    monkeypatch.setattr(ws,"time",SimpleNamespace(time=lambda:clock[0]))
    assert not player._apply_talent_space(frame())
    player._arm_talent_space()
    early=frame();early.captured_at=100.49
    clock[0]=100.49
    assert player._apply_talent_space(early)
    mock.assert_not_called()
    clock[0]=100.50
    assert player._apply_talent_space(early)
    mock.assert_not_called()  # stale queued frame at the deadline
    due=frame();due.captured_at=100.50
    assert player._apply_talent_space(due)
    assert not player._apply_talent_space(due)
    mock.assert_called_once()
    player._arm_talent_space()
    board=frame()
    board.screen=None
    board.state=ws.STATE_PREP
    board.visual_vote={"prep_controls_verified":True}
    assert not player._apply_talent_space(board)
    assert not player._apply_talent_space(due)
    mock.assert_called_once()


def test_adb_sends_only_one_space_without_second_capture(monkeypatch):
    calls=[]
    def record(*a,**k):
        assert fg.backend_authorized()
        calls.append(a)
    monkeypatch.setattr(boot,"_adb",record)
    monkeypatch.setattr(wa,"save_action_shot",Mock())
    monkeypatch.setattr(wa,"flush_pending_after_shot",Mock())
    capture=Mock(side_effect=AssertionError("no second capture"))
    monkeypatch.setattr(boot,"_fresh_targets",capture)
    for k in ("_LAST_ACTION_AT","_LAST_ACTION_GAP","_PENDING_AFTER","_LAST_VIEW","_LAST_CAPTURE"):
        monkeypatch.setattr(wa,k,getattr(wa,k))
    f=frame()
    box=f.screen["context_boxes"][0]
    assert boot._talent_space(f,box)
    assert calls==[("shell","input","-d",boot.DISPLAY,"keyevent",62)]
    with pytest.raises(fg.ActionCancelled):
        boot._talent_space(f,box)
    capture.assert_not_called()
    assert len(calls)==1


def test_shop_purchase_checks_fresh_name_on_every_attempt(monkeypatch):
    monkeypatch.setattr(fg,"template_for",Mock(return_value=("template",75.)))
    scores = Mock(side_effect=[55.,55.,90.])
    monkeypatch.setattr(fg,"score_fresh",scores)
    box=(.2,.4,.4,.55); point=(.3,.5)
    capture=Mock(side_effect=lambda intent,boxes:fg.crop_targets(intent.frame,intent.frame.size,boxes))
    dispatch=Mock(side_effect=fg.backend_authorized)
    for attempt in range(3):
        with fg.bind(frame().view,(box,),(point,),shop_purchase="弈星"):
            if attempt < 2:
                with pytest.raises(fg.TargetChanged,match="牌名模板"):
                    fg.send((point,),capture,dispatch,audit={"label":"购买 弈星"})
                dispatch.assert_not_called()
            else:
                assert fg.send((point,),capture,dispatch,audit={"label":"购买 弈星"})
    assert scores.call_count == capture.call_count == 3
    dispatch.assert_called_once()


@pytest.mark.parametrize("fresh,error", [
    ((b"x",),"新裁片不完整"),
    (TimeoutError("timeout"),"未取到可用新帧"),
])
def test_shop_purchase_rejects_invalid_capture(monkeypatch,fresh,error):
    monkeypatch.setattr(fg,"template_for",Mock(return_value=("template",75.)))
    cap=Mock(side_effect=fresh if isinstance(fresh,Exception) else None, return_value=fresh)
    dispatch=Mock()
    box=(.2,.4,.4,.55); point=(.3,.5)
    with fg.bind(frame().view,(box,),(point,),shop_purchase="弈星"), pytest.raises(fg.ActionCancelled,match=error):
        fg.send((point,),cap,dispatch,audit={"label":"购买 弈星"})
    dispatch.assert_not_called()


def test_deer_plain_hand_is_not_a_variant_or_equipment(monkeypatch):
    import wanxiangqi_special_cards as atlas
    assert atlas.exact("神奇小鹿","bench")["key"]=="player-yaomei:live:deer"
    assert atlas.exact("神奇小鹿·共鸣","bench") is None
    assert atlas.exact("神奇小鹿·共鸣","yao_deer_choice")["use_target_mode"]=="none"
    assert atlas.exact("小鹿的庇护","yao_deer_choice") is None
    player=ws.Player(False,1)
    shot=frame()
    shot.state=ws.STATE_PREP
    send=Mock()
    monkeypatch.setattr(player,"use_bench_card",send)
    card={"text":"神奇小鹿","identify_method":"专项精确OCR","centre":72.,
          "special_card":{"key":"player-yaomei:live:deer"},"bbox":[.2,.86,.2,.13]}
    assert not player._try_yao_deer(shot,[dict(card,text="神奇小鹿·共鸣")])
    assert not player._try_yao_deer(shot,[dict(card,identify_method="卡图")])
    assert player._try_yao_deer(shot,[card])
    assert send.call_args.kwargs["verify_destination"] is False
    assert player._effect_followup[0]=="神奇小鹿"


def test_non_purchase_archives_original_only_and_requires_bounds(monkeypatch):
    monkeypatch.setenv("WXQ_LOG_ACTION_ROI","1")
    archived=Mock()
    monkeypatch.setattr(fg.archive,"save_success",archived)
    monkeypatch.setattr(fg,"template_for",Mock(side_effect=AssertionError("template read")))
    source=frame().view
    b=(.2,.4,.4,.55);point=(.3,.5)
    cap=Mock(side_effect=TimeoutError("must not capture"))
    dispatch=Mock(side_effect=fg.backend_authorized)
    with fg.bind(source,(b,),(point,)):
        assert fg.send((point,),cap,dispatch,audit={"label":"选择天赋"}) is True
    cap.assert_not_called()
    dispatch.assert_called_once()
    assert archived.call_args.args[0]["secondary_verification"] is False
    assert archived.call_args.args[2]==(None,)
    with fg.bind(source,(b,),(point,)),pytest.raises(fg.ActionCancelled):
        fg.send((point,),cap,dispatch)
    with fg.bind(frame().view,(None,),(point,)),pytest.raises(fg.ActionCancelled,match="完整目标范围"):
        fg.send((point,),cap,dispatch)


def test_three_rejected_attempts_recover_once_and_stay_disabled(monkeypatch,tmp_path):
    from types import SimpleNamespace
    monkeypatch.setattr(fg,"_rejection_scope",None)
    fg.set_rejection_scope(("match",8))
    monkeypatch.setattr(fg,"time",lambda:100.)
    monkeypatch.setattr(ws.time,"time",lambda:101.)
    touched=Mock()
    capture=Mock()
    for i in range(3):
        source=frame().view
        p=(.4+i*.001,.5)
        name=f"点击 选择天赋 ({500+i},461) 法潮灵杖（第1张；策略）"
        with fg.bind(source,(None,),(p,)),pytest.raises(fg.ActionCancelled,match="完整目标范围"):
            fg.send((p,),capture,touched,audit={"label":name})
        with fg.bind(source,(None,),(p,)),pytest.raises(fg.ActionCancelled):
            fg.send((p,),capture,touched,audit={"label":name})
        assert len(fg._match_disabled)==(i==2)
    touched.assert_not_called()
    capture.assert_not_called()
    player=ws.Player(True,1)
    input_key=Mock(return_value=True)
    monkeypatch.setattr(ws.wa,"press_recovery_space",input_key)
    stale=SimpleNamespace(state=ws.STATE_TALENT,captured_at=100.)
    assert not player._apply_action_recovery(stale)
    lobby=SimpleNamespace(state=ws.STATE_LOBBY,captured_at=101.)
    assert not player._apply_action_recovery(lobby)
    fresh=SimpleNamespace(state=ws.STATE_TALENT,captured_at=100.5)
    assert player._apply_action_recovery(fresh)
    assert not player._apply_action_recovery(fresh)
    input_key.assert_called_once_with(fresh,player.owner)
    fg.set_rejection_scope(("match",9))
    p=(.4,.5); b=(.3,.4,.5,.6)
    source=frame().view
    with fg.bind(source,(b,),(p,)),pytest.raises(fg.MatchActionDisabled):
        fg.send((p,),capture,touched,audit={"label":"点击 选择天赋 (519,460) 法潮灵杖"})
    assert not getattr(source,"_wxq_consumed_frame",False)
    good=lambda intent,boxes:fg.crop_targets(intent.frame,intent.frame.size,boxes)
    with fg.bind(source,(b,),(p,)):
        fg.send((p,),good,touched,audit={"label":"点击 选择天赋 (519,460) 节能商店"})
    monkeypatch.setattr(ws,"BOARD_STATE_PATH",tmp_path/"board.json")
    monkeypatch.setattr(ws.wa,"release_match_memory",Mock())
    player.start_match()
    fg.set_rejection_scope(("match",1))
    with fg.bind(frame().view,(b,),(p,)):
        fg.send((p,),good,touched,audit={"label":"点击 选择天赋 (519,460) 法潮灵杖"})
    assert touched.call_count==2


def test_recovery_native_sends_space_only(monkeypatch):
    from types import SimpleNamespace
    fixture=SimpleNamespace(view=frame().view,rect=(0,0,40,30))
    monkeypatch.setattr(ws.wa,"frontmost_app",lambda:"王者万象棋")
    mock=Mock(side_effect=lambda *args:fg.backend_authorized())
    monkeypatch.setattr(ws.wa,"_mouse_unchecked",mock)
    assert ws.wa.press_recovery_space(fixture,"王者万象棋")
    with pytest.raises(fg.ActionCancelled):
        ws.wa.press_recovery_space(fixture,"王者万象棋")
    mock.assert_called_once_with("keychar"," ")


def test_known_deploy_failure_streak_resets_only_on_confirmed_success(monkeypatch):
    monkeypatch.setattr(fg,"_rejection_scope",None)
    fg.set_rejection_scope(("match",4))
    for ok in (False,False,True,False,False):
        fg.note_deploy_outcome("赵云",ok)
        assert not fg._match_disabled
    fg.note_deploy_outcome("赵云",False)
    assert fg._match_disabled=={"拖拽 赵云"}

def test_recovery_adb_sends_single_space(monkeypatch):
    from importlib import import_module
    boot=import_module("启动bot_adb")
    monkeypatch.setattr(boot,"_mac_capture",None)
    adb=Mock(side_effect=lambda *a,**kw:fg.backend_authorized())
    monkeypatch.setattr(boot,"_adb",adb)
    assert boot._recovery_space(frame())
    adb.assert_called_once_with("shell","input","-d",boot.DISPLAY,"keyevent",62,timeout=2)


def test_real_card_name_template_passes_matching_crop_and_rejects_other_card():
    import json
    import wanxiangqi_shop_verify as verifier

    manifest = json.loads((verifier.TEMPLATE_DIR / "manifest.json").read_text())
    names = ("弈星", "无忧猛士·猪八戒")
    samples = {}
    for key in manifest["scenes"]["商店"]:
        item = manifest["templates"][key]
        if item["kind"] != "卡名" or item["name"] not in names:
            continue
        filename = manifest["assets"][item["asset"]]["path"]
        with Image.open(verifier.TEMPLATE_DIR / filename) as asset:
            strip = asset.crop((48, 3, 308, 57)).convert("RGB")
            x,y,r,b = verifier.NAME_BOX
            card = Image.new("RGB", verifier.SIZE)
            card.paste(strip.resize((r-x,b-y), Image.Resampling.BOX), (x,y))
            samples.setdefault(item["name"], card)
    match, cutoff = verifier.template_for("弈星")
    bounds=(0,0,*verifier.SIZE)
    assert verifier.score_fresh(samples["弈星"].tobytes(),bounds,match) > cutoff
    assert verifier.score_fresh(samples["无忧猛士·猪八戒"].tobytes(),bounds,match) <= cutoff


def test_talent_choice_skips_unbounded_and_disabled_cards(monkeypatch):
    im = Image.new("RGB", (1000, 620))
    options = [
        {"name": "", "text": "一莲托生", "centre": 300},
        {"name": "学识宝石", "text": "学识宝石", "centre": 510,
         "bbox_xyxy_normalized": (.42, .25, .62, .70)},
        {"name": "噬神之书", "text": "噬神之书", "centre": 720,
         "bbox_xyxy_normalized": (.63, .25, .83, .70)},
    ]
    monkeypatch.setattr(wa, "read_talent_options", Mock(return_value=options))
    monkeypatch.setattr(wa, "load_catalogs", Mock(return_value={}))
    monkeypatch.setattr(wa, "talent_priority", Mock(return_value={}))
    monkeypatch.setattr(wa, "record_command", Mock())
    monkeypatch.setattr(wa, "record_action_result", Mock())
    send = Mock(return_value=True)
    monkeypatch.setattr(wa, "click_observed", send)
    monkeypatch.setattr(fg, "_rejection_scope", ("match", "talent-test"))
    disabled = set()
    monkeypatch.setattr(fg, "_match_disabled", disabled)

    def choose(name=None):
        return wa.talent_action(wa.load_config(), None, (0, 0, *im.size),
                                (0, 0, *im.size), True, name=name, source_view=im)

    assert choose()["name"] == "学识宝石"
    assert "第2张" in send.call_args.kwargs["detail"]
    disabled.add(fg._match_action_key("选择天赋 (30,40) 学识宝石（第2张）"))
    assert choose()["name"] == "噬神之书"
    assert "第3张" in send.call_args.kwargs["detail"]
    send.reset_mock()
    with pytest.raises(ValueError):
        choose("学识宝石")
    disabled.add("选择天赋 噬神之书")
    with pytest.raises(fg.ActionCancelled, match="下一帧"):
        choose()
    send.assert_not_called()


def test_talent_fallback_skips_unbounded_candidate(monkeypatch):
    player = ws.Player(False, 1)
    player.execute = True
    f = frame()
    f.path = None
    f.box = (0, 0, *f.view.size)
    options = [
        {"text": "一莲托生", "centre": f.view.width * .30},
        {"text": "学识宝石", "centre": f.view.width * .51,
         "bbox_xyxy_normalized": (.42, .25, .62, .70)},
    ]
    monkeypatch.setattr(ws.act, "talent_choice", Mock(side_effect=RuntimeError("fixture")))
    monkeypatch.setattr(wa, "read_selection_options", Mock(return_value=options))
    select = Mock(return_value=True)
    monkeypatch.setattr(ws.act, "select_talent", select)
    monkeypatch.setattr(player, "_record_talent", Mock())
    monkeypatch.setattr(player, "_arm_talent_space", Mock())
    player.talent_step(f)
    select.assert_called_once()
    assert select.call_args.args[1][0] == .51
    assert select.call_args.kwargs["detail"].startswith("学识宝石")
    select.reset_mock()
    monkeypatch.setattr(wa, "save_new_screen", Mock())
    options.pop()
    player.talent_step(f)
    select.assert_not_called()

def test_effect_pouch_is_usable_without_tier():
    for name in ("效果锦囊", "3阶效果锦囊", "4阶效果锦囊", "6阶效果锦囊", "阶效果锦囊"):
        assert ws._is_effect_card({"text": name})
        assert ws.effect_picks(name) == 1
        assert not ws.effect_needs_target(name)
    assert not ws._is_effect_card({"text": "3阶英雄锦囊"})


def test_same_name_without_card_bounds_is_not_selection(monkeypatch):
    player = ws.Player(False, 1)
    f = frame()
    f.state = ws.STATE_PREP
    reads = [{"text": "吕布", "centre": x, "match":{"category":"英雄","item":{"name":"吕布"}}}
             for x in (65, 165)]
    monkeypatch.setattr(ws, "hero_choice_options", Mock(return_value=reads))
    monkeypatch.setattr(ws, "_shop_page_visible", Mock(return_value=False))
    monkeypatch.setattr(ws, "_shop_refresh_text_visible", Mock(return_value=False))
    select = Mock()
    monkeypatch.setattr(ws.act, "select_effect_option", select)
    assert not player.selection_step(f)
    select.assert_not_called()


def test_cancelled_pouch_selection_keeps_next_frame_available(monkeypatch):
    player = ws.Player(False, 1)
    f = frame()
    f.state = ws.scene_bridge.SELECTION
    readings = [
        {"text": "吕布", "centre": 65, "bbox_xyxy_normalized": (.2,.1,.4,.8)},
        {"text": "赵云", "centre": 165},
    ]
    monkeypatch.setattr(ws, "hero_choice_options", Mock(return_value=readings))
    monkeypatch.setattr(ws, "_shop_page_visible", Mock(return_value=False))
    monkeypatch.setattr(ws, "_shop_refresh_text_visible", Mock(return_value=False))
    choose = Mock(return_value=(readings[0], "fixture"))
    monkeypatch.setattr(wa, "choose_selection", choose)
    monkeypatch.setattr(wa, "set_action_context", Mock())
    select = Mock(side_effect=fg.ActionCancelled("模拟边界取消"))
    monkeypatch.setattr(ws.act, "select_effect_option", select)
    assert player.selection_step(f)
    assert choose.call_args.args[0] == readings[:1]
    assert not player._blocked("锦囊选择框")
    select.side_effect = None
    select.return_value = True
    assert player.selection_step(f)
    assert select.call_count == 2


def test_effect_pouch_tiers_use_ordinary_bench_templates():
    from tools import bench_identify as bench
    expected = {f"{i}阶效果锦囊" for i in range(1, 6)}
    rows = bench.bench_templates()
    assert expected <= {name for name, kind, _ in rows if kind == "卡名"}
    assert expected <= {name for name, kind, _ in rows if kind == "Benth"}
    assert "效果锦囊" not in {name for name, _, _ in rows}
    assert not bench._confident_name(bench.name_fit(Image.new("RGB", (150, 24), "gray")))

def test_choice_ocr_error_does_not_escape_match_loop(monkeypatch):
    player = ws.Player(False, 1)
    monkeypatch.setattr(player, "selection_step", Mock(side_effect=OSError("模拟 OCR 读取失败")))
    assert player.safe_selection_step(frame())


def test_settlement_pair_beats_even_board_fallback(monkeypatch):
    import numpy as np
    from wanxiangqi_frame_guard import LocatedPoint
    rules = ws.state_rules
    monkeypatch.setattr(rules, "_judge",
                        Mock(side_effect=AssertionError("settlement must run first")))
    gray = np.zeros((450, 720), dtype=np.uint8)
    templates = rules._paired_settlement_templates()
    for k in ("exit_board", "watch"):
        ref, (l, t, r, b) = templates[k]
        gray[t:b, l:r] = ref
    im = Image.fromarray(gray)
    rule = rules.judge(im)
    assert rule.settlement_confirmed
    assert rule.exit_point[0] < rule.watch_point[0]
    monkeypatch.setattr(rules, "battle_stats_visible",
                        Mock(side_effect=AssertionError("don't replace confirmed settlement")))
    _, state, screen = ws.read_frame_state(im, rule)
    assert state == ws.STATE_LOBBY
    assert screen["label"] == "现在退出"
    assert screen["action_bbox"] == rule.exit_point.bbox
    gray[330:415, 365:595] = 0
    assert rules._paired_settlement_controls(Image.fromarray(gray)) == (None,None)


def test_shop_toggle_waits_for_two_fresh_consistent_frames(monkeypatch):
    player = ws.Player(False, 1)
    t = [50.]
    monkeypatch.setattr(ws.time, "monotonic", lambda: t[0])
    first = NS(captured_at=100.)
    player._note_shop_toggle(first, True)
    assert player._shop_toggle_inflight(first, False)
    f2 = NS(captured_at=100.1)
    assert player._shop_toggle_inflight(f2, True)
    player._release_shop_toggle(f2, True)
    assert player._shop_toggle_pending is not None
    assert player._shop_toggle_inflight(NS(captured_at=100.2), False)
    f3 = NS(captured_at=100.3)
    player._release_shop_toggle(f3, True)
    assert not player._shop_toggle_inflight(f3, True)
    player._note_shop_toggle(f3, False)
    t[0] += 1.3
    assert not player._shop_toggle_inflight(NS(captured_at=101.5), True)


def test_shop_refresh_uses_confirmed_slot_even_if_old_name_unreadable(monkeypatch):
    import numpy as np
    player = ws.Player(False, 3)
    player.refresh_pending = True
    player.refresh_before = np.zeros((4, 6), dtype=np.uint8)
    player.refresh_prev = player.refresh_before.copy()
    player.refresh_prev[1] = 255
    player._refresh_previous_names = {}
    card = {"slot":2,"name":"曹操","match_name":"曹操","score":.82,
            "bbox_xyxy_normalized":(.30,.20,.44,.52)}
    f = NS(shop_cards=[card])
    monkeypatch.setattr(player, "shop_price", Mock(return_value=3))
    monkeypatch.setattr(player, "energy_now", Mock(return_value=9))
    monkeypatch.setattr(player, "buy", Mock(return_value=True))
    assert player._buy_verified_target_during_refresh(f, {"曹操"})
    player.buy.assert_called_once_with(f,2,"曹操",3,9)


def test_priority_auction_never_reuses_selected_frame_or_repeats_price(monkeypatch):
    player = ws.Player(False, 1)
    card = {"name":"露娜","slot":4,"centre":(.577,.33),"category":"英雄",
            "bbox_xyxy_normalized":(.52,.18,.64,.48)}
    monkeypatch.setattr(ws, "must_heroes", lambda: ["露娜"])
    monkeypatch.setattr(wa, "load_auction_bid", lambda *a: None)
    monkeypatch.setattr(wa, "read_auction_cards", Mock(return_value=[card]))
    price = Mock(side_effect=[1,1,3,3,4])
    monkeypatch.setattr(wa, "read_bid_price", price)
    select = Mock(return_value=True)
    bid = Mock(return_value=True)
    monkeypatch.setattr(ws.act, "select_auction_card", select)
    monkeypatch.setattr(ws.act, "place_bid", bid)
    def f(time):
        return NS(captured_at=time, view=Image.new("RGB",(240,150)), visual_vote={})
    original = f(1.)
    player.auction_step(original)
    player.auction_step(original)
    assert price.call_count == 0
    for i in range(2, 7):
        player.auction_step(f(float(i)))
    select.assert_called_once()
    assert [call.args[0].captured_at for call in bid.call_args_list] == [2.,4.]
    assert player._auction_target is None


def test_desktop_talent_sends_escape_then_space_and_stops_on_focus_loss(monkeypatch):
    f=frame()
    monkeypatch.setattr(wa,"_ADB_YIELD_ACTIONS",False,raising=False)
    monkeypatch.setattr(wa,"_same_window_owner",lambda a,b:a==b)
    monkeypatch.setattr(wa,"frontmost_app",Mock(side_effect=["game","game","game","other"]))
    send=Mock()
    monkeypatch.setattr(wa,"_mouse_unchecked",send)
    box=f.screen["context_boxes"][0]
    assert wa.press_talent_space(f,box,"game")
    assert [c.args for c in send.call_args_list]==[("keychar",chr(27)),("keychar"," ")]
    with pytest.raises(fg.ActionCancelled):
        wa.press_talent_space(frame(),box,"game")
    assert [c.args for c in send.call_args_list][-1]==("keychar",chr(27))
    assert send.call_count==3


def test_ali_sends_once_if_same_selection_stays_after_click(monkeypatch):
    player=ws.Player(False,2)
    player.execute=True
    mock=Mock(return_value=True)
    monkeypatch.setattr(wa,"press_talent_space",mock)
    monkeypatch.setattr(fg,"verify_roi",Mock(return_value=True))
    now=[100.]
    monkeypatch.setattr(ws,"time",NS(time=lambda:now[0]))
    old=frame(); old.state=ws.STATE_TALENT; old.screen=None
    box=(.2,.4,.4,.55)
    player._arm_talent_space(frame=old,box=box)
    now[0]=100.5
    fresh=frame()
    fresh.state=ws.STATE_TALENT
    fresh.rule=NS(label="天赋选择")
    fresh.screen=None
    fresh.captured_at=100.5
    assert player._apply_talent_space(fresh)
    assert not player._apply_talent_space(fresh)
    mock.assert_called_once_with(fresh,box,player.owner)
