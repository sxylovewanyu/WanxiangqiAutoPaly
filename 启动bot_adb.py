#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""启动 bot（ADB 视觉+操控层）——完全绕过 macOS 屏幕录制/辅助功能权限

替换点：
  1) 截图 capture_after/capture_view → adb screencap display2（缩 2206x1380）
  2) 点击 click_action、底层 _mouse(click/drag/keychar) → adb input tap/swipe/keyevent
  3) 窗口几何/存帧几何 → 假几何（仅满足内部契约，坐标已由 ADB 供给）
用法：python3 启动bot_adb.py
"""
import os, sys, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

ADB = '/Users/sun/Library/Application Support/com.tencent.yybmac/reshub/ff8e64f990/app/online/VMS_5000/vms/tools/adb'
DEV = 'emulator-5554'
GW, GH = 2206, 1380      # bot 标准坐标系
DW, DH = 2560, 1600      # 安卓画布（游戏画布所在 display2）

import numpy as np
import cv2
import wanxiangqi_reader as wr
import wanxiangqi_actions as wa


def _adb_shot(output, *a, **k):
    out = subprocess.run([ADB, '-s', DEV, 'exec-out', 'screencap', '-p', '-d', '2'],
                         capture_output=True, check=False)
    img = cv2.imdecode(np.frombuffer(out.stdout, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError('ADB 截屏失败')
    cv2.imwrite(str(output), cv2.resize(img, (GW, GH)))
    return wr.monotonic_shared()


def _capture_after(output, after=None, *a, **k):
    return _adb_shot(output)


def _capture_view(output, after=None, box=None, *a, **k):
    return _adb_shot(output), True


def _px(pt):
    return int(pt[0] * DW), int(pt[1] * DH)


def _shot_view():
    p = '/tmp/_adb_view.png'
    _adb_shot(p)
    from PIL import Image
    return Image.open(p).convert('RGB')


def _click_action(rect, point, label, execute=True, owner=None, detail='', wait=None, *a, **k):
    if not execute:
        return True
    x, y = _px(point)
    try:
        wa.save_action_shot('前', label, view=_shot_view())
    except Exception:
        pass
    subprocess.run([ADB, '-s', DEV, 'shell', 'input', '-d', '2', 'tap', str(x), str(y)], check=False)
    wa._LAST_ACTION_AT = wa.monotonic_shared()  # 下一帧重新识别备战席
    print(f'{label}: ADB点击 ({x}, {y})', flush=True)
    try:
        wa.save_action_shot('后', label, view=_shot_view())
    except Exception:
        pass
    return True


def _drag_action(rect, start, end, label, execute=True, owner=None, seconds=None, record=None, detail='', *a, **k):
    if not execute:
        return True
    x1, y1 = _px(start); x2, y2 = _px(end)
    ms = int(float(seconds or 0.35) * 1000)
    try:
        wa.save_action_shot('前', label, view=_shot_view())
    except Exception:
        pass
    subprocess.run([ADB, '-s', DEV, 'shell', 'input', '-d', '2', 'swipe',
                    str(x1), str(y1), str(x2), str(y2), str(ms)], check=False)
    print(f'{label}: ADB拖拽 ({x1},{y1})→({x2},{y2})', flush=True)
    try:
        wa.save_action_shot('后', label, view=_shot_view())
    except Exception:
        pass
    return True


# 安卓端游戏不吃键盘（W 键实测"无变化"），且 ESC(keyevent 111) 会弹
# "是否退出游戏"确认框（2026-12-07 15:27 实际发生，差点被兜底"确定"点出去）。
# 按键一律改成语义等价的触屏动作，不认识的按键直接忽略。
_TAP_KEYS = {
    '\x1b': (0.15, 0.55),   # ESC=点空白关弹窗/预览（原"空格+ESC"语义）
    'w': (0.12, 0.92), 'W': (0.12, 0.92),   # W=升级按钮（左下角）
}


def _mouse(*arguments):
    """底层鼠标/键盘动作 → ADB。坐标是 2206x1380 标准空间像素。"""
    verb = str(arguments[0]) if arguments else ''
    label = getattr(wa, '_ACTION_SHOT_LABEL', '') or verb
    if verb == 'click':
        x, y = float(arguments[1]), float(arguments[2])
        xd, yd = int(x / GW * DW), int(y / GH * DH)
        try:
            wa.save_action_shot('前', label, view=_shot_view())
        except Exception:
            pass
        subprocess.run([ADB, '-s', DEV, 'shell', 'input', '-d', '2', 'tap', str(xd), str(yd)], check=False)
        wa._LAST_ACTION_AT = wa.monotonic_shared()
        print(f'{label}: ADB点击(_mouse) ({xd}, {yd})', flush=True)
        try:
            wa.save_action_shot('后', label, view=_shot_view())
        except Exception:
            pass
        return 'ok'
    if verb == 'drag':
        x1, y1, x2, y2 = (float(arguments[i]) for i in (1, 2, 3, 4))
        secs = float(arguments[5]) if len(arguments) > 5 and arguments[5] not in (None, '') else 0.35
        ms = int(secs * 1000)
        try:
            wa.save_action_shot('前', label, view=_shot_view())
        except Exception:
            pass
        subprocess.run([ADB, '-s', DEV, 'shell', 'input', '-d', '2', 'swipe',
                        str(int(x1 / GW * DW)), str(int(y1 / GH * DH)),
                        str(int(x2 / GW * DW)), str(int(y2 / GH * DH)), str(ms)], check=False)
        wa._LAST_ACTION_AT = wa.monotonic_shared()
        print(f'{label}: ADB拖拽(_mouse) ({int(x1)},{int(y1)})→({int(x2)},{int(y2)})', flush=True)
        try:
            wa.save_action_shot('后', label, view=_shot_view())
        except Exception:
            pass
        return 'ok'
    if verb == 'keychar':
        ch = str(arguments[1]) if len(arguments) > 1 else ''
        tap = _TAP_KEYS.get(ch)
        if tap is not None:
            tx, ty = int(tap[0] * DW), int(tap[1] * DH)
            subprocess.run([ADB, '-s', DEV, 'shell', 'input', '-d', '2', 'tap', str(tx), str(ty)], check=False)
            print(f'{label}: ADB按键替代 {ch!r}→tap ({tx},{ty})', flush=True)
        else:
            print(f'ADB按键忽略 {ch!r}（安卓端无键盘映射）', flush=True)
        return 'ok'
    # 查询类动词（windowat/frontmost/window/activate/scale/trusted）：返回宽松值
    if verb in ('windowat', 'frontmost', 'window'):
        return 'ADB游戏'
    return 'ok'


wr.capture_after = _capture_after
wr.capture_view = _capture_view
for mod in (wa,):
    if hasattr(mod, 'capture_after'): mod.capture_after = _capture_after
    if hasattr(mod, 'capture_view'): mod.capture_view = _capture_view
wa.click_action = _click_action
# 旧 _drag_action 垫片参数契约与真 drag_action(rect, screenshot, scale, card,
# destination, ...) 不符会静默错位；不覆盖，让原函数走已被 ADB 化的 _mouse。
wa._mouse = _mouse
wa.display_scale = lambda *a, **k: 1.0
wa.window_bounds = lambda owner=None, *a, **k: (0.0, 0.0, float(GW), float(GH))
wa.cached_game_box = lambda *a, **k: (0, 0, GW, GH)
# 鼠标合成权限门：ADB 点击/拖拽不需要辅助功能权限，直接放行
if hasattr(wa, '_require_executable'):
    wa._require_executable = lambda *a, **k: None
# 窗口遮挡/前台检查只对 macOS 合成事件有意义；ADB 直发安卓显示层，一律放行。
wa._require_on_game = lambda *a, **k: None
wa._require_on_game_center = lambda *a, **k: None

import wanxiangqi_action_api as api
api_click_backup = getattr(api, 'click', None)

import wanxiangqi_strategy as ws
print('[启动bot_adb v3] 视觉=ADB截屏 操控=ADB tap/swipe/keyevent(_mouse全链路) 坐标系 2206x1380', flush=True)
sys.exit(ws.main(["--execute"]) or 0)
