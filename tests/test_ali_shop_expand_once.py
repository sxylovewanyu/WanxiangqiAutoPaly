from types import SimpleNamespace as NS
from unittest.mock import Mock
import wanxiangqi_strategy as w

def test_ali_expand_click_once_until_new_open_frame(monkeypatch):
    monkeypatch.setattr(w.lineups,"ali_mode",True)
    p=w.Player(False,1)
    p.rounds=2
    p.key=Mock(return_value=True)
    p._blocked=Mock(return_value=False)
    p.shop_settled=Mock(return_value=True)
    t=[50.]
    monkeypatch.setattr(w.time,"monotonic",lambda:t[0])
    frame=NS(captured_at=100.,round=2,shop_is_open=False)
    assert p.expand_shop(frame)
    assert p.key.call_count==1
    for i in range(1,12):
        t[0]+=1
        assert p.expand_shop(NS(captured_at=100.+i,round=2,shop_is_open=False))
    assert p.key.call_count==1
    # Same old frame cannot unlock; first NEW open result can.
    assert p._ali_wait_shop_open(NS(captured_at=100.),True)
    assert not p._ali_wait_shop_open(NS(captured_at=112.),True)
    assert p._shop_toggle_pending is None
    assert p.expand_shop(NS(captured_at=113.,round=2,shop_is_open=False))
    assert p.key.call_count==2
