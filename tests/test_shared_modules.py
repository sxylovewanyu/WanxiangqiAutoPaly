"""验证共享组件的接口、可移植性及其与旧入口的兼容性。"""
import subprocess
import sys

import pytest

from wanxiangqi import geometry, samples, shop
from wanxiangqi.adb import AdbSettings
from wanxiangqi.board_report import board_state_lines
from wanxiangqi.config import read_json
from wanxiangqi.paths import ROOT


def test_lightweight_imports_from_other_directory(tmp_path):
    code = f"""
import os, sys
sys.path.insert(0, {str(ROOT)!r})
cwd = os.getcwd()
import wanxiangqi.board_report, wanxiangqi.geometry, wanxiangqi.shop
import 识别率评测, 识别记录扫描, 识别调试
assert os.getcwd() == cwd
assert not set(sys.modules).intersection(('cv2', 'numpy', 'wanxiangqi_strategy'))
"""
    subprocess.run([sys.executable, "-S", "-c", code], cwd=tmp_path, check=True)


def test_legacy_exports():
    import wanxiangqi_actions as actions
    import wanxiangqi_reader as reader
    import wanxiangqi_strategy as strategy

    assert actions.board_state_lines is board_state_lines
    assert reader.crop_box is geometry.crop_box
    assert actions.region_center is geometry.region_center
    assert strategy.parse_shop_odds is shop.parse_shop_odds
    assert strategy.BOARD_STATE_PATH == actions.BOARD_STATE_PATH


@pytest.mark.parametrize("level,values", shop.SHOP_ODDS_TABLE.items())
def test_both_shop_layouts(level, values):
    rows = [(f"{v}%", 0.3 + x, 0) for v, x in zip(values, shop.SHOP_ODDS_COLUMNS)]
    assert shop.parse_shop_odds([("当前概率", 0.3, 0)] + rows) == level
    assert shop._parse_vertical_odds(rows) == level
    assert shop._parse_vertical_odds(rows[:-1]) is None


def test_uncertain_readings():
    assert shop.parse_shop_odds([("当前概率", .3, 0), ("0%", .635, 0), ("0%", .7, 0)]) is None
    assert shop._odds_percent("2U%") == 20
    assert shop.free_refresh_count("刷新 4") == 0
    assert shop.free_refresh_count("临时刷新 ×2") == 2


def test_geometry_letterbox():
    source = {"xywh": [0, 0, 1, 1]}
    result = geometry.scale_regions_for_image(source, (200, 100), (100, 100))
    assert result["xywh"] == [.25, 0, .5, 1]
    assert source["xywh"] == [0, 0, 1, 1]


def test_sample_selection(tmp_path, monkeypatch):
    monkeypatch.setattr(samples, "ACTION_SHOTS", tmp_path)
    older = tmp_path / "2026-10-10"
    newer = tmp_path / "2026-10-11"
    older.mkdir()
    newer.mkdir()
    shot = older / "购买.jpg"
    shot.touch()
    (newer / "大厅.jpg").touch()
    assert samples.find_frames(None, samples.ACTIONS) == (older, [shot])
    with pytest.raises(FileNotFoundError):
        samples.find_frames(newer, samples.ACTIONS)


def test_device_configuration(monkeypatch):
    for key, value in dict(ADB="custom adb", DEVICE="abc", DISPLAY="0", WIDTH="800", HEIGHT="500").items():
        monkeypatch.setenv("WANXIANQI_" + key, value)
    assert AdbSettings.from_env() == AdbSettings("custom adb", "abc", 0, 800, 500)
    monkeypatch.setenv("WANXIANQI_WIDTH", "0")
    with pytest.raises(ValueError):
        AdbSettings.from_env()


def test_bad_config_includes_path(tmp_path):
    path = tmp_path / "配置.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(RuntimeError, match="配置.json"):
        read_json(path)


@pytest.mark.parametrize("template_state", ["未识别", "局内-棋盘阶段待确认", "局内-棋盘"])
def test_confirmed_board_defaults_to_preparation(template_state):
    import wanxiangqi_scene_bridge as bridge
    from scene_votes_shared import classify_votes

    vote = classify_votes({"board_players": 1., "board_bench": 1., "board_field": 1.})
    assert bridge.select_state(template_state, None, None, vote, ready_visible=lambda: False,
                               auction_open_text=lambda: False) == ("备战", None)
    assert bridge.prep_route_clear(vote)
    assert vote["prep_phase_fallback"]
    assert not bridge.prep_vote_clear(vote)


