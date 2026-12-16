#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""识别调试：把当前状态/商店/备战席三路识别的原始返回
输出到 日志/实时动作.log（可读摘要）和 日志/识别调试.json（完整结构）。"""
import datetime
import io
import json
import subprocess

from wanxiangqi.adb import AdbSettings
from wanxiangqi.paths import LOG_DIR
from wanxiangqi.samples import open_frame, report
from wanxiangqi_env import ensure_dependencies


def main() -> None:
    ensure_dependencies()
    import wanxiangqi_strategy as ws
    import wanxiangqi_actions as wa
    import wanxiangqi_reader as wr

    settings = AdbSettings.from_env()
    out = subprocess.run(
        [settings.executable, "-s", settings.serial, "exec-out", "screencap",
         "-p", "-d", str(settings.display)],
        capture_output=True, check=True, timeout=8,
    )
    img = open_frame(io.BytesIO(out.stdout))
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    state, info = ws.detect_state(img)
    shop = ws.recognize_shop_cards(img)
    bench = wa.read_hand_cards(img, wa.hand_band({}), wr.load_catalogs())

    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    data = {'time': now, 'state': state, 'state_info': info, 'shop': shop, 'bench': bench}
    with (LOG_DIR / '识别调试.json').open('w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1, default=str)

    def fmt(rows):
        return '; '.join(str({k: r.get(k) for k in ('slot', 'kind', 'text', 'name', 'score', 'star', 'price', 'centre') if k in r}) for r in rows) or '(空)'

    lines = [
        f'{now} ══════ 识别调试══════',
        f'[状态识别] detect_state → state={state!r}  info={json.dumps(info, ensure_ascii=False, default=str)[:300]}',
        f'[商店识别] recognize_shop_cards → {fmt(shop)}',
        f'[备战席识别] read_hand_cards → {fmt(bench)}',
        '══════ 识别调试结束（完整数据见 日志/识别调试.json）══════',
    ]
    report(lines)


if __name__ == "__main__":
    main()
