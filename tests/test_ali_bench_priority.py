from types import SimpleNamespace as NS
from unittest.mock import Mock
from PIL import Image
import wanxiangqi_strategy as w

def test_recorded_effect_target_no_blood_bar(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,2)
    p.board.target_cell=Mock(return_value=("盾山",(1,6)))
    p.board.heroes["盾山"]=w.BoardHero("盾山",1,6)
    monkeypatch.setattr(w,"board_heroes",Mock(side_effect=AssertionError("no recheck")))
    monkeypatch.setattr(w.wa,"cell_center",lambda *a:(.6,.4))
    assert p.effect_target({"名称":"复印机","目标":{"品阶":[1,3]}},NS(view=object()))==("盾山",(.6,.4))
    assert p._ali_bounded_hero_drop(NS(view=object()),"盾山",(.6,.4))==(.6,.4)

def test_full_bench_stops_buy_and_refresh(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,3); p.rounds=9; p.ali_battlefield_reader=Mock()
    p.board.heroes["盾山"]=w.BoardHero("盾山",1,6)
    p.buy=Mock(return_value=True); p.click=Mock(return_value=True)
    p._ready_tail=Mock(return_value=True)
    p._ali_try_bench_effect=Mock(return_value=False)
    p._equip_point_for_hero=Mock(return_value=None)
    monkeypatch.setattr(w.ali_observation,"heluo_banned",lambda _:False)
    monkeypatch.setattr(w,"frame_refresh_template",lambda _:NS(kind="paid",count=1))
    p.shop_price=Mock(return_value=3)
    raw=[dict(text="未识别") for _ in range(12)]
    f=NS(view=Image.new("RGB",(160,100)),state=w.STATE_PREP,round=9,capture_stamp=3.,_board_bench_cards=raw)
    o=NS(bench_readable=True,shop_open=True,shop_locked=False,energy=10,level=3,shop_cards=[])
    assert not p._ali_prep(f,o,[])
    p._ali_try_bench_effect.assert_called_once()
    p.buy.assert_not_called();p.click.assert_not_called();p._ready_tail.assert_not_called()


"""S2 target and selection contracts used by the actual Ali strategy."""
from types import SimpleNamespace as NS
from unittest.mock import Mock
import wanxiangqi_strategy as ws


def test_s2_catalog_all_target_modes():
    rules = ws.effect_natures()
    assert len(rules) == 118
    assert sum(r["目标类型"] == "hero" for r in rules.values()) == 40
    assert sum(r["目标类型"] == "board_cell" for r in rules.values()) == 1
    assert sum(r["目标类型"] is None for r in rules.values()) == 77
    assert sum(bool(r.get("选择")) for r in rules.values()) == 16


def test_s2_summon_requires_free_cell(monkeypatch):
    p = ws.Player(False, 2)
    p.battlefield_shape = lambda: (1, 2)
    p.reserved_cells = lambda: set()
    p.board.deploy("盾山", (1, 1))
    rule = ws.effect_rule("烽火令")
    assert p.effect_target(rule, NS(view=object())) == ("空格(1,2)", ws.wa.cell_center(p.config, 1, 2))
    p.board.deploy("李元芳", (1, 2))
    assert p.effect_target(rule, NS(view=object())) == (None, None)


def test_s2_awakening_is_required():
    h = ws.BoardHero("测试英雄", 1, 1, faction="逐鹿")
    spec = ws.effect_rule("久经沙场")["目标"]
    for value in (0, 1, 2, 3):
        h.awaken = value
        assert not ws.BoardState.matches(h, spec)
    h.awaken = 4
    assert ws.BoardState.matches(h, spec)


def test_s2_ali_targeted_choice_and_retired_card(monkeypatch):
    monkeypatch.setattr(ws.lineups, "ali_mode", True)
    p = ws.Player(False, 2)
    p.use_effect_card = Mock()
    p.use_bench_card = Mock(return_value=True)
    f = NS(state=ws.STATE_PREP, view=NS())
    p.board.deploy("公孙离", (4, 5))
    def card(name):
        return dict(text=name, bbox=[.4,.86,.08,.11], catalog_exact=True,
                    match={"category":"效果牌", "item":{"name":name}})
    assert not p._ali_try_bench_effect(f, [card("归元复始")])
    p.use_bench_card.assert_not_called()
    c = card("求贤")
    assert p._ali_try_bench_effect(f, [c])
    p.use_effect_card.assert_called_once_with(f, "求贤", target=ws.wa.cell_center(p.config, 4, 5), picks=1, source_card=c)
