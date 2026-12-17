"""匹配流程的离线回归，不连接真实输入设备。"""
from time import sleep
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

import wanxiangqi_action_api as api
import wanxiangqi_actions as actions
import wanxiangqi_frame_guard as guard

BOX = (.25, .25, .75, .75)
RECT = (10, 20, 200, 100)


def button(light):
    im = Image.new("RGB", (400, 200), (80 + light, 90 + light, 100 + light))
    draw = ImageDraw.Draw(im)
    for x in range(155, 245, 15):
        draw.rectangle((x, 80, x + 6, 120), fill="white")
    return im


@pytest.mark.parametrize("label", ["开始匹配", "再来一局", "确认进入对局", "升级", "收起商店"])
def test_non_purchase_button_uses_original_bounds_without_recapture(monkeypatch, label):
    monkeypatch.setattr(actions, "rect_now", lambda rect: rect)
    point = guard.LocatedPoint((.5, .5), BOX)
    capture = Mock(side_effect=AssertionError("non-purchase must not capture"))
    sent = Mock()

    def dispatch(*args, **kwargs):
        guard.send((point,), capture, sent)

    monkeypatch.setattr(actions, "click_action", dispatch)
    frame = SimpleNamespace(view=button(0), rule=None)
    api.click(RECT, point, label, execute=True, owner=None, frame=frame, target_bbox=BOX)
    sent.assert_called_once()
    capture.assert_not_called()
    with pytest.raises(guard.ActionCancelled):
        api.click(RECT, point, label, execute=True, owner=None, frame=frame, target_bbox=BOX)


def test_purchase_api_cannot_send_without_registered_card_name(monkeypatch):
    monkeypatch.setattr(actions, "rect_now", lambda rect: rect)
    frame = SimpleNamespace(view=button(0), rule=None)
    with pytest.raises(guard.ActionCancelled, match="本帧已识别的牌名"):
        api.click(RECT, (.5,.5), "购买 弈星", execute=True, owner=None, frame=frame, target_bbox=BOX)


def test_native_full_screen_fallback_and_window_motion(monkeypatch, tmp_path):
    view = button(0)
    screen = Image.new("RGB", (480, 260))
    screen.paste(view, (20, 40))
    path = tmp_path / "verify.png"
    scale = Mock(return_value=2)
    monkeypatch.setattr(actions, "display_scale", scale)
    monkeypatch.setattr(actions, "_FRAME_RECT", RECT)
    monkeypatch.setattr(actions, "_FRAME_BOUNDS", RECT)
    monkeypatch.setattr(actions, "window_bounds", lambda: RECT)
    monkeypatch.setattr(actions, "_native_target_worker", None)
    monkeypatch.setattr(actions, "new_capture_path", lambda: path)
    monkeypatch.setattr(actions, "forget_window_geometry", Mock())

    def fallback(output, after, union, wait_change):
        assert union == (120, 90, 320, 190)
        sleep(.86)  # 超过旧的 0.8 秒时限
        screen.save(output)
        return after, False

    monkeypatch.setattr(actions, "capture_view", fallback)
    claim = SimpleNamespace(geometry=RECT, frame=view)
    boxes = (guard.pixel_box(view.size, BOX),)
    assert actions._native_target_bytes(claim, boxes) == guard.crop_targets(view, view.size, boxes)
    scale.assert_called_once()
    assert not path.exists()
    monkeypatch.setattr(actions, "window_bounds", lambda: (13, 20, 200, 100))
    with pytest.raises(ValueError, match="已移动"):
        actions._native_target_bytes(claim, boxes)


