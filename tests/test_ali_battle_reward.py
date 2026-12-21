from types import SimpleNamespace as NS
from unittest.mock import Mock

from PIL import Image
import pytest
import wanxiangqi_strategy as w
from wanxiangqi.ali_battle_reward import AfterBattle, heroes


def card(name, *, slot=1, category="hero"):
    return {"name":name,"slot":slot,"category":category,"kind":"英雄","state":"recognized",
            "bbox_xyxy_norm":[.3,.85,.45,1.], "price":3}


def bench(*cards):
    return {"state":"confirmed","slot_count":len(cards),"slots":list(cards)}


def armed(*old):
    task=AfterBattle(1,10.)
    task.sample(heroes(bench(*old)),10.)
    return task


@pytest.mark.parametrize("new", [
    (card("暃"),),
    (card("桑启"),card("暃"),card("赵云")),
    (card("桑启"),card("桑启")),
])
def test_uncertain_inventory_changes_are_not_a_reward_target(new):
    task=armed(card("桑启"))
    assert task.identify(heroes(bench(*new)),20.) is None
    assert task.stage=="end"


def test_single_clear_prep_frame_is_enough():
    task=armed(card("桑启"))
    count=heroes(bench(card("桑启"),card("赵云")))
    assert task.identify(count,20.)=="赵云"
    assert task.stage=="deploy"


def test_missing_or_unreadable_hero_does_not_trigger_action():
    task=armed(card("桑启"))
    unknown=card(None)
    assert heroes(bench(unknown)) is None
    assert task.identify(None,20.) is None
    assert task.identify(heroes(bench(card("桑启"))),22.) is None
    assert task.stage=="end"


