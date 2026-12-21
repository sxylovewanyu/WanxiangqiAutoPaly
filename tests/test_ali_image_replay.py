from unittest.mock import Mock

from wanxiangqi.ali_image_replay import image_report, strategy_frame


def test_image_replay_consumes_same_frame_and_keeps_shop_slot_index():
    report = {
        "state": {"phase": "备战", "round": 4}, "is_preparation": True, "health": 28,
        "level": 2, "energy": 5,
        "shop": {"state": "open", "locked": False, "slots": [
            {"slot": 2, "state": "recognized", "name": "李元芳", "price": 2}],
            "refresh": {"kind": "temporary", "remaining": 2}},
        "bench": {"state": "confirmed", "slot_count": 2, "slots": [
            {"state": "recognized", "name": "桑启", "category": "hero"},
            {"state": "recognized", "name": "古币", "category": "effect"}]},
        "upgrade": {"kind": "visible", "sufficient_energy": True},
    }
    annotation = {"image": "frame.jpg", "round": 9, "shop": [], "board": [{"name": "盾山"}]}
    actual = strategy_frame(annotation, report)
    assert (actual["round"], actual["health"], actual["energy"], actual["tier"]) == (4,28,5,2)
    assert actual["bench"] == ["桑启"] and actual["hand"] == ["古币"]
    assert actual["shop"] == [None, {"name": "李元芳", "cost": 2}, None, None]
    assert actual["board"] == annotation["board"]
    assert actual["free_refresh"] is True and actual["can_level"] is True


def test_image_replay_does_not_guess_current_hand_from_partial_observation():
    got = strategy_frame({"image":"frame.jpg","bench":["李元芳"],"shop_open":True},
                         {"state":{"phase":"备战"}, "is_preparation":True,
                          "shop":{"state":"unconfirmed"},
                          "bench":{"state":"confirmed","slot_count":1,
                                   "slots":[{"state":"unknown","category":"unknown"}]}})
    assert got["bench"] is None and got["shop_open"] is None


def test_battle_still_reports_observation_but_not_action_advice():
    choose = Mock()
    o = {"is_preparation": True, "state":{"phase":"战斗","round":8}, "health":45}
    r = image_report({"image":"battle.jpg"},o,choose)
    assert r["advice"]["action"] == "hold" and r["observation"]["health"] == 45
    choose.assert_not_called()


def test_observation_logs_shop_positions_bench_and_zero_values():
    from wanxiangqi.ali_image_replay import format_observation
    payload = {"state":{"phase":"备战","round":9},"energy":0,"level":1,
               "shop":{"state":"open","slots":[{"slot":2,"name":"曜"},{"slot":4,"state":"empty"}],
                       "refresh":{"kind":"temporary","remaining":0}},
               "bench":{"slot_count":3,"slots":[{"slot":1,"name":"桑启"},{"slot":3,"state":"occluded"}]}}
    result = format_observation(payload,"策略")
    assert "1=未识别、2=曜、3=未识别、4=空位" in result
    assert "备战：1=桑启、2=未识别、3=遮挡" in result
    assert "能量 0 | 等级 1 | 刷新 临时×0" in result
    payload.update(shop={"state":"closed"},bench={"slot_count":0})
    closed = format_observation(payload,"战场")
    assert "1=折叠、2=折叠、3=折叠、4=折叠" in closed
    assert "备战：空" in closed and "刷新 折叠" in closed
