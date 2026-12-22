from types import SimpleNamespace as NS
from unittest.mock import Mock
from PIL import Image
import wanxiangqi_strategy as w

def test_recorded_effect_target_no_blood_bar(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,2)
    p.board.target_cell=Mock(return_value=("盾山",(1,6)))
    p.board.heroes["盾山"]=w.BoardHero("盾山",1,6)
    monkeypatch.setattr(w,"board_heroes",Mock(side_effect=AssertionError("no recheck")))
    monkeypatch.setattr(w.wa,"cell_center",lambda *a:(.6,.4))
    assert p.effect_target({"名称":"复印机","目标":{"品阶":[1,3]}},NS(view=object()))==("盾山",(.6,.4))
    assert p._ali_bounded_hero_drop(NS(view=object()),"盾山",(.6,.4))==(.6,.4)

def test_full_bench_stops_buy_and_refresh(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,3); p.rounds=9; p.ali_battlefield_reader=Mock()
    p.board.heroes["盾山"]=w.BoardHero("盾山",1,6)
    p.buy=Mock(return_value=True); p.click=Mock(return_value=True)
    p._ready_tail=Mock(return_value=True)
    p._ali_try_bench_effect=Mock(return_value=False)
    p._equip_point_for_hero=Mock(return_value=None)
    monkeypatch.setattr(w.ali_observation,"heluo_banned",lambda _:False)
    monkeypatch.setattr(w,"frame_refresh_template",lambda _:NS(kind="paid",count=1))
    p.shop_price=Mock(return_value=3)
    raw=[dict(text="未识别") for _ in range(12)]
    f=NS(view=Image.new("RGB",(160,100)),state=w.STATE_PREP,round=9,capture_stamp=3.,_board_bench_cards=raw)
    o=NS(bench_readable=True,shop_open=True,shop_locked=False,energy=10,level=3,shop_cards=[])
    assert not p._ali_prep(f,o,[])
    p._ali_try_bench_effect.assert_called_once()
    p.buy.assert_not_called();p.click.assert_not_called();p._ready_tail.assert_not_called()
