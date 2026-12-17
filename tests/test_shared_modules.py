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


def test_opening_shot_is_main_lineup_with_measured_board_seats(monkeypatch):
    import wanxiangqi_lineups as lineups
    import wanxiangqi_actions as actions
    import wanxiangqi_strategy as strategy
    import wanxiangqi_shop_verify as shop_verify
    from PIL import Image

    monkeypatch.delenv("WXQ_TEST_CHESSMASTER", raising=False)
    monkeypatch.setattr(lineups, "_active", False)
    expected = {
        "公孙离": (3, 1), "虞姬": (4, 2), "鬼谷子": (2, 2), "瑶": (2, 1),
        "张良": (3, 3), "少司缘": (4, 1), "云中君": (3, 2),
    }
    assert strategy._must_data()["阵容码"] == "86187182345348200"
    assert strategy.must_heroes() == list(expected)
    assert strategy.deploy_cells() == expected
    assert {hero: strategy.fixed_cells()[hero] for hero in expected} == expected
    assert actions.unified_hero_priority()[:7] == tuple(expected)
    assert not strategy.extra_heroes()
    assert lineups.wanted_chessmaster() == "香香"
    assert lineups.chessmaster_point(
        Image.new("RGB",(1600,1000)), "香香",
        lambda *args, **kwargs: {"chessmasters":[("孙尚香", .4, .05)]},
    ) is not None
    for hero, place in expected.items():
        assert shop_verify.template_for(hero) is not None
        assert len(actions.cell_center(actions.load_config(), *place)) == 2
    assert not lineups.apply(("三分之地",))
    assert lineups.apply(("大河流域",))
    assert lineups.apply(())  # Same match keeps its chosen backup.
    assert lineups.wanted_chessmaster() == "瑶"
    assert strategy.must_heroes()[0] == "苏烈"
