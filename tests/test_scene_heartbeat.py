from threading import Event, Thread
from types import SimpleNamespace as NS
from unittest.mock import Mock

from PIL import Image
import pytest
import wanxiangqi_strategy as w
from wanxiangqi.scene_heartbeat import Scene, SceneHeartbeat, compatible, signature


def known(state=w.STATE_PREP, *, screen=None):
    return Scene(8, state, screen, NS(shop_open=True),
                 {"board_context": {"confirmed": True}})


@pytest.fixture
def hb():
    clock = [100.]
    classify = Mock(return_value=known())
    worker = SceneHeartbeat(classify, w._heartbeat_board, interval=60., clock=lambda:clock[0],
                            log=Mock())
    try:
        yield worker, clock, classify
    finally:
        worker.close()


def picture(colour):
    return Image.new("RGB", (540, 338), colour)


def test_latest_only_classification_does_not_block_caller(hb):
    svc, clock, classify = hb
    img = picture("black")
    svc.seed(img, 100., known())
    clock[0] = 100.4
    assert svc.observe(img, 100.2)[0] == "cached"
    assert svc.observe(img, 100.4)[0] == "cached"
    classify.assert_not_called()
    svc._tick()
    classify.assert_not_called()
    changed = picture("white")
    clock[0] = 100.6
    assert svc.observe(changed, 100.5) == ("hold", None)
    assert svc.observe(changed, 100.6) == ("hold", None)
    svc._tick()
    classify.assert_called_once()
    assert svc._result.captured_at == 100.6
    assert svc.observe(changed, 100.6)[0] == "cached"
    svc._tick()
    classify.assert_called_once()


def test_modal_holds_current_frame_and_discards_background_targets(hb):
    svc, clock, classify = hb
    board, overlay = picture("black"), picture("white")
    svc.seed(board, 100., known())
    classify.return_value = known(w.STATE_TALENT, screen={"click":(.2,.3)})
    clock[0] = 100.4
    assert svc.observe(overlay, 100.4) == ("hold", None)
    svc._tick()
    assert svc.observe(overlay, 100.4) == ("sync", None)


def test_unchanged_scene_does_not_expire_but_older_frame_does_not_route(hb):
    svc, clock, classify = hb
    img = picture("black")
    svc.seed(img, 100., known())
    assert svc.observe(img, 99.) == ("hold", None)
    clock[0] = 103.5
    assert svc.observe(img, 103.5)[0] == "cached"
    svc._tick()
    classify.assert_not_called()


def test_explicit_marker_signal_requests_recognition_on_same_image(hb):
    svc, clock, classify = hb
    img = picture("black")
    svc.seed(img, 100., known())
    clock[0] = 100.2
    svc.signal_change(img, 100.2)
    assert svc.observe(img, 100.2) == ("hold", None)
    classify.return_value = known(w.STATE_BATTLE)
    svc._tick()
    assert svc.observe(img, 100.2)[1].state == w.STATE_BATTLE


def test_small_card_update_is_not_a_scene_restart_but_shop_toggle_is():
    img = picture("black")
    card = img.copy()
    card.paste("white",(201,50,236,81))
    shop = img.copy()
    shop.paste("white",(407,18,444,41))
    assert compatible(signature(img),signature(card))
    assert not compatible(signature(img),signature(shop))