def test_deploy_confirmation_precedes_shop_and_only_buy_counts(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    monkeypatch.setattr(w.wa,"record_action_result",Mock())
    monkeypatch.setattr(w.wa,"hand_click_y",lambda _: .93)
    monkeypatch.setattr(w,"frame_population",lambda _: (1,2))
    p=w.Player(False,1)
    p.execute=True
    p._ali_count_known=True
    p.rounds=2
    p._ali_after_battle=armed()
    p.deploy_hero=Mock(return_value=True)
    p.expand_shop=Mock(return_value=True)
    p._ali_click_returned_shop_card=Mock(return_value=True)
    p._settle_deploy_watch=Mock()
    p._settle_ali_deploy=Mock()
    key=("赵云",(1,2))
    def send(*args,**kwargs):
        p.watch_deploy[key]=object()
        return True
    p.deploy_hero.side_effect=send
    current={"bench":bench(card("赵云")),"state":{"phase":"备战"},"energy":6,
             "shop":{"state":"open","slots":[card("李元芳")]}}
    p.ali_battlefield_reader=Mock(side_effect=lambda *_, **__: current)
    view=Image.new("RGB",(160,100))
    f=NS(round=2,state=w.STATE_PREP,screen=None,rule=NS(shop_open=True),
         visual_vote={"board_context":{"confirmed":True}},view=view,capture_stamp=20.)
    assert p._ali_reward_prep(f)
    p.deploy_hero.assert_called_once()
    assert p.deploy_hero.call_args.args[2]=="赵云"
    # The following frame may trade immediately while placement is still awaiting proof.
    assert p._ali_after_battle.stage=="shop" and key in p.watch_deploy
    assert p.ali_battlefield_reader.call_args.kwargs["include_shop"] is False
    current["shop"]={"state":"closed"}
    f.capture_stamp=20.2
    assert p._ali_reward_prep(f)
    p.expand_shop.assert_called_once()
    p._ali_click_returned_shop_card.assert_not_called()
    current["shop"]={"state":"open","slots":[card("李元芳")]}
    current["bench"]=bench()
    f.capture_stamp=20.3
    assert p._ali_reward_prep(f)
    p._ali_click_returned_shop_card.assert_called_once()
    assert not p._ali_counted_purchases
    current["bench"]=bench(card("李元芳"))
    f.capture_stamp=20.6
    assert p._ali_reward_prep(f)
    assert len(p._ali_counted_purchases)==1
    assert p._ali_after_battle.stage=="end"
    assert not p._ali_reward_prep(f)


def test_auction_breaks_the_old_reward_observation(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=Mock()
    p._ali_after_battle=armed()
    frame=NS(state=w.STATE_AUCTION,view=object())
    w._dispatch_current_scene(p,frame)
    p.auction_step.assert_called_once_with(frame)
    assert p._ali_after_battle is None


def test_only_free_refresh_and_recheck_new_stock_before_buying(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,1)
    p._ali_count_known=True
    p._ali_after_battle=AfterBattle(1,10.,stage="shop")
    p.click=Mock(return_value=True)
    p._ali_click_returned_shop_card=Mock(return_value=True)
    first=[card(n,slot=i) for i,n in enumerate(("桑启","暃","曜","狂铁"),1)]
    second=[card(n,slot=i) for i,n in enumerate(("桑启","妲己","曜","霸主"),1)]
    third=[card(n,slot=i) for i,n in enumerate(("桑启","李元芳","曜","霸主"),1)]
    shop={"state":"open","locked":False,"slots":first,
          "refresh":{"kind":"free","remaining":2,"cost_energy":0,
                     "bbox_xyxy_norm":[.8,.2,.9,.3]}}
    data={"state":{"phase":"备战"},"shop":shop,"bench":bench(),"energy":6}
    p.ali_battlefield_reader=lambda *_,**__:data
    f=NS(round=2,state=w.STATE_PREP,screen=None,rule=NS(shop_open=True),
         visual_vote={"board_context":{"confirmed":True}},view=Image.new("RGB",(160,100)),
         capture_stamp=20.)
    assert p._ali_reward_prep(f)
    p.click.assert_called_once()
    assert p.click.call_args.args[2]=="刷新商店"
    f.capture_stamp=20.1
    shop["refresh"]["remaining"]=1
    assert p._ali_reward_prep(f)
    p.click.assert_called_once()  # old cards still on screen
    shop["slots"]=second
    f.capture_stamp=20.2
    assert p._ali_reward_prep(f)
    assert p.click.call_count==2
    shop.update(slots=third,refresh={"kind":"paid","cost_energy":1})
    f.capture_stamp=20.3
    assert p._ali_reward_prep(f)
    p._ali_click_returned_shop_card.assert_called_once()
    assert p._ali_click_returned_shop_card.call_args.args[2]=="李元芳"
    assert p._ali_after_battle.stage=="buy_wait"
    assert p.click.call_count==2


@pytest.mark.parametrize("kind,remaining,lock",[
    ("paid",None,False),("free",0,False),("free",2,True),("temporary",2,False),
])
def test_reward_hunt_does_not_refresh_when_not_confirmed_free(kind,remaining,lock):
    p=w.Player(False,1)
    p._ali_count_known=True
    p._ali_after_battle=AfterBattle(1,10.,stage="shop")
    p.click=Mock()
    data={"state":{"phase":"备战"},"bench":bench(),"shop":{"state":"open","locked":lock,
          "slots":[card(name,slot=i) for i,name in enumerate(("桑启","曜","暃","狂铁"),1)],
          "refresh":{"kind":kind,"cost_energy":1 if kind=="paid" else 0,"remaining":remaining,
                     "bbox_xyxy_norm":[.8,.2,.9,.3]}}, "energy":6}
    p.ali_battlefield_reader=lambda *_,**__:data
    f=NS(round=2,state=w.STATE_PREP,screen=None,rule=NS(shop_open=True),
         visual_vote={"board_context":{"confirmed":True}},view=Image.new("RGB",(160,100)),
         capture_stamp=20.)
    assert p._ali_reward_prep(f)
    assert p._ali_after_battle.stage=="end"
    p.click.assert_not_called()
