#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""商店/备战席识别记录：扫描对局内帧,明细落 CSV + 分布分析。"""
import csv
import datetime
from collections import Counter

from wanxiangqi.paths import LOG_DIR
from wanxiangqi.samples import ACTIONS, open_frame, report, sample_frames
from wanxiangqi_env import ensure_dependencies


def main() -> None:
    folder, sample = sample_frames(40, 42, ACTIONS + ("出价",))
    ensure_dependencies()
    import wanxiangqi_strategy as ws
    import wanxiangqi_actions as wa
    import wanxiangqi_reader as wr

    catalogs = wr.load_catalogs()
    rows = []
    bench_names = Counter()
    shop_names = Counter()
    scores = []
    for fp in sample:
        base = fp.name[:15]
        img = open_frame(fp)
        for c in ws.recognize_shop_cards(img):
            nm = c.get('name') or ''
            rows.append({'frame': base, 'type': '商店', 'slot': c.get('slot'), 'kind': c.get('kind', ''), 'name': nm, 'score': c.get('score')})
            if c.get('kind') == '牌背':
                shop_names['(牌背)'] += 1
            elif nm:
                shop_names[nm] += 1
                if c.get('score'):
                    scores.append(float(c['score']))
            else:
                shop_names['(未认)'] += 1
        for b in wa.read_hand_cards(img, wa.hand_band({}), catalogs):
            nm = b.get('text') or ''
            rows.append({'frame': base, 'type': '备战席', 'slot': '', 'kind': '', 'name': nm, 'score': ''})
            bench_names[nm] += 1
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    output = LOG_DIR / f"识别记录_{folder.resolve().name}.csv"
    with output.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['frame', 'type', 'slot', 'kind', 'name', 'score'])
        w.writeheader()
        w.writerows(rows)
    scores.sort()
    avg = sum(scores) / len(scores) if scores else 0
    low = sum(1 for s in scores if s < 0.65)
    lines = [
        f'{datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")} ══════ 商店/备战席识别记录（{len(sample)} 帧样本）══════',
        f'[商店] 名称分布 TOP12: {shop_names.most_common(12)}',
        f'[商店] 已认名槽分数: 均值 {avg:.3f} 中位 {scores[len(scores)//2] if scores else 0:.3f} 最低 {scores[0] if scores else 0:.3f}；<0.65 采信线占 {low}/{len(scores)}',
        f'[备战席] 卡名分布 TOP12: {bench_names.most_common(12)}',
        f'明细已存 {output}（{len(rows)} 行）',
        '══════ 记录结束 ══════',
    ]
    report(lines)


if __name__ == "__main__":
    main()
