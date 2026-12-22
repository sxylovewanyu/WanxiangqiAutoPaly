from types import SimpleNamespace as NS
from unittest.mock import Mock
from PIL import Image
import pytest

import wanxiangqi_strategy as w
from wanxiangqi.ali_battle_reward import AfterBattle


@pytest.fixture(autouse=True)
def ali_mode(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)


def frame():
    return NS(round=3,state=w.STATE_PREP,screen=None,rule=NS(shop_open=True),
              visual_vote={"board_context":{"confirmed":True}},capture_stamp=100.,
              view=Image.new("RGB",(160,100)))


def card(name,slot):
    return {"slot":slot,"name":name,"kind":"英雄","state":"recognized","price":3,
            "bbox_xyxy_norm":[.2,.1,.3,.3],"title_bbox_xyxy_norm":[.22,.16,.28,.18]}


def bench_hero(name):
    return {"text":name,"catalog_exact":True,"bbox":[.3,.85,.1,.1],
            "match":{"category":"英雄","item":{"name":name}}}


def setup():
    p=w.Player(False,1)
    p._ali_yuanfang_used.update(range(4))
    p.click=Mock(return_value=True)
    p._ali_click_returned_shop_card=Mock(return_value=True)
    state={"state":{"phase":"备战"},"level":1,"energy":12,
           "upgrade":{"kind":"visible","cost_energy":12,"sufficient_energy":True,
                      "bbox_xyxy_norm":[.02,.72,.10,.80]}, "shop":{"state":"closed"}}
    p.ali_battlefield_reader=Mock(side_effect=lambda *_,**__:state)
    return p,state


def test_use_four_before_click_upgrade_and_wait_for_confirmed_level():
    p,state=setup()
    f=frame()
    obs=NS(level=1)
    p._ali_yuanfang_used.remove(3)
    assert p._ali_four_card_progression(f,obs,[]) is None
    p.click.assert_not_called()
    p._ali_yuanfang_used.add(3)
    state["energy"]=11
    assert p._ali_four_card_progression(f,obs,[]) is False
    p.click.assert_not_called()
    state["energy"]=12
    assert p._ali_four_card_progression(f,obs,[]) is True
    assert p.click.call_args.args[2]=="升级"
    f.capture_stamp+=.1
    assert p._ali_four_card_progression(f,obs,[]) is None
    p.click.assert_called_once()
    state.update(level=2)
    obs.level=2
    p.expand_shop=Mock(return_value=True)
    assert p._ali_four_card_progression(f,obs,[]) is True
    p.expand_shop.assert_called_once()


@pytest.mark.parametrize("target",[w.ali.ENGINE,w.ali.CARRY,w.ali.TANK])
def test_two_book_buys_each_requested_target(target):
    p,state=setup()
    f=frame()
    state.update(level=2,shop={"state":"open","slots":[card(target,3)]})
    assert p._ali_four_card_progression(f,NS(level=2),[]) is True
    assert p._ali_click_returned_shop_card.call_args.args[2]==target
    f.capture_stamp+=.1
    assert p._ali_four_card_progression(f,NS(level=2),[]) is None
    p._ali_click_returned_shop_card.assert_called_once()


def test_two_book_uses_free_only_when_no_mandatory_offers():
    p,state=setup()
    f=frame()
    shop={"state":"open","locked":False,"slots":[card(n,i) for i,n in
          enumerate(("姜子牙","曜","李元芳","狂铁"),1)],
          "refresh":{"kind":"free","remaining":1,"cost_energy":0,
                      "bbox_xyxy_norm":[.8,.2,.9,.3]}}
    state.update(level=2,shop=shop)
    owned=[bench_hero(w.ali.ENGINE)]
    assert p._ali_four_card_progression(f,NS(level=2),owned) is True
    p._ali_click_returned_shop_card.assert_not_called()
    p.click.assert_called_once()
    f.capture_stamp+=.1
    shop.update(slots=[card(n,i) for i,n in enumerate(("扁鹊","妲己","李元芳","狂铁"),1)],
                refresh={"kind":"paid","cost_energy":1})
    assert p._ali_four_card_progression(f,NS(level=2),owned) is None
    p.click.assert_called_once()


def test_purchase_is_not_use_and_confirmed_use_is_deduplicated(monkeypatch):
    p=w.Player(False,1)
    p.execute=True
    p._ali_count_known=True
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    monkeypatch.setattr(w.wa,"record_action_result",Mock())
    p._note_ali_purchase({"name":"李元芳","started_at":10.})
    assert len(p._ali_yuanfang_used)==0
    for stamp in (1.,1.,2.,3.,4.):
        p._ali_note_yuanfang_used(stamp,"上阵或合成确认")
    assert len(p._ali_yuanfang_used)==4
    assert p._ali_yuanfang_closed()


def test_fusion_usage_requires_card_consumption_on_later_frame(monkeypatch):
    p=w.Player(False,1)
    p.execute=True
    p.rounds=3
    p.board.heroes["李元芳"]=w.BoardHero("李元芳",1,2)
    p._ali_note_yuanfang_used=Mock()
    p._ali_fusion_pending=(3,100.,1,w.time.monotonic())
    f=frame()
    assert p._ali_follow_confirmed_fusion(f,[])
    f.capture_stamp+=.1
    assert p._ali_follow_confirmed_fusion(f,[bench_hero("李元芳")])
    p._ali_note_yuanfang_used.assert_not_called()
    assert not p._ali_follow_confirmed_fusion(f,[])
    p._ali_note_yuanfang_used.assert_called_once_with(100.,"合成确认")
