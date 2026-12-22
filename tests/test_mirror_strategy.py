from wanxiangqi.mirror_strategy import MirrorStrategy
import pytest

def hero(id, n):
    return dict(id=id, name=n, type="hero", cost_to_play=0, playable=True)

M = dict(id="m", name="镜像", type="mirror", cost_to_play=0, playable=True)
W = dict(id="w", name="万镜", type="wanjing", cost_to_play=0, playable=True)
B = [
    dict(id="a", name="曹操", awake=False, copies_to_awake=2),
    dict(id="b", name="小乔", awake=False, copies_to_awake=1),
    dict(id="c", name="甄姬", awake=False, copies_to_awake=2),
]
H = [hero("z","甄姬"), hero("x","小乔"), M]

def frame(fid=1, **kw):
    return dict(dict(mode="training", phase="prep", chessmaster="镜", match_id="test",
                     round=8, frame_id=fid, seconds_left=30, board=B, hand=H,
                     board_capacity=6, hand_free_slots=4, popup=None, mirror_progress=3,
                     energy=15, reserve_energy=4, shop_open=True, shop_locked=False,
                     shop_tier=4, shop=[], refresh_cost=1, confirmed_pending_deploy=1), **kw)

def ack(action, **kw):
    return dict(action_id=action["action_id"],ok=True,**kw)

@pytest.mark.parametrize("kw", [
    {"mode":"ranked"}, {"mode":None}, {"chessmaster":"阿离"}, {"board":None},
    {"hand":None}, {"energy":None}, {"seconds_left":None}, {"popup":False},
])
def test_unknown_and_mode(kw):
    assert MirrorStrategy().step(frame(**kw))["action"] == "hold"

def test_single_group_and_distinct_copy():
    s=MirrorStrategy()
    a=s.step(frame())
    assert (a["action"],a["card"],a["launch"])==("play_original","甄姬","full")
    assert s.step(frame())["action"]=="hold"
    assert s.step(frame(2))["action"]=="wait_for_new_frame"
    b=s.step(frame(3, hand=[H[1],M], last_hero_played="甄姬",verified_event=ack(a,hero_played="甄姬")))
    assert b["action"]=="play_mirror"
    c=s.step(frame(4, hand=[H[1],hero("cl","甄姬")],last_hero_played="甄姬",
                   verified_event=ack(b,mirror_result="card_created",copied_hero="甄姬",copy_id="cl")))
    assert (c["action"],c["target_id"])==("play_copy","cl")
    d=s.step(frame(5,hand=[H[1]],verified_event=ack(c,hero_played="甄姬"),seconds_left=6))
    assert d["action"]=="hold"

def test_popup_before_mirror():
    s=MirrorStrategy()
    a=s.step(frame())
    b=s.step(frame(2,last_hero_played="甄姬",verified_event=ack(a,hero_played="甄姬"),
                   popup={"kind":"hero_choice","options":[{"id":"t","name":"小乔","known_effect":True,
                                                        "actionable":True,"completes_awakening":True}]}))
    assert b["action"]=="choose_hero_offer"
    c=s.step(frame(3,last_hero_played="甄姬",verified_event=ack(b)))
    assert c["action"]=="play_mirror"

def test_other_hero_interposed():
    s=MirrorStrategy()
    a=s.step(frame())
    b=s.step(frame(2,last_hero_played="曹操",verified_event=ack(a,hero_played="甄姬")))
    assert b["action"]=="hold"
    assert s.step(frame(3))["action"]=="hold"

def test_early_open_and_upgrade():
    s=MirrorStrategy()
    assert s.step(frame(round=1,shop_tier=1,board=[],hand=[hero("y","弈星")]))["action"]=="deploy"
    assert s.step(frame(2,round=3,shop_tier=3,upgrade_cost=5))["action"]=="upgrade"

def test_confirmed_core_buy_without_overspend():
    c={"slot":2,"name":"甄姬","price":4,"available":True}
    state=frame(round=5,hand=[],board=B[:2],shop=[c])
    a=MirrorStrategy().step(state)
    assert (a["action"],a["target_id"])==("buy","shop:2")
    assert MirrorStrategy().step(dict(state,energy=6))["action"]=="hold"

def test_refresh_only_when_allowed():
    f=frame(round=7,board=B[:2],hand=[],mirror_progress=0)
    assert MirrorStrategy().step(f)["action"]=="refresh"
    for changes in (dict(seconds_left=6),dict(shop_locked=True),dict(reserve_energy=None),dict(shop_tier=3)):
        assert MirrorStrategy().step(dict(f,**changes))["action"]!="refresh"

def test_wanjing_needs_actual_card_and_space():
    board=B+[{"id":"d","name":"阿轲"}]
    f=frame(board=board,hand=[W],mirror_progress=0)
    assert MirrorStrategy().step(f)["action"]=="play_wanjing"
    assert MirrorStrategy().step(dict(f,hand_free_slots=3))["action"]!="play_wanjing"
    assert MirrorStrategy().step(dict(f,hand=[],mirror_progress=4))["action"]!="play_wanjing"
    assert MirrorStrategy().step(dict(f,hand=[dict(W,type="shop_copy")]))["action"]!="play_wanjing"

def test_late_suggestion_needs_current_proof():
    dest={"safe":True,"frame_id":1,"target_id":"a","row":4,"col":2}
    f=frame(round=13,seconds_left=6,verified_position_target=dest,enemy_carry_side="left")
    assert MirrorStrategy().step(f)["action"]=="reposition"
    assert MirrorStrategy().step(dict(f,enemy_carry_side=None))["action"]=="hold"
    assert MirrorStrategy().step(dict(f,frame_id=2))["action"]=="hold"

def test_resolved_mirror_and_wanjing_no_fake_copy():
    s=MirrorStrategy()
    a=s.step(frame())
    b=s.step(frame(2,last_hero_played="甄姬",hand=[M],verified_event=ack(a,hero_played="甄姬")))
    c=s.step(frame(3,board=B+[{"id":"d","name":"阿轲"}],hand=[W],mirror_progress=0,
                   verified_event=ack(b,mirror_result="resolved",copied_hero="甄姬")))
    assert c["action"]=="play_wanjing"

def test_round_transition_discards_old_pending():
    s=MirrorStrategy()
    s.step(frame())
    assert s.step(frame(2,phase="battle"))["action"]=="hold"
    assert s.step(frame(3,round=9,seconds_left=3))["action"]=="hold"

def test_auction_is_advice_and_budget_checked():
    opts=[{"id":"p","name":"小乔","role":"find_core","known_effect":True,"actionable":True,
           "approved_bid_target":True,"price":4}]
    f=frame(phase="auction",offers=opts)
    assert MirrorStrategy().step(f)["action"]=="recommend_bid"
    assert MirrorStrategy().step(dict(f,energy=7))["action"]=="review"
