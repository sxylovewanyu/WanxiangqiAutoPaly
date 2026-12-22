import json
import subprocess
import sys

import pytest

from wanxiangqi.ali_strategy import choose, CARRY, ENGINE, COINER, OPENER, TANK


def unit(n, count=0, awake=False):
    return {"name": n, "equipment_count": count, "awakened": awake}


def prep(r=4, **state):
    return {"round": r, "phase": "prep", "tier": 2, "board": [], "bench": [], **state}


def core(c=3, w=1, tank=1, *, awake=True):
    return [unit(CARRY, c, awake), unit(ENGINE, w, awake), unit(COINER, 1, awake), unit(TANK, tank)]


def test_opening_deploy_priority_and_missing_pieces():
    out = choose(prep(1, tier=1, bench=[OPENER, COINER], free_slots=2))
    assert (out["action"], out["card"], out["zone"]) == ("deploy", COINER, "rear")
    out = choose(prep(1, tier=1, bench=[OPENER], free_slots=1))
    assert (out["action"], out["card"]) == ("deploy", OPENER)


def test_opening_uses_available_filler():
    assert choose(prep(2, tier=1, bench=["狂铁"], free_slots=1))["card"] == "狂铁"


def test_yuanfang_four_purchase_limit_and_free_refresh():
    s = prep(1, tier=1, yuanfang_purchased=2, board=[unit(COINER, awake=True)],
             shop_open=True, energy=5, can_level=True, free_refresh=True,
             shop=[{"name": COINER, "cost": 3}, {"name": OPENER, "cost": 2}])
    assert choose(s)["card"] == OPENER
    s["board"].append(unit(OPENER))
    assert choose(s)["card"] == COINER
    assert choose(dict(s, yuanfang_purchased=4))["action"] == "level_up"
    assert choose(dict(s, shop=[]))["action"] == "refresh_free"
    assert choose(dict(s, shop=[], free_refresh=False))["action"] == "level_up"


def test_yuanfang_finish_at_level_two_without_overbuying():
    s = prep(3, tier=2, yuanfang_purchased=3, shop_open=True, energy=5,
             shop=[{"name": COINER, "cost": 3}])
    assert choose(s)["card"] == COINER
    assert choose(dict(s, yuanfang_purchased=4))["action"] == "hold"


def test_unknown_count_can_upgrade_and_ban_does_not_stall():
    s = prep(4, tier=1, yuanfang_purchased=4, yuanfang_count_unknown=True,
             board=[unit(OPENER)], shop_open=True, energy=10, can_level=True,
             free_refresh=False)
    assert choose(s)["action"] == "level_up"
    assert choose(dict(s, yuanfang_purchased=1, yuanfang_count_unknown=False,
                       heluo_banned=True, free_refresh=True))["action"] == "level_up"


def test_opening_transient_does_not_guess_target():
    assert choose(prep(3, tier=1, board=[unit(OPENER)], hand=["转瞬牌"], verified_transient=["转瞬牌"]))["action"] == "review_transient"


def test_shop_requires_energy_and_current_slot():
    rows = [{"name": ENGINE, "cost": 2}, {"name": CARRY, "cost": 3}]
    assert choose(prep(shop=rows, energy=2, shop_open=True))["slot"] == 1
    assert choose(prep(shop=rows, energy=3, shop_open=True))["slot"] == 2
    assert choose(prep(shop=rows, energy=3, shop_open=False))["action"] == "hold"


def test_do_not_buy_awakening_for_missing_hero_already_on_bench():
    rows = [{"name": CARRY, "cost": 3}, {"name": TANK, "cost": 3}]
    assert choose(prep(5, bench=[CARRY], shop=rows, energy=3, shop_open=True))["card"] == TANK


def test_umbrella_bind_checks_current_target_and_existing_binding():
    s = prep(6, board=[unit(CARRY)], hand=["枫叶舞"])
    assert choose(dict(s, umbrella="unbound"))["target"] == CARRY
    assert choose(dict(s, umbrella="bound_other"))["action"] == "review"
    assert choose(s)["action"] == "hold"


