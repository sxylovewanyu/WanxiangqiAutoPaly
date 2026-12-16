"""Card text review for S2 2.0.1.2. No runtime click authorization."""
from collections import Counter
import csv
import json
from pathlib import Path

TARGETED_EFFECTS = set("""7093 7092 311002 3110023 313007 307001 313011 7040 7095 7550
322002 322001 7537 7037 7041 7062 311003 7073 7074 7541 7549 7081 307002 7547
7545 7538 313009 7536 7530 7539 7083 7064 7089 313012 7076 10403 7127 10404
7113 7102 7124""".split())

# count of options is null if the public text does not provide it.
EFFECT_CHOICES = {
    "7051":(3,1,"1阶英雄牌"), "7052":(3,1,"2阶英雄牌"),
    "7053":(3,1,"3阶英雄牌"), "7054":(3,1,"4阶英雄牌"), "7055":(3,1,"5阶英雄牌"),
    "7038":(4,1,"英雄牌"), "7063":(5,2,"英雄牌"), "7540":(3,1,"有登场词条的英雄牌"),
    "313010":(3,1,"逐鹿英雄牌"), "7082":(4,1,"基础装备"),
    "7090":(3,1,"特殊装备或天赋装备"), "7096":(5,1,"特殊装备或天赋装备"),
    "7105":(5,1,"3～5阶英雄牌"), "7125":(3,1,"觉醒幻形法器"),
    "7095":(3,1,"基础装备"), "7064":(3,1,"与指定英雄同阵营的英雄牌"),
}
PLAYER_CHOICES = {
    "92010":(None,1,"枫叶舞强化"),"92004":(None,1,"枫叶舞强化"),
    "92001":(None,1,"枫叶舞强化"),"92003":(None,1,"枫叶舞强化"),
    "92002":(None,1,"枫叶舞强化"),"93210":(3,1,"终极宝藏"),
    "93410":(3,1,"冻结强化"),"93508":(3,1,"机关"),"93910":(2,1,"命运馈赠"),
    "94309":(4,1,"至高决策"), "95010":(None,1,"武器改造方案"),
    "95136":(None,1,"飞行器特性模块"), "665104":(None,1,"获取神秘力量的天赋"),
    "93756":(3,1,"2阶天赋"),"93763":(3,1,"3阶天赋"), "93764":(3,1,"特殊装备牌"),
    "93784":(5,2,"觉醒幻形法器"),"93785":(3,1,"棋手6级专属天赋"),
    "664009":(3,1,"棋手技能所选阵营的天赋"),
}

# Locally reviewed related cards with an explicit use action/target or an
# immediate output; other related entries are not silently made playable.
PLAYER_HERO_TARGET = set("93200 663308 93733 93755 93761 93772 93781 94110".split())
PLAYER_SELECTION_CONTEXT = {
    "91110":"神奇小鹿候选", "91111":"神奇小鹿候选", "91112":"神奇小鹿候选",
    "91113":"神奇小鹿候选", "91115":"神奇小鹿候选",
}
PLAYER_NO_TARGET = set("""90810 91010 92110 92210 92410 92501 92502 92503 92504 92510 93110 663109
93201 93202 93203 93204 93205 93211 93212 93213 93214 93215 93216
93610 93710 93742 93741 93732 93731 93743 93744 93751 93752 93753 93754 93757
93762 93766 93767 93768 93769 93770 93771 93773 93780 93782 93783 93810 93811 94010""".split())

CONFLICTS = {
    "7127":"旧项目标为二次选择；S2 牌面是先指定英雄，再和系统找出的最高等级英雄交换。",
    "7113":"旧项目限制 1～3 阶；S2 牌面允许 1～4 阶。",
    "91010":"旧项目标为指定敌方；这份 S2 牌面显示为临时刷新和折扣，不指定敌方。",
    "93410":"旧项目标为立即生效；S2 牌面包含随机三个强化中选一。",
    "93910":"旧项目标为立即生效；S2 牌面包含两个馈赠中选一。",
    "7105":"旧项目候选类别为任意牌；S2 牌面限定 3～5 阶英雄牌。",
}

