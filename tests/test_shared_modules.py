"""验证共享组件的接口、可移植性及其与旧入口的兼容性。"""
import subprocess
import sys

import pytest

from wanxiangqi import geometry, samples, shop
from wanxiangqi.adb import AdbSettings
from wanxiangqi.board_report import board_state_lines
from wanxiangqi.config import read_json
from wanxiangqi.paths import ROOT


def test_lightweight_imports_from_other_directory(tmp_path):
    code = f"""
import os, sys
sys.path.insert(0, {str(ROOT)!r})
cwd = os.getcwd()
import wanxiangqi.board_report, wanxiangqi.geometry, wanxiangqi.shop
import 识别率评测, 识别记录扫描, 识别调试
assert os.getcwd() == cwd
assert not set(sys.modules).intersection(('cv2', 'numpy', 'wanxiangqi_strategy'))
"""
    subprocess.run([sys.executable, "-S", "-c", code], cwd=tmp_path, check=True)


def test_legacy_exports():
    import wanxiangqi_actions as actions
    import wanxiangqi_reader as reader
    import wanxiangqi_strategy as strategy

    assert actions.board_state_lines is board_state_lines
    assert reader.crop_box is geometry.crop_box
    assert actions.region_center is geometry.region_center
    assert strategy.parse_shop_odds is shop.parse_shop_odds
    assert strategy.BOARD_STATE_PATH == actions.BOARD_STATE_PATH


@pytest.mark.parametrize("level,values", shop.SHOP_ODDS_TABLE.items())
def test_both_shop_layouts(level, values):
    rows = [(f"{v}%", 0.3 + x, 0) for v, x in zip(values, shop.SHOP_ODDS_COLUMNS)]
    assert shop.parse_shop_odds([("当前概率", 0.3, 0)] + rows) == level
    assert shop._parse_vertical_odds(rows) == level
    assert shop._parse_vertical_odds(rows[:-1]) is None


def test_uncertain_readings():
    assert shop.parse_shop_odds([("当前概率", .3, 0), ("0%", .635, 0), ("0%", .7, 0)]) is None
    assert shop._odds_percent("2U%") == 20
    assert shop.free_refresh_count("刷新 4") == 0
    assert shop.free_refresh_count("临时刷新 ×2") == 2


def test_geometry_letterbox():
    source = {"xywh": [0, 0, 1, 1]}
    result = geometry.scale_regions_for_image(source, (200, 100), (100, 100))
    assert result["xywh"] == [.25, 0, .5, 1]
    assert source["xywh"] == [0, 0, 1, 1]


def test_sample_selection(tmp_path, monkeypatch):
    monkeypatch.setattr(samples, "ACTION_SHOTS", tmp_path)
    older = tmp_path / "2026-10-10"
    newer = tmp_path / "2026-10-11"
    older.mkdir()
    newer.mkdir()
    shot = older / "购买.jpg"
    shot.touch()
    (newer / "大厅.jpg").touch()
    assert samples.find_frames(None, samples.ACTIONS) == (older, [shot])
    with pytest.raises(FileNotFoundError):
        samples.find_frames(newer, samples.ACTIONS)


def test_device_configuration(monkeypatch):
    for key, value in dict(ADB="custom adb", DEVICE="abc", DISPLAY="0", WIDTH="800", HEIGHT="500").items():
        monkeypatch.setenv("WANXIANQI_" + key, value)
    assert AdbSettings.from_env() == AdbSettings("custom adb", "abc", 0, 800, 500)
    monkeypatch.setenv("WANXIANQI_WIDTH", "0")
    with pytest.raises(ValueError):
        AdbSettings.from_env()


def test_bad_config_includes_path(tmp_path):
    path = tmp_path / "配置.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(RuntimeError, match="配置.json"):
        read_json(path)
