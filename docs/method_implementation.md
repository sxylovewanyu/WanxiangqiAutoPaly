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
    
    # 2. 战斗阶段使用右上展开的伤害统计，不测备战席高度
    if battle_stats_visible(view):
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

### 操作前的目标裁片接口

识别结果在当前 `Frame.targets` 中按 ID 输出 `bbox=[x1,y1,x2,y2]`（游戏视口内 0～1），同时记录 `label`、`actionable`，按钮还记录 `point`。商店四格和备战席逐张输出，牌背、未认出牌名和借用上一帧名字的牌位只展示坐标，不允许操作。选择牌、升级、出价等目标由各自的识别器定位时写入同一张截图的目标表，未重新识别就不跨帧继承。结算退出与继续观战分开，继续观战始终仅供观察。暂停菜单的「继续游戏」与「退出游戏」需要识别到具体按钮边框才能输出；只识别到文字时不以文案中心代替完整区域。

测试和离线回放可直接调用 `verify_roi(旧截图, 新截图, bbox)`。真实操作入口在一次新截图中裁出同一组旧坐标，默认复用 `verify_frames(旧裁片, 新裁片)`。两帧尺寸不同、缺少范围或任一裁片相似度不大于 60 均取消操作；拖拽通常必须同时通过起点和落点，英雄上场（含同名合并）和预先标定的视口外出售手势例外，只比对起点裁片。上场仍使用原识别的落点坐标，装备、锦囊等拖拽维持原规则。验证本身不运行 OCR、不比整张截图，也不保存裁片。没有可见操作对象的旧快捷键和空白点击不绕过验证。

点击与拖拽有不同的取点规则：点击通过裁片验证后，在原目标框横向缩进各 15%、纵向缩进各 10% 的内部按实际输入坐标随机取点（居中 70% 宽 × 80% 高）。验证失败时不取点也不点击；拖拽继续使用已识别的原始起点和落点。

### 成功发送动作的裁片调试日志

当前默认开启。在 `日志/裁片调试/<日期>/<进程会话>/` 查看 `动作.jsonl` 索引；每个动作只保存验证用的原识别帧和最新执行前帧的目标 PNG，以及 `动作.json`（动作名、时间、裁片坐标、相似度和实际点击或拖拽坐标）。拖拽的源和目标分别保存；英雄上场落点仅供留档与标点，相似度为空；只有源在视口内的出售手势只保存源。验证失败、发送报错或演练不留档。「成功」指系统输入命令正常发出，不额外截图确认游戏内购买、出价等结果。写文件在后台，不增加一次取帧。调试完以 `WXQ_LOG_ACTION_ROI=0 .venv/bin/python 启动bot_adb.py` 启动即可关闭这一项（不关闭帧验证，也不清理既有日志）。

每个带落点的验证裁片还会生成一张 `执行前帧_标点.png`，红点为真正发出的点击或对应拖拽坐标，原始两张 PNG 不改动。

天赋牌是半透明界面。先按实际三牌底边定位完整牌面；只对识别为天赋的裁片，在严格像素比对不通过时，额外核验牌名亮字和下方说明，同时限制整张牌的变化比例。牌名或说明变化、只出现一张且没有定位证据时不点；拖拽和其他按钮仍使用原阈值。

宽版英雄三选一的卡面框以 1279×800 实机卡牌校准，纵向仅比较画面 2.2%–45.0%，不再把牌底下的棋盘混入验证。仍确认三张牌名顺序，点击仍需要原有的帧验证通过。

锦囊的英雄四选一、效果三选一、英雄五选二分别按截图里的实际卡边定位。只裁到卡底，不把下方棋盘和“请选择”计数混入验证。五选二首选消失后仍按原五格排位，不重新编号；未确认五张卡的布局时不猜框。

锦囊选择统一经 `select_effect_option(frame, option, config, ...)`。每次只提交被选中的那一张牌的边界给帧验证；五选二第二次点选使用重新识别的当前帧，不复用第一次截图。调试导出用 `effect_choice_crop(view, option)`，一次返回一张卡的单独裁片。

