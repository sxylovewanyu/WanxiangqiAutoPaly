"""Read-only bridge from battlefield screenshots to Ali's offline test inputs."""
from __future__ import annotations

from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from time import perf_counter
import sys

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
ENGINE_ROOT = Path(__file__).resolve().parents[1]
BATTLEFIELD_ROOT = ENGINE_ROOT.parent / "WanxiangqiBattlefieldState"


def _int(value, lo=0, hi=None):
    return value if type(value) is int and value >= lo and (hi is None or value <= hi) else None


def _named(row):
    return (row.get("state") == "recognized"
            and isinstance(row.get("name"), str) and bool(row["name"].strip()))


def strategy_frame(annotation, observed):
    """Never substitute annotated or previous-frame data for missing visual results."""
    frame = dict(annotation)
    frame.pop("image", None)
    state = observed.get("state") or {}
    shop = observed.get("shop") or {}
    bench = observed.get("bench") or {}
    refresh = shop.get("refresh") or {}
    upgrade = observed.get("upgrade") or {}
    phase = ("battle" if state.get("phase") == "战斗" else
             "prep" if observed.get("is_preparation") is True else None)
    shop_open = {"open": True, "closed": False}.get(shop.get("state"))
    cards = shop.get("slots")
    shop_rows = None
    if shop_open is True and isinstance(cards, list):
        shop_rows = [None] * 4
        for row in cards:
            slot = _int(row.get("slot"), 1, 4)
            cost = _int(row.get("price"))
            if slot is not None and _named(row) and cost is not None:
                shop_rows[slot - 1] = {"name": row["name"], "cost": cost}

    hand_rows = bench.get("slots")
    known_categories = {"hero", "secret", "effect", "equipment", "talent"}
    complete = (bench.get("state") in ("empty", "confirmed")
                and isinstance(hand_rows, list)
                and _int(bench.get("slot_count")) == len(hand_rows)
                and all(_named(row) and row.get("category") in known_categories for row in hand_rows))
    heroes = [r["name"] for r in hand_rows if r["category"] == "hero"] if complete else None
    # Recognized non-heroes are positive evidence even if another slot is unknown.
    hand = ([r["name"] for r in hand_rows if _named(r)
             and r.get("category") in known_categories - {"hero"}]
            if isinstance(hand_rows, list) else None)

    free, price = None, None
    if shop_open is True and shop.get("locked") is False:
        remaining = _int(refresh.get("remaining"))
        if refresh.get("kind") in ("free", "temporary") and remaining is not None:
            free = remaining > 0
        elif refresh.get("kind") == "paid":
            free = False
            price = _int(refresh.get("cost_energy"), 1)
    can_level = upgrade.get("sufficient_energy") if upgrade.get("kind") == "visible" else None
    frame.update(phase=phase, round=_int(state.get("round"), 1), health=_int(observed.get("health"), 1, 60),
                 tier=_int(observed.get("level"), 1, 6), energy=_int(observed.get("energy")),
                 bench=heroes, hand=hand, shop_open=shop_open, shop=shop_rows,
                 free_refresh=free, refresh_price=price,
                 can_level=can_level if type(can_level) is bool else None)
    return frame


def image_report(annotation, observed, choose):
    frame = strategy_frame(annotation, observed)
    if frame["phase"] != "prep":
        reason = "当前帧识别为战斗" if frame["phase"] == "battle" else "当前帧没有通过备战详情检查"
        advice = {"round": frame["round"], "action": "hold", "reason": reason}
    else:
        advice = choose(frame)
    return {"image": annotation["image"], "observation": observed, "strategy_input": frame,
            "advice": advice}


def _battlefield_api(project_root=None):
    root = Path(project_root or BATTLEFIELD_ROOT).expanduser().resolve()
    expected = root / "battlefield_state.py"
    if not expected.is_file():
        raise ValueError(f"找不到战场识别工程：{root}（可指定 --ali-battlefield-root）")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    api = import_module("battlefield_state")
    if Path(api.__file__).resolve() != expected:
        raise ValueError("当前进程已载入另一份战场识别工程")
    return api


