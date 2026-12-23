from pathlib import Path

from PIL import Image
import numpy as np

import wanxiangqi_state_rules as rules
import wanxiangqi_strategy as strategy


def test_real_s2_monthly_reward_limit_returns_live_next_bounds():
    view = Image.open(Path(__file__).with_name("reward_limit_mini.png"))
    result = rules.judge(view)
    assert result.label == "局外-翻奖励卡"
    assert result.reward_next_point is not None
    _, state, screen = strategy.read_frame_state(view, result, vote={}, foreground_hint=(None,None))
    assert state == strategy.STATE_LOBBY
    assert screen["label"] == "下一步"
    x,y = screen["click"]
    l,t,r,b = screen["action_bbox"]
    assert 0.88 < x < 0.91 and 0.90 < y < 0.93
    assert 0.81 < l < x < r < 0.99 and 0.87 < t < y < b < 0.97


def test_monthly_reward_limit_requires_title_and_button():
    original = Image.open(Path(__file__).with_name("reward_limit_mini.png"))
    for region in ((212,20,325,37),(453,303,536,327)):
        view = original.copy()
        view.paste((27,34,47),region)
        gray = np.asarray(view.convert("L"),dtype=np.int16)
        title, _ = rules._settlement_anchor(gray,"reward_limit_title")
        button = rules._match_button(gray,"reward_limit_next",0.80)
        assert not (title >= 0.80 and button is not None)


def test_real_air_empty_reward_limit_returns_live_next_bounds():
    view = Image.open(Path(__file__).with_name("reward_limit_air.png"))
    result = rules.judge(view)
    assert result.label == "局外-翻奖励卡"
    assert result.reward_next_point is not None
    _, state, screen = strategy.read_frame_state(view, result, vote={}, foreground_hint=(None,None))
    assert state == strategy.STATE_LOBBY and screen["label"] == "下一步"
    x,y = screen["click"]
    l,t,r,b = screen["action_bbox"]
    assert .88 < x < .92 and .89 < y < .94
    assert l < x < r and t < y < b


def test_air_empty_reward_limit_requires_paired_evidence():
    original = Image.open(Path(__file__).with_name("reward_limit_air.png"))
    for region in ((190,10,345,45),(450,300,545,337)):
        view = original.copy()
        view.paste(30,region)
        gray = np.asarray(view.convert("L"),dtype=np.int16)
        title, _ = rules._settlement_anchor(gray,"reward_limit_air_title")
        button = rules._match_button(gray,"reward_limit_air_next",.80)
        assert not (title >= .80 and button is not None)
