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
    names = ("弈星", "猪八戒")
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
    assert verifier.score_fresh(samples["猪八戒"].tobytes(),bounds,match) <= cutoff
