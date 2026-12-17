import importlib
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace

from PIL import Image
import pytest

from wanxiangqi.latest_frame import Captured, FramePending, LatestFramePump


def poll(condition, timeout=1.5):
    until=monotonic()+timeout
    while monotonic()<until:
        if condition():
            return
        sleep(.005)
    raise AssertionError("producer did not reach expected state")


def test_empty_consumer_does_not_wait_for_slow_capture():
    entered,release=Event(),Event()
    def acquire():
        entered.set()
        release.wait(1.)
        return Captured(Image.new("RGB",(2,2)),4.)
    pump=LatestFramePump(acquire,clock=lambda:4.)
    pump.start()
    try:
        assert entered.wait(.5)
        before=monotonic()
        with pytest.raises(FramePending):
            pump.take()
        assert monotonic()-before < .080
        release.set()
        poll(lambda:pump.published==1)
        assert pump.take().stamp==4.
        with pytest.raises(FramePending):
            pump.take()
    finally:
        release.set()
        assert pump.close()


def test_latest_overwrites_and_post_action_floor_discards_previous_frame():
    clock=[10.]
    sent=[9.,9.5,10.]
    def acquire():
        return Captured(Image.new("RGB",(1,1)),sent.pop(0)) if sent else None
    pump=LatestFramePump(acquire,clock=lambda:clock[0],interval=.005)
    pump.start()
    try:
        poll(lambda:pump.published==3)
        assert pump.replaced==2
        with pytest.raises(FramePending):
            pump.take(not_before=10.05)
        clock[0]=10.075
        sent.append(10.075)
        poll(lambda:pump.published==4)
        assert pump.take(not_before=10.05).stamp==10.075
        clock[0]=10.1
        sent.append(10.08)
        poll(lambda:pump.published==5)
        clock[0]=11.6
        with pytest.raises(FramePending):
            pump.take()
    finally:
        assert pump.close()


def test_capture_failure_discards_slot_and_recovery_does_not_reuse_old_stamp():
    sent=[Captured(Image.new("RGB",(1,1)),1.),OSError("foreground changed")]
    notes=[]
    def acquire():
        if not sent:
            return None
        a=sent.pop(0)
        if isinstance(a,Exception):
            raise a
        return a
    pump=LatestFramePump(acquire,clock=lambda:1.2,interval=.003,logger=notes.append)
    pump.start()
    try:
        poll(lambda:bool(notes))
        with pytest.raises(FramePending):
            pump.take()
        sent.append(Captured(Image.new("RGB",(1,1)),1.1))
        poll(lambda:pump.published==2)
        assert pump.take().stamp==1.1
    finally:
        assert pump.close()


def test_consumer_frame_uses_queue_not_capture_file(monkeypatch,tmp_path):
    import wanxiangqi_strategy as ws
    import wanxiangqi_actions as wa
    im=Image.new("RGB",(2206,1380),(42,57,87))
    due=[]
    def take(floor):
        due.append(floor)
        return Captured(im,999.)
    monkeypatch.setattr(ws,"_take_live_frame",take)
    monkeypatch.setattr(wa,"capture_deadline",lambda:998.9)
    monkeypatch.setattr(wa,"monotonic_shared",lambda:999.05)
    monkeypatch.setattr(wa,"_capture",lambda *a,**k:pytest.fail("blocking capture called"))
    monkeypatch.setattr(wa,"new_capture_path",lambda:tmp_path/"materialized.png")
    monkeypatch.setattr(wa,"note_frame_geometry",lambda *a:None)
    monkeypatch.setattr(wa,"note_frame_view",lambda image:None)
    monkeypatch.setattr(wa,"adopt_queued_capture",lambda stamp:None)
    monkeypatch.setattr(ws,"live_foreground",lambda *a:(None,None))
    monkeypatch.setattr(ws.state_rules,"judge",lambda *a:None)
    monkeypatch.setattr(ws.scene_bridge,"read_votes",lambda *a:{})
    monkeypatch.setattr(ws.action_regions,"publish_scene",lambda *a,**k:None)
    monkeypatch.setattr(ws,"read_frame_state",lambda *a,**k:(1,"未识别",None))
    f=ws.Frame(False)
    assert f.view is im and due==[998.9] and f._path is None
    assert f.path.is_file()
    with Image.open(f.path) as png:
        assert png.getpixel((10,12))==(42,57,87)