def test_change_yuanfang_target_then_feed_next_frame():
    s = prep(5, board=core(), hand=["古币"], umbrella="bound_carry")
    assert choose(dict(s, yuanfang_target="盾山"))["action"] == "set_yuanfang_target"
    assert choose(dict(s, yuanfang_target="武则天"))["target"] == ENGINE
    assert choose(s)["action"] == "hold"


@pytest.mark.parametrize("rows", [core(c=2, w=2), core(c=2, tank=3), core(c=None)])
def test_never_feed_when_gear_destination_is_uncertain(rows):
    assert choose(prep(10, board=rows, hand=["古币"], yuanfang_target=ENGINE))["action"] == "hold"


def test_restore_unique_gear_count_before_feeding():
    out = choose(prep(10, board=core(2, 2), hand=["日渊", "古币"], yuanfang_target=ENGINE))
    assert (out["action"], out["target"]) == ("equip", CARRY)


def test_survival_need_moves_defensive_gear_above_riyuan():
    out = choose(prep(10, board=core(2), hand=["日渊", "名刀"], carry_needs_survival=True))
    assert out["card"] == "名刀·司命"


def test_broken_coin_not_assumed_equivalent():
    s = prep(10, board=core(), hand=["破损古币"], yuanfang_target=ENGINE, umbrella="bound_carry")
    assert choose(s)["action"] == "hold"
    assert choose(dict(s, broken_coin_verified=True))["target"] == ENGINE
    assert choose(dict(s, broken_coin_verified=True, board=core(awake=False)))["action"] == "hold"


def test_zhongkui_gear_cannot_tie_carry():
    s = prep(12, board=core()+[unit("钟馗", 2)], hand=["破晓", "寒霜侵袭"])
    assert choose(s)["action"] == "hold"
    assert choose(dict(s, board=core(4)+[unit("钟馗", 2)]))["target"] == "钟馗"


def test_talent_choice_marks_tie_break_as_policy():
    s = prep(6, phase="talent", board=core(), offers=["幸运硬币", "零钱兑换", "多彩古币"])
    assert choose(s)["card"] == "幸运硬币"
    assert choose(dict(s, offers=["零钱兑换"]))["card"] == "零钱兑换"
    fallback = choose(dict(s, offers=["零钱兑换", "多彩古币"], board=core(awake=False)))
    assert (fallback["action"], fallback["card"], fallback["offer_index"]) == ("choose_talent", "零钱兑换", 0)


def test_auction_awakening_over_growth_and_survival_over_long_term():
    s = prep(12, phase="auction", board=core(awake=False), offers=["天籁琴音", "神明垂佑", "破境之证"])
    assert choose(s)["card"] == "天籁琴音"
    assert choose(dict(s, board=core(), carry_needs_survival=True))["card"] == "神明垂佑"


def test_team_levels_are_not_donated_without_confirmation():
    s = prep(12, board=core(), hand=["众星拱月"])
    assert choose(s)["action"] == "hold"
    assert choose(dict(s, can_spare_team_levels=True))["target"] == CARRY


def test_dismantle_never_touches_final_roster():
    s = prep(12, board=core(4)+[unit(OPENER, 3)], hand=["武装分解"], dismantle_target_verified=True)
    assert choose(dict(s, dismantle_target=CARRY))["action"] == "hold"
    assert choose(dict(s, dismantle_target=OPENER))["target"] == OPENER


def test_level_uses_condition_instead_of_round_number():
    s = prep(8, board=core(), shop_open=True, energy=10, can_level=True, can_fill_next_slot=True, umbrella="bound_carry", yuanfang_target=ENGINE)
    assert choose(dict(s, stable=True))["action"] == "level_up"
    assert choose(dict(s, stable=False, free_refresh=True))["action"] == "refresh_free"
    assert choose(dict(s, stable=True, board=core(awake=False)))["action"] == "hold"
    assert choose(dict(s, stable=True, umbrella=None))["action"] == "hold"
    assert choose(dict(s, round=4, stable=True))["action"] == "level_up"


def test_paid_refresh_requires_positive_cost_budget_and_actual_missing_card():
    s = prep(7, shop_open=True, energy=7, refresh_price=2, refresh_energy_reserve=5, refresh_target_cost=3)
    assert choose(s)["action"] == "refresh"
    assert choose(dict(s, energy=6))["action"] == "hold"
    assert choose(dict(s, refresh_price=0))["action"] == "hold"
    assert choose(dict(s, board=core()[:-1]+[unit(TANK, 1, True)]))["action"] == "hold"


