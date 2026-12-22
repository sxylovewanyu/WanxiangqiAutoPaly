"""S2 古币伞阿离：离线 JSON / 截图回放，不接触游戏窗口或输入设备。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from functools import lru_cache

CARRY = "公孙离"
ENGINE = "真假女帝·武则天"
COINER = "李元芳"
OPENER = "桑启"
TANK = "盾山"
SUPPORT = ("钟馗", "程咬金")
CORE = (CARRY, ENGINE, COINER, TANK)
FINAL = CORE + SUPPORT
SHOP_CAPS = {OPENER: 1, TANK: 4, COINER: 4, "程咬金": 4}
SHOP_LEVEL_GOALS = {
    2: (ENGINE, TANK),
    3: ("程咬金", "钟馗"),
    4: (CARRY, ENGINE, TANK, "程咬金", "钟馗"),
}
SHOP_GOAL_HEROES = {2: 1, 3: 1, 4: 4}
SHOP_GOAL_COPIES = 4
SHOP_ACCEPT_SCORE = .70
MANDATORY_AUCTION_BID_CAP = 3


def must_buy_offer(rows, priority, energy, eligible, *, returned=False):
    """First affordable confirmed mandatory offer, independently of hand/board copies."""
    if not known_int(energy):
        return None
    order = tuple(dict.fromkeys((CARRY, *(name(n) for n in priority))))
    for target in order:
        if target is None or not eligible(target):
            continue
        for row in rows or ():
            raw, price = row.get("name"), row.get("price")
            valid = (row.get("state")=="recognized" and row.get("kind")=="英雄" if returned
                     else raw==row.get("match_name") and float(row.get("score") or 0)>=SHOP_ACCEPT_SCORE)
            if (name(raw)==target and valid and type(row.get("slot")) is int
                    and 1<=row["slot"]<=4 and known_int(price) and 0<price<=energy):
                return row
    return None


COINS = ("古币", "精致古币", "破损古币")
GROWTH = ("破境之证", "众星拱月", "神明垂佑")
CARRY_GEAR = ("日渊", "名刀·司命", "贤者的庇护")
ALIASES = {"武则天": ENGINE, "真假女帝武则天": ENGINE, "名刀": "名刀·司命", "复活甲": "贤者的庇护", "冰刀": "寒霜侵袭"}
SOURCE = "https://www.bilibili.com/video/BV1HDmdzYEy3/"
FORMATION_PATH = Path(__file__).resolve().parents[1] / "策略" / "阵容预设" / "伞阿离·站位.json"


def name(value):
    if not isinstance(value,str):
        return None
    if value.strip().translate(str.maketrans("．•・‧∙.", "······"))==ENGINE:
        return ENGINE
    return ALIASES.get(value,value)


def known_int(value):
    return type(value) is int and value >= 0


def result(round_no, action, reason, **fields):
    return {"round": round_no, "action": action, "reason": reason, **fields}


def decide_umbrella_and_link(frame, board, hand, umbrella, emit):
    """只推荐当前可确认的伞与元芳联动对象。"""
    if CARRY in board and "枫叶舞" in hand and umbrella == "unbound":
        return emit("bind_umbrella", "枫叶舞明确未绑定，给公孙离", card="枫叶舞", target=CARRY)
    if CARRY in board and umbrella == "bound_other":
        return emit("review", "枫叶舞已绑定别的英雄，先核对回收方式再转伞", target=CARRY)

    if COINER in board and ENGINE in board:
        target = name(frame.get("yuanfang_target"))
        if target == "unassigned" or (target in board and target != ENGINE):
            return emit("set_yuanfang_target", "李元芳从原目标改指定真假女帝", target=ENGINE)
    return None


def _cell(value):
    if (isinstance(value, (tuple, list)) and len(value) == 2
            and all(known_int(n) for n in value)
            and 1 <= value[0] <= 4 and 1 <= value[1] <= 7):
        return tuple(value)
    return None


@lru_cache(maxsize=1)
def load_formation(path=FORMATION_PATH):
    data = json.loads(path.read_text(encoding="utf-8"))
    plans, side = data["站位"], data["默认方案"]
    required = FINAL + (OPENER,)
    if side not in ("right", "left") or set(plans) != {"right", "left"}:
        raise ValueError("站位方案无效")
    for plan in plans.values():
        if set(plan) != set(required) or any(_cell(plan[n]) is None for n in required):
            raise ValueError("阵容格子缺失或越界")
        if len({_cell(plan[n]) for n in FINAL}) != len(FINAL):
            raise ValueError("核心英雄格子重叠")
    return data


def deploy_advice(frame, board, card, zone, reason, emit):
    """返回首选格；只有确认未被占用才把它同时作为建议落点。"""
    base = {"card": card, "zone": zone}
    try:
        data = load_formation()
    except (OSError, ValueError, KeyError, TypeError):
        return emit("deploy", reason, **base, cell_status="invalid_formation")
    side = frame.get("formation_side", data["默认方案"])
    if side not in ("right", "left"):
        return emit("deploy", reason, **base, cell_status="unknown_side")
    target = _cell(data["站位"][side].get(card))
    if target is None:
        return emit("deploy", reason, **base)
    pos = {"row": target[0], "column": target[1]}
    base.update(formation_side=side, preferred_cell=pos)
    occupied = {n: _cell(row.get("cell")) for n, row in board.items()}
    occupants = [n for n, cell in occupied.items() if cell == target]
    if occupants:
        return emit("review_position", "首选格已被占用，先核对站位，不自动换人",
                    **base, cell_status="occupied", occupied_by=occupants)
    if any(cell is None for cell in occupied.values()):
        return emit("deploy", reason, **base, cell_status="occupancy_unknown")
    return emit("deploy", reason, **base, cell_status="available", cell=pos)


def decide_deploy(frame, board, bench, slots, wanted, opening, emit):
    """有空位或调用方启用经目标格验证的尝试时，返回上场建议。"""
    if (known_int(slots) and slots > 0) or frame.get("allow_trial_deploy") is True:
        for card in wanted:
            if card in bench and card not in board:
                zone = "rear" if card in (CARRY, COINER) else "front" if card in (OPENER, TANK) else "middle"
                return deploy_advice(frame, board, card, zone, "先补当前缺失的阵容位", emit)
        fillers = [n for n in ("狂铁", "妲己") if n in bench and n not in board]
        if fillers and (opening or frame.get("stable") is False):
            return emit("deploy", "缺战力先用已知过渡牌", card=fillers[0], zone="front" if fillers[0] == "狂铁" else "rear")
        if frame.get("allow_bench_fill") is True:
            for card in bench:
                if card not in board:
                    return emit("deploy", "有空位，先上备战席已确认的英雄", card=card)
    return None


def decide_awakening(frame, board, hand, needs_awake, opening, emit):
    """根据已确认的觉醒材料推荐觉醒或使用相关效果。"""
    # 不硬猜合成条件。ready_to_awaken 来自清楚的库存/觉醒进度或人工标注。
    for card in (COINER, CARRY, ENGINE, TANK, *SUPPORT):
        if card in board and board[card].get("awakened") is False and card in (frame.get("ready_to_awaken") or ()):
            return emit("awaken", "该英雄已确认可觉醒", card=card)
    effect_awake = ([COINER] if COINER in needs_awake else []) if opening else needs_awake
    if "妙音" in hand and effect_awake:
        return emit("use_effect", "补关键觉醒", card="妙音", target=effect_awake[0])
    if "天籁琴音" in hand and effect_awake:
        return emit("use_effect", "缺觉醒，获得妙音", card="天籁琴音")
    return None


def decide_coin(frame, board, hand, umbrella, is_unique, count, awake, r, emit):
    """决定是否试投一枚、继续投币或停下复核。"""
    if (umbrella == "bound_carry" and COINER in board and ENGINE in board and
            name(frame.get("yuanfang_target")) == ENGINE and is_unique):
        for card in ("精致古币", "古币", "破损古币"):
            if card not in hand or (card == "破损古币" and
                    (not awake(ENGINE) or frame.get("broken_coin_verified") is not True)):
                continue
            probe = frame.get("coin_verification")
            if probe is not None and (not isinstance(probe, dict)
                    or not known_int(probe.get("before_level")) or not known_int(probe.get("after_level"))
                    or probe["after_level"] <= probe["before_level"]):
                return emit("review_coin", "上一枚古币的效果未确认或公孙离未涨级，先核对再投",
                            card=card, target=ENGINE, verify_target=CARRY)
            verified = (isinstance(probe, dict) and probe.get("card") == card
                        and probe.get("equipment_count") == count
                        and probe.get("round") == r)
            return emit("use_effect",
                        "已核对本回合该类型古币的落点" if verified else "先用一枚，核对公孙离使用前后等级",
                        card=card, target=ENGINE, quantity=1, verification_required=not verified,
                        verify_target=CARRY, equipment_count=count)
    return None


def decide_purchase(board, bench, hand, rank, shop, energy, awake, opening, frontline_problem, emit, yuanfang_needed=False):
    """按候选牌优先级和当前能量返回原始商店槽位。"""
    for card in rank:
        if not (card == COINER and yuanfang_needed) and (awake(card) or card in bench):
            continue
        if card in board and card not in CORE:
            continue
        for slot, row in enumerate(shop, 1):
            if row is None:
                continue
            cost = row.get("cost")
            if name(row.get("name")) == card and known_int(cost) and cost <= energy:
                why = ("元芳未觉醒，继续优先拿元芳" if opening and card == COINER and not awake(COINER)
                       else "前排先倒，优先补盾山" if frontline_problem and card == TANK
                       else "有古币和主输出，先补女帝" if card == ENGINE and any(c in hand for c in COINS)
                       else "购买缺失卡或核心觉醒材料" if card in CORE
                       else "购买能立即上场的过渡牌" if opening else "补六人阵容位")
                return emit("buy", why, card=card, slot=slot)
    return None


def decide_later_upgrade(frame, tier, stable_ready, urgent, frontline_problem, survival, emit):
    """二本及以后必须确认升阶能带来当前战力。"""
    if (known_int(tier) and tier >= 2 and stable_ready and not urgent and not frontline_problem
            and not survival and frame.get("can_level") is True and frame.get("can_fill_next_slot") is True):
        return emit("level_up", "双核心已觉醒且当前稳定，确认升本后有牌能上")
    return None


def decide_refresh(frame, needs_search, urgent, energy, emit):
    """先免费刷新，付费后必须留足预算和目标牌价。"""
    if needs_search and frame.get("free_refresh") is True:
        return emit("refresh_free", "核心仍缺，先用已确认的免费刷新")
    reserve = frame.get("refresh_energy_reserve")
    price = frame.get("refresh_price")
    target_cost = frame.get("refresh_target_cost")
    if (needs_search and not urgent and known_int(reserve) and known_int(price) and price > 0
            and known_int(target_cost) and target_cost > 0 and energy - price >= max(reserve, target_cost)):
        return emit("refresh", "刷新后仍能买目标并保留预算", energy_after=energy-price)
    return None


def choose(frame):
    """返回一项建议；调用方必须在动作后提供下一份状态，不能重用旧帧。"""
    if not isinstance(frame, dict):
        return result(None, "hold", "局面必须是 JSON 对象")
    r = frame.get("round")
    emit = lambda action, reason, **fields: result(r, action, reason, **fields)
    if not known_int(r) or r < 1:
        return emit("hold", "回合未确认")
    phase = frame.get("phase")
    if phase not in ("prep", "talent", "auction"):
        return emit("hold", "不在已确认的可决策阶段")

    board_rows = frame.get("board")
    board_known = isinstance(board_rows, list)
    if board_rows is not None and (not board_known or not all(isinstance(row, dict) for row in board_rows)):
        return emit("hold", "棋盘数据格式无效")
    for key in ("bench", "hand", "offers", "verified_transient", "ready_to_awaken", "must_heroes"):
        if key in frame and frame[key] is not None and not isinstance(frame[key], list):
            return emit("hold", f"{key} 数据格式无效")
    board = {name(row.get("name")): row for row in board_rows or []}
    bench = [name(n) for n in (frame.get("bench") or ())]
    hand = [name(n) for n in (frame.get("hand") or ())]
    offers = [name(n) for n in (frame.get("offers") or ())]
    awake = lambda n: board.get(n, {}).get("awakened") is True
    needs_awake = [n for n in (COINER, ENGINE, CARRY, TANK) if n in board and board[n].get("awakened") is False]

    if phase == "talent":
        if "幸运硬币" in offers:
            return emit("choose_talent", "优先保持古币触发；两者并列时取幸运硬币是本策略默认", card="幸运硬币")
        if "零钱兑换" in offers and awake(ENGINE):
            return emit("choose_talent", "女帝已觉醒才启用兑换方案；破损币不按普通币计", card="零钱兑换")
        for index, card in enumerate(offers):
            if card:
                return emit("choose_talent", "没有优先天赋，选择首个可用候选", card=card, offer_index=index)
        return emit("review", "未识别到可用天赋")

    if phase == "auction":
        configured = frame.get("must_heroes")
        mandatory = FINAL + (OPENER,) if configured is None else tuple(map(name, configured))
        for card in dict.fromkeys((CARRY, ENGINE, *mandatory)):
            if card and offers.count(card) == 1:
                label = "武则天" if card == ENGINE else card
                return emit("recommend_auction", f"竞拍必选英雄 {label}", card=card,
                            suggested_bid_cap=MANDATORY_AUCTION_BID_CAP)
        if CARRY in board and frame.get("carry_needs_survival") is True and "神明垂佑" in offers:
            return emit("recommend_auction", "主 C 急需生存，优先立即保命，不自动出价", card="神明垂佑")
        if "天籁琴音" in offers and needs_awake:
            return emit("recommend_auction", "缺核心觉醒，优先拿妙音", card="天籁琴音")
        # 扶摇直上不需要指定棋子。确切的保命和觉醒缺口仍优先。
        if "扶摇直上" in offers:
            return emit("recommend_auction", "棋手直接升一级，满级则回收10能量",
                        card="扶摇直上", suggested_bid_cap=2)
        if CARRY in board:
            for card in ("破境之证", "众星拱月"):
                if card in offers and (card != "众星拱月" or frame.get("can_spare_team_levels") is True):
                    return emit("recommend_auction", "单核资源按当前缺口选择，不自动出价", card=card)
        # 来自手动实盘的保守参考价。只在对应阶段缺少优先项时提示。
        if r <= 3 and "赵云" in offers and "赵云" not in board and "赵云" not in bench:
            return emit("recommend_auction", "前期上场补等级，已有赵云时跳过",
                        card="赵云", suggested_bid_cap=2)
        if 4 <= r <= 10 and "杨玉环" in offers and "杨玉环" not in board and "杨玉环" not in bench:
            return emit("recommend_auction", "中期备选，弦音可推进1至3阶英雄觉醒",
                        card="杨玉环", suggested_bid_cap=4)
        return emit("review", "没有已核实的竞拍优先项")

    if not board_known:
        return emit("hold", "棋盘未确认，不能分配目标或判断是否缺核心")
    if not isinstance(frame.get("bench"), list):
        return emit("hold", "备战席未确认，不能把已有牌当缺牌")
    if None in board or len(board_rows) != len(board):
        return emit("hold", "场上存在未识别或重名目标，不猜操作对象")

    tier = frame.get("tier")
    slots = frame.get("free_slots")
    early = r <= 3
    in_one_book = type(tier) is int and tier == 1
    opening = in_one_book or (not known_int(tier) and early)
    purchased = frame.get("yuanfang_purchased")
    tracked = known_int(purchased)
    frontline_problem = frame.get("frontline_falls_early") is True
    survival = frame.get("carry_needs_survival") is True
    urgent = frame.get("must_survive_next_round") is True
    if opening:
        core_rank = (COINER,)
    elif frontline_problem:
        core_rank = (TANK, CARRY, ENGINE, COINER)
    elif CARRY in board and ENGINE not in board and any(c in hand for c in COINS):
        core_rank = (ENGINE, CARRY, TANK, COINER)
    else:
        core_rank = CORE
    if tracked and purchased >= 4:
        core_rank = tuple(n for n in core_rank if n != COINER)
    wanted = (*core_rank, OPENER) if opening else (*core_rank, *SUPPORT, OPENER)
    if tracked and purchased >= 4 and COINER in bench and COINER not in board:
        wanted = (COINER, *wanted)
    # 只允许当前已经上场的目标；过渡伞若已经绑定，不盲卖或假设可摘。
    umbrella = frame.get("umbrella")
    if (advice := decide_umbrella_and_link(frame, board, hand, umbrella, emit)) is not None:
        return advice
    if (advice := decide_deploy(frame, board, bench, slots, wanted, opening, emit)) is not None:
        return advice
    if (advice := decide_awakening(frame, board, hand, needs_awake, opening, emit)) is not None:
        return advice
    if opening and OPENER in board:
        transient = [c for c in (frame.get("verified_transient") or ()) if name(c) in hand]
        if transient:
            return emit("review_transient", "桑启产出的转瞬牌优先处理，按牌面核对目标", card=transient[0])

    is_unique = False
    if CARRY in board:
        count = board[CARRY].get("equipment_count")
        others = [row.get("equipment_count") for n, row in board.items() if n != CARRY]
        counts_known = known_int(count) and all(known_int(v) for v in others)
        is_unique = counts_known and bool(others) and count > max(others)
        if counts_known and count < 4:
            gear = ("名刀·司命", "贤者的庇护", "日渊") if survival else CARRY_GEAR
            for card in gear:
                if card in hand:
                    return emit("equip", "公孙离优先配装，保命缺口优先", card=card, target=CARRY)
        if survival and "神明垂佑" in hand:
            return emit("use_effect", "公孙离需要立刻补生存", card="神明垂佑", target=CARRY)
        if (advice := decide_coin(frame, board, hand, umbrella, is_unique, count, awake, r, emit)) is not None:
            return advice
        if "武装分解" in hand and frame.get("dismantle_target_verified") is True:
            target = name(frame.get("dismantle_target"))
            if target in board and target not in FINAL and counts_known and board[target]["equipment_count"] >= 3:
                return emit("use_effect", "仅分解已核对的非阵容装备载体", card="武装分解", target=target)
        for card in GROWTH:
            if card in hand and (card != "众星拱月" or frame.get("can_spare_team_levels") is True):
                return emit("use_effect", "单核成长资源给公孙离", card=card, target=CARRY)
        if "破晓" in hand and "钟馗" in board and known_int(board["钟馗"].get("equipment_count")) and board["钟馗"]["equipment_count"] < 4 and is_unique and count > board["钟馗"]["equipment_count"] + 1:
            return emit("equip", "钟馗带破晓，装备后不会与公孙离持平", card="破晓", target="钟馗")
        if "寒霜侵袭" in hand and "钟馗" in board and known_int(board["钟馗"].get("equipment_count")) and board["钟馗"]["equipment_count"] < 4 and is_unique and count > board["钟馗"]["equipment_count"] + 1:
            return emit("equip", "钟馗补寒霜侵袭，不影响古币去向", card="寒霜侵袭", target="钟馗")

    # 过渡牌只有可立即上场才买；同名已在席位但尚未上场时不再囤一张。
    can_deploy = known_int(slots) and slots > 0
    rank = (*core_rank, OPENER) if opening and tracked else (*core_rank, *((OPENER, "狂铁", "妲己") if can_deploy else ())) if opening else (
        *core_rank, *(SUPPORT if not urgent or can_deploy else ()))
    if tracked and purchased < 4 and not opening:
        rank = (COINER, *(n for n in rank if n != COINER))
    if frame.get("opener_bought"):
        rank = tuple(card for card in rank if card != OPENER)
    shop = frame.get("shop")
    if shop is None:
        shop = []
    if not isinstance(shop, list) or not all(row is None or isinstance(row, dict) for row in shop):
        return emit("hold", "商店槽位数据无效")
    energy = frame.get("energy")
    if frame.get("shop_open") is True and known_int(energy):
        ready_to_level = purchased >= 4 if tracked else awake(COINER)
        missing_opener = not frame.get("opener_bought") and OPENER not in board and OPENER not in bench
        if in_one_book and tracked and missing_opener:
            if (advice := decide_purchase(board, bench, hand, (OPENER,), shop, energy, awake,
                                         opening, frontline_problem, emit)) is not None:
                return advice
        free_left = frame.get("free_refresh")
        seeking_opener = missing_opener and free_left is True and slots != 0
        if (in_one_book and ready_to_level and frame.get("can_level") is True
                and not urgent and not seeking_opener and (not tracked or purchased >= 4)):
            return emit("level_up", "购买次数未知，停止买李元芳并继续升级"
                        if frame.get("yuanfang_count_unknown") else "一级目标已达成，升二本")
        if (advice := decide_purchase(board, bench, hand, rank, shop, energy, awake, opening, frontline_problem, emit,
                                      yuanfang_needed=tracked and purchased < 4)) is not None:
            return advice
        if (in_one_book and tracked and purchased < 4
                and (free_left is False or (frame.get("heluo_banned") is True and not seeking_opener))
                and frame.get("can_level") is True):
            return emit("level_up", "一级免费刷新已用完，升二级后继续补足李元芳")
        stable_ready = (all(n in board for n in CORE) and
                        all(awake(n) for n in (CARRY, ENGINE)) and frame.get("stable") is True and
                        umbrella == "bound_carry" and is_unique and name(frame.get("yuanfang_target")) == ENGINE)
        if (advice := decide_later_upgrade(frame, tier, stable_ready, urgent, frontline_problem, survival, emit)) is not None:
            return advice
        needs_search = ((in_one_book and tracked and
                         ((purchased < 4 and not frame.get("heluo_banned"))
                          or missing_opener))
                        or (in_one_book and not tracked and not awake(COINER) and not
                         (COINER in bench and COINER not in board))
                        or (tier == 2 and not stable_ready and
                            (any(n not in board and n not in bench for n in CORE) or bool(needs_awake))))
        refresh_frame = dict(frame, refresh_price=None) if in_one_book and tracked else frame
        if (advice := decide_refresh(refresh_frame, needs_search, urgent, energy, emit)) is not None:
            return advice
        if in_one_book and not tracked and not awake(COINER) and not urgent:
            return emit("hold", "元芳未确认觉醒，且没有安全的刷新预算")

    if survival or frame.get("carry_landing_problem") is True:
        if CARRY in board:
            return emit("review_position", "核对对手切入方向，再换公孙离的后排侧或让前排保护", target=CARRY)
    if frontline_problem and board:
        return emit("review_position", "前排先倒，先复核站位和承伤，不盲换当前棋子",
                    **({"target": TANK} if TANK in board else {}))
    if CARRY in board and any(c in hand for c in COINS):
        return emit("hold", "伞、联动、装备独占或币类型未确认，不盲投")
    if urgent:
        return emit("hold", "当前回合保命优先，不透支刷新冲长期成长")
    return emit("hold", "无已确认的可执行动作；保留当前阵容")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path, help="局面 JSON（单帧或数组）或游戏截图")
    parser.add_argument("--ali-battlefield-root", type=Path, help="截图识别工程路径")
    args = parser.parse_args(argv)
    from wanxiangqi.ali_image_replay import IMAGE_SUFFIXES, ImageReplay
    replay = None

    def evaluate(frame):
        nonlocal replay
        if not isinstance(frame, dict) or "image" not in frame:
            return choose(frame)
        if replay is None:
            replay = ImageReplay(args.ali_battlefield_root)
        return replay.run(frame, args.state.resolve().parent, choose)

    try:
        data = ({"image": str(args.state.resolve())}
                if args.state.suffix.lower() in IMAGE_SUFFIXES
                else json.loads(args.state.read_text(encoding="utf-8")))
        output = [evaluate(frame) for frame in data] if isinstance(data, list) else evaluate(data)
    except (OSError, ValueError, ImportError, RuntimeError) as exc:
        parser.error(f"阿离回放：{exc}")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