备战席超过 12 张时，先按现有规则裁出单卡，再把牌名模板缩放到实机名条尺寸，只比较实际可见的宽度和笔画。低票数 SIFT 或整张卡图不再单独给拥挤卡位定名；不确定保留未识别。秘技仍走专用核验，12 张及以下的牌名识别逻辑不变。

### 商店买牌的专用帧验证

买牌只用最新帧中已识别槽位的牌名区域与目标牌名模板比对，不再拿两帧画面互比。不扫其他槽位，不运行 OCR，不比较价格和卡面。模板在启动时加载。基础门槛 72 分；对于容易混淆的名称，按不同名模板的离线最高分提高专名门槛。无模板或无法可靠区分时取消。整卡范围仍用于随机点击和红点留档。校准文件随模板库更新：运行 `.venv/bin/python wanxiangqi_shop_verify.py` 重新生成。

### 2026-12-16：天赋与预览点击前校验

仅天赋选择使用同槽位三块牌面证据：局部对比度提取牌名笔画、图标内芯和说明文字，说明按整体笔画相似度检查，不使用孤立局部峰值。
顶部五卡预览只有识别器独立确认预览几何与局内 HUD 时才发布牌外点击范围，并绑定左右两个牌名区。先处理有锦囊后续的主动选择，不把预览关闭当作选牌。
商店刷新如果在验帧阶段被拦截，清理刷新等待，结束这一帧，不在作废帧上继续装备或准备；短暂退避后在新帧重新决策。装备源和目标仍保留验证。

### 买入与上阵等待（12 月 16 日）

- 排位匹配前完成备战席模板预热。对局进入时仍清理跨局画面与 OCR，不清除刚加载的只读模板。
- 刷新时记录旧槽位牌名与指纹；确认同一槽位换成可买的必拿牌时，走该槽位的原有牌名验帧，不等其他槽位。
- 购买后，若备战席的精确可用同名卡数量已增长，不等扣费动画；有已确认空位时优先上该英雄。记录从买入到发出上阵的用时，不把拖拽发出当作上阵确认。

## 商店与备战席：双区域哈希回退

- 离线通过 `tools/build_card_hash_index.py` 重建 `config/card_hash_s2.npz`。输入是裁片索引，商店要求名条和卡图证据一致，备战席的自动归档样本还必须与同槽宽的图鉴卡图一致；调试动作命名、仅卡图、低分和待复核裁片不会直接进表。
- 商店与备战席分表；备战席再按裁片宽、高分桶。拥挤备战席在相同纵向布局中从实拍牌左侧裁出可见区域，不整体缩小模板；查表最多容忍一像素的横向槽宽舍入。
- 卡图感知哈希用八段倒排表召回，裁片卡图与名条分别核对汉明距离和归一化相关性。相近候选为不同牌名、缺少清晰牌名特征或两区域不一致时不确认。普通哈希只补未识别，不覆盖原有结论。单独用人工核对、记录源文件摘要的实拍样本建立「万镜」黑字名条＋卡图表，用来纠正已知的「万镜」误读为「庄周」；不绕过秘技位、禁用镜像或已发现的证据冲突。
- 表在匹配前随模板预热。运行时只读取内存索引，表缺失、格式不兼容或模板版本摘要变化则沿用原流程。设置 `WXQ_CARD_HASH=0` 禁用哈希回退。无改动价格、槽位坐标、点击、拖拽和执行前验帧。
- 建表按场景时间切分，最后 25% 的归档裁片不建表。归档名为自动标签，不是人工真值；增益须核对实际未识别的裁片或整帧回放，不以哈希命中数替代识别率。

重建命令（项目根目录）：

```sh
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python tools/build_card_hash_index.py \
  日志/裁片按名称_20261216/裁片索引.csv \
  --report 日志/裁片按名称_20261216/哈希建表.json
```

