from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from PIL import Image
import pytest
import wanxiangqi_state_rules as rules
import wanxiangqi_strategy as strategy


@pytest.mark.parametrize("color", ["copper","silver"])
def test_real_talent_backs_wait_without_exit(color):
    view=Image.open(Path(__file__).with_name(f"talent_back_{color}.png"))
    rule=rules.judge(view)
    assert rule.label == rules.TALENT_BACK_WAIT
    assert strategy.read_frame_state(view,rule,vote={},foreground_hint=(None,None)) == (None,strategy.STATE_TALENT,None)
    player=SimpleNamespace(talent_screen_since=9,_blocked=Mock(return_value=False),_block=Mock(),talk=Mock(),key=Mock())
    strategy.Player.talent_step(player,SimpleNamespace(rule=rule,view=view))
    assert player.talent_screen_since == 0
    player.key.assert_not_called()


def test_one_missing_back_is_not_three_card_selection():
    v=Image.open(Path(__file__).with_name("talent_back_copper.png"))
    v.paste((37,45,55),(258,125,301,184))
    assert rules.talent_back_result(v) is None


def test_confirmed_single_talent_preview_still_closes():
    player=SimpleNamespace(talent_selected_at=1,talent_screen_since=9,talk=Mock(),key=Mock())
    f=SimpleNamespace(rule=SimpleNamespace(label="天赋选择后-天赋预览"))
    strategy.Player.talent_step(player,f)
    player.key.assert_called_once_with(f,"blank","关闭天赋预览")