@pytest.mark.parametrize("round_no", [2, 3, 4, 8])
def test_one_book_level_requires_confirmed_yuanfang_awakening_at_any_round(round_no):
    s = prep(round_no, tier=1, can_level=True, energy=7, shop_open=True)
    assert choose(s)["action"] == "hold"
    assert choose(dict(s, board=[unit(COINER, awake=False)]))["action"] == "hold"
    assert choose(dict(s, board=[unit(COINER, awake=None)]))["action"] == "hold"
    assert choose(dict(s, board=[unit(COINER, awake=True)]))["action"] == "level_up"


def test_one_book_keeps_looking_for_yuanfang_past_round_three():
    s = prep(5, tier=1, can_level=True, energy=7, shop_open=True, board=[unit(COINER)])
    assert choose(dict(s, free_refresh=True))["action"] == "refresh_free"
    assert choose(dict(s, shop=[{"name": COINER, "cost": 3}]))["card"] == COINER
    assert choose(dict(s, ready_to_awaken=[COINER]))["action"] == "awaken"


def test_transition_or_missing_board_does_not_generate_action():
    assert choose(prep(7, phase="battle", hand=["日渊"]))["action"] == "hold"
    assert choose(prep(7, board=None, hand=["日渊"]))["action"] == "hold"
    assert choose(prep(7, board=[unit(CARRY), unit(CARRY)]))["action"] == "hold"


def test_invalid_inputs_fail_closed_and_empty_shop_slot_keeps_its_number():
    assert choose([])["action"] == "hold"
    assert choose(prep(board=["公孙离"]))["action"] == "hold"
    s = prep(shop_open=True, energy=4, shop=[None, {"name": CARRY, "cost": 3}])
    assert choose(s)["slot"] == 2


def test_module_cli_replays_ordered_states(tmp_path):
    f = tmp_path / "states.json"
    f.write_text(json.dumps([prep(1, bench=[COINER], free_slots=1), prep(12, board=core(), hand=["古币"], yuanfang_target=ENGINE, umbrella="bound_carry")]), encoding="utf-8")
    out = subprocess.check_output([sys.executable, "-B", "-m", "wanxiangqi.ali_strategy", str(f)], text=True)
    assert [r["action"] for r in json.loads(out)] == ["deploy", "use_effect"]


def test_main_script_routes_ali_offline_before_live_setup(monkeypatch, tmp_path, capsys):
    import wanxiangqi_strategy as live
    f = tmp_path / "ali.json"
    f.write_text(json.dumps(prep(1, bench=[COINER], free_slots=1)), encoding="utf-8")
    def no_live(*args, **kwargs):
        raise AssertionError("offline entry point must not initialize the game")
    monkeypatch.setattr(live.wa, "clean_old_captures", no_live)
    monkeypatch.setattr(live.wa, "start_output_log", no_live)
    assert live.main(["--ali-replay", str(f)]) == 0
    assert json.loads(capsys.readouterr().out)["card"] == COINER
    with pytest.raises(SystemExit) as exc:
        live.main(["--ali-replay", str(f), "--execute"])
    assert exc.value.code == 2


@pytest.mark.parametrize("r", [2, 5, 10])
def test_one_book_strict_refresh_cost_and_urgency(r):
    s = prep(r, tier=1, shop_open=True, energy=5, refresh_price=2,
             refresh_energy_reserve=2, refresh_target_cost=3)
    assert choose(s)["action"] == "refresh"
    assert choose(dict(s, energy=4))["action"] == "hold"
    assert choose(dict(s, refresh_target_cost=None))["action"] == "hold"
    assert choose(dict(s, must_survive_next_round=True))["action"] == "hold"
    assert choose(dict(s, energy=0, free_refresh=True))["action"] == "refresh_free"


