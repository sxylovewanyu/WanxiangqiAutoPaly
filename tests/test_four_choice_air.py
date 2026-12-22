from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image
import pytest
import wanxiangqi_action_regions as regions
import wanxiangqi_state_rules as rules
import wanxiangqi_strategy as strategy


@pytest.mark.parametrize('index', [1, 2])
def test_actual_weak_left_edge_hero_four_choice_is_not_board(index):
    view = Image.open(Path(__file__).with_name(f'air_four_choice_{index}.png')).convert('RGB')
    assert regions.choice_card_layout(view) == (4, (0, 1, 2, 3))
    assert rules.four_choice_foreground(view)
    result = rules.judge(view)
    assert result.label == rules.HERO_FOUR_CHOICE
    assert result.selection_kind == '英雄'
    assert strategy.read_frame_state(view, result, vote={}, foreground_hint=(None,None)) == (
        None, strategy.scene_bridge.SELECTION, None)
    from wanxiangqi.ali_image_replay import ali_current_board
    # Do not allow either direct or heartbeat board fast paths to consume this
    # foreground, even when the cached round or background HUD are valid.
    hud = Mock(return_value=SimpleNamespace(health=60, clover=False))
    engine = SimpleNamespace(ws=strategy, player_hud=hud)
    for direct in (False, True):
        assert ali_current_board(view, engine, direct=direct, last_round=5) is None
    hud.assert_not_called()


def test_geometry_does_not_override_distinct_shop_marker(monkeypatch):
    view = Image.open(Path(__file__).with_name('air_four_choice_1.png')).convert('RGB')
    monkeypatch.setattr(rules, '_shop_proves_board', lambda gray: True)
    assert not rules.four_choice_foreground(view)