@pytest.mark.parametrize("scenario", [
    {"vetoes": ["battle_stats"]}, {"vetoes": ["battle_warning"]},
    {"vetoes": ["wait"]}, {"vetoes": ["spectator"]}, {"transition": "animation"},
    {"board_context": {"confirmed": False}}, {"family": "auction", "transition": "intro"},
    {"reason": "auction_preparation_conflict"}, {"family": None},
])
def test_board_prep_fallback_does_not_override_other_routes(scenario):
    import wanxiangqi_scene_bridge as bridge

    vote = {"family": "board", "board_context": {"confirmed": True}, **scenario}
    route, screen = bridge.select_state("未识别", None, None, vote, ready_visible=lambda: False,
                                       auction_open_text=lambda: False)
    assert route != "备战" and screen is None
    assert not vote.get("prep_phase_fallback")


@pytest.mark.parametrize("stats,expected", [(True, "战斗"), (False, "备战")])
def test_frame_state_prefers_damage_statistics_to_board_fallback(monkeypatch, stats, expected):
    from PIL import Image
    import wanxiangqi_strategy as strategy

    monkeypatch.setattr(strategy.state_rules, "battle_stats_visible", lambda view: stats)
    monkeypatch.setattr(strategy, "detect_state", lambda view, rule: ("未识别", None))
    monkeypatch.setattr(strategy, "protection_cancel_point", lambda view: None)
    monkeypatch.setattr(strategy, "read_round", lambda view: 8)
    vote = {"family": "board", "board_context": {"confirmed": True}}
    assert strategy.read_frame_state(
        Image.new("RGB", (720, 450)), None, vote=vote, foreground_hint=(None, None)
    ) == (8, expected, None)
    assert bool(vote.get("prep_phase_fallback")) is not stats


