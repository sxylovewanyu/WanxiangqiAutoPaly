import pytest
from types import SimpleNamespace as NS
from unittest.mock import Mock
from PIL import Image
import wanxiangqi_strategy as w

@pytest.mark.parametrize("wait", ["backoff","click_failed","pending_buy","unknown_refresh"])
def test_temporary_wait_not_ready(monkeypatch,wait):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,2); p.rounds=8
    p.ali_battlefield_reader=Mock()
    p.board.heroes["桑启"]=w.BoardHero("桑启",1,6)
    p._ready_tail=Mock(return_value=True)
    p.shop_price=Mock(return_value=3)
    p._equip_point_for_hero=Mock(return_value=None)
    p.begin_refresh=Mock()
    p.click=Mock(return_value=False)
    p._blocked=lambda name: wait=="backoff" and name=="刷新验帧退避"
    frame=NS(view=Image.new("RGB",(160,100)),state=w.STATE_PREP,round=8,capture_stamp=3.)
    o=NS(bench_readable=True,shop_open=True,shop_locked=False,energy=27,level=2,
        shop_cards=[dict(slot=i,name=n,match_name=n,score=.95,bbox=[.2,.2,.1,.2])
                    for i,n in enumerate(("弈星","苏烈","李元芳","王昭君"),1)])
    monkeypatch.setattr(w.ali_observation,"heluo_banned",lambda _:False)
    monkeypatch.setattr(w,"frame_refresh_template",lambda _:None if wait=="unknown_refresh" else NS(kind="paid",count=1))
    if wait=="pending_buy":
        p.pending_buys=[{"name":"公孙离","energy":30,"price":3}]
        p.settle_pending_buy=Mock(return_value=False)
    p._ali_prep(frame,o,[])
    p._ready_tail.assert_not_called()

def test_level_six_true_stop_can_ready(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,6); p.rounds=8
    p.ali_battlefield_reader=Mock()
    p.board.heroes["桑启"]=w.BoardHero("桑启",1,6)
    p._ready_tail=Mock(return_value=True); p.shop_price=Mock(return_value=3)
    p._equip_point_for_hero=Mock(return_value=None)
    frame=NS(view=Image.new("RGB",(160,100)),state=w.STATE_PREP,round=8,capture_stamp=3.)
    o=NS(bench_readable=True,shop_open=True,shop_locked=False,energy=27,level=6,shop_cards=[])
    monkeypatch.setattr(w.ali_observation,"heluo_banned",lambda _:False)
    assert p._ali_prep(frame,o,[])
    p._ready_tail.assert_called_once()