def condition(field, op, value, note=None):
    row={"field":field,"op":op,"value":value}
    if note:
        row["note"]=note
    return row

def make_use(row):
    rid,kind=row["raw_id"],row["kind"]
    u={"target_mode":"unknown","target_kind":None,"target_count":None,"target_filters":[],
       "preconditions":[],"effective_conditions":[],"effect_triggers":[],"acquisition_conditions":[],
       "post_use_choice":None,"interaction_context":"unverified","review_status":"needs_verification",
       "preconditions_scope":"未逐项实机验证；空数组不代表客户端没有其他限制",
       "auto_action_verified":False,"notes":[]}
    if rid in CONFLICTS:
        u["notes"].append(CONFLICTS[rid])
    def mode(target="none", kind=None, count=0, context="card_effect"):
        u.update(target_mode=target,target_kind=kind,target_count=count,interaction_context=context,
                 review_status="card_text_reviewed")
    def filt(field, op, value, note=None):
        u["target_filters"].append(condition(field,op,value,note))
    def pre(field, op, value, note=None):
        u["preconditions"].append(condition(field,op,value,note))
    def effective(field, op, value, note=None):
        u["effective_conditions"].append(condition(field,op,value,note))
    def trigger(field, op, value, note=None):
        u["effect_triggers"].append(condition(field,op,value,note))
    def acquire(field, op, value, note=None):
        u["acquisition_conditions"].append(condition(field,op,value,note))
    def choice(data):
        total,select,category=data
        u["post_use_choice"]={"candidate_count":total,"select_count":select,"category":category}
    if kind=="player_ability_info":
        u.update(target_mode="not_applicable",interaction_context="atlas_information_card",
                 review_status="not_hand_action_record")
        u["notes"].append("本条是棋手档案说明，按实际入手牌或独立棋手技能另行判断。")
        return u
    if kind=="effect":
        mode("specified","hero",1) if rid in TARGETED_EFFECTS else mode()
        if rid=="7093":
            mode("specified","board_cell",1)
            filt("legal_summon_cell","eq",True)
        elif u["target_kind"]=="hero":
            filt("eligible_friendly_hero","eq",True,"可选中的己方英雄；具体可交互区域以实机为准。")
        for faction,ids in {"河洛":{"311002","3110023","311003"},"逐鹿":{"313011","313012","7530"},
                            "建木":{"7545"},"三分之地":{"7539"}}.items():
            if rid in ids:filt("faction","eq",faction)
        if rid in {"7041","7083"}:filt("zone","eq","battlefield")
        if rid=="7083":filt("hero_level","gte",10,"牌面写10级以上；旧项目按最低10级。")
        if rid=="7530":filt("awakened","eq",True)
        if rid=="307001":filt("tier","between",[1,3])
        if rid=="7113":filt("tier","between",[1,4])
        if rid=="7073":filt("keyword","contains","整备")
        if rid=="7074":filt("keyword","contains","登场")
        if rid in EFFECT_CHOICES:choice(EFFECT_CHOICES[rid])
        if rid in {"7095","7081"}:
            effective("target_equipped_item_count","gte",1,"想置换或重构装备时需有装备；无装备时客户端是否允许使用待实测。")
        if rid=="7089":
            effective("target_equipped_item_count","gte",0,"零件装备也有能量收益；不可错标成必须有装备。")
        if rid=="7541":
            effective("akomia_core_level","gt",0,"核心需有可夺取等级才能获益；不等同于需要选核心。")
        if rid=="3110023":
            u["notes"].append("仍须指定河洛英雄，但不会增加目标等级。")
        if rid in {"7536","10404","7041","7083","7127"}:
            effective("other_friendly_hero_count","gte",1,"涉及另一个英雄、被夺取英雄或承接者；无其他英雄时客户端行为待实测。")
        if rid=="7083":effective("other_friendly_hero_count","gte",3,"有3个不同承接者才能完整生效，不当作客户端硬门槛。")
        if rid=="7113":effective("eligible_non_field_tier5_pool","gte",1)
        if rid in {"7032","7104","7066","7534","7128","7079","7080","7558","7535","313001","313008","313013","313014","7107"}:
            effective("matching_field_hero_count","gte",1,"需有可复制、强化或符合阵营／词条的英雄才有对应效果；不等同于手动指定英雄。")
        if rid in {"322002","322001"}:
            trigger("awakened_friendly_hero_count","gte",2,"每满2名觉醒英雄提高加成；不到2名仍有基础效果。")
        if rid=="7545":trigger("target_awakened","eq",True,"决定产出觉醒法器；非觉醒目标仍可用。")
        if rid=="7115":trigger("first_time_chessmaster_health_reaches_zero","eq",True,"保护触发时机，不是用牌前要求。")
        if rid=="7120":trigger("chessmaster_at_max_level","eq",True,"改为获得能量，不会因满级而不可用。")
        if rid=="7550":trigger("target_next_death","eq",True,"触发追加等级；不要求先阵亡才能用。")
        if rid=="7553":trigger("held_rounds","gte",1,"持有回合决定收益；刚获得时有零收益。")
        if rid in {"7529","7552"}:effective("unobtained_faction_reward_item_count","gte",1,"奖励不重复；全拿完时的使用行为待实测。")
        if rid in {"7106","7123"}:
            u["notes"].append("只获得其他牌；目标要求属于生成后的卡，不能套到本卡。")
        return u
    if kind=="linked_atlas_card" and rid=="641008":
        mode("specified","hero",1,"equip")
        filt("legal_wearer","eq",True,"装备应给合法目标，不能当作无对象锦囊；是否仅小鹿可穿未核实。")
        effective("accepts_equipment","eq",True)
        return u
    if rid in PLAYER_SELECTION_CONTEXT:
        mode(context="choice_option")
        u["notes"].append("效果自动作用于己方小鹿，无需指定英雄。此为小鹿系列候选，不当作独立手牌拖拽。")
        effective("yaomei_deer_present","eq",True,"依赖小鹿，不要求玩家去点小鹿。")
        if rid=="91112":
            trigger("match_battle_wins","gte",5,"只决定额外等级，未满5胜仍有复制体效果。")
    elif rid in {"93501","93502","93503"}:
        mode("specified","board_cell",1,"place_construct")
        filt("legal_construct_cell","eq",True,"位置合法性以机关放置提示为准，不与英雄空格规则混用。")
    elif rid=="93504":
        mode("specified","construct",1)
        filt("zone","eq","battlefield")
        filt("can_upgrade","eq",True,"有可升级的场上机关；等级上限待核。")
    elif rid in PLAYER_HERO_TARGET:
        mode("specified","hero",1)
        filt("eligible_friendly_hero","eq",True)
        if rid=="93761":effective("target_can_awaken","eq",True)
    elif rid=="92100":
        u["interaction_context"]="transforms_into_previous_hero_card"
        u["notes"].append("先变为上一张打出的、可被复制的英雄牌；变形后的上阵或合成规则另判。未核验原始镜像的直接操作。")
        pre("copyable_previous_played_hero_exists","eq",True,"与变形效果对应；不把另一张打出的镜像当作可复制对象。")
    elif rid in PLAYER_CHOICES:
        mode()
        choice(PLAYER_CHOICES[rid])
    elif rid in PLAYER_NO_TARGET:
        mode()
    else:
        u["notes"].append("关联卡可能是被动、专属天赋、强化候选或说明，公开文字不足以认定独立手牌用法。")
    if rid=="92110":
        effective("distinct_friendly_field_hero_count","gte",1,"系统随机复制，不手选；不到4名时是否限制出牌待实测。")
        effective("distinct_friendly_field_hero_count","gte",4,"此项是完整获得4张不同英雄牌所需数量，不是硬门槛。")
    if rid=="93110":
        effective("field_faction_matching_heroes","gte",3,"成套梦幻手牌的阵营匹配条件，不能当成拖拽目标。")
    if rid=="93710":
        effective("gashapon_coins","gt",0,"开奖收益随持币数变化；零币能否用未核实。")
        acquire("gashapon_coins_inserted","gte",20,"达到秘技任务才获得该牌，不是打出时必须仍有20币。")
    if rid=="93744":trigger("chessmaster_at_max_level","eq",True,"满级获得能量而非经验。")
    if rid=="93205":effective("hand_non_awakened_hero_count","gte",1)
    if rid=="94010":effective("selected_faction_exists","eq",True)
    if rid in {"93610","10403"}:
        trigger("combat_starts","eq",True,"结算时机，不是指令的用前目标。")
    if rid in {"93810","93811"}:
        trigger("next_round_starts","eq",True,"记录的牌到下回合开始时重新触发。")
    if rid=="92510":effective("recorded_fingerings","gte",6,"有6次历史指法才能完整复现；不足时是否能用待实测。")
    return u