def test_frame_reuses_only_board_state_and_vetoes_new_battle_stats(monkeypatch):
    img = picture("black")
    calls = Mock(return_value=known())
    monkeypatch.setattr(w, "_read_scene", calls)
    monkeypatch.setattr(w, "_take_live_frame", lambda *a:NS(view=img,stamp=100.))
    monkeypatch.setattr(w.wa, "note_frame_view", Mock())
    monkeypatch.setattr(w.wa, "note_frame_geometry", Mock())
    monkeypatch.setattr(w.wa, "adopt_queued_capture", Mock())
    monkeypatch.setattr(w.wa, "monotonic_shared", lambda:100.)
    monkeypatch.setattr(w.action_regions,"publish_scene", Mock())
    snap = known()
    snap.rule.watch_point = (.2,.4)
    heart = NS(observe=lambda *a:("cached",snap), signal_change=Mock())
    stats = Mock(side_effect=[False,True])
    monkeypatch.setattr(w.state_rules,"battle_stats_visible",stats)
    f = w.Frame(True,heartbeat=heart)
    assert f.state == w.STATE_PREP and f.round == 8 and f.screen is None
    assert not hasattr(f.rule,"watch_point")
    assert w.Frame(True,heartbeat=heart).scene_hold
    heart.signal_change.assert_called_once_with(img, 100.)
    calls.assert_not_called()


def test_classifier_can_stall_without_holding_main_thread():
    entered, release, returned = Event(), Event(), Event()
    def classify(_):
        entered.set()
        release.wait(2.)
        return known()
    image = picture("black")
    svc = SceneHeartbeat(classify, w._heartbeat_board, interval=.02, log=Mock())
    try:
        svc.seed(image, svc._clock(), known())
        svc.signal_change(image, svc._clock())
        assert entered.wait(1.)
        output = []
        def check_current():
            output.append(svc.observe(image, svc._clock())[0])
            returned.set()
        Thread(target=check_current, daemon=True).start()
        assert returned.wait(.5)
        assert output == ["hold"]
    finally:
        release.set()
        svc.close()


def test_ali_heartbeat_reads_latest_same_frame_only_after_board_confirmation():
    clock = [100.]
    markers = []
    shop_open = known()
    battle = known(w.STATE_BATTLE)
    outside = known(w.STATE_LOBBY, screen={"name":"大厅"})
    scenes = {10: shop_open, 11: battle, 255: outside}

    def classify(view):
        pixel = view.getpixel((0,0))[0]
        markers.append(("classify", pixel))
        return scenes[pixel]

    def details(view, scene):
        pixel = view.getpixel((0,0))[0]
        assert scene is scenes[pixel]
        markers.append(("details", pixel))
        return {"health": 45, "state": {"phase": scene.state}}

    svc = SceneHeartbeat(classify, w._heartbeat_board, read_battlefield=details,
                         interval=60., clock=lambda:clock[0], log=Mock())
    try:
        first, latest, other = [picture((v,v,v)) for v in (10,11,255)]
        svc.seed(other, 99., outside)
        svc._tick()
        assert not markers and svc.latest_battlefield() is None
        svc.seed(first, 100., shop_open)
        clock[0] = 100.2
        assert svc.observe(latest, 100.2)[0] == "cached"
        svc._tick()
        assert markers == [("classify",11), ("details",11)]
        found = svc.latest_battlefield()
        assert found.captured_at == 100.2 and found.data["health"] == 45
        svc._tick()
        assert len(markers) == 2
        clock[0] = 100.3
        assert svc.observe(other, 100.3)[0] == "hold"
        assert svc.latest_battlefield() is None
        svc._tick()
        assert markers[-1] == ("classify",255) and len(markers) == 3
        assert svc.latest_battlefield() is None
    finally:
        svc.close()


def test_ali_can_read_confirmed_combat_with_unconfirmed_shop_without_caching_scene():
    scene = Scene(7, w.STATE_BATTLE, None, NS(shop_open=None),
                  {"battle_stats_verified": True})
    assert w._ali_battlefield_board(scene) and not w._heartbeat_board(scene)
    img = picture("black")
    read = Mock(return_value={"health": 45})
    svc = SceneHeartbeat(Mock(return_value=scene), w._heartbeat_board,
                         read_battlefield=read, battlefield_check=w._ali_battlefield_board,
                         interval=60., clock=lambda: 100., log=Mock())
    try:
        svc.seed(img, 100., scene)
        assert svc.observe(img, 100.) == ("sync", None)
        svc._tick()
        read.assert_called_once()
        assert svc.latest_battlefield().data["health"] == 45
    finally:
        svc.close()


