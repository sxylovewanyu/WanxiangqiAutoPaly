from pathlib import Path

import pytest
from PIL import Image
import wanxiangqi_state_rules as rules
import wanxiangqi_strategy as strategy


@pytest.mark.parametrize("name,expected_x", [
    ("settlement_third_air.png", .5),
    ("settlement_third_single_glyph_air.png", .5),
    ("settlement_third_holdout.png", .5),
    ("settlement_third_wide.png", .385),
    ("settlement_third_dual_air.png", .386),
    ("settlement_third_border_air.png", .374),
    ("settlement_third_text_air.png", .386),
])
def test_rank_three_exit_real_frames(name,expected_x):
    view=Image.open(Path(__file__).with_name(name))
    result=rules.judge(view)
    assert result.label == rules.TOP_THREE_SETTLEMENT
    assert result.rank == "第3名"
    assert result.settlement_confirmed and result.exit_point is not None
    _,state,screen=strategy.read_frame_state(view,result,vote={},foreground_hint=(None,None))
    assert state==strategy.STATE_LOBBY and screen["name"]=="局外·第三名结算"
    assert screen["label"]=="现在退出"
    x,y=screen["click"]
    l,t,r,b=screen["action_bbox"]
    assert abs(x-expected_x)<.025 and .78<y<.89
    assert l<x<r and t<y<b


def test_rank_three_does_not_depend_on_light_wall():
    view=Image.open(Path(__file__).with_name("settlement_third_air.png"))
    # Occlude only stage lights; retain the actual bronze badge and exit.
    view.paste(70,(0,45,190,260))
    result=rules._third_place_settlement(view)
    assert result is not None and result.exit_point is not None


@pytest.mark.parametrize("region", [(230,100,330,225),(205,265,350,310)])
def test_rank_three_requires_badge_and_exit(region):
    view=Image.open(Path(__file__).with_name("settlement_third_air.png"))
    view.paste(30,region)
    assert rules._third_place_settlement(view) is None


def test_reward_limit_not_third_place():
    view=Image.open(Path(__file__).with_name("reward_limit_air.png"))
    assert rules._third_place_settlement(view) is None
    assert rules.judge(view).reward_next_point is not None


@pytest.mark.parametrize("mask", [(240,120,310,220), (151,270,270,299), (272,270,395,299)])
def test_dual_rank_three_requires_medal_and_both_controls(mask):
    view=Image.open(Path(__file__).with_name("settlement_third_border_air.png"))
    view.paste(30, mask)
    assert rules._third_place_settlement(view) is None


def test_rank_three_exit_retries_on_same_confirmed_screen(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    view=Image.open(Path(__file__).with_name("settlement_third_text_air.png"))
    rule=rules.judge(view)
    _,state,screen=strategy.read_frame_state(view,rule,vote={},foreground_hint=(None,None))
    frame=SimpleNamespace(view=view,rule=rule,state=state,screen=screen,rect=(0,0,552,345))
    player=strategy.Player(False,1)
    t=[100.]
    monkeypatch.setattr(strategy.time,"monotonic",lambda:t[0])
    click=Mock(return_value=True)
    monkeypatch.setattr(strategy.act,"click",click)
    for now in (100.,101.,103.,106.,109.):
        t[0]=now
        player.outside_step(frame)
    assert [c.args[2] for c in click.call_args_list]==["现在退出"]*3
    assert all(c.kwargs["target_bbox"]==screen["action_bbox"] for c in click.call_args_list)
