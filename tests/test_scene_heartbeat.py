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
