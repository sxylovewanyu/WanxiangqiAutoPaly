from itertools import combinations
from types import SimpleNamespace

import pytest

from scene_votes_shared import BOARD_FEATURES, classify_votes
from wanxiangqi_scene_bridge import AUCTION_WAIT, BOARD_WAIT, SELECTION, select_state


def scores(*keys):
    return {key: 1.0 for key in keys}


def route(votes, state="未识别", rule=None, screen=None):
    return select_state(state, screen, rule, votes, ready_visible=lambda: False)


@pytest.mark.parametrize("pair", tuple(combinations(sorted(BOARD_FEATURES), 2)))
def test_any_two_distinct_board_cues_confirm_the_board(pair):
    vote = classify_votes(scores(*pair))
    assert vote["board_context"]["confirmed"]
    assert vote["board_context"]["required"] == 2
    assert vote["family"] == "board"


@pytest.mark.parametrize("key", sorted(BOARD_FEATURES))
def test_one_cue_is_not_enough(key):
    vote = classify_votes(scores(key))
    assert not vote["board_context"]["confirmed"]
    assert vote["family"] is None


def test_bench_energy_takes_board_path_instead_of_waiting_for_third_cue():
    vote = classify_votes(scores("board_bench", "board_energy", "prep_start"))
    assert route(vote) == ("备战", None)


@pytest.mark.parametrize("cue", ["battle_stats", "battle_warning", "spectator", "wait"])
def test_two_board_cues_do_not_override_special_evidence(cue):
    vote = classify_votes(scores("board_bench", "board_energy", "prep_start", cue))
    assert route(vote) == (BOARD_WAIT, None)


def test_auction_overlay_still_has_priority_over_two_board_cues():
    vote = classify_votes(scores("board_bench", "board_energy", "prep_start", "a_left", "a_right"))
    assert vote["family"] == "auction"
    assert route(vote) == (AUCTION_WAIT, None)


def test_explicit_battle_or_foreground_overlay_keeps_its_route():
    vote = classify_votes(scores("board_bench", "board_energy"))
    assert route(vote, state="战斗") == ("战斗", None)
    assert route(vote, rule=SimpleNamespace(selection_kind="英雄", label="锦囊")) == (SELECTION, None)
    overlay = {"name": "局内·英雄资料侧栏"}
    assert route(vote, state="对局准备", screen=overlay) == ("对局准备", overlay)
