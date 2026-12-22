from types import SimpleNamespace

import pytest

import wanxiangqi_action_api as api
import wanxiangqi_timing as timing


@pytest.fixture
def trace_log(monkeypatch, capsys):
    monkeypatch.setattr(timing, "TIMING_LOG_MODE", 2)
    monkeypatch.setattr(timing, "_LOCAL", SimpleNamespace())
    return capsys


def test_actions_show_intervals_capture_and_block_reasons(trace_log, monkeypatch):
    clock = iter((1.0, 1.05, 1.3, 2.0, 2.2, 2.25, 2.26))
    monkeypatch.setattr(timing.time, "perf_counter", lambda: next(clock))
    with timing.trace_action("购买盾山", execute=True) as trace:
        trace.result(True)
    frame = SimpleNamespace(state="备战中", round=2)
    timing.note_wait("等待画面恢复")
    timing.note_wait("等待画面恢复")
    timing.note_frame(frame, 0.55)
    with timing.trace_action("盾山上阵", execute=True, frame=frame) as trace:
        timing.note_wait("帧验证取消：目标更新")
        trace.result(False)
    lines = trace_log.readouterr().out.splitlines()
    assert len(lines) == 4
    assert "动作间隔ms=900.0" in lines[2]
    assert "当前帧采集识别ms=550.0" in lines[2]
    assert "间隔内主帧数=1" in lines[2]
    assert "当前帧就绪后至动作ms=200.0" in lines[2]
    assert "等待画面恢复×2" in lines[2]
    assert "结果=跳过/未执行" in lines[3]
    assert "帧验证取消：目标更新×1" in lines[3]


def test_public_api_and_strategy_share_action_id(trace_log, monkeypatch):
    monkeypatch.setattr(api.wa, "press_key", lambda *args: None)
    with timing.trace_action("开战", execute=False) as trace:
        trace.result(api.press("ready", "开战", execute=False, owner=None))
    lines = trace_log.readouterr().out.splitlines()
    assert len(lines) == 3
    assert "开始" in lines[0]
    assert "动作接口耗时:按键" in lines[1]
    assert "子段ms(可重叠)=动作接口耗时=" in lines[2]
    assert all(line.split()[0] == lines[0].split()[0] for line in lines)


def test_direct_api_exception_still_terminates_action(trace_log, monkeypatch):
    def fail(*args):
        raise RuntimeError("test input unavailable")

    monkeypatch.setattr(api.wa, "press_key", fail)
    with pytest.raises(RuntimeError):
        api.press("ready", "直接开战", execute=True, owner=None)
    lines = trace_log.readouterr().out.splitlines()
    assert "接口/按键「直接开战」 开始 模式=执行" in lines[0]
    assert "结束 结果=异常:RuntimeError" in lines[-1]

def test_match_journal_rounds_empty_round_and_actual_input_only(tmp_path):
    import json
    from wanxiangqi.match_journal import MatchActionJournal
    journal=MatchActionJournal(tmp_path)
    journal.start()
    journal.observe_round(1,"备战")
    journal.sent(context="第1回合 备战",label="点击 购买 李元芳",verb="click",args=[530,245],backend="macOS")
    journal.sent(context="第1回合 备战",label="李元芳上场",verb="drag",args=[1,2,3,4],backend="macOS")
    journal.observe_round(2,"战斗")
    journal.observe_round(3,"备战")
    journal.sent(context="第3回合 备战",label="刷新",verb="click",args=[1,2],backend="macOS")
    journal.sent(context="第3回合 局外·匹配中",label="开始匹配",verb="click",args=[1,2],backend="macOS")
    path=journal.finish(rank_text="-- 对局结束:第2名 --")
    data=json.loads(path.read_text())
    assert data["rank"]==2 and data["outcome"]=="completed"
    assert data["action_count"]==3
    assert [(g["round"],g["action_count"]) for g in data["rounds"]]==[(1,2),(2,0),(3,1)]
    assert journal.finish(rank_text="第2名") is None
    assert len(list(tmp_path.rglob("*.json")))==1
    assert not list(tmp_path.rglob("*.tmp"))


def test_match_journal_new_match_and_interrupted_are_separate(tmp_path):
    import json
    from wanxiangqi.match_journal import MatchActionJournal
    j=MatchActionJournal(tmp_path)
    j.ensure()
    j.sent(context="第7回合 备战",label="买牌",verb="click",args=[1,2],backend="macOS")
    j.start()
    j.observe_round(1,"备战")
    j.finish(reason="interrupted")
    data=[json.loads(p.read_text()) for p in tmp_path.rglob("*.json")]
    assert len(data)==2
    assert len({x["match_id"] for x in data})==2
    assert all(x["outcome"]=="interrupted" for x in data)
    assert sorted(x["action_count"] for x in data)==[0,1]
