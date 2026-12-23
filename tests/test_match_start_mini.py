from pathlib import Path
from PIL import Image
import numpy as np
import wanxiangqi_state_rules as rules
import wanxiangqi_strategy as strategy


def test_real_mini_ranked_room_start_click():
    view = Image.open(Path(__file__).with_name("match_start_mini.png"))
    result = rules.judge(view)
    assert result.label == "局外-开始匹配"
    assert result.match_start_point is not None
    _, state, screen = strategy.read_frame_state(view,result,vote={},foreground_hint=(None,None))
    assert state == strategy.STATE_LOBBY and screen["label"] == "开始匹配"
    x,y = screen["click"]
    l,t,r,b = screen["action_bbox"]
    assert .84 < x < .90 and .87 < y < .93
    assert l < x < r and t < y < b


def test_mini_start_variant_requires_ranked_header_and_button():
    src=Image.open(Path(__file__).with_name("match_start_mini.png"))
    for region in ((242,6,309,21),(427,296,529,324)):
        view=src.copy(); view.paste((81,80,92),region)
        gray=np.asarray(view.convert("L"),dtype=np.int16)
        title,_=rules._settlement_anchor(gray,rules._MATCH_ROOM_TITLE_ALT)
        btn=rules._scene_button_point(gray,rules._MATCH_START_ALT,.82)
        assert not (title>=.82 and btn is not None)



def test_start_match_retries_only_confirmed_start_and_waits_when_queued(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    view=Image.open(Path(__file__).with_name("match_start_mini.png"))
    rule=rules.judge(view)
    _,state,screen=strategy.read_frame_state(view,rule,vote={},foreground_hint=(None,None))
    start=SimpleNamespace(view=view,rule=rule,state=state,screen=screen,rect=(0,0,552,345))
    waiting=SimpleNamespace(view=view,rule=SimpleNamespace(label="局外-匹配中", match_start_point=None),
                            state=state,screen={"name":"局外·正在匹配","state":state},rect=start.rect)
    p=strategy.Player(False,1)
    now=[100.]
    monkeypatch.setattr(strategy.time,"monotonic",lambda:now[0])
    click=Mock(return_value=True)
    monkeypatch.setattr(strategy.act,"click",click)
    for t in (100.,101.,103.,104.,106.,109.,112.):
        now[0]=t
        p.outside_step(start)
    assert [c.args[2] for c in click.call_args_list]==["开始匹配"]*5
    now[0]=115.
    p.outside_step(waiting)
    assert click.call_count==5
    now[0]=119.
    p.outside_step(waiting)
    assert click.call_count==5
    # Match cancelled / returned to room: a fresh Start is allowed again.
    p.outside_step(start)
    assert click.call_count==6