## 连续截图队列与动作目标验帧

- `启动bot_adb.py` 默认启用常驻截图生产线程。Python 只保留一张最新 RGB 游戏帧，有新帧就覆盖尚未处理的旧帧。识别从内存单槽非阻塞取图；没有新帧时让出 CPU，既不请求截图也不重复识别旧帧。
- Mac 后端读取同一个 ScreenCaptureKit 窗口流，只取新的原始像素，不逐帧编码 PNG。旧逻辑确实需要文件时，才把当前识别用的原帧补存为 PNG。ADB 可选后端也用单槽队列，按捕获请求起点记时间，防止传输迟到的动作前帧被当成动作后帧。
- 通过采集时间戳拒绝过期帧和早于动作截止时间的帧；截图异常清空队列并且有上限退避。截图线程不改策略、识别帧或动作状态。关闭窗口、移动窗体、前台切换、助手换代、新裁片超时都不能触发用旧图执行。
- 每次点击或拖拽仍按原识别帧的目标坐标单独抓取更新裁片，优先于背景截图。动作授权只消费一次。普通目标采用灰度边缘配准（最大 ±2 原始像素，只有明显唯一的匹配才对齐）、局部 SSIM（至少 0.974）、差异像素占比（必须严格小于 20%，等于 20% 不通过）。局部变化数只记录，不再作为拒绝条件；单像素峰值和天赋描述的局部笔画峰值也不单独否决。允许极小均匀亮度变化，但仍检查整块颜色和结构变化；配准不改变点击坐标。
- 商店购买仍用牌名模板，天赋仍核对标题、图标与说明，登录、镜像和指定英雄格有各自的语义校验。结算光效按钮允许已登记的轮廓复核；辅助上下文和无明确按钮的整窗关闭采用整块平均像素差。上阵落点不参与否决，留档保留。少数显式动作后核验仍按原逻辑取图，不混入主识别队列。
- 如需排障可设置 `WXQ_CAPTURE_QUEUE=0` 回到串行主截图；不关闭动作验帧。

## 天赋后空格、重复拒绝与瑶的秘技

- 点击天赋成功发出后，最早在 0.5 秒后使用一张同样晚于截止时间的识别帧。仅确认左侧天赋详情或单卡预览仍在时，局部验帧再发送一次空格；Android 输入是 KEYCODE_SPACE，已回到棋盘不按。无需主动阻塞截图或输入 ESC。
- 按当前回合／局外页面、动作标签及同槽重叠去重。第一次视觉否决消耗起因帧并记录；再次提出同一动作时不申请新验证截图、不发输入，也不消耗该帧，已接入的策略可以改选其他动作。换回合或换目标可重新验证。
- 瑶的「神奇小鹿」只接受备战席该裸名的精确读取，不把「小鹿的庇护」或带后缀的五种候选当成手牌。基础秘技不指定英雄；选项需看到明确选择框及完整、可核验的小鹿候选。

同一回合内，同一动作及相同目标区域首次画面不符时拦截；重新识别后同一动作有一次免相似度重试。仍须读取有效新帧，坐标缺失、截图失败、新裁片损坏一律取消。跨回合不保留资格，日志注明放行原因。

临时总开关：将 \`wanxiangqi_frame_guard.SECONDARY_VERIFICATION\` 设为 \`False\`，验帧直接通过、不采第二张图；仍需识别帧和合法坐标。同一识别帧不得重复发输入。裁片留档只写真正存在的识别帧和红点，不伪造验帧。设回 \`True\` 并重启恢复原有规则。

同一动作连续三次确认失败后，本局停用该动作。下一张有效局内帧只发送一次空格，若窗口离焦或发送不确定，不盲目重复。新局清空停用记录。旧帧重复提交不计为新失败。记录统一输入失败，并纳入有明确棋盘反馈的上阵失败；只看不出游戏反馈的动作不猜为失败。