def format_observation(data, source):
    """One line per call; distinguish missing data from a confirmed empty slot."""
    state, shop, bench = (data.get(k) or {} for k in ("state","shop","bench"))

    def value(raw):
        return "未知" if raw is None else str(raw)

    def label(row):
        state = row.get("state")
        if state in ("empty","sold"):
            return "空位" if state == "empty" else "已售"
        if state in ("card_back","occluded","not_read"):
            return {"card_back":"牌背","occluded":"遮挡","not_read":"未读取"}[state]
        name = row.get("name")
        if not name:
            return "未识别"
        return " ".join(str(name).split()) + ("（不可用）" if row.get("disabled") else "")

    def slots(rows, count, missing):
        if type(count) is not int or count < 0:
            return "未确认"
        if count == 0:
            return "空"
        by_id = {r.get("slot",i):r for i,r in enumerate(rows or (),1)}
        return "、".join(f"{i}={label(by_id[i]) if i in by_id else missing}" for i in range(1,count+1))

    opened = shop.get("state")
    miss = {"closed":"折叠","not_visible":"不可见"}.get(opened,"未读取" if shop.get("slots") is None else "未识别")
    store = slots(shop.get("slots") if opened == "open" else None,4,miss)
    hand = slots(bench.get("slots"),bench.get("slot_count"),"未识别")
    if bench.get("state") == "not_visible":
        hand = "不可见"
    ref = shop.get("refresh") or {}
    kind, left, cost = ref.get("kind"),ref.get("remaining"),ref.get("cost_energy")
    if opened != "open":
        refresh = miss
    elif kind in ("free","temporary"):
        refresh = f"{'免费' if kind == 'free' else '临时'}×{value(left)}"
    elif kind == "paid":
        refresh = f"收费 {value(cost)} 能量"
    elif kind == "count_only":
        refresh = f"免能量×{value(left)}（类型未识别）"
    else:
        refresh = "未识别"
    phase = state.get("scene_phase") or state.get("phase")
    return (f"识别[{source}] {value(phase)} 回合 {value(state.get('round'))} | "
            f"商店：{store} | 备战：{hand} | 能量 {value(data.get('energy'))} | "
            f"等级 {value(data.get('level'))} | 刷新 {refresh}")


