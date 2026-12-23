"""Offline scene vote adapter for the actual automation screenshot path."""
from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np
from scene_votes_shared import SceneVotes, classify_votes, BOARD_FEATURES

from wanxiangqi.paths import ROOT
BOARD_WAIT = "局内-棋盘阶段待确认"
AUCTION_WAIT = "拍卖-阶段待确认"
AUCTION_CURTAIN = "拍卖-切入动画"
SCENE_WAIT = "局内-识别冲突"
SELECTION = "局内-锦囊选择"
WAIT_STATES = frozenset({BOARD_WAIT, AUCTION_WAIT, AUCTION_CURTAIN, SCENE_WAIT})


@lru_cache(maxsize=1)
def _detector():
    bank = SceneVotes(ROOT / "config")
    if not BOARD_FEATURES.issubset(bank.bank):
        raise ValueError("缺少 Vision 棋盘裁切模板，请运行 tools/sync_scene_votes.py")
    return bank


def read_votes(view):
    if view.width < 320 or view.height < 180:
        return {}
    image = cv2.cvtColor(np.asarray(view.convert("RGB")), cv2.COLOR_RGB2BGR)
    work = _detector().score(image)
    result = classify_votes(work)
    result["scores"] = {key: round(value, 4) for key, value in work.items()}
    return result


def positive_nonprep_warning(view):
    """Only positive warning/observer evidence, never the old board quorum."""
    from scene_votes_shared import THRESHOLDS
    image = cv2.cvtColor(np.asarray(view.convert("RGB")), cv2.COLOR_RGB2BGR)
    scores = _detector().score(image, keys={"battle_warning","spectator","wait"})
    return any(value >= THRESHOLDS[key] for key,value in scores.items())


def preferred_template_bank(previous, vote):
    """Previous verified family permits optimization only if this frame agrees."""
    if previous in {"备战","战斗","拍卖","强化选择"}:
        family = vote.get("family")
        context = vote.get("board_context", {})
        board_and_round = (
            context.get("confirmed") and context.get("has_players_or_field")
            and {"board_controls","round"} <= set(vote.get("deciding_features", ()))
            and not vote.get("vetoes")
        )
        if family == "preparation" and (prep_vote_clear(vote) or board_and_round):
            return "preparation"
        if family == "auction" and not vote.get("transition"):
            return "auction"
    if (isinstance(previous, str) and previous.startswith("局外")
            and not vote.get("family") and not vote.get("board_context", {}).get("confirmed")):
        # The state-rule layer must also find a present-frame match-room button.
        return "outside"
    return None


def prep_vote_clear(vote):
    """A visible phase button can remain behind an overlay. Require the lower HUD too."""
    context = vote.get("board_context", {})
    if vote.get("prep_controls_verified"):
        return True
    return (vote.get("family") == "preparation"
            and vote.get("screen_id") in {"board_folded_start", "board_folded_ready"}
            and context.get("confirmed")
            and {"board_energy", "board_level"} <= set(context.get("matched", ())))


def prep_route_clear(vote):
    # Phase fallback is not proof that a preparation button is present.
    return prep_vote_clear(vote) or bool(vote.get("prep_phase_fallback"))


def ali_hud_phase(state, screen, rule, vote, read_hud):
    """Use the local player's current HP and clover, not the old five-vote gate."""
    if (read_hud is None or screen is not None
            or state not in {"未识别", BOARD_WAIT, "局内-棋盘", "备战", "战斗"}
            or getattr(rule, "selection_kind", None)
            or str(getattr(rule,"label","") or "").startswith(("拍卖","局外","对局准备","战斗结束"))
            or vote.get("family") == "auction" or vote.get("transition")
            or vote.get("reason") == "auction_preparation_conflict"
            or set(vote.get("vetoes", ())) & {"spectator","wait","battle_warning","battle_stats"}):
        return None
    hud = read_hud()
    health = getattr(hud,"health",None)
    if type(health) is not int or not 1 <= health <= 60:
        return None  # not a confirmed player HP row; leave the existing scene result alone
    vote["ali_hud_verified"] = True
    vote["prep_phase_fallback"] = getattr(hud,"clover",None) is not True
    return "备战" if vote["prep_phase_fallback"] else "战斗"


def ali_prep_action_phase(frame):
    """Accept current Ali HUD prep evidence for in-match board actions only."""
    vote = getattr(frame, "visual_vote", {}) or {}
    rule = getattr(frame, "rule", None)
    return (getattr(frame, "state", None) == "备战"
            and getattr(frame, "screen", None) is None
            and not getattr(frame, "scene_hold", False)
            and not getattr(rule, "selection_kind", None)
            and not str(getattr(rule, "label", "") or "").startswith(
                ("拍卖", "局外", "对局准备", "战斗结束", "天赋", "锦囊"))
            and vote.get("ali_hud_verified") is True
            and vote.get("family") != "auction"
            and not vote.get("transition")
            and vote.get("reason") != "auction_preparation_conflict"
            and not set(vote.get("vetoes") or ()) & {
                "spectator", "wait", "battle_warning", "battle_stats"})