@pytest.mark.parametrize("kind", ["notice", "event", "settings"])
def test_popup_close_retains_matched_bounds(monkeypatch, kind):
    import numpy as np
    import wanxiangqi_state_rules as rules
    import wanxiangqi_action_regions as regions

    gray = np.zeros((rules.MATCH_H, rules.MATCH_W), np.uint8)
    # 模拟关闭按钮相对模板右移两像素、上移一像素。
    gray[39:51, 102:114] = np.eye(12, dtype=np.uint8) * 255
    template = rules._title_edges(gray)[39:51, 102:114]
    monkeypatch.setattr(rules, "_load_scene_anchors", lambda: {
        f"{kind}_close": (template, (100, 40, 112, 52))
    })
    monkeypatch.setattr(rules, "_settlement_anchor", lambda *_: (1.0, 0))
    rule = rules._popup_result(gray)
    assert rule.label == rules._POPUP_LABELS[kind]
    box = (102/rules.MATCH_W, 39/rules.MATCH_H, 114/rules.MATCH_W, 51/rules.MATCH_H)
    assert rule.action_boxes["close_point"] == pytest.approx(box)
    screen = {"name": rule.label, "label": "关闭", "click": rule.close_point}
    frame = SimpleNamespace(rule=rule, screen=screen, view=Image.fromarray(gray))
    regions.publish_scene(frame, {})
    assert screen["action_bbox"] == pytest.approx(box)
    assert rules._popup_result(np.zeros_like(gray)) is None


