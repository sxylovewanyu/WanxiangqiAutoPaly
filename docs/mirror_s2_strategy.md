# 棋手镜 · S2 三分倒转
手工录入或由回放数据集提供训练局快照，不读取客户端。输出是建议，不是执行命令。原策略、阵容、阿离入口不变。

```sh
python -m wanxiangqi.mirror_strategy examples/mirror_s2_replay.json
python wanxiangqi_strategy.py --mirror-replay examples/mirror_s2_replay.json
```

- 每帧递增的 frame_id；新对局请换 match_id。mode=training，chessmaster=镜，phase=prep/talent/auction。popup=null 表示确认无弹窗；没字段不是无弹窗。board 与 hand 必须明确是数组，每个实体有唯一 id 和 name。
- hand 的 hero/mirror/wanjing 类型互斥，按 playable=true 与已验证的 cost_to_play 决策。镜花影留下的副本不能标作 mirror。mirror_progress 是 0–3 的当前秘技计数，不能用领片次数代替。reserve_energy 是调用端按后续必要购买、升本或领片计算出的保留线；缺值不盲目花钱。confirmed_pending_deploy 表示已核对的可接续登场牌数。
- 对上一条建议，用**后续帧**的 verified_event 回传 action_id、ok；本体和副本需要 hero_played；镜片需要 copied_hero 和 mirror_result=resolved/card_created，后者还需要 copy_id。未确认动作不重发；冲突停止本回合。模式、回合和牌面都由调用端确认。
- 天赋/三选一/拍卖只接受已知作用且可用的候选：id/name/known_effect/actionable，以及 role=find_core/economy/stabilize/growth 或 completes_awakening。拍卖还需要 approved_bid_target 与 price。装备和移动只产出对调用端已验证目标的建议；本模块不识图、不估值、不点击。
- 先完成核心组确认再接镜片；错目标取消。万镜需要实牌及接牌空间，普通局只对合适四人盘面开；危急局在确认有三个核心相关目标时允许小启动。默认剩 12 秒不新开完整启动、剩 6 秒只做收尾，可通过 Limits 调整。
