from threading import Event
from time import monotonic, sleep

from wanxiangqi.latest_recognition import LatestRecognition


def wait_for(worker, key, stamp):
    deadline=monotonic()+2
    while monotonic()<deadline:
        value=worker.take(newer_than=stamp,not_after=stamp,key=key)
        if value is not None:
            return value
        sleep(.002)
    raise AssertionError("recognition result not published")


def test_only_latest_pending_and_each_result_once():
    start, release=Event(), Event()
    seen=[]
    def recognize(value):
        seen.append(value)
        if value==1:
            start.set()
            assert release.wait(2)
        return value
    worker=LatestRecognition(recognize)
    key=("prep",1)
    try:
        worker.scene(key)
        worker.submit(1,key,1)
        assert start.wait(2)
        worker.submit(2,key,2)
        worker.submit(3,key,3)
        release.set()
        assert wait_for(worker,key,3)==3
        assert worker.take(newer_than=0,not_after=5,key=key) is None
        assert seen==[1,3]
    finally:
        release.set()
        worker.close()


def test_invalidates_inflight_results_and_rejects_pre_action_frames():
    start, release=Event(), Event()
    def recognize(value):
        if value==1:
            start.set()
            assert release.wait(2)
        return value
    worker=LatestRecognition(recognize)
    prep=("prep",1)
    battle=("battle",1)
    try:
        worker.scene(prep)
        worker.submit(1,prep,1)
        assert start.wait(2)
        worker.scene(battle)
        release.set()
        worker.submit(2,battle,2)
        assert worker.take(newer_than=0,not_after=9,key=prep) is None
        assert worker.take(newer_than=3,not_after=9,key=battle) is None
        assert wait_for(worker,battle,2)==2
    finally:
        release.set()
        worker.close()


def test_strategy_polls_without_reusing_or_falling_back_to_sync(monkeypatch):
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_strategy as ws

    monkeypatch.setattr(ws.wa,"monotonic_shared",lambda: 12.1)
    monkeypatch.setattr(ws.wa,"capture_deadline",lambda: 11.9)
    monkeypatch.setattr(ws.wa,"last_input_stamp",lambda: 12.)
    frame=NS(state=ws.STATE_PREP, round=2, screen=None, rule=NS(shop_open=True),
             view=Image.new("RGB",(32,20)),capture_stamp=12.1)
    recognized=NS(**vars(frame))
    recognized.capture_stamp=12.05
    worker=Mock()
    worker.take.side_effect=[None,recognized,None]
    p=NS(ali_battlefield_reader=None,ali_recognition_worker=worker,level=2,
         _ali_book_goal_met=lambda level:False,_ali_upgrade_sent=None,pending_buys=[],
         prep_step=Mock())
    for _ in range(3):
        ws._dispatch_current_scene(p,frame)
    p.prep_step.assert_called_once_with(recognized)
    assert worker.take.call_args.kwargs["newer_than"]==12.



def test_slow_foreground_can_consume_recent_same_scene_result(monkeypatch):
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_strategy as ws

    monkeypatch.setattr(ws.wa,"monotonic_shared",lambda: 12.25)
    monkeypatch.setattr(ws.wa,"capture_deadline",lambda: 0.)
    monkeypatch.setattr(ws.wa,"last_input_stamp",lambda: 0.)
    frame=NS(state=ws.STATE_PREP,round=7,screen=None,rule=NS(shop_open=True),
             view=Image.new("RGB",(32,20)),capture_stamp=11.8)
    recognized=NS(**vars(frame))
    recognized.capture_stamp=11.1   # 1.15s old, but same scene within 0.70s
    worker=Mock()
    worker.take.side_effect=lambda *,newer_than,not_after,key: (
        recognized if newer_than<=recognized.capture_stamp<=not_after else None)
    p=NS(ali_battlefield_reader=None,ali_recognition_worker=worker,level=2,
         _ali_book_goal_met=lambda level:False,_ali_upgrade_sent=None,pending_buys=[],
         prep_step=Mock())
    ws._dispatch_current_scene(p,frame)
    p.prep_step.assert_called_once_with(recognized)
    frame.capture_stamp=11.9  # 0.80s behind the checked screen: do not reuse it
    ws._dispatch_current_scene(p,frame)
    p.prep_step.assert_called_once()


def test_round_drops_and_jumps_keep_same_mailbox_key_until_confirmed():
    from types import SimpleNamespace as NS
    from PIL import Image
    import wanxiangqi_strategy as ws
    from wanxiangqi.latest_recognition import StableRound

    tracker=StableRound()
    readings=(2,None,1,8,2,3,None,3,3)
    keys=[]
    for raw in readings:
        frame=NS(state=ws.STATE_PREP,screen=None,rule=NS(shop_open=True),
                 round=raw,view=Image.new("RGB",(32,20)))
        ws._ali_worker_stabilize_round(frame,tracker)
        assert frame.raw_round==raw
        keys.append(ws._ali_worker_scene_key(frame))
    assert [key[1] for key in keys]==[2,2,2,2,2,2,2,2,3]
    tracker.reset()
    assert tracker.read(None) is None
    assert tracker.read(1)==1


def test_round_noise_does_not_clear_unconsumed_shop_result():
    from types import SimpleNamespace as NS
    from PIL import Image
    import wanxiangqi_strategy as ws
    from wanxiangqi.latest_recognition import StableRound

    tracker=StableRound()
    frame=NS(state=ws.STATE_PREP,screen=None,rule=NS(shop_open=True),
             round=2,view=Image.new("RGB",(32,20)))
    ws._ali_worker_stabilize_round(frame,tracker)
    key=ws._ali_worker_scene_key(frame)
    worker=LatestRecognition(lambda value:value)
    try:
        worker.scene(key)
        worker.submit(1,key,{"李元芳":"能量不足"})
        frame.round=None
        ws._ali_worker_stabilize_round(frame,tracker)
        worker.scene(ws._ali_worker_scene_key(frame))
        assert wait_for(worker,key,1)=={"李元芳":"能量不足"}
    finally:
        worker.close()