def test_tier_overrides_round_and_shop_prioritizes_live_needs():
    s = prep(2, tier=2, shop_open=True, energy=3, shop=[{"name": n, "cost": 3}
                                                      for n in (CARRY, ENGINE, TANK)])
    assert choose(s)["card"] == CARRY
    assert choose(dict(s, frontline_falls_early=True))["card"] == TANK
    assert choose(dict(s, board=[unit(CARRY)], hand=["古币"]))["card"] == ENGINE
    assert choose(dict(s, tier=1, free_refresh=True))["action"] == "refresh_free"


def test_opening_does_not_stock_fillers_or_spend_awakening_on_filler():
    s = prep(2, tier=1, board=[unit(OPENER)], shop_open=True, energy=2,
             shop=[{"name": "狂铁", "cost": 1}])
    assert choose(dict(s, free_slots=0))["action"] == "hold"
    assert choose(dict(s, free_slots=1))["card"] == "狂铁"
    assert choose(dict(s, free_slots=0, board=[unit(TANK)], hand=["妙音"]))["action"] == "hold"
    assert choose(dict(s, free_slots=1, shop=s["shop"]+[{"name": COINER, "cost": 2}]))["card"] == COINER


def test_asks_for_new_coin_evidence_and_never_spams_unconfirmed_coin():
    s = prep(9, board=core(), hand=["精致古币"], yuanfang_target=ENGINE,
             umbrella="bound_carry")
    first = choose(s)
    assert (first["action"], first["target"], first["verify_target"], first["quantity"],
            first["verification_required"]) == ("use_effect", ENGINE, CARRY, 1, True)
    assert choose(dict(s, umbrella=None))["action"] == "hold"
    probe = {"round": 9, "equipment_count": 3, "card": "精致古币", "before_level": 20}
    assert choose(dict(s, coin_verification=probe))["action"] == "review_coin"
    assert choose(dict(s, coin_verification=dict(probe, after_level=20)))["action"] == "review_coin"
    assert not choose(dict(s, coin_verification=dict(probe, after_level=22)))["verification_required"]
    assert choose(dict(s, round=10, coin_verification=dict(probe, after_level=22)))["verification_required"]
    assert choose(dict(s, board=core(4), coin_verification=dict(probe, after_level=22)))["verification_required"]


def test_survival_response_beats_coin_and_recommends_review_not_blind_move():
    s = prep(12, board=core(), hand=["古币", "神明垂佑"], yuanfang_target=ENGINE,
             umbrella="bound_carry", carry_needs_survival=True)
    assert choose(s)["card"] == "神明垂佑"
    assert choose(dict(s, hand=[]))["action"] == "review_position"
    assert choose(dict(s, carry_needs_survival=False, frontline_falls_early=True,
                       hand=[]))["target"] == TANK


def test_post_two_upgrade_checks_next_slot_and_immediate_survival():
    s = prep(10, board=core(), shop_open=True, energy=5, can_level=True, stable=True,
             umbrella="bound_carry", yuanfang_target=ENGINE, can_fill_next_slot=True)
    assert choose(s)["action"] == "level_up"
    assert choose(dict(s, can_fill_next_slot=None))["action"] == "hold"
    assert choose(dict(s, must_survive_next_round=True))["action"] == "hold"
    assert choose(dict(s, frontline_falls_early=True))["action"] == "review_position"


@pytest.mark.parametrize("fn,state", [
    ("decide_umbrella_and_link", prep(board=[unit(CARRY)])),
    ("decide_deploy", prep(1, tier=1, bench=[COINER], free_slots=1)),
    ("decide_awakening", prep(board=[unit(ENGINE)], ready_to_awaken=[ENGINE])),
    ("decide_coin", prep(board=core(), hand=["古币"], umbrella="bound_carry", yuanfang_target=ENGINE)),
    ("decide_purchase", prep(shop_open=True, energy=3, shop=[{"name": CARRY, "cost": 3}])),
    ("decide_later_upgrade", prep(board=core(), shop_open=True, energy=5, stable=True,
                                 can_level=True, can_fill_next_slot=True,
                                 umbrella="bound_carry", yuanfang_target=ENGINE)),
    ("decide_refresh", prep(shop_open=True, energy=5, free_refresh=True)),
])
def test_choose_calls_the_decision_function(monkeypatch, fn, state):
    import wanxiangqi.ali_strategy as ali
    monkeypatch.setattr(ali, fn, lambda *_, **__: {"action": "function_called", "branch": fn})
    assert ali.choose(state) == {"action": "function_called", "branch": fn}


