from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from PIL import Image
import wanxiangqi_strategy as w

@pytest.mark.parametrize("tier",[1,2,3,4,5])
@pytest.mark.parametrize("energy,can_refresh",[(1,False),(2,False),(3,False),(4,True)])
def test_paid_refresh_preserves_three_energy(monkeypatch,tier,energy,can_refresh):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,tier);p.rounds=5;p.ali_battlefield_reader=Mock()
    p.click=Mock(return_value=True);p.begin_refresh=Mock();p._ali_four_card_progression=Mock(return_value=False)
    p._ready_tail=Mock(return_value=False);p.shop_price=Mock(return_value=3)
    p._equip_point_for_hero=Mock(return_value=None)
    f=NS(view=Image.new("RGB",(160,100)),state=w.STATE_PREP,round=5,capture_stamp=2.)
    o=NS(level=tier,energy=energy,shop_open=True,shop_locked=False,bench_readable=True,shop_cards=[])
    monkeypatch.setattr(w.ali_observation,"heluo_banned",lambda _:False)
    monkeypatch.setattr(w,"frame_refresh_template",lambda _:NS(kind="paid",count=1))
    monkeypatch.setattr(w.wa,"refresh_center",lambda _:(.8,.2))
    p._ali_prep(f,o,[])
    assert any(c.args[2]=="刷新商店" for c in p.click.call_args_list)==can_refresh
