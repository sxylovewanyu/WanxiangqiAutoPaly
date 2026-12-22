from types import SimpleNamespace as NS
from unittest.mock import Mock
from PIL import Image
import wanxiangqi_strategy as w

def test_catalog_effect_metadata_is_not_a_player_special(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,1)
    p.use_bench_card=Mock(return_value=True)
    frame=NS(view=Image.new("RGB",(160,100)),state=w.STATE_PREP)
    card={"text":"研读会","catalog_exact":True,"match":{"category":"效果牌","item":{"name":"研读会"}},"special_card":{"kind":"effect","use_target_mode":"none","stage":"shop_effect"},"bbox":[.4,.8,.1,.1]}
    assert p._ali_try_bench_effect(frame,[card])
    p.use_bench_card.assert_called_once_with(frame,card,"研读会",None)

def test_empty_talent_returns_esc_space(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    player=w.Player(False,1)
    player.key=Mock(return_value=True)
    monkeypatch.setattr(w.wa,"read_selection_options",lambda *a,**kw:[])
    monkeypatch.setattr(w.wa,"actionable_talent_options",lambda *a,**kw:[])
    frame=NS(view=Image.new("RGB",(160,100)),state=w.STATE_TALENT,round=4)
    player._ali_offer(frame)
    player.key.assert_called_once_with(frame,"blank_esc_first","退出天赋详情")