def select_state(state, screen, rule, vote, *, ready_visible, auction_open_text=None,
                 auction_phase_text=None, prep_exact_text=None, folded_board_visible=None, open_shop_ready=False):
    """Return routing only. Never generate click coordinates or authorization."""
    label = str(getattr(rule, "label", "") or "")
    family = vote.get("family")
    vetoes = set(vote.get("vetoes", ()))
    vote.pop("prep_phase_fallback", None)
    vote.pop("prep_fallback_evidence", None)
    vote.pop("auction_raise_fallback", None)
    if (screen is not None or state == "当前回合确认"
            or (state.startswith("局内-") and state not in WAIT_STATES and state != "局内-棋盘")
            or state in {"局外","对局准备","结束"}
            or label.startswith(("局外","对局准备","战斗结束"))):
        return state, screen
    if vote.get("reason") == "auction_preparation_conflict":
        return SCENE_WAIT, None
    if getattr(rule, "selection_kind", None) and family != "auction":
        return SELECTION, None
    if family == "auction" or state == "拍卖":
        if (vote.get("transition") or label in {"拍卖完成","拍卖等待","拍卖-未开启"}
                or family in {"board","preparation"}
                or vetoes & {"spectator","wait","battle_warning","battle_stats"}):
            return AUCTION_WAIT, None
        if family == "auction" and vote.get("screen_id") == "auction_active":
            return "拍卖", None
        phase = (auction_phase_text() if auction_phase_text is not None
                 else "active" if auction_open_text is not None and auction_open_text() else "unknown")
        if phase == "waiting":
            return AUCTION_WAIT, None
        if phase == "active":
            return "拍卖", None
        # A recognized auction with an unknown phase uses the existing
        # raise strategy, which still reads the actual next bid on the card.
        vote["auction_raise_fallback"] = True
        return "拍卖", None
    if state == "强化选择":
        return state, screen
    if "spectator" in vetoes or "wait" in vetoes:
        return BOARD_WAIT, None
    if vetoes & {"battle_warning", "battle_stats"} and state != "战斗":
        return BOARD_WAIT, None
    if state == "战斗":
        return state, screen
    # An open shop can cover the bench/level anchors used by the folded-board
    # quorum. The exact current ready button plus independent shop controls,
    # round title and board controls prove this alternative layout.
    if (open_shop_ready and family in {"preparation","board"} and not vetoes
            and not vote.get("transition") and state in {"未识别",BOARD_WAIT,"局内-棋盘","备战"}
            and getattr(rule,"shop_open",None) is True and label=="备战-商店展开-备战中"
            and {"round","board_controls","shop_odds","shop_refresh"} <= set(vote.get("matched",()))
            and prep_exact_text is not None and prep_exact_text()):
        vote["prep_controls_verified"] = True
        vote["prep_fallback_evidence"] = "open_shop_ready"
        return "备战", None
    if (open_shop_ready and family in {None,"preparation","board"} and not vetoes
            and not vote.get("transition") and state in {"未识别",BOARD_WAIT,"局内-棋盘","备战"}
            and getattr(rule,"shop_open",None) is False and label=="备战-商店折叠-备战中"
            and {"board_energy","round"} <= set(vote.get("matched",()))
            and prep_exact_text is not None and prep_exact_text()):
        # A folded shop is a valid prep layout. Round header + energy are
        # independent of the exact ready/start text in the lower right.
        vote["prep_controls_verified"] = True
        vote["prep_fallback_evidence"] = "folded_shop_ready"
        return "备战", None
    if family == "preparation":
        # 单靠旧按钮模板不够。允许棋盘纹理和头像都失配的帧，但只在两个
        # 底栏 HUD 同时在、无覆盖/战斗否决、且按钮 OCR 一致时确认。
        hud=set(vote.get("board_context", {}).get("matched", ()))
        if (not vetoes and prep_exact_text is not None
                and {"board_energy", "board_level"} <= hud and prep_exact_text()):
            vote["prep_controls_verified"]=True
        if prep_vote_clear(vote):
            return "备战", None
    if family == "board":
        context = vote.get("board_context", {})
        hud = set(context.get("matched", ()))
        # A template miss does not erase a button we can read on this frame.
        # Both lower HUD anchors and the board quorum are independent of its text.
        if (not vetoes and context.get("confirmed")
                and {"board_energy", "board_level"} <= hud
                and prep_exact_text is not None and prep_exact_text()):
            vote["prep_controls_verified"] = True
            return "备战", None
        if state == "备战" and not vetoes and ready_visible():
            return state, screen
    if (family in {None, "board", "preparation"} and not vetoes
            and not vote.get("transition")
            and state in {"未识别", BOARD_WAIT, "局内-棋盘", "备战"}):
        # A new board skin may miss the three-feature vote; independently
        # corroborate a folded board using the upper and lower HUD anchors.
        quorum = (family in {"board", "preparation"}
                  and vote.get("board_context", {}).get("confirmed"))
        if quorum or (folded_board_visible is not None and folded_board_visible()):
            vote["prep_phase_fallback"] = True
            vote["prep_fallback_evidence"] = "board_votes" if quorum else "folded_board_hud"
            return "备战", None
    if family in {"board", "preparation"}:
        return (state if state == "局内-棋盘" else BOARD_WAIT), None
    return state, screen

