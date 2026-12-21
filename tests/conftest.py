"""共用测试设置。"""

import pytest


@pytest.fixture(autouse=True)
def _isolated_auction_bids(tmp_path, monkeypatch):
    """拍卖出价记忆每个用例都从空白开始，用例之间不互相影响。"""
    import wanxiangqi_actions as actions

    monkeypatch.setattr(
        actions, "AUCTION_BIDS", tmp_path / "拍卖出价状态.json"
    )


@pytest.fixture(autouse=True)
def _disable_project_roi_logs(monkeypatch):
    """Tests explicitly opt in to a temporary archive, never the live project log."""
    monkeypatch.setenv("WXQ_LOG_ACTION_ROI","0")
    monkeypatch.setenv("WXQ_PIC_SAVE_FLAG","0")


@pytest.fixture(autouse=True)
def _isolated_match_action_failures():
    import wanxiangqi_frame_guard as guard
    guard.reset_match_failures()
    guard.clear_rejection_history()
    yield
    guard.reset_match_failures()
    guard.clear_rejection_history()
