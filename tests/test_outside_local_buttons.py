from pathlib import Path
from PIL import Image
import wanxiangqi_state_rules as r
import wanxiangqi_strategy as s
import wanxiangqi_lineups as lineups

def test_ace_next_is_a_current_frame_local_button(monkeypatch):
    monkeypatch.setattr(lineups,"ali_mode",True)
    v=Image.open(Path(__file__).with_name("outside_ace_third_air.png"))
    rule=r.local_outside_rule(v)
    assert rule.label=="局外-结算-王牌展示"
    assert rule.reward_next_point.bbox
    scene=s._read_scene(v)
    assert scene.screen["name"]=="局外·王牌展示"
    assert scene.screen["label"]=="下一步"
    assert .88<scene.screen["click"][0]<.93

def test_ace_next_requires_current_button_and_independent_badge():
    v=Image.open(Path(__file__).with_name("outside_ace_third_air.png"))
    for box in ((480,309,518,325),(15,280,75,340)):
        copy=v.copy()
        copy.paste((0,0,0),box)
        assert r.local_outside_rule(copy) is None


def test_ali_fixed_ace_screen_returns_calibrated_action_without_button(monkeypatch):
    monkeypatch.setattr(lineups,"ali_mode",True)
    v=Image.open(Path(__file__).with_name("outside_ace_third_air.png"))
    v.paste((0,0,0),(480,309,518,325))
    rule=r.local_outside_rule(v, infer_fixed=True)
    assert rule.label=="局外-结算-王牌展示"
    assert .88 < rule.reward_next_point[0] < .93
    scene=s._read_scene(v)
    assert scene.screen["label"]=="下一步"
    assert scene.screen["click"] == rule.reward_next_point
    v.paste((0,0,0),(15,280,75,340))
    assert r.local_outside_rule(v, infer_fixed=True) is None

def test_gold_rank_medal_recovers_without_score_text(monkeypatch):
    monkeypatch.setattr(lineups,"ali_mode",True)
    v=Image.open(Path(__file__).with_name("outside_rank_gold_holdout.png"))
    rule=r.local_outside_rule(v,infer_fixed=True)
    assert rule.label=="局外-结算-段位得分"
    assert .88 < rule.reward_next_point[0] < .93
    scene=s._read_scene(v)
    assert scene.screen["label"]=="下一步"
