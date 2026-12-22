from pathlib import Path
from PIL import Image
import wanxiangqi_state_rules as rules
import wanxiangqi_strategy as strategy


def test_fifth_place_mini_returns_actual_left_exit():
    v=Image.open(Path(__file__).with_name("settlement_fifth_mini.png"))
    rule=rules.judge(v)
    assert rule.settlement_confirmed
    assert rule.exit_point[0] < rule.watch_point[0]
    _,state,screen=strategy.read_frame_state(v,rule,vote={},foreground_hint=(None,None))
    assert state==strategy.STATE_LOBBY and screen["label"]=="现在退出"
    x,y=screen["click"]
    assert .36 < x < .40 and .81 < y < .86
    assert screen["action_bbox"]==rule.exit_point.bbox


def test_fifth_place_mini_requires_both_controls():
    v=Image.open(Path(__file__).with_name("settlement_fifth_mini.png"))
    for box in ((190,353,357,400),(359,353,530,400)):
        frame=v.copy(); frame.paste((30,40,50),box)
        assert rules.paired_settlement(frame) is None
