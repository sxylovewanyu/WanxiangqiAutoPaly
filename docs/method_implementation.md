# 王者万象棋自动化 - 方法实现方式总结

## 📊 核心方法实现概览

### 1️⃣ 购买英雄

**核心方法**: `buy()` (行 6121)

**实现流程**:
```python
def buy(self, frame, entry, name, price, energy) -> bool:
    # 1. 检查是否被封禁
    if self._blocked(f"购买{label}"):
        return False
    
    # 2. 点击购买按钮
    self.click(frame, (entry["x"], SHOP_CLICK_Y), f"购买 {entry['text']}")
    
    # 3. 记录到待验证队列
    self.pending_buys.append({
        "name": label,
        "price": price,
        "energy": energy,
        "attempts": 1,
        "clicked_at": now,
    })
    
    # 4. 下一帧核对（settle_pending_buy）
    return True
```

**关键点**:
- ✅ 异步验证：点击后不立即验证，下一帧顺路核对
- ✅ 重复点击保护：两次都没买到才放弃
- ✅ 能量核对：记录购买前后能量变化

---

### 2️⃣ 出售英雄

**核心方法**: 
- `sell_bench_card()` (行 5799) - 从备战席出售
- `sell_field_hero()` (行 5962) - 从场上出售

**实现流程**:
```python
def sell_bench_card(self, frame, card, name):
    # 1. 收起商店（避免遮挡）
    if self.collapse_shop(frame):
        return
    
    # 2. 计算起始位置（卡牌中心）
    start = (frame.rect[0] + card["centre"] / frame.scale, ...)
    
    # 3. 选择最近的出售区（左/右）
    sides = sorted(sides, key=lambda s: abs(s[1] - start_x_norm))
    
    # 4. 拖拽到出售区
    wa._mouse("drag", start[0], start[1], end[0], end[1], DRAG_SECONDS)
    
    # 5. 验证出售成功
    if self._sold_from_bench(name, card):
        self.talk(f"已出售 {name}")
```

**关键点**:
- ✅ 就近选侧：离哪侧近拖哪侧
- ✅ 拖拽验证：`_sold_from_bench()` 核对消失
- ✅ 禁售检测：`unsellable` 封禁无法出售的卡

---

### 3️⃣ 上场英雄

**核心方法**: `deploy_hero()` (行 4872)

**实现流程**:
```python
def deploy_hero(self, frame, card, hero, fixed, detail) -> bool:
    # 1. 计算目标位置
    cell, point = self.deploy_point(hero, fixed)
    
    # 2. 检查封禁/上限
    if self._blocked(f"上阵{hero}"):
        return False
    if self._deploy_capped(hero):
        return False
    
    # 3. 收起商店（避免遮挡）
    if self.collapse_shop(frame):
        return False
    
    # 4. 记录上场前血条数量
    before = len(self._field_bar_points(frame.view))
    
    # 5. 拖拽上场
    self.use_bench_card(frame, card, hero, point)
    
    # 6. 记录待验证
    self.watch_deploy[(hero, cell)] = (before, time.time(), existed)
    
    # 7. 下一帧核对（血条出现才算成功）
    return True
```

**关键点**:
- ✅ 位置计算：`deploy_point()` 自动选格子
- ✅ 异步验证：`watch_deploy` 下一帧核对血条
- ✅ 失败回滚：5秒没上成就撤回记录

---

### 4️⃣ 使用卡牌

**核心方法**: 
- `use_bench_card()` (行 5297) - 备战席卡牌
- `use_effect_card()` (行 5336) - 效果牌

**实现流程**:
```python
def use_effect_card(self, frame, name, target, picks):
    # 调用 wa.selection_action() 处理选择界面
    wa.selection_action(
        self.config,
        frame.path,
        frame.box,
        frame.rect,
        self.execute,
        self.owner,
        use=name,
        target=target,
        picks=picks,
        dialog_check=lambda view: bool(hero_choice_options(view, self.config)),
        equipment=wa.equipment_strategy(),
        heroes_on_board=[hero.name for hero in self.board.heroes.values()],
    )
```

**关键点**:
- ✅ 选择框处理：自动选择英雄/装备
- ✅ 优先度排序：按 `unified_hero_priority`
- ✅ 防误判：`dialog_check` 验证是选择框

---

### 5️⃣ 刷新商店

**核心方法**: `refresh_button_state()` (行 2410)

**实现流程**:
```python
def refresh_button_state(text: str) -> str:
    # 识别刷新按钮状态
    # - "免费刷新" -> 免费
    # - "临时刷新" -> 临时
    # - 数字 -> 付费（显示能量消耗）
    
    # 点击刷新
    self.click(frame, refresh_button_pos, "刷新商店")
    
    # 等待换牌（通过卡图指纹判断）
    self.refresh_pending = True
    self.refresh_before = current_cards_fingerprint
```

