"""S2 棋手镜：结构化训练帧 -> 单步建议。纯离线，无截图、鼠标或游戏客户端依赖。"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path

CAO, XIAO, ZHEN, KE = "曹操", "小乔", "甄姬", "阿轲"
CORE = (CAO, XIAO, ZHEN)
FRONT = (CAO, "刘禅", "赵云", "蔡文姬")
LATE = ("蔡文姬", "裴擒虎", "周瑜", "露娜")
PLANS = (
    "弈星过渡，不付费刷新", "留首张曹操，必要时补前排", "速四，不追过渡对子",
    "四阶找甄姬和小乔", "补缺失发动机，再找阿轲", "天赋补找牌、经济或保命",
    "清点镜片、空间与能量，可提前启动", "优先连打与万镜，不强转",
    "根据战报补前排或切后排", "牌够先小乔，断牌先甄姬", "有拍卖按剩余预算出价",
    "前排稳定后才补周瑜或露娜", "只按已识别敌方主力调整切入侧",
    "被切时拆开甄姬和小乔", "只补能改变下一战的战力",
    "先上场、装备、站位，再找指定牌",
)

def number(value):
    return type(value) is int and value >= 0

def rows(value, key):
    if not isinstance(value, list):
        return None
    if any(not isinstance(x, dict) or not isinstance(x.get(key), str)
           or not x[key] or not isinstance(x.get("name"), str) or not x["name"]
           for x in value):
        return None
    return value if len({x[key] for x in value}) == len(value) else None

@dataclass(frozen=True)
class Limits:
    full_min_seconds: int = 13
    finish_seconds: int = 6

@dataclass
class Pending:
    action: str
    token: str
    target: str | None
    name: str | None
    progress: int | None = None

class MirrorStrategy:
    def __init__(self, limits=None):
        self.limits = limits or Limits()
        self.scope = None
        self.last_frame = -1
        self.pending = None
        self.stage = "idle"
        self.combo = None
        self.locked = False

    def _reset(self):
        self.pending = None
        self.stage = "idle"
        self.combo = None
        self.locked = False

    def step(self, f):
        if not isinstance(f, dict):
            return {"action": "hold", "reason": "局面不是对象", "advisory_only": True}
        r, fid = f.get("round"), f.get("frame_id")
        scoped = f.get("match_id")
        plan = PLANS[min(r, len(PLANS)) - 1] if number(r) and r else None

        def result(action, reason, **fields):
            return dict(action=action, reason=reason, frame_id=fid, round=r,
                        plan=plan, advisory_only=True, **fields)

        def issue(action, reason, target=None, name=None, **fields):
            token = f"{scoped or 'replay'}:{r}:{fid}:{action}"
            self.pending = Pending(action, token, target, name, f.get("mirror_progress"))
            return result(action, reason, target_id=target, card=name, action_id=token,
                          on_unverified="wait_for_new_frame", **fields)

        if f.get("mode") != "training" or f.get("chessmaster") != "镜":
            self._reset()
            return result("hold", "未确认训练模式和棋手镜；不提供可执行建议")
        if not number(fid) or not number(r) or not r:
            return result("hold", "帧号或回合未确认")
        if scoped is not None and not isinstance(scoped, str):
            return result("hold", "对局标识无效")
        if self.scope != (scoped, r):
            if self.scope and scoped == self.scope[0] and r < self.scope[1]:
                return result("hold", "旧回合忽略")
            if self.scope and scoped != self.scope[0]:
                self.last_frame = -1
            self._reset()
            self.scope = (scoped, r)
        if fid <= self.last_frame:
            return result("hold", "旧帧或重复帧")
        self.last_frame = fid
        phase, secs = f.get("phase"), f.get("seconds_left")
        if phase not in ("prep", "talent", "auction"):
            self._reset()
            return result("hold", "已切到非备战/选择阶段，取消待执行计划")
        if self.locked:
            return result("hold", "动作结果不一致，本回合停止自动建议")
        hand, board = rows(f.get("hand"), "id"), rows(f.get("board"), "id")
        popup = f.get("popup")
        if "popup" not in f or (popup is not None and not isinstance(popup, dict)):
            return result("hold", "弹窗状态未确认")
        if self.pending:
            p = self.pending
            e = f.get("verified_event")
            if not isinstance(e, dict) or e.get("action_id") != p.token:
                return result("wait_for_new_frame", "等新帧确认上一步，不重发", pending_action_id=p.token)
            if e.get("ok") is not True:
                self.pending, self.locked = None, True
                return result("hold", "上一步失败或证据冲突，本回合不重试")
            if p.action == "play_original":
                if not e.get("hero_played") == p.name or f.get("last_hero_played") != p.name:
                    self.pending, self.locked = None, True
                    return result("hold", "原牌或最后打出的英雄未能核对")
                self.stage = "mirror"
            elif p.action == "play_mirror":
                mode = e.get("mirror_result")
                removed = hand is not None and not any(c["id"] == p.target for c in hand)
                if not removed or e.get("copied_hero") != p.name or mode not in ("resolved", "card_created"):
                    self.pending, self.locked = None, True
                    return result("hold", "镜片消耗或复制对象不符")
                if mode == "card_created":
                    cid = e.get("copy_id")
                    if not isinstance(cid, str) or not cid or cid == p.target:
                        self.pending, self.locked = None, True
                        return result("hold", "实体副本 ID 未确认")
                    self.stage, self.combo = "copy", (p.name, cid)
                else:
                    self.stage, self.combo = "idle", None
            elif p.action == "play_copy":
                if e.get("hero_played") != p.name:
                    self.pending, self.locked = None, True
                    return result("hold", "复制牌落地未确认")
                self.stage, self.combo = "idle", None
            self.pending = None

        if not number(secs):
            return result("hold", "倒计时未知")
        energy = f.get("energy")
        reserve = f.get("reserve_energy")
        skill_cost = f.get("mirror_skill_cost")
        free_hand = f.get("hand_free_slots")
        urgent = f.get("survival_risk") == "high"
        front_bad = f.get("frontline_falls_early") is True
        damage_bad = f.get("damage_insufficient") is True
        tier = f.get("shop_tier")

        if popup is not None or phase in ("talent", "auction"):
            panel = popup if popup is not None else {"kind": phase, "options": f.get("offers")}
            kind = panel.get("kind")
            options = rows(panel.get("options"), "id")
            if not options or kind not in ("talent", "hero_choice", "auction"):
                return result("review", "未登记选项或弹窗，交人工")
            if secs <= self.limits.finish_seconds:
                return result("review", "倒计时太短，交人工处理选择")
            need = ZHEN if f.get("confirmed_pending_deploy") in (0, 1) else XIAO
            roles = ("stabilize", "find_core", "economy", "growth") if urgent else ("find_core", "economy", "growth", "stabilize")
            def option_score(c):
                role = c.get("role")
                by_role = len(roles) - roles.index(role) if role in roles else 0
                return (c.get("completes_awakening") is True,
                        c["name"] == need, c["name"] in (*CORE, KE), by_role)
            valid = [c for c in options if c.get("known_effect") is True and c.get("actionable") is True
                     and (any(option_score(c)))]
            if kind == "auction":
                valid = [c for c in valid if c.get("approved_bid_target") is True
                         and number(c.get("price")) and number(energy) and number(reserve)
                         and energy - c["price"] >= reserve]
            if not valid:
                return result("review", "没有证据充分且在预算内的候选")
            opt = max(valid, key=option_score)
            action = {"talent":"choose_talent","hero_choice":"choose_hero_offer","auction":"recommend_bid"}[kind]
            return issue(action, "先处理已识别的选择面板", opt["id"], opt["name"], max_price=opt.get("price"))

        if board is None or hand is None:
            return result("hold", "棋盘/手牌未确认，不当成空")
        if not number(energy):
            return result("hold", "能量未知")
        bnames, hnames = {c["name"] for c in board}, {c["name"] for c in hand}
        awake_in_one = {c["name"] for c in board if c.get("awake") is False and c.get("copies_to_awake") == 1}
        cap = f.get("board_capacity")
        can_add = number(cap) and len(board) < cap
        if number(cap) and len(board) > cap:
            return result("hold", "已识别站位数超过容量")
        def playable(c):
            cost = c.get("cost_to_play")
            return (c.get("playable") is True and number(cost) and cost <= energy
                    and (c.get("type") != "hero" or c["name"] in bnames or can_add))
        mirrors = [c for c in hand if c.get("type") == "mirror" and c["name"] == "镜像" and playable(c)]
        heroes = [c for c in hand if c.get("type") == "hero" and playable(c)]
        if self.stage == "mirror":
            if f.get("last_hero_played") != self.combo[0]:
                self.stage, self.combo = "idle", None
                return result("hold", "英雄牌已被插打，取消本组镜片")
            if not mirrors or secs <= self.limits.finish_seconds:
                return result("hold", "没有可确认镜片或来不及完成复制")
            return issue("play_mirror", "本体已确认，直接接镜片", mirrors[0]["id"], self.combo[0],
                         expected=["mirror_consumed", "copied_target_confirmed"])
        if self.stage == "copy":
            n, cid = self.combo
            copy = next((c for c in heroes if c["id"] == cid and c["name"] == n), None)
            if not copy:
                return result("hold", "实体副本当前无法确认或不可打")
            return issue("play_copy", "复制结果为实体手牌，使用该副本", cid, n, expected=["hero_played"])

        # 最后几秒只整理当前持有资源；装备/站位由识别层提供明确目标。
        def finish():
            for action, key in (("equip", "verified_equipment_target"), ("reposition", "verified_position_target")):
                t = f.get(key)
                if (isinstance(t, dict) and t.get("frame_id") == fid and t.get("safe") is True
                        and isinstance(t.get("target_id"), str)
                        and (action != "reposition" or (r >= 13 and f.get("enemy_carry_side") in ("left", "right")
                              or r >= 14 and f.get("backline_threat") is True))):
                    return issue(action, "先用已确认的装备或对位", t["target_id"], destination=t)
            fill = next((c for c in heroes if c.get("immediate_power") is True and c["name"] not in bnames), None)
            if can_add and fill:
                return issue("deploy", "填补已确认空位", fill["id"], fill["name"])
            return result("hold", "没有证据充分的收尾动作")

        if secs <= self.limits.finish_seconds:
            return finish()
        if r >= 16:
            closing = finish()
            if closing["action"] != "hold":
                return closing
        if r <= 3 and not board and can_add and heroes:
            opener = next((c for c in heroes if c["name"] == "弈星"), None)
            opener = opener or next((c for c in heroes if c.get("immediate_power") is True), None)
            if opener:
                return issue("deploy", "早期低投入过渡", opener["id"], opener["name"])

        owned = bnames | hnames
        deployable = set(c["name"] for c in heroes)
        # 没有可用空间或任一核心不可打，不宣称能够完整启动。
        prog = f.get("mirror_progress")
        if type(prog) is not int or not 0 <= prog < 4:
            prog = None
        skill_ready = (f.get("mirror_skill_available") is True and number(skill_cost) and
                       number(reserve) and energy >= reserve + skill_cost and number(free_hand) and free_hand > 0)
        full = (r >= 7 and secs >= self.limits.full_min_seconds and number(tier) and tier >= 4
                and number(free_hand) and free_hand >= 2 and set(CORE) <= (bnames | deployable)
                and bool(awake_in_one & deployable) and prog is not None
                and len(mirrors) + int(skill_ready) >= 4 - prog)
        wan = next((c for c in hand if c.get("type") == "wanjing" and c["name"] == "万镜" and playable(c)), None)
        useful_board = len(bnames & {*CORE, KE})
        if wan and secs >= self.limits.full_min_seconds and number(free_hand) and free_hand >= 4:
            if useful_board >= 3 and (len(bnames) == 4 or urgent):
                return issue("play_wanjing", "万镜已在手，核对当下场上目标和接牌空间", wan["id"], wan["name"])
        pending_entries = f.get("confirmed_pending_deploy")
        lead = []
        if (front_bad or urgent) and CAO in awake_in_one:
            lead.append(CAO)
        if number(pending_entries) and pending_entries <= 1:
            lead.append(ZHEN)
        if number(pending_entries) and pending_entries >= 2 and XIAO in awake_in_one:
            lead.append(XIAO)
        if damage_bad:
            lead.append(KE)
        lead.extend(n for n in (XIAO, CAO, ZHEN, KE) if n in awake_in_one)
        if ZHEN not in lead and (full or urgent or number(pending_entries) and pending_entries <= 1):
            lead.append(ZHEN)
        pick = next((c for n in lead for c in heroes if c["name"] == n and
                     (n in awake_in_one or n == ZHEN or n == KE and damage_bad)), None)
        small = (urgent or r >= 8 and bool(awake_in_one & deployable) or
                 r >= 8 and number(pending_entries) and pending_entries <= 1)
        if pick and (full or small) and (mirrors or skill_ready):
            if XIAO not in bnames and pick["name"] == ZHEN and XIAO in deployable:
                xiao = next(c for c in heroes if c["name"] == XIAO)
                return issue("deploy", "先让小乔在场，再接甄姬", xiao["id"], XIAO)
            if not mirrors:
                return issue("gain_mirror", "预留费用后领取本轮可用镜片")
            self.stage, self.combo = "original", (pick["name"], pick["id"])
            return issue("play_original", "完整启动" if full else "小启动：先转一组",
                         pick["id"], pick["name"], launch="full" if full else "small")

        if (r >= 2 and (urgent or front_bad or r >= 4) and can_add):
            order = (CAO, "刘禅", "赵云", "蔡文姬", XIAO, ZHEN) if urgent or front_bad else CORE
            ready = next((c for n in order for c in heroes if c["name"] == n and n not in bnames), None)
            if ready:
                return issue("deploy", "现成核心进场，不先刷新", ready["id"], ready["name"])

        if type(f.get("shop_open")) is not bool:
            return result("hold", "商店开合未知")
        shop = f.get("shop")
        known_shop = isinstance(shop, list) and all(isinstance(c, dict) for c in shop)
        candidates = []
        if urgent or front_bad:
            candidates.extend(n for n in FRONT if n not in owned)
        if r == 1 and "弈星" not in owned and not board:
            candidates.append("弈星")
        if r >= 2 and CAO not in owned:
            candidates.append(CAO)
        if r >= 4 and number(tier) and tier >= 4:
            priority = (XIAO, ZHEN) if number(pending_entries) and pending_entries >= 2 else (ZHEN, XIAO)
            candidates.extend(n for n in (*priority, KE) if n not in owned)
            if r >= 12 and f.get("frontline_stable") is True:
                candidates.extend(n for n in LATE if n not in owned and
                                  (n != "露娜" or f.get("sunset_sea_open") is True
                                   and f.get("worthy_preparation_target") is True))
        if f["shop_open"] and known_shop and number(reserve):
            for n in dict.fromkeys(candidates):
                for c in shop:
                    price, slot = c.get("price"), c.get("slot")
                    if (c.get("name") == n and c.get("available") is True and number(price) and
                            type(slot) is int and 1 <= slot <= 4 and energy - price >= reserve and
                            number(free_hand) and free_hand > 0 and sum(x.get("slot") == slot for x in shop) == 1):
                        return issue("buy", "按当前缺口购买已确认卡牌", f"shop:{slot}", n, price=price)
        upgrade = f.get("upgrade_cost")
        if (r >= 2 and number(tier) and tier < 4 and number(upgrade) and upgrade > 0
                and number(reserve) and energy - upgrade >= reserve and board and not urgent and not front_bad):
            return issue("upgrade", "保留必要预算后升到四本方向")
        missing = [n for n in candidates if n in CORE and n not in owned]
        if (2 <= r <= 8 and skill_ready and len(mirrors) < 4
                and (number(tier) and tier >= 4 or f.get("upgrade_budget_secured") is True)
                and not urgent and secs >= self.limits.full_min_seconds):
            return issue("gain_mirror", "升本或购牌预算已保留，积攒启动镜片")
        if r == 1 and not board and can_add and f["shop_open"] and known_shop and number(reserve):
            pool = [c for c in shop if c.get("available") is True and c.get("immediate_power") is True
                    and isinstance(c.get("name"), str) and number(c.get("price"))
                    and energy - c["price"] >= reserve and type(c.get("slot")) is int and 1 <= c["slot"] <= 4
                    and sum(x.get("slot") == c["slot"] for x in shop) == 1]
            if pool and number(free_hand) and free_hand > 0:
                c = min(pool, key=lambda x: (x["price"], x["slot"]))
                return issue("buy", "无弈星，购买已确认能上场的低成本牌", f"shop:{c['slot']}", c["name"], price=c["price"])
        price = f.get("refresh_cost")
        if (r >= 4 and number(tier) and tier >= 4 and missing and f["shop_open"] and known_shop
                and f.get("shop_locked") is False and number(price) and number(reserve)
                and number(free_hand) and free_hand > 0 and energy - price >= reserve
                and secs >= self.limits.full_min_seconds and not urgent
                and not any(c.get("available") is True and c.get("name") in missing for c in shop)):
            return issue("refresh", "四阶只为缺失核心刷新，保留后续费用", search_for=list(dict.fromkeys(missing)))
        return finish()

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("replay", type=Path, help="单帧对象或帧数组的 JSON 文件")
    args = p.parse_args(argv)
    try:
        data = json.loads(args.replay.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    if not isinstance(data, (list, dict)):
        p.error("JSON 顶层必须是帧对象或帧数组")
    state = MirrorStrategy()
    frames = data if isinstance(data, list) else [data]
    print(json.dumps([state.step(frame) for frame in frames], ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