def test_unknown_link_text_and_falsey_malformed_shop_are_not_trusted():
    s = prep(board=core(), hand=["古币"], umbrella="bound_carry")
    for target in ("未识别", [], 0, None):
        assert choose(dict(s, yuanfang_target=target))["action"] == "hold"
    assert choose(dict(s, yuanfang_target="unassigned"))["action"] == "set_yuanfang_target"
    assert choose(prep(shop={}, shop_open=True, free_refresh=True, energy=5))["reason"] == "商店槽位数据无效"


@pytest.mark.parametrize("card,col_right,col_left,row", [
    (TANK, 6, 2, 1), ("钟馗", 4, 4, 2), ("程咬金", 5, 3, 2), (ENGINE, 6, 2, 2),
    (COINER, 4, 4, 4), (CARRY, 5, 3, 4), (OPENER, 6, 2, 1),
])
def test_formation_maps_each_hero_for_both_sides(card, col_right, col_left, row):
    s = prep(tier=1 if card == OPENER else 2, bench=[card], free_slots=1)
    assert choose(s)["cell"] == {"row": row, "column": col_right}
    assert choose(dict(s, formation_side="left"))["cell"] == {"row": row, "column": col_left}


def test_formation_does_not_claim_occupied_or_unread_cell_is_usable():
    s = prep(board=[unit(OPENER)], bench=[TANK], free_slots=1)
    out = choose(s)
    assert out["cell_status"] == "occupancy_unknown"
    assert out["preferred_cell"] == {"row": 1, "column": 6}
    assert "cell" not in out
    blocked = choose(dict(s, board=[dict(unit(OPENER), cell=[1, 6])]))
    assert blocked["action"] == "review_position" and blocked["occupied_by"] == [OPENER]
    assert "cell" not in blocked
    assert choose(dict(s, board=[dict(unit(OPENER), cell=[1, 5])]))["cell"]["column"] == 6
    assert "cell" not in choose(dict(s, formation_side="unknown"))


def test_invalid_formation_returns_zone_only(monkeypatch):
    import wanxiangqi.ali_strategy as ali
    def invalid():
        raise ValueError("bad formation config")
    monkeypatch.setattr(ali, "load_formation", invalid)
    out = choose(prep(bench=[CARRY], free_slots=1))
    assert out["zone"] == "rear" and out["cell_status"] == "invalid_formation"
    assert "cell" not in out


def test_observed_auction_fallbacks_are_advisory_and_contextual():
    for turn, card, cap in [(3, "赵云", 2), (7, "杨玉环", 4), (11, "扶摇直上", 2)]:
        frame = dict(round=turn, phase="auction", offers=[card])
        advice = choose(frame)
        assert (advice["action"], advice["card"], advice["suggested_bid_cap"]) == (
            "recommend_auction", card, cap
        )
        if card != "扶摇直上":
            assert choose(dict(frame, bench=[card]))["action"] == "review"
    assert choose(dict(round=7, phase="auction", offers=["杨玉环", "公孙离"]))["card"] == "公孙离"

@pytest.mark.parametrize("hero", [CARRY, ENGINE, COINER, TANK, "钟馗", "程咬金", OPENER])
def test_ali_mandatory_auction_price_is_capped_at_three(hero):
    advice = choose(dict(round=4, phase="auction", offers=[hero]))
    assert (advice["card"], advice["suggested_bid_cap"]) == (hero, 3)


def test_ali_auction_prefers_carry_then_empress_then_configured_order():
    frame = dict(round=4, phase="auction", must_heroes=["盾山", "程咬金", "李元芳"])
    assert choose(dict(frame, offers=["盾山", "李元芳", "武则天", "公孙离"]))["card"] == CARRY
    assert choose(dict(frame, offers=["盾山", "李元芳", "武则天"]))["card"] == ENGINE
    assert choose(dict(frame, offers=["李元芳", "盾山"]))["card"] == TANK
    assert choose(dict(frame, offers=["李元芳", "盾山", "盾山"]))["card"] == COINER