def test_current_proof_supersedes_wait_without_background_work(hb):
    svc, clock, classify=hb
    original,current=picture("black"),picture("white")
    svc.seed(original,100.,known())
    clock[0]=100.1
    assert svc.observe(current,100.1)==("hold",None)
    assert svc.accept_current(current,100.1,known())
    classify.assert_not_called()
    assert svc.observe(current,100.1)[0]=="cached"
    assert svc.take_scene_update() is None


def test_heartbeat_posts_single_nonblocking_notification_on_actual_phase_change(hb):
    svc,clock,classify=hb
    first,current=picture("black"),picture("white")
    svc.seed(first,100.,known())
    clock[0]=100.2
    classify.return_value=known(w.STATE_BATTLE)
    assert svc.observe(current,100.2)[0]=="hold"
    assert svc.take_scene_update() is None
    svc._tick()
    assert svc.take_scene_update().state==w.STATE_BATTLE
    assert svc.take_scene_update() is None

def test_ali_transition_miss_stays_nonblocking_and_does_not_reuse_cached_state(monkeypatch):
    img = picture("black")
    full = Mock(side_effect=AssertionError("pending transition must not block main loop"))
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    monkeypatch.setattr(w.ali_observation,"maple_choices",lambda _:())
    monkeypatch.setattr(w,"_read_scene",full)
    monkeypatch.setattr(w,"_ali_current_board_reader",Mock(return_value=None))
    monkeypatch.setattr(w,"_take_live_frame",lambda *a:NS(view=img,stamp=100.))
    monkeypatch.setattr(w.wa,"note_frame_view",Mock())
    monkeypatch.setattr(w.wa,"note_frame_geometry",Mock())
    monkeypatch.setattr(w.wa,"adopt_queued_capture",Mock())
    monkeypatch.setattr(w.wa,"monotonic_shared",lambda:100.)
    heart=NS(observe=lambda *a:("hold",None),take_scene_update=lambda:None)
    f=w.Frame(True,heartbeat=heart)
    assert f.scene_hold and f.state==w.scene_bridge.SCENE_WAIT and f.round is None
    full.assert_not_called()


def test_ali_transition_can_accept_current_proof_before_the_background(monkeypatch):
    img=picture("black")
    proof=known()
    full=Mock(side_effect=AssertionError("current proof must bypass full classification"))
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    monkeypatch.setattr(w.ali_observation,"maple_choices",lambda _:())
    monkeypatch.setattr(w,"_read_scene",full)
    monkeypatch.setattr(w,"_ali_current_board_reader",Mock(return_value=proof))
    monkeypatch.setattr(w,"_take_live_frame",lambda *a:NS(view=img,stamp=100.))
    monkeypatch.setattr(w.wa,"note_frame_view",Mock())
    monkeypatch.setattr(w.wa,"note_frame_geometry",Mock())
    monkeypatch.setattr(w.wa,"adopt_queued_capture",Mock())
    monkeypatch.setattr(w.wa,"monotonic_shared",lambda:100.)
    monkeypatch.setattr(w.action_regions,"publish_scene",Mock())
    heart=NS(observe=lambda *a:("hold",None),take_scene_update=lambda:None,accept_current=Mock())
    f=w.Frame(True,heartbeat=heart)
    assert not f.scene_hold and f.state==w.STATE_PREP and f.round==8
    heart.accept_current.assert_called_once_with(img,100.,proof)
    full.assert_not_called()


def test_scene_change_wakes_ali_background_before_periodic_tick():
    entered = Event()
    def classify(_):
        entered.set()
        return known()
    img=picture("black")
    svc=SceneHeartbeat(classify,w._heartbeat_board,interval=60.,wake_on_change=True,log=Mock())
    try:
        svc.seed(img,svc._clock(),known())
        assert svc.observe(picture("white"),svc._clock())[0]=="hold"
        assert entered.wait(1.)
    finally:
        svc.close()
