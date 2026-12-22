from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from PIL import Image
import wanxiangqi_state_rules as rules
import wanxiangqi_strategy as strategy


def test_real_mini_ranking_buttons():
    view=Image.open(Path(__file__).with_name("ranking_replay_mini.png"))
    result=rules.judge(view)
    assert result.label=="局外-结算-名次一览"
    assert result.replay_point and result.replay_home_point
    _,state,screen=strategy.read_frame_state(view,result,vote={},foreground_hint=(None,None))
    assert state==strategy.STATE_LOBBY and screen["label"]=="再来一局"
    assert .85<screen["click"][0]<.89 and .92<screen["click"][1]<.96
    assert screen["action_bbox"]==result.replay_point.bbox


def test_confirmed_replay_retries_same_frame_then_uses_visible_home(monkeypatch):
    view=Image.open(Path(__file__).with_name("ranking_replay_mini.png"))
    rule=rules.judge(view)
    _,state,screen=strategy.read_frame_state(view,rule,vote={},foreground_hint=(None,None))
    frame=SimpleNamespace(view=view,rule=rule,state=state,screen=screen,rect=(0,0,552,345))
    player=strategy.Player(False,1)
    times=[100.0]
    monkeypatch.setattr(strategy.time,"monotonic",lambda:times[0])
    click=Mock(return_value=True); monkeypatch.setattr(strategy.act,"click",click)
    player.outside_step(frame);times[0]=101.0;player.outside_step(frame)
    assert click.call_count==1
    times[0]=103;player.outside_step(frame)
    times[0]=106;player.outside_step(frame)
    times[0]=109;player.outside_step(frame)
    assert [c.args[2] for c in click.call_args_list]==["再来一局","再来一局","返回大厅"]
    assert click.call_args_list[-1].kwargs["target_bbox"]==rule.replay_home_point.bbox


def test_ranking_generic_fallback_is_not_a_confirmed_button(monkeypatch):
    view=Image.open(Path(__file__).with_name("ranking_replay_mini.png"))
    rule=rules.judge(view); rule.replay_point=None
    frame=SimpleNamespace(view=view,rule=rule,state=strategy.STATE_LOBBY,
        screen={"name":"局外·名次一览","label":"再来一局","click":(.88,.93),"action_bbox":(.80,.87,.98,.98)},rect=(0,0,552,345))
    player=strategy.Player(False,1); click=Mock(return_value=True); monkeypatch.setattr(strategy.act,"click",click)
    player.outside_step(frame); click.assert_not_called()
