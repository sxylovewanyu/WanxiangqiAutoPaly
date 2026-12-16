#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""识别率评测：只统计对局内帧（购买/上阵/出售/拖拽/拍卖等动作帧）。"""
import datetime
from collections import Counter

from wanxiangqi.samples import open_frame, report, sample_frames
from wanxiangqi_env import ensure_dependencies


def main() -> None:
    _, sample = sample_frames(25, 7)
    ensure_dependencies()
    import wanxiangqi_strategy as ws
    import wanxiangqi_actions as wa
    import wanxiangqi_reader as wr

    catalogs = wr.load_catalogs()
    st_names = Counter()
    slots = named = back = bf = bc = 0
    scores = []
    for fp in sample:
        img = open_frame(fp)
        st, _ = ws.detect_state(img)
        if st != '未识别':
            st_names[st] += 1
        for c in ws.recognize_shop_cards(img):
            slots += 1
            if c.get('kind') == '牌背':
                back += 1
            elif c.get('name'):
                named += 1
            sc = c.get('score')
            if sc and c.get('kind') != '牌背':
                scores.append(float(sc))
        bench = wa.read_hand_cards(img, wa.hand_band({}), catalogs)
        if bench:
            bf += 1
            bc += len(bench)
    n = len(sample)
    st_ok = sum(st_names.values())
    avg = sum(scores) / len(scores) if scores else 0
    lines = [
        f'{datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")} ══════ 识别率评测v2（对局内帧 {n} 张）══════',
        f'[状态识别] 命中 {st_ok}/{n} = {st_ok*100//n}%  分布:{dict(st_names)}',
        f'[商店识别] 槽位 {slots}：认名 {named}、牌背 {back}、空/未认 {slots-named-back}；非牌背槽均分 {avg:.3f}',
        f'[备战席] 含卡帧 {bf}/{n} = {bf*100//n}%  共 {bc} 张（{bc/n:.1f} 张/帧）',
        '══════ 评测结束 ══════',
    ]
    report(lines)


if __name__ == "__main__":
    main()