def write_use_index(out,rows):
    modes=dict(Counter(r["use"]["target_mode"] for r in rows))
    for r in rows:
        u=r["use"]
        assert not u["auto_action_verified"]
        if u["target_mode"]=="specified":
            assert u["target_kind"] in {"hero","board_cell","construct"} and u["target_count"]==1 and u["target_filters"]
        if u["target_mode"]=="none":
            assert u["target_kind"] is None and u["target_count"]==0 and not u["target_filters"]
    for rid,kind,mode in [
        ("311002","hero","specified"),("313001",None,"none"),
        ("7093","board_cell","specified"),("7064","hero","specified"),
        ("7127","hero","specified"),("92110",None,"none"),
        ("93504","construct","specified"),("92100",None,"unknown"),
    ]:
        u=next(r["use"] for r in rows if r["raw_id"]==rid and r["kind"]!="player_ability_info")
        assert (u["target_kind"],u["target_mode"])==(kind,mode), (rid,u)
    assert all(r["use"]["target_mode"] in {"none","specified"} for r in rows if r["kind"]=="effect")
    effect=next(r["use"] for r in rows if r["raw_id"]=="7064")
    assert effect["post_use_choice"]["select_count"]==1
    cols=("key","raw_id","name","kind","source_url","fleeting")
    keys=("target_mode","target_kind","target_count","target_filters","preconditions","effective_conditions",
          "effect_triggers","acquisition_conditions","post_use_choice","interaction_context","review_status","notes")
    flat=[{**{k:r.get(k) for k in cols},**r["use"]} for r in rows]
    guidance={
        "target_mode":{"none":"无手动对象","specified":"需指定对象或位置","unknown":"对象或操作待核","not_applicable":"说明卡，不是本条记录可用"},
        "target_filters":"指定对象必须满足的约束", "preconditions":"文本明确的用前条件（未测得所有客户端门槛）",
        "effective_conditions":"想产生收益或完整生效所需；不是硬门槛",
        "effect_triggers":"使用后效果的条件或差异；不是硬门槛",
        "acquisition_conditions":"取得卡牌的条件；不等同于打出卡牌的条件",
        "post_use_choice":"拖出后在候选面板继续选；不等于用前指定目标",
        "safety":"任何条目都未授权实战自动操作；保留客户端合法性校验及不确定时跳过。",
    }
    (out/"卡牌使用条件.json").write_text(json.dumps({"schema_version":1,"patch":"2.0.1.2",
         "counts":modes,"field_guide":guidance,"cards":flat},ensure_ascii=False,indent=2)+"\n")
    with (out/"卡牌使用条件.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f);writer.writerow((*cols,*keys))
        for r in flat:
            writer.writerow([json.dumps(r.get(k),ensure_ascii=False) if isinstance(r.get(k),(dict,list)) else r.get(k) for k in (*cols,*keys)])
    return modes
