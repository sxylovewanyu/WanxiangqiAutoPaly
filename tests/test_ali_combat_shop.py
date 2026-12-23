from collections import Counter
from types import SimpleNamespace as NS
from unittest.mock import Mock
from PIL import Image
import pytest
import wanxiangqi_strategy as w
from wanxiangqi.ali_battle_reward import AfterBattle


def row(name,slot=1):
    return dict(slot=slot,name=name,match_name=name,kind="英雄",score=.95,bbox=[.15+.14*slot,.04,.11,.3])


def bench(name):
    return dict(text=name,match={"category":"英雄","item":{"name":name}},catalog_exact=True,bbox=[.2,.85,.09,.12])


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    monkeypatch.setattr(w.wa,"monotonic_shared",lambda:10.2)
    monkeypatch.setattr(w.wa,"capture_deadline",lambda:0.)
    monkeypatch.setattr(w.wa,"last_input_stamp",lambda:0.)
    p=w.Player(False,2); p.rounds=5; p._ali_count_known=True
    p.ali_battlefield_reader=Mock()
    p.expand_shop=Mock(return_value=True); p.buy=Mock(return_value=True)
    p.click=Mock(return_value=True); p.begin_refresh=Mock(); p.shop_settled=Mock(return_value=True)
    p._ali_purchase_pair=Mock(return_value=True)
    p._ali_prep=Mock(side_effect=AssertionError("combat must never invoke prep"))
    p._ali_observe_battle=Mock()
    f=NS(view=Image.new("RGB",(1104,690)),state=w.STATE_BATTLE,screen=None,round=5,capture_stamp=10.,
         visual_vote={"ali_hud_verified":True,"combat_shop_verified":True},rule=NS(shop_open=True),
         _ali_direct_board=True,_ali_seen_shop_prices={1:3,2:3})
    def data(rows=(),energy=6,opened=True,locked=False,cards=(),readable=True):
        f.board_data=w.BoardFrameData(w.STATE_BATTLE,5,tuple(cards),readable,opened,tuple(rows),locked,energy,2)
        f._board_energy=energy
        f._board_bench_cards=list(cards)
        return f
    return p,f,data


def test_combat_priority_buy_fresh_frame_without_prep(live):
    p,f,data=live; data([row("盾山"),row("公孙离",2)])
    w._dispatch_current_scene(p,f)
    assert p._ali_purchase_pair.call_args.args[1]["name"]=="公孙离"
    p._ali_prep.assert_not_called()
    p.click.assert_not_called()


def test_combat_closed_shop_toggles_only_once_and_stale_abstains(live,monkeypatch):
    p,f,data=live; data(opened=False)
    assert p._ali_combat_shop(f)
    p.expand_shop.assert_called_once_with(f)
    p._shop_toggle_pending=(True,9.,0.)
    f.captured_at=10.
    assert p._ali_combat_shop(f)
    p.expand_shop.assert_called_once()
    monkeypatch.setattr(w.wa,"last_input_stamp",lambda:10.1)
    assert not p._ali_combat_shop(f)
    p.expand_shop.assert_called_once()


@pytest.mark.parametrize("energy,locked,kind,count,expected",[(3,False,"paid",1,False),(4,False,"paid",1,True),
    (3,False,"free",1,False),(4,False,"free",1,True),(6,True,"free",1,False),(6,None,"free",1,False)])
def test_combat_refresh_preserves_existing_tier2_budget(live,monkeypatch,energy,locked,kind,count,expected):
    p,f,data=live; data([row("曜")],energy=energy,locked=locked)
    monkeypatch.setattr(w,"frame_refresh_template",lambda _:NS(kind=kind,count=count))
    assert p._ali_combat_shop(f) is expected
    assert p.click.called is expected
    if expected: assert p.click.call_args.args[2]=="刷新商店"


def test_combat_reward_baseline_counts_confirmed_purchase_not_reward(live):
    p,f,data=live; data([row("盾山")],cards=[bench("盾山"),bench("赵云")]); p._ali_after_battle=AfterBattle(5,9.,baseline=Counter(),combat_pending=1)
    receipt={"name":"盾山","combat_purchase":True,"energy":6,"price":3,"_ali_confirmed":True}
    p.pending_buys=[receipt]
    p.settle_pending_buy=Mock(side_effect=lambda *a:p.pending_buys.clear())
    p._ali_combat_shop(f)
    assert p._ali_after_battle.baseline==Counter({"盾山":1})
    assert p._ali_after_battle.combat_pending==0
    assert p._ali_after_battle.identify(Counter({"盾山":1,"赵云":1}),11.)=="赵云"


def test_combat_unconfirmed_bench_space_prevents_buy(live):
    p,f,data=live; data([row("公孙离")],readable=False)
    assert not p._ali_combat_shop(f)
    p._ali_purchase_pair.assert_not_called()