def test_outside_missing_box_can_click_on_immediately_following_frame(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_strategy as st

    player = st.Player(False, 1)
    send = Mock(return_value=True)
    monkeypatch.setattr(st.act, "click", send)
    frame = SimpleNamespace(state=st.STATE_LOBBY, view=Image.new("RGB", (200, 100)),
                            rect=(0, 0, 200, 100),
                            screen={"name": "局外·匹配成功", "label": "确认进入对局",
                                    "click": (.5, .6)})
    player.outside_step(frame)
    send.assert_not_called()
    frame.screen["action_bbox"] = (.4, .55, .6, .65)
    player.outside_step(frame)
    send.assert_called_once()
    player.outside_step(frame)
    send.assert_called_once()  # An unchanged button does not get a duplicate click.
    frame.view = Image.new("RGB", (200, 100), "white")
    player.outside_step(frame)
    assert send.call_count == 2  # A changed target is not held by a fixed timer.


def test_unknown_without_bounds_never_sends_blind_input(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import wanxiangqi_strategy as st

    dismiss = Mock(side_effect=AssertionError("no unbound key on unknown page"))
    monkeypatch.setattr(st.wa, "dismiss_overlay", dismiss)
    player = SimpleNamespace(execute=True, talk=Mock())
    assert not st._dispatch_unknown(player, None, [{"label": "确认", "point": (.5, .5)}])
    dismiss.assert_not_called()


def test_dark_frame_checks_match_confirmation_before_loading(monkeypatch):
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_state_rules as rules

    frame = Image.new("RGB", (rules.MATCH_W, rules.MATCH_H))
    result = rules.StateRuleResult(label="局外-匹配成功", match_confirm_point=(.5, .7))
    monkeypatch.setattr(rules, "_match_success_result", Mock(return_value=result))
    blocked = Mock(side_effect=AssertionError("loading should not run before a concrete match"))
    monkeypatch.setattr(rules, "_loading_lineup_score", blocked)
    assert rules.judge(frame) is result
    blocked.assert_not_called()


@pytest.mark.parametrize("concrete,expected", [
    ("天赋选择", "天赋选择"),
    ("未识别", "对局准备-加载中"),
])
def test_loading_lineup_is_used_only_after_concrete_scene_rules(monkeypatch, concrete, expected):
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_state_rules as rules

    frame = Image.new("RGB", (rules.MATCH_W, rules.MATCH_H), "gray")
    monkeypatch.setattr(rules, "_judge_non_loading",
                        Mock(return_value=rules.StateRuleResult(label=concrete)))
    probe = Mock(return_value=86.0)
    monkeypatch.setattr(rules, "_loading_lineup_score", probe)
    assert rules.judge(frame).label == expected
    assert probe.call_count == int(concrete == "未识别")


def test_empty_dark_frame_is_loading_not_match_success():
    from PIL import Image
    import wanxiangqi_state_rules as rules

    result = rules.judge(Image.new("RGB", (rules.MATCH_W, rules.MATCH_H)))
    assert result.label == "对局准备-加载中"
    assert result.match_confirm_point is None


def test_dark_interface_not_mistaken_for_blank_loading(monkeypatch):
    from PIL import Image, ImageDraw
    import wanxiangqi_state_rules as rules

    frame = Image.new("RGB", (rules.MATCH_W, rules.MATCH_H), (16, 16, 16))
    ImageDraw.Draw(frame).rectangle((225, 217, 320, 240), fill="white")
    monkeypatch.setattr(rules, "_judge_non_loading", lambda *args: rules.StateRuleResult())
    monkeypatch.setattr(rules, "_loading_lineup_score", lambda gray: 0)
    result = rules.judge(frame)
    assert result.label == "未识别" and result.loading_evidence is None


def test_loading_grid_needs_both_ban_cue_and_two_complete_rows(monkeypatch):
    import numpy as np
    import wanxiangqi_state_rules as rules

    score = .70
    monkeypatch.setattr(rules, "_settlement_anchor", lambda *args: (score, 0))
    gray = np.zeros((rules.MATCH_H, rules.MATCH_W), dtype=np.int16)
    for left, right in ((265, 338), (356, 431), (449, 522)):
        gray[43:165, left:right] = 100
        gray[172:293, left:right] = 100
    assert rules._loading_lineup_score(gray) == 70
    gray[172:, 448:] = 0
    assert rules._loading_lineup_score(gray) == 0
    score = .6
    assert rules._loading_lineup_score(gray) == 0


def test_baige_main_lineup_and_backup(monkeypatch):
    import wanxiangqi_lineups as lineups
    import wanxiangqi_actions as actions
    import wanxiangqi_strategy as strategy
    import wanxiangqi_shop_verify as shop_verify
    from PIL import Image

    monkeypatch.delenv("WXQ_TEST_CHESSMASTER", raising=False)
    monkeypatch.setattr(lineups, "_active", False)
    expected = {
        "暃": (2, 3), "曹操": (1, 4), "阿轲": (2, 5), "小乔": (4, 3),
        "甄姬": (4, 5), "露娜": (1, 5), "周瑜": (4, 4),
    }
    assert strategy._must_data()["名称"] == "白歌·三分倒转"
    assert strategy.must_heroes() == list(expected)
    assert strategy.deploy_cells() == expected
    assert {hero: strategy.fixed_cells()[hero] for hero in expected} == expected
    assert actions.unified_hero_priority()[:7] == tuple(expected)
    assert not strategy.extra_heroes()
    assert lineups.wanted_chessmaster() == "白歌"
    assert lineups.chessmaster_point(
        Image.new("RGB",(1600,1000)), "白歌",
        lambda *args, **kwargs: {"chessmasters":[("白歌", .4, .05)]},
    ) is not None
    for hero, place in expected.items():
        if hero != "暃":
            assert shop_verify.template_for(hero) is not None
        assert len(actions.cell_center(actions.load_config(), *place)) == 2
    assert not lineups.apply(("大河流域",))
    assert lineups.apply(("三分之地",))
    assert lineups.apply(())  # Same match keeps its chosen backup.
    assert lineups.wanted_chessmaster() == "瑶"
    assert strategy.must_heroes()[0] == "苏烈"


def test_xiangxiang_atlas_separates_playable_hand_and_weapon_options():
    from collections import Counter
    import wanxiangqi_special_cards as cards

    rows = [row for row in cards.records() if row.get("player_id") == cards.XIANGXIANG_PLAYER]
    assert Counter(map(cards.xiangxiang_role, rows)) == {
        "secret_hand": 1, "weapon_mode": 4, "tactic_option": 9, "upgrade_option": 16,
    }
    assert all((cards.ROOT / row[asset]).is_file() for row in rows for asset in ("title", "art"))
    hand = cards.exact("武器改造", "bench")
    assert cards.public_meta(hand)["xiangxiang_role"] == "secret_hand"
    assert cards.public_meta(hand)["auto_action_verified"] is False
    assert cards.exact("武器改造", "shop") is None
    assert cards.exact("武器改造", "xiangxiang_weapon_choice") is None
    for name in ("究极弩炮", "枪炮艺术", "火力全开", "狙击模式", "战术·蓄势", "大号弹头"):
        assert cards.exact(name, "bench") is None
    assert cards.xiangxiang_candidate_group([{"text": x} for x in ("狙击模式", "激光模式")])
    assert not cards.xiangxiang_candidate_group([{"text": x} for x in ("狙击模式", "武器改造")])
    assert not cards.xiangxiang_candidate_group([{"text": x} for x in ("狙击模式", "狙击模式")])


def test_weapon_option_ocr_attaches_metadata_without_generic_click_match(monkeypatch):
    from PIL import Image
    import wanxiangqi_actions as actions

    names = [("激光模式", .2, .1), ("战术·蓄势", .48, .1), ("大号弹头", .72, .1)]
    monkeypatch.setattr(actions, "read_visible_texts", lambda *args, **kwargs: {"band": names})
    monkeypatch.setattr(actions, "_option_match", lambda name, _: {"item": {"name": name},
                                                                     "category": "效果牌"})
    result = actions.read_selection_options(Image.new("RGB", (1600,1000)), (.1,.25,.8,.10), {})
    assert [row["special_card"]["xiangxiang_role"] for row in result] == [
        "weapon_mode", "tactic_option", "upgrade_option",
    ]
    assert all(row["match"] is None and row["choice_group"] == "xiangxiang_weapon_choice" for row in result)


@pytest.mark.parametrize("phase,layout,expected,raise_fallback", [
    ("unknown", {}, "拍卖", True),
    ("active", {}, "拍卖", False),
    ("waiting", {}, "拍卖-阶段待确认", False),
    ("unknown", {"transition": "auction_intro_transition"}, "拍卖-阶段待确认", False),
    ("unknown", {"vetoes": ["spectator"]}, "拍卖-阶段待确认", False),
    ("unknown", {"family": None}, "未识别", False),
])
def test_auction_unknown_defaults_to_the_raise_strategy(phase, layout, expected, raise_fallback):
    import wanxiangqi_scene_bridge as bridge

    vote = {"family": "auction", "layout": "auction_theatre", **layout}
    assert bridge.select_state("未识别", None, None, vote,
                               ready_visible=lambda: False, auction_phase_text=lambda: phase) == (expected, None)
    assert bool(vote.get("auction_raise_fallback")) == raise_fallback


def test_auction_fallback_uses_raise_strategy_even_with_a_priority_hero(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_strategy as st

    player = st.Player(False, 1)
    card = {"name":"公孙离","category":"英雄","slot":1,"centre":(.35,.3),
            "bbox_xyxy_normalized":(.30,.24,.42,.47)}
    monkeypatch.setattr(st.wa, "read_auction_cards", lambda *a: [card])
    player._auction_raise = Mock()
    frame = SimpleNamespace(view=Image.new("RGB",(1600,1000)), state=st.STATE_AUCTION,
                            visual_vote={"auction_raise_fallback": True})
    player.auction_step(frame)
    player._auction_raise.assert_called_once_with(frame, [card], "公孙离")


@pytest.mark.parametrize("price,has_bounds,bid", [
    (None, True, False), (1, True, False), (2, True, True),
    (3, True, False), (4, True, False), (2, False, False),
])
def test_raise_needs_a_bound_card_and_price_two(monkeypatch, price, has_bounds, bid):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import wanxiangqi_strategy as st

    player = st.Player(False, 1)
    card = {"name":"公孙离","slot":1,"centre":(.35,.3)}
    if has_bounds:
        card["bbox_xyxy_normalized"] = (.30,.24,.42,.47)
    select = Mock(return_value=True)
    monkeypatch.setattr(st.act, "select_auction_card", select)
    monkeypatch.setattr(st.wa, "load_auction_bid", lambda *args: None)
    monkeypatch.setattr(st.wa, "read_bid_price", lambda *args: price)
    player._view = Mock(side_effect=AssertionError("拍卖不应同步重截"))
    player._auction_click_bid = Mock()
    first = SimpleNamespace(view=object(), captured_at=1.0)
    player._auction_raise(first, [card], "公孙离")
    player._auction_click_bid.assert_not_called()
    player._auction_raise(first, [card], "公孙离")
    player._auction_click_bid.assert_not_called()
    second = SimpleNamespace(view=object(), captured_at=1.2)
    player._auction_raise(second, [card], "公孙离")
    assert player._auction_click_bid.call_count == int(bid)
    assert select.call_count == int(has_bounds)
    if bid:
        assert player._auction_click_bid.call_args.args[0] is second
        player._auction_raise(SimpleNamespace(view=object(), captured_at=1.4), [card], "公孙离")
        player._auction_click_bid.assert_called_once()
        select.assert_called_once()


@pytest.mark.parametrize("veto,expected", [(None, "备战"), ("battle_stats", "局内-棋盘阶段待确认")])
def test_folded_hud_allows_prep_without_texture_votes_but_keeps_veto(veto, expected):
    import wanxiangqi_scene_bridge as bridge
    vote = {"family":"board","board_context":{"confirmed":False},"vetoes":[veto] if veto else []}
    assert bridge.select_state("未识别", None, None, vote, ready_visible=lambda: False,
                               folded_board_visible=lambda: True) == (expected, None)
    assert vote.get("prep_fallback_evidence") == (None if veto else "folded_board_hud")


@pytest.mark.parametrize("left,right,expected", [
    ("激光模式", "炮击模式", "激光模式"),
    ("炮击模式", "激光模式", "炮击模式"),
    ("战术·蓄势", "大号弹头", "战术·蓄势"),
    ("", "炮击模式", None),
    ("炮击模式", "炮击模式", None),
    ("武器改造", "炮击模式", None),
    ("三十而达", "积极整备", None),
])
def test_xiangxiang_overlay_chooses_first_visible_position(monkeypatch, left, right, expected):
    from types import SimpleNamespace
    from PIL import Image, ImageDraw
    import wanxiangqi_actions as wa
    from wanxiangqi_strategy import Player

    view = Image.new("RGB", (960, 600))
    draw = ImageDraw.Draw(view)
    for x in (310, 680):
        draw.ellipse((x - 25, 112, x + 25, 170), fill=(53, 232, 120))
    reads = {"left": [(left, .1, .5)], "right": [(right, .1, .5)]}
    monkeypatch.setattr(wa, "read_visible_texts", lambda *args, **kwargs: reads)
    calls = []
    bot = SimpleNamespace(click=lambda *args, **kw: calls.append((args, kw)) or True)
    frame = SimpleNamespace(view=view)
    assert Player.xiangxiang_choice_step(bot, frame) is bool(expected)
    assert Player.xiangxiang_choice_step(bot, frame) is bool(expected)
    if not expected:
        assert calls == []
        return
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args[2] == f"香香强化·第1项 {expected}"
    assert args[1][0] < .5
    x0, y0, x1, y1 = kwargs["target_bbox"]
    assert x0 < args[1][0] < x1 and y0 < args[1][1] < y1
    assert not Player.xiangxiang_choice_step(bot, SimpleNamespace(view=Image.new("RGB", view.size)))
    assert Player.xiangxiang_choice_step(bot, frame)
    assert len(calls) == 2


def test_xiangxiang_overlay_without_green_icons_skips_ocr(monkeypatch):
    from PIL import Image
    import wanxiangqi_actions as wa

    def unexpected_ocr(*args, **kwargs):
        pytest.fail("non-overlay frames must not trigger the dedicated OCR")
    monkeypatch.setattr(wa, "read_visible_texts", unexpected_ocr)
    assert wa.read_xiangxiang_overlay(Image.new("RGB", (960, 600))) == []


@pytest.mark.parametrize("opened", [True, False])
def test_board_frame_reads_once_and_does_not_guess_hidden_shop(monkeypatch, opened):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_strategy as s

    view = Image.new("RGB", (800, 500))
    frame = SimpleNamespace(view=view, state=s.STATE_PREP, round=4,
                            rule_state=s.STATE_PREP, rule_shop_open=opened)
    cfg, slots = {}, []
    bench = Mock(return_value=[{"text": "瑶"}, {"text": "旧牌", "target_stale": True}])
    store = Mock(return_value=[{"slot": 1, "match_name": "虞姬"}])
    energy = Mock(return_value=None)
    level = Mock(return_value=3)
    lock = Mock(return_value=False)
    monkeypatch.setattr(s, "_bench_cards_from_pipeline", bench)
    monkeypatch.setattr(s, "_stabilize_bench_cards", lambda c: c)
    monkeypatch.setattr(s.action_regions, "publish_scene", lambda *a, **k: None)
    monkeypatch.setattr(s, "recognize_shop_cards", store)
    monkeypatch.setattr(s, "frame_player_level", level)
    monkeypatch.setattr(s.wa, "read_energy", energy)
    monkeypatch.setattr(s.wa, "read_shop_lock", lock)

    payload = s.read_board_frame(frame, cfg, slots)
    assert payload is s.read_board_frame(frame, cfg, slots)
    assert payload.phase == "备战" and payload.round_number == 4 and payload.level == 3
    assert payload.bench_cards == ({"text": "瑶"},)
    assert payload.shop_open is opened and bool(payload.shop_cards) is opened
    assert s.frame_energy(frame, cfg) is None  # failed OCR is cached too
    assert s.frame_shop_lock(frame, cfg) is (False if opened else None)
    assert s.frame_shop_cards(frame, slots) == list(payload.shop_cards)
    assert len(s.bench_cards(frame, cfg)) == 2
    assert (bench.call_count, store.call_count, energy.call_count, level.call_count, lock.call_count) == (
        1, int(opened), 1, 1, int(opened))

    new_frame = SimpleNamespace(view=view.copy(), state=s.STATE_BATTLE, round=5,
                                rule_state=s.STATE_BATTLE, rule_shop_open=opened)
    new_payload = s.read_board_frame(new_frame, cfg, slots)
    assert new_payload is not payload and new_payload.phase == "战斗"
    assert bench.call_count == energy.call_count == 2


def test_shop_visibility_and_level_share_one_odds_read(monkeypatch):
    from unittest.mock import Mock
    from PIL import Image
    import wanxiangqi_strategy as s

    img = Image.new("RGB", (800, 500))
    read = Mock(return_value={"odds": [("当前概率", .1, .5)]})
    monkeypatch.setattr(s.wa, "read_visible_texts", read)
    monkeypatch.setattr(s, "_parse_vertical_odds", lambda rows: 5)
    assert s._shop_odds_bar_visible(img)
    assert s.read_shop_odds(img) == 5
    read.assert_called_once()


@pytest.mark.parametrize("phase", ["备战", "拍卖-阶段待确认"])
def test_page_state_uses_same_board_payload_and_keeps_wait(phase, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PIL import Image
    import page_state
    import wanxiangqi_strategy as s

    view = Image.new("RGB", (800, 500))
    monkeypatch.setattr(s.scene_bridge, "read_votes", lambda view: {})
    monkeypatch.setattr(s.state_rules, "judge", lambda view: SimpleNamespace(
        state=phase, shop_open=True, score=95))
    parse = Mock(return_value=(4, phase, None))
    monkeypatch.setattr(s, "read_frame_state", parse)
    bundle = s.BoardFrameData("备战", 4, ({"text": "瑶"},), True,
                              True, ({"match_name": "虞姬"},), False, 9, 3)
    snapshot = Mock(return_value=bundle)
    monkeypatch.setattr(s, "read_board_frame", snapshot)
    monkeypatch.setattr(s, "frame_free_refresh", lambda *a: 2)
    detector = page_state.StateDetector(SimpleNamespace(config={}))
    result = detector.detect(view, use_history=False)
    parse.assert_called_once()
    if phase == "备战":
        snapshot.assert_called_once()
        assert snapshot.call_args.args[0].round == 4
        assert result.data["phase"] == "备战" and result.data["round_number"] == 4
        assert result.data["shop_cards"][0]["match_name"] == "虞姬"
        assert result.data["bench_cards"][0]["text"] == "瑶"
        assert (result.data["energy"], result.data["level"], result.data["free_refresh_count"]) == (9, 3, 2)
    else:
        assert result.features["wait_only"] and not result.data
        snapshot.assert_not_called()