def ali_current_board(view, engine, *, direct=False, last_round=None):
    """Classify a live board from local evidence; abstain on a partial transition."""
    ws = engine.ws
    rules = ws.state_rules
    from wanxiangqi_state_rules import four_choice_foreground
    if four_choice_foreground(view):
        return None  # selection overlay must be routed by the main scene reader
    from fast_scene import (_native_board_size, _prep_shop_state, fast_scene, rank_round)
    from fast_foreground import blocked
    if not _native_board_size(view):
        return None
    hud = engine.player_hud(view)
    health = getattr(hud,"health",None)
    if type(health) is not int or not 1 <= health <= 60:
        return None
    stats = rules.battle_stats_visible(view)
    if hud.clover is True or stats:
        if direct and (ws.ali_observation.maple_choices(view)
                       or rules._has_single_talent_preview(view)
                       or (rules._has_hero_card_row(view) and not rules.heartbeat_shop_icon_visible(view))):
            return None
        # No clover absence inference on an interrupted board; combat fast path
        # needs both own-HUD clover and positive damage panel, plus known round.
        if hud.clover is not True or (not stats and not direct):
            return None
        round_no,score,margin = rank_round(view)
        if direct and round_no is None:
            round_no = last_round
        if (round_no is None or rules.paired_settlement(view) is not None
                or blocked(view,ws.live_foreground,ws.protection_cancel_point)):
            return None
        opened = _prep_shop_state(view,rules)
        if opened is None:
            return None
        rule = rules._board_result("备战-商店展开" if opened else "备战-商店折叠",
                                   round(score*100,1),{},True)
        vote = dict(ali_hud_verified=True,battle_stats_verified=bool(stats),
                    combat_shop_verified=True,
                    heartbeat_shop_icon=rules.heartbeat_shop_icon_visible(view),
                    fast_scene={"round_score":score,"round_margin":margin})
        return ws.Scene(round_no,ws.STATE_BATTLE,None,rule,vote)
    if direct:
        # Ownership was transferred by an already-confirmed in-game scene.
        # The current player's HP plus absence of a clover is preparation;
        # a missing ready button, ring, or shop control is not a phase veto.
        # Only positively identified foreground screens leave the board route.
        if (rules.paired_settlement(view) is not None
                or blocked(view,ws.live_foreground,ws.protection_cancel_point)
                or ws.ali_observation.maple_choices(view)
                or rules.talent_back_result(view) is not None
                or ws.scene_bridge.positive_nonprep_warning(view)):
            return None
        from wanxiangqi_action_regions import choice_card_layout
        opened = _prep_shop_state(view,rules)
        layout = choice_card_layout(view)
        if layout is not None and layout[0] in (3, 5) and opened is not True:
            return None
        # Face-up central talent cards have a distinct dark description area.
        # Work on a compact frame rather than re-running the old board gate.
        import numpy as np
        import cv2
        from PIL import Image
        hsv = cv2.cvtColor(np.asarray(view.convert("RGB").resize((552,345), Image.Resampling.BOX)),
                           cv2.COLOR_RGB2HSV)
        if ws._talent_columns(hsv):
            return None
        if rules._has_single_talent_preview(view):
            return None
        round_no,score,margin = rank_round(view)
        if round_no is None:
            round_no=last_round
        rule=rules._board_result("备战-商店展开" if opened is True else "备战-商店折叠",
                                 round(score*100,1),{},False)
        if opened is None:
            rule.shop_open=None
        vote = dict(ali_hud_verified=True,prep_phase_fallback=True,direct_hud_phase=True,
                    heartbeat_shop_icon=opened,
                    battle_stats_verified=False,
                    fast_scene={"round_score":score,"round_margin":margin})
        return ws.Scene(round_no,ws.STATE_PREP,None,rule,vote)
    scene = fast_scene(view,engine,allow_board_fallback=True,preparation_only=True,allow_ali=True)
    if scene is None or scene.rule.shop_open is None:
        return None
    if scene.round is None:
        if not direct or last_round is None:
            return None
        scene = ws.Scene(last_round,scene.state,scene.screen,scene.rule,scene.vote)
    scene.vote["ali_hud_verified"] = True
    return scene


def heartbeat_reader(strategy, project_root=None):
    """Construct one reader and log the result of every live call."""
    api = _battlefield_api(project_root)
    legacy_bench = getattr(strategy,"_bench_identify_module",lambda:None)()
    engine = api.ExistingEngine(ENGINE_ROOT, strategy_module=strategy, offline=False,
                                bench_module=legacy_bench)
    report = engine.warm()
    def read(view, scene, *, include_shop=True):
        observed = api.recognize_state(view, engine=engine, scene=scene, include_shop=include_shop)
        print(format_observation(observed, "战场"), flush=True)
        return observed
    def fast_level(view):
        progress = engine.progress(view)
        return progress.level if progress is not None else None
    def fast_current_board(view):
        return ali_current_board(view,engine)
    read.fast_level = fast_level
    read.fast_energy = engine.energy
    read.fast_upgrade = engine.upgrade
    read.fast_current_board = fast_current_board
    read.scan_board = lambda view, last_round=None: ali_current_board(view,engine,direct=True,last_round=last_round)
    read.player_hud = engine.player_hud
    read.preload_report = report
    read.shared_bench_module = legacy_bench is not None
    return read


class ImageReplay:
    def __init__(self, project_root=None):
        with redirect_stdout(sys.stderr):
            api = _battlefield_api(project_root)
            self.engine = api.ExistingEngine(ENGINE_ROOT)
            self.read = api.recognize_preparation
            self.engine.warm()

    def run(self, annotation, base, choose):
        from PIL import Image
        name = annotation["image"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError("image 必须是本地截图路径")
        path = (base / Path(name).expanduser()).resolve()
        with redirect_stdout(sys.stderr), Image.open(path) as screenshot:
            start = perf_counter()
            observed = self.read(screenshot, engine=self.engine)
            elapsed = (perf_counter() - start) * 1000
        report = image_report(annotation, observed, choose)
        report["recognition_ms"] = round(elapsed, 3)
        return report
