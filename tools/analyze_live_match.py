
#!/usr/bin/env python3
"""Build an auditable timeline and next-candidate priority from a single match trace."""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

def read_events(path):
    # The trace may still be running; do not hallucinate a partly-written event.
    cases=[]
    for line in path.read_text(encoding="utf-8").splitlines():
        try: cases.append(json.loads(line))
        except json.JSONDecodeError: continue
    return cases

def csvout(path, cols, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f);w.writerow(cols);w.writerows(rows)

def key(e):
    state,name,label,round_,layout=e["new"]
    if label=="局外-开始匹配": return "局外·开始匹配"
    if label=="局外-匹配中": return "局外·正在匹配"
    if state=="拍卖-切入动画": return state
    if state=="拍卖-阶段待确认": return f"拍卖等待·{layout or label}"
    if name: return name
    if state in {"备战","战斗"}:
        if "商店展开" in label: return state+"·商店展开"
        if "商店折叠" in label: return state+"·商店折叠"
    return state

def report(root):
    events=read_events(root/"events.jsonl")
    frames=[e for e in events if e["event"]=="frame"]
    changes=[e for e in events if e["event"]=="transition"]
    stop=[e for e in events if e["event"]=="stop"]
    last=frames[-1] if frames else events[-1]
    end=float(last.get("elapsed",0))
    rows=[]; holds=[]; edges=defaultdict(Counter)
    audited = [key(e) for e in changes]
    try:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from PIL import Image
        from wanxiangqi_live_ui import live_foreground
        overlay_names = {"lineup":"局内·阵容预选","upgrade_detail":"局内·人口提升详情",
                         "auction_curtain":"拍卖-切入动画","talent_detail":"局内·左侧天赋详情"}
        for i,e in enumerate(changes):
            try:
                with Image.open(root/e["snapshot"]) as image:
                    kind,_=live_foreground(image)
            except OSError:
                continue
            if kind in overlay_names:
                audited[i]=overlay_names[kind]
    except ImportError:
        pass
    for i,e in enumerate(changes):
        state,name,label,round_,layout=e["new"]
        name=audited[i]
        dt=(changes[i+1]["elapsed"] if i+1<len(changes) else end)-e["elapsed"]
        rows.append([i+1,e["wall"],e["elapsed"],round_,name,key(e),state,label,layout,round(dt,2),e["snapshot"]])
        if dt>=8:
            # Duration is a measured dwell, not proof that the game was frozen.
            expected = "正常等待候选" if "加载" in name or "拍卖等待" in name or "匹配" in name else "需核对是否漏动作"
            holds.append(["画面停留",e["wall"],e["elapsed"],name,round(dt,2),expected,e["snapshot"]])
        if i+1<len(changes):
            successor=audited[i+1]
            if successor!=name: edges[name][successor]+=1
    for f in frames:
        if (f.get("gap_s") or 0)>=3.5:
            holds.append(["主循环帧间隔",f["wall"],f["elapsed"],f["screen"] or f["state"],
                          f["gap_s"],"可能含动作/OCR/截图；看 events.jsonl", ""])
    holds.sort(key=lambda r:r[2])
    ordering=[]
    for parent,cases in edges.items():
        for i,(name,count) in enumerate(cases.most_common(),1):
            ordering.append([parent,i,name,count,sum(cases.values()),"仅影响匹配计算顺序，不代替正证据"])
    modes={}
    names={"begin":"原版 PNG + 前台","resume_patched":"PNG 无前台＋复用截图","resume_raw":"原始帧无前台＋复用截图","resume_rules":"原始帧无前台＋复用截图"}
    current=None
    for e in events:
        flag=e["event"]
        if flag in names:
            current=names[flag];modes.setdefault(current,[])
        if flag=="frame" and current and e.get("frame_s"):modes[current].append(e["frame_s"])
    bench={k:{"n":len(t),"median_s":round(median(t),3),"p95_s":round(sorted(t)[max(0,int(len(t)*.95)-1)],3)}
           for k,t in modes.items() if t}
    terminal=[e for e in events if e["event"]=="match_terminal"]
    summary={"frames":len(frames),"screen_segments":len(rows),"wait_candidates":sum(r[0]=="画面停留" for r in holds),
             "frame_gap_candidates":sum(r[0]=="主循环帧间隔" for r in holds),
             "actions_sent":sum(e["event"]=="adb_action" and e.get("returncode")==0 for e in events),
             "match_started":any(e["event"]=="match_started" for e in events),
             "terminal":terminal[-1] if terminal else None,"stop":stop[-1] if stop else None,
             "frame_time_by_segment":bench,
             "source":"同一局；每个启动版本的分段耗时发生在不同画面，不能当成严格同画面对照"}
    csvout(root/"画面顺序.csv",["序号","本地时间","经过秒","回合","复核类型","当时类型","路由","旧模板","视觉布局","停留秒","截图"],rows)
    csvout(root/"停顿候选.csv",["依据","本地时间","经过秒","状态","耗时秒","判读","截图"],holds)
    csvout(root/"下一画面优先度.csv",["上一画面","拟合顺序","下一画面","出现次数","该前态总数","说明"],ordering)
    priorities={
        "hard_first":["明确的前景弹层：阵容预选、人口提升详情","拍卖切入动画：等待不点",
                      "明确的结算、匹配确认或局内选择","拍卖或备战的阶段专用证据",
                      "棋盘背景和阶段未知：等待"],
        "next_candidates":{old:[{"scene":new,"count":count} for new,count in next_.most_common()]
                           for old,next_ in edges.items()},
        "fallback":"没认出优先候选时扩大搜索；频率不代替正证据。",
        "source":"单局路线，仅用于拟合优先级，不是通用状态机或概率。"
    }
    (root/"拟合优先度.json").write_text(json.dumps(priorities,ensure_ascii=False,indent=2)+"\n")
    (root/"盘点.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    return summary

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("report",type=Path)
    print(json.dumps(report(p.parse_args().report),ensure_ascii=False,indent=2))