**关键点**:
- ✅ 三种状态识别：免费/付费/临时
- ✅ 换牌检测：卡图指纹对比
- ✅ 防重复：`refresh_pending` 标记

---

### 6️⃣ 点击准备

**核心方法**: `click_ready()` / `click_cancel_ready()`

**实现流程**:
```python
# 准备按钮识别
def ready_button(view):
    # OCR 识别 "准备" / "开战"
    # 模板匹配
    
# 点击准备
self.click(frame, ready_button_pos, "准备")

# 点击开战
self.click(frame, battle_start_pos, "开战")
```

**关键点**:
- ✅ 按钮识别：OCR + 模板匹配
- ✅ 状态切换：准备 ↔ 取消准备
- ✅ 防重复：看到"取消准备"就不再点

---

### 7️⃣ 页面状态识别

**核心方法**: `shop_state()` (行 6568)

**实现流程**:
```python
def shop_state(self, frame) -> str:
    # 1. 检查商店展开（圆形刷新按钮）
    if self._shop_refresh_circle(view):
        return "商店展开"
    
    # 2. 检查战斗（备战席顶边）
    if bench_top >= 0.845:
        return "战斗"
    
    # 3. 检查拍卖（右下按钮区饱和度）
    if saturation < 120:
        return "拍卖"
    
    # 4. 检查强化选择（中部三卡区）
    if dark_ratio >= 0.28:
        return "强化选择"
    
    # 5. 默认备战
    return "备战"
```

**关键点**:
- ✅ 多特征判断：颜色/形状/OCR
- ✅ 优先级：商店 > 战斗 > 拍卖 > 强化 > 备战
- ✅ 置信度：每个状态有置信度评分

---

## 🔧 通用机制

### 1. 异步验证（pending_buys / watch_deploy）
```python
# 点击时不验证，记录到队列
self.pending_buys.append({...})

# 下一帧顺路核对（零额外截图）
def settle_pending_buy(self, frame):
    for buy in self.pending_buys:
        if verify_success(buy):
            self.pending_buys.remove(buy)
        else:
            retry_or_giveup(buy)
```

### 2. 封禁机制（_block / _blocked）
```python
# 封禁 15 秒
self._block("上阵阿轲", 15.0)

# 检查是否被封禁
if self._blocked("上阵阿轲"):
    return False
```

### 3. 收起商店（collapse_shop）
```python
# 出售/上场前收起商店
if self.collapse_shop(frame):
    return  # 刚点收起，下一帧继续
```

### 4. 点击保护（_last_click_key）
```python
# 同一标签 + 同一屏 3 秒内只发一次
if (label, fingerprint) == self._last_click_key:
    return
```

---

## 📈 优化建议

### 1. 统一验证机制
- 将 `pending_buys` / `watch_deploy` / `watch_used` 统一为一个队列
- 统一验证逻辑，减少重复代码

### 2. 状态机重构
```python
class GameState(Enum):
    PREP = "prep"
    BATTLE = "battle"
    SHOP_OPEN = "shop_open"
    SHOP_CLOSED = "shop_closed"
    AUCTION = "auction"
    ENHANCE = "enhance"

class StateMachine:
    def transition(self, new_state):
        # 状态切换逻辑
        pass
```

### 3. 动作队列
```python
class ActionQueue:
    def __init__(self):
        self.queue = []
    
    def add(self, action, priority=0):
        self.queue.append((priority, action))
    
    def execute_next(self):
        # 按优先级执行
        pass
```

### 4. 错误恢复
```python
class ErrorRecovery:
    def recover(self, error_type):
        if error_type == "stuck":
            self.skip_animation()
        elif error_type == "popup":
            self.close_popup()
```

---

## 📊 统计

| 方法类别 | 核心方法 | 实现行数 | 复杂度 |
|---------|---------|---------|--------|
| 购买英雄 | `buy()` | 60+ | 中 |
| 出售英雄 | `sell_bench_card()` | 50+ | 中 |
| 上场英雄 | `deploy_hero()` | 80+ | 高 |
| 使用卡牌 | `use_effect_card()` | 40+ | 中 |
| 刷新商店 | `refresh_button_state()` | 30+ | 低 |
| 点击准备 | `click_ready()` | 20+ | 低 |
| 页面状态 | `shop_state()` | 100+ | 高 |

**总实现代码**: 约 2000+ 行
**封装后接口**: 45 个方法（`game_actions.py`）
