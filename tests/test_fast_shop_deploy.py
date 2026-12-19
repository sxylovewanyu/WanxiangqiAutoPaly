from types import SimpleNamespace as NS
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image

import wanxiangqi_strategy as w


def prep(shop=True, stamp=101.0):
    return NS(view=Image.new("RGB", (320, 200)), state=w.STATE_PREP, round=8,
              captured_at=stamp, screen=None, rule_shop_open=shop,
              visual_vote={"board_context": {"confirmed": True}})


@pytest.fixture
def player(monkeypatch):
    p = w.Player(False, 1)
    p.execute = True
    p.rounds = 8
    monkeypatch.setattr(w.wa, "record_action_result", Mock())
    return p


def prior(fast=False):
    return {"slot": 1, "name": "甄姬", "round": 8, "clicked_at": 100.0,
            "started_at": 100.0, "price": 3, "energy": 22, "fast": fast,
            "shop_signature": np.zeros((4, 5, 5), dtype=np.uint8)}


def shop(monkeypatch, p, *, raw=22, other_delta=0, vacated="牌背", target="曹操"):
    row = prior()["shop_signature"].copy()
    row[0] = 49
    row[1] = other_delta
    cards = [{"slot": 1, "kind": vacated, "score": 0},
             {"slot": 2, "kind": "英雄", "name": target, "match_name": target,
              "score": .75, "bbox_xyxy_normalized": [.36, .1, .48, .3]}]
    monkeypatch.setattr(w.art, "row_signature", Mock(return_value=row))
    monkeypatch.setattr(w, "frame_shop_cards", Mock(return_value=cards))
    monkeypatch.setattr(w, "frame_energy", Mock(return_value=raw))
    monkeypatch.setattr(w, "bench_cards", Mock(side_effect=AssertionError("bench on buy path")))
    monkeypatch.setattr(p, "buy", Mock(return_value=True))


def test_buy_reserves_energy_and_keeps_guarded_entry(monkeypatch, player):
    shop(monkeypatch, player)
    player.pending_buys = [prior()]
    f = prep()
    assert player._fast_prep_allowed(f)
    assert player._fast_shop_buy(f, {"甄姬", "曹操"})
    player.buy.assert_called_once_with(f, 2, "曹操", 3, 19, fast=True)
    assert player._limit_purchase_energy(21) == 19
    assert player._limit_purchase_energy(19) == 19
    assert player._fast_energy_ceiling is None
    assert player._limit_purchase_energy(20) == 20


@pytest.mark.parametrize("delta,kind,stamp", [(8, "牌背", 101), (0, "", 101), (0, "牌背", 100)])
def test_ambiguous_or_old_shop_frame_falls_back(monkeypatch, player, delta, kind, stamp):
    shop(monkeypatch, player, other_delta=delta, vacated=kind)
    player.pending_buys = [prior()]
    assert not player._fast_shop_buy(prep(stamp=stamp), {"曹操"})
    assert len(player.pending_buys) == 1 and player.pending_buys[0]["name"] == "甄姬"
    player.buy.assert_not_called()


@pytest.mark.parametrize("raw,target", [(2, "曹操"), (22, "甄姬"), (None, "曹操")])
def test_no_fast_click_without_budget_or_on_same_name(monkeypatch, player, raw, target):
    shop(monkeypatch, player, raw=raw, target=target)
    player.pending_buys = [prior()]
    assert not player._fast_shop_buy(prep(), {"曹操", "甄姬"})
    player.buy.assert_not_called()


def test_provisional_second_debit_not_subtracted_twice(player):
    player._fast_energy_ceiling = (8, 19)
    p = dict(prior(True), energy=19)
    player.pending_buys = [p]
    assert player._limit_purchase_energy(22) == 16
    assert player._limit_purchase_energy(19) == 16
    assert player._limit_purchase_energy(16) == 16
    player.pending_buys = []
    player._reserve_confirmed_buy(p, 18)
    assert player._limit_purchase_energy(18) == 16
    player.rounds = 9
    assert player._limit_purchase_energy(22) == 22


def hero(name, stale=False):
    return {"text": name, "catalog_exact": True, "target_stale": stale,
            "match": {"category": "英雄", "item": {"name": name}},
            "bbox_xyxy_normalized": [.4, .8, .48, .91]}


def test_fast_deploy_uses_new_exact_card_without_shop(monkeypatch, player):
    player.board.updated_round = 8
    f = prep(False)
    card = hero("曹操")
    monkeypatch.setattr(w, "frame_population", Mock(return_value=(0, 3)))
    monkeypatch.setattr(w, "bench_cards", Mock(return_value=[card, hero("甄姬", True)]))
    monkeypatch.setattr(w, "frame_shop_cards", Mock(side_effect=AssertionError("shop on deploy path")))
    monkeypatch.setattr(player, "_fill_open_seat", Mock(return_value=True))
    assert player._fast_deploy(f)
    player._fill_open_seat.assert_called_once_with(f, [card], bench_snapshot=("曹操", "甄姬"))


@pytest.mark.parametrize("population,stamp,confirmed", [((1, 3), 101, True),
    ((0, 3), 101, False), ((1, 3), 100, False), ((2, 3), 101, False)])
def test_fast_deploy_confirmation_requires_fresh_increase(monkeypatch, player, population, stamp, confirmed):
    player.watch_deploy[("甄姬", (1, 1))] = (0, 100., None, (), 0)
    monkeypatch.setattr(player.board, "save", Mock())
    one = prep(False, stamp)
    player._settle_deploy_watch(one, population, fast=True)
    assert bool(not player.watch_deploy) == confirmed


def test_never_fast_on_overlay_battle_or_different_round(player):
    f = prep()
    f.screen = {"name": "天赋选择"}
    assert not player._fast_prep_allowed(f)
    f.screen = None
    f.state = w.STATE_BATTLE
    assert not player._fast_prep_allowed(f)
    f.state = w.STATE_PREP
    f.round = 9
    assert not player._fast_prep_allowed(f)


def test_prep_routes_fast_action_before_full_board_read(monkeypatch, player):
    f = prep()
    monkeypatch.setattr(w, "lineup_panel_open", Mock(return_value=False))
    full = Mock(side_effect=AssertionError("read_board_frame on fast path"))
    monkeypatch.setattr(w, "read_board_frame", full)
    monkeypatch.setattr(player, "_fast_shop_buy", Mock(return_value=True))
    deploy = Mock(return_value=True)
    monkeypatch.setattr(player, "_fast_deploy", deploy)
    assert player.prep_step(f)
    deploy.assert_not_called()
    player._fast_shop_buy.return_value = False
    assert player.prep_step(f)
    deploy.assert_called_once_with(f)
    full.assert_not_called()