@pytest.mark.parametrize("index,top", [(0, 301), (1, 296)])
def test_login_requires_logo_and_entry_and_rechecks_text(index, top):
    import numpy as np
    from wanxiangqi import login
    from wanxiangqi.paths import ROOT
    import wanxiangqi_state_rules as rules

    gray = np.full((345, 552), 75, np.uint8)
    with np.load(ROOT / "config/state_templates/login_entry.npz") as bank:
        gray[top:top + 10, 247:305] = bank[f"entry{index}"]
        assert login.locate(gray) is None
        gray[10:28, 11:89] = bank[f"logo{index}"]
    view = Image.fromarray(gray).convert("RGB").resize((2208, 1380), Image.Resampling.NEAREST)
    rule = rules.judge(view)
    assert rule.label == login.LABEL
    box = guard.pixel_box(view.size, rule.start_point.bbox)
    original = guard.crop_targets(view, view.size, [box])[0]
    assert login.verify_entry(original, original, box) > 90
    gray[top:top + 10, 247:305] = 75
    assert login.locate(gray) is None
    hidden = bytearray(original)
    hidden[:len(hidden)//2] = bytes(len(hidden)//2)
    assert login.verify_entry(original, bytes(hidden), box) == 0


def test_three_unknown_frames_never_press_unbound_keys(monkeypatch):
    import wanxiangqi_strategy as st
    import wanxiangqi_shop_verify as shop_verify

    view = Image.new("RGB", (800, 500))
    frame = SimpleNamespace(view=view, state="未识别", screen=None, round=None, rule=None)
    player = st.Player(False, 1)
    player.execute = True
    player.flow_seen_at = 0
    player.wait_for_manual_chessmaster = Mock(return_value=False)
    monkeypatch.setattr(st, "Player", Mock(return_value=player))
    monkeypatch.setattr(st, "Frame", Mock(return_value=frame))
    monkeypatch.setattr(st, "is_unknown_frame", Mock(return_value=True))
    monkeypatch.setattr(st, "read_ranking", Mock(return_value=None))
    monkeypatch.setattr(st, "unknown_screen_actions", Mock(return_value=[]))
    monkeypatch.setattr(st, "shop_card_recognizer", Mock())
    monkeypatch.setattr(st, "_warm_bench_recognition", Mock())
    monkeypatch.setattr(shop_verify, "warm_templates", Mock())
    monkeypatch.setattr(actions, "free_disk_gb", Mock(return_value=20))
    monkeypatch.setattr(actions, "clean_old_captures", Mock(return_value=0))
    for name in ("_require_executable", "_focus_window", "start_output_log", "record_command",
                 "clear_auction_bids", "set_action_context", "save_new_screen", "flush_pending_after_shot"):
        monkeypatch.setattr(actions, name, Mock())
    monkeypatch.setattr(api, "press", Mock(side_effect=AssertionError("unexpected key")))
    monkeypatch.setattr(api, "click", Mock(side_effect=AssertionError("unexpected click")))
    assert st.main(["--execute", "--frames", "4"]) == 0
    assert st.Frame.call_count == st.unknown_screen_actions.call_count == 4
    actions.save_new_screen.assert_called_once()


def test_unknown_click_keeps_original_frame_and_bounds(monkeypatch):
    import wanxiangqi_strategy as st

    view = Image.new("RGB", (1000, 560))
    draw = ImageDraw.Draw(view)
    draw.line((30, 14, 58, 42), fill="white", width=3)
    draw.line((58, 14, 30, 42), fill="white", width=3)
    monkeypatch.setattr(actions, "read_visible_texts",
                        Mock(return_value={"bottom_right": [("确认", .5, .1)]}))
    found = st.unknown_screen_actions(view)
    player = st.Player(False, 1)
    frame = SimpleNamespace(view=view, rect=RECT)
    monkeypatch.setattr(actions, "set_action_context", Mock())
    monkeypatch.setattr(api, "click", Mock(return_value=True))
    assert not st._dispatch_unknown(player, frame, found[:1])
    api.click.assert_not_called()
    assert st._dispatch_unknown(player, frame, found)
    assert api.click.call_args.kwargs["frame"] is frame
    point = api.click.call_args.args[1]
    assert point.bbox == api.click.call_args.kwargs["target_bbox"]
    assert guard.contains(point.bbox, point)
    api.click.side_effect = guard.ActionCancelled("stale")
    assert not st._dispatch_unknown(player, frame, found)
    assert player.unknown_tries == 1


def test_configured_centers_keep_bounds_after_copy():
    from copy import deepcopy
    from wanxiangqi.geometry import region_center

    point = deepcopy(region_center({"xywh": (.1, .2, .3, .4)}))
    assert point == pytest.approx((.25, .4))
    assert point.bbox == pytest.approx((.1, .2, .4, .6))


def test_loading_requires_progress_bar_and_percent_sign():
    from wanxiangqi import login
    import wanxiangqi_strategy as st

    view = Image.new("RGB", (2206, 1380))
    draw = ImageDraw.Draw(view)
    draw.rectangle((177, 1322, 390, 1331), fill=(38, 107, 255))
    assert not login.loading(view)
    draw.ellipse((1976, 1286, 1998, 1307), outline="white", width=3)
    draw.ellipse((2007, 1310, 2029, 1331), outline="white", width=3)
    draw.line((1987, 1331, 2019, 1286), fill="white", width=3)
    rule = st.state_rules.judge(view)
    assert rule.label == login.LOADING
    state, screen = st.detect_state(view, rule=rule)
    assert state == st.STATE_LOBBY and not screen.get("click")
    assert not st.is_unknown_frame(None, screen, state, view)


def test_home_uses_measured_start_only_with_hall_controls(monkeypatch):
    import numpy as np
    import wanxiangqi_state_rules as rules

    gray = np.zeros((rules.MATCH_H, rules.MATCH_W), np.uint8)
    gray[280:300, 453:473] = np.eye(20, dtype=np.uint8)*255
    template = rules._title_edges(gray)[280:300, 453:473]
    monkeypatch.setattr(rules, "_load_scene_anchors", lambda: {
        "ranked_start": (template, (451, 282, 471, 302))
    })
    monkeypatch.setattr(rules, "_settlement_anchor", lambda *_: (0, 0))
    assert rules._home_result(gray) is None
    monkeypatch.setattr(rules, "_settlement_anchor", lambda *_: (.91, 0))
    point = rules._home_result(gray).start_point
    assert guard.pixel_box(gray.shape[::-1], point.bbox) == (453, 280, 473, 300)
