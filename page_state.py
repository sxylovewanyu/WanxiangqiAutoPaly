"""
页面状态判断模块(优化版)
统一的状态识别接口 + 置信度评分 + 多帧验证
"""

from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass
from enum import Enum
from PIL import Image
import numpy as np
import cv2
import time
from wanxiangqi_timing import timed


class PageState(Enum):
    """页面状态枚举(完整版)"""

    # ============ 局内状态 ============
    PREP = "备战"
    BATTLE = "战斗"
    AUCTION = "拍卖"
    AUCTION_WAIT = "拍卖-阶段待确认"
    AUCTION_CURTAIN = "拍卖-切入动画"
    BOARD_WAIT = "局内-棋盘阶段待确认"
    SCENE_WAIT = "局内-识别冲突"
    SELECTION = "局内-锦囊选择"
    TALENT = "强化选择"
    SHOP_OPEN = "商店展开"
    SHOP_CLOSED = "商店折叠"
    OVER = "结束"
    PREGAME = "对局准备"

    # ============ 局外状态(弹窗类) ============
    POPUP_POINTS_PROTECT = "局外·积分保护卡弹窗"
    POPUP_LOGIN_NOTICE = "局外·登录公告"
    POPUP_ACTIVITY = "局外·活动弹窗"
    POPUP_START = "局外·启动页"

    # ============ 局外状态(匹配类) ============
    MATCH_SUCCESS = "局外·匹配成功"
    MATCH_SELECT_TEAM = "局外·匹配成功选队伍"
    MATCH_JOIN_CONFIRM = "局外·加入队伍确认"
    MATCHING = "局外·匹配中"

    # ============ 局外状态(结算类) ============
    RESULT_RANK = "局外·名次一览"
    RESULT_POST_GAME = "局外·赛后互动"
    RESULT_SELECT = "局外·结算选择"
    RESULT_TEAMMATE_FIGHTING = "局外·队友仍在战斗"
    RESULT_FLIP_DONE = "局外·翻牌完成"
    RESULT_RANK_SCORE = "局外·段位得分"
    RESULT_RANK_SETTLE = "局外·段位结算"
    RESULT_FLIP = "局外·翻牌"

    # ============ 局外状态(其他) ============
    LOBBY = "局外·大厅"
    LOADING = "局外·加载中"
    CHARACTER_SELECT = "局外·角色选择"
    WAITING = "局外·等待开局"

    # ============ 兼容旧格式 ============
    STATE_LOBBY = "局外"  # 旧格式
    POPUP = "弹窗"
    UNKNOWN = "未知"


@dataclass
class StateResult:
    """状态识别结果"""
    state: PageState
    confidence: float  # 置信度 0.0-1.0
    features: Dict[str, Any]  # 特征数据
    timestamp: float
    data: Dict[str, Any] = None  # 状态数据(新增)

    def __post_init__(self):
        if self.timestamp == 0:
            self.timestamp = time.time()
        if self.data is None:
            self.data = {}

    @property
    def state_name(self) -> str:
        return self.state.value

    @property
    def state_type(self) -> str:
        """获取状态类型(局内/局外)"""
        if self.state in [PageState.PREP, PageState.BATTLE, PageState.AUCTION,
                          PageState.TALENT, PageState.SHOP_OPEN, PageState.SHOP_CLOSED]:
            return "ingame"
        elif self.state in [PageState.MATCHING, PageState.LOADING,
                           PageState.CHARACTER_SELECT] or self.state.value.startswith("局外·"):
            return "outside"
        else:
            return "unknown"

    @property
    def state_category(self) -> str:
        """获取状态分类"""
        if self.state in [PageState.PREP, PageState.BATTLE, PageState.AUCTION,
                          PageState.TALENT, PageState.SHOP_OPEN, PageState.SHOP_CLOSED,
                          PageState.OVER, PageState.PREGAME]:
            return "ingame"
        elif self.state.value.startswith("局外·"):
            return "outside"
        else:
            return "unknown"

    @property
    def shop_expanded(self) -> bool:
        """商店是否展开"""
        return self.state in [PageState.SHOP_OPEN, PageState.PREP]

    @property
    def can_read_shop(self) -> bool:
        """是否可以读取商店数据"""
        return self.shop_expanded

    @property
    def can_read_board(self) -> bool:
        """是否可以读取场上英雄"""
        # 战斗中场上英雄可见,但商店折叠时备战席不可见
        return self.state in [PageState.PREP, PageState.BATTLE, PageState.SHOP_OPEN, PageState.SHOP_CLOSED]


@dataclass
class GameData:
    """游戏数据结构"""

    # ============ 基础信息 ============
    round_number: Optional[int] = None  # 回合
    energy: Optional[int] = None  # 能量
    level: Optional[int] = None  # 等级

    # ============ 角色信息 ============
    player_hp: Optional[int] = None  # 角色血量
    player_name: Optional[str] = None  # 角色名

    # ============ 场上英雄 ============
    board_heroes: List[Dict[str, Any]] = None  # 场上英雄列表

    # ============ 商店数据(商店展开时可见) ============
    shop_cards: List[Dict[str, Any]] = None  # 商店卡牌
    free_refresh_count: Optional[int] = None  # 免费刷新剩余
    shop_locked: Optional[bool] = None  # 商店是否锁定

    # ============ 备战席 ============
    bench_cards: List[Dict[str, Any]] = None  # 备战席卡牌

    # ============ 元数据 ============
    shop_expanded: bool = False  # 商店是否展开
    data_available: Dict[str, bool] = None  # 各数据是否可读

    def __post_init__(self):
        if self.board_heroes is None:
            self.board_heroes = []
        if self.shop_cards is None:
            self.shop_cards = []
        if self.bench_cards is None:
            self.bench_cards = []
        if self.data_available is None:
            self.data_available = {
                "board_heroes": True,
                "shop_cards": self.shop_expanded,
                "bench_cards": True,
                "energy": True,
                "level": True,
                "round_number": True,
            }

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "round_number": self.round_number,
            "energy": self.energy,
            "level": self.level,
            "player_hp": self.player_hp,
            "player_name": self.player_name,
            "board_heroes": self.board_heroes,
            "shop_cards": self.shop_cards if self.shop_expanded else [],
            "free_refresh_count": self.free_refresh_count,
            "shop_locked": self.shop_locked,
            "bench_cards": self.bench_cards,
            "shop_expanded": self.shop_expanded,
            "data_available": self.data_available,
        }


class StateDetector:
    """状态检测器"""

    # 特征阈值(可调优)
    THRESHOLDS = {
        "shop_refresh_circle": 0.3,  # 圆形刷新按钮检测阈值
        "auction_saturation": 120,    # 拍卖饱和度阈值
        "talent_dark_ratio": 0.28,    # 强化选择暗区占比阈值
        "confidence_threshold": 0.7,  # 置信度阈值
    }

    def __init__(self, strategy=None):
        """
        初始化

        Args:
            strategy: WanxiangStrategy 实例(可选,用于访问现有方法)
        """
        self.strategy = strategy
        self.history: List[StateResult] = []
        self.max_history = 10

    def detect(self, view: Image.Image,
               use_history: bool = True) -> StateResult:
        """
        检测页面状态

        Args:
            view: 游戏画面
            use_history: 是否使用历史记录(多帧验证)

        Returns:
            StateResult: 状态识别结果
        """
        # 提取特征
        features = self._extract_features(view)

        # 判断状态
        state, confidence = self._classify(features, view)

        # 创建结果
        result = StateResult(
            state=state,
            confidence=confidence,
            features=features,
            timestamp=time.time()
        )

        # 多帧验证
        if use_history:
            result = self._verify_with_history(result)

        # 记录历史
        self.history.append(result)
        if len(self.history) > self.max_history:
            self.history.pop(0)

        return result

    def _extract_features(self, view: Image.Image) -> Dict[str, Any]:
        """提取图像特征"""
        hsv = cv2.cvtColor(np.asarray(view), cv2.COLOR_RGB2HSV)
        height, width = hsv.shape[:2]

        features = {}

        # 1. 商店展开检测(圆形刷新按钮)
        features["shop_refresh_circle"] = self._detect_shop_refresh_circle(view)

        # 2. 右下角饱和度(拍卖检测)
        saturation_roi = hsv[
            int(height * 0.66):int(height * 0.84),
            int(width * 0.86):int(width * 0.985),
            1
        ]
        features["saturation"] = float(saturation_roi.mean())

        # 3. 中部暗区占比(强化选择检测)
        cards_roi = hsv[
            int(height * 0.21):int(height * 0.67),
            int(width * 0.21):int(width * 0.83),
            2
        ]
        features["dark_ratio"] = float((cards_roi < 30).mean())

        # 4. 备战席顶边（仅记录）
        features["bench_top"] = self._detect_bench_top(hsv)

        # 5. 备战席是否为空
        features["bench_empty"] = self._detect_bench_empty(hsv)

        # 6. 准备按钮检测
        features["prep_button"] = self._detect_prep_button(view)

        # 7. 拍卖证据
        features["auction_evidence"] = self._detect_auction_evidence(view, hsv)

        # 8. 强化选择证据
        features["talent_evidence"] = self._detect_talent_evidence(view, hsv)

        # 9. 商店"当前概率"条
        features["shop_odds_bar"] = self._detect_shop_odds_bar(view)

        # 10. 回合号(局内判断)
        features["round_number"] = self._detect_round_number(view)

        return features

    def _classify(self, features: Dict[str, Any],
                  view: Image.Image) -> Tuple[PageState, float]:
        """根据特征分类状态"""
        scores = {}

        # ============ 商店展开 ============
        if features["shop_refresh_circle"] or features["shop_odds_bar"]:
            scores[PageState.SHOP_OPEN] = 0.95

        # ============ 强化选择 ============
        talent_score = 0.0
        if features["dark_ratio"] >= self.THRESHOLDS["talent_dark_ratio"]:
            talent_score += 0.4
        if features["talent_evidence"]:
            talent_score += 0.5
        if talent_score > 0:
            scores[PageState.TALENT] = min(0.95, talent_score)

        # ============ 拍卖 ============
        auction_score = 0.0
        if features["saturation"] < self.THRESHOLDS["auction_saturation"]:
            auction_score += 0.3
        if features["auction_evidence"]:
            auction_score += 0.6
        if auction_score > 0:
            scores[PageState.AUCTION] = min(0.95, auction_score)

        # 不用备战席高度/空席判断开战；实际诊断走 read_frame_state。
        # ============ 备战(默认) ============
        if PageState.PREP not in scores:
            scores[PageState.PREP] = 0.7

        # 选择最高分
        best_state = max(scores.items(), key=lambda x: x[1])
        return best_state[0], best_state[1]

    def _verify_with_history(self, current: StateResult) -> StateResult:
        """多帧验证(减少误判)"""
        if len(self.history) < 2:
            return current

        # 检查最近几帧是否一致
        recent_states = [r.state for r in self.history[-3:]]
        if len(recent_states) >= 2:
            # 如果最近几帧都是同一状态,提高置信度
            if all(s == current.state for s in recent_states):
                current.confidence = min(1.0, current.confidence + 0.1)
            # 如果状态突然变化,降低置信度
            elif recent_states[-1] != current.state:
                current.confidence *= 0.8

        return current

    # ==================== 特征检测方法 ====================

    def _detect_shop_refresh_circle(self, view: Image.Image) -> bool:
        """检测商店圆形刷新按钮"""
        # 调用现有的检测方法
        if self.strategy and hasattr(self.strategy, '_shop_refresh_circle'):
            return self.strategy._shop_refresh_circle(view)

        # 简单实现:检测右侧中部圆形按钮
        # TODO: 实现圆形检测
        return False

    def _detect_bench_top(self, hsv: np.ndarray) -> Optional[float]:
        """检测备战席顶边位置"""
        if self.strategy and hasattr(self.strategy, '_bench_top'):
            return self.strategy._bench_top(hsv)

        # 简单实现
        return None

    def _detect_bench_empty(self, hsv: np.ndarray) -> bool:
        """检测备战席是否为空"""
        if self.strategy and hasattr(self.strategy, '_bench_cards_empty'):
            return self.strategy._bench_cards_empty(hsv)

        return False

    def _detect_prep_button(self, view: Image.Image) -> bool:
        """检测准备按钮"""
        if self.strategy and hasattr(self.strategy, '_prep_button_visible'):
            return self.strategy._prep_button_visible(view)

        return False

    def _detect_auction_evidence(self, view: Image.Image,
                                  hsv: np.ndarray) -> bool:
        """检测拍卖证据"""
        if self.strategy and hasattr(self.strategy, '_auction_evidence'):
            return self.strategy._auction_evidence(view, hsv, None)

        return False

    def _detect_talent_evidence(self, view: Image.Image,
                                hsv: np.ndarray) -> bool:
        """检测强化选择证据"""
        if self.strategy and hasattr(self.strategy, '_talent_names_readable'):
            return self.strategy._talent_names_readable(view)

        return False

    def _detect_shop_odds_bar(self, view: Image.Image) -> bool:
        """检测商店'当前概率'条"""
        if self.strategy and hasattr(self.strategy, '_shop_odds_bar_visible'):
            return self.strategy._shop_odds_bar_visible(view)

        return False

    def _detect_round_number(self, view: Image.Image) -> Optional[int]:
        """检测回合号"""
        if self.strategy and hasattr(self.strategy, 'read_round'):
            return self.strategy.read_round(view)

        # 使用全局函数
        try:
            from wanxiangqi_strategy import read_round
            return read_round(view)
        except:
            return None

    def detect(self, view: Image.Image,
               use_history: bool = True,
               extract_data: bool = True) -> StateResult:
        """
        检测页面状态

        Args:
            view: 游戏画面
            use_history: 是否使用历史记录(多帧验证)
            extract_data: 是否提取游戏数据

        Returns:
            StateResult: 状态识别结果(包含游戏数据)
        """
        # 使用与自动化循环相同的逐帧判断，避免局内阶段待确认时
        # API 的历史状态把它又报成可操作的备战/拍卖。
        try:
            from wanxiangqi_strategy import read_frame_state
            import wanxiangqi_scene_bridge as scene_bridge
            import wanxiangqi_state_rules as state_rules

            vote = scene_bridge.read_votes(view)
            rule = state_rules.judge(view)
            rounds, route, screen = read_frame_state(view, rule, vote=vote)
            state_str = str(screen.get("name", route)) if screen else route
            state = self._map_to_page_state(state_str)
            if screen and state is PageState.UNKNOWN:
                state = self._map_to_page_state(route)
            confidence = min(1.0, max(0.0, float(rule.score) / 100))
            features = {
                "round_number": rounds,
                "route": route,
                "visual_family": vote.get("family"),
                "visual_transition": vote.get("transition"),
                "board_context": vote.get("board_context", {}),
                "battle_stats_verified": bool(vote.get("battle_stats_verified")),
                "prep_phase_fallback": bool(vote.get("prep_phase_fallback")),
                "prep_fallback_evidence": vote.get("prep_fallback_evidence"),
                "auction_raise_fallback": bool(vote.get("auction_raise_fallback")),
                "wait_only": route in scene_bridge.WAIT_STATES,
            }
            if screen is not None:
                features["screen"] = screen

            # 提取游戏数据
            data = {}
            if extract_data:
                game_data = self.extract_game_data(view, state)
                data = game_data.to_dict()

            result = StateResult(
                state=state,
                confidence=confidence,
                features=features,
                timestamp=time.time(),
                data=data
            )

        except Exception as e:
            # 缺模板或读图异常时，API 不返回可能被误用的可操作阶段。
            features = {"wait_only": True, "recognition_error": type(e).__name__}
            state, confidence = PageState.UNKNOWN, 0.0

            result = StateResult(
                state=state,
                confidence=confidence,
                features=features,
                timestamp=time.time(),
                data={}
            )

        # 多帧验证
        if use_history and not result.features.get("wait_only"):
            result = self._verify_with_history(result)

        # 记录历史
        self.history.append(result)
        if len(self.history) > self.max_history:
            self.history.pop(0)

        return result

    def _map_to_page_state(self, state_str: str) -> PageState:
        """映射状态字符串到 PageState 枚举"""
        mapping = {
            # ============ 局内状态 ============
            "备战": PageState.PREP,
            "战斗": PageState.BATTLE,
            "拍卖": PageState.AUCTION,
            "拍卖-阶段待确认": PageState.AUCTION_WAIT,
            "拍卖-切入动画": PageState.AUCTION_CURTAIN,
            "局内-棋盘阶段待确认": PageState.BOARD_WAIT,
            "局内-识别冲突": PageState.SCENE_WAIT,
            "局内-锦囊选择": PageState.SELECTION,
            "强化选择": PageState.TALENT,
            "商店展开": PageState.SHOP_OPEN,
            "商店折叠": PageState.SHOP_CLOSED,
            "结束": PageState.OVER,
            "对局准备": PageState.PREGAME,

            # ============ 局外状态(弹窗类) ============
            "局外·积分保护卡弹窗": PageState.POPUP_POINTS_PROTECT,
            "局外·登录公告": PageState.POPUP_LOGIN_NOTICE,
            "局外·活动弹窗": PageState.POPUP_ACTIVITY,
            "局外·启动页": PageState.POPUP_START,

            # ============ 局外状态(匹配类) ============
            "局外·匹配成功": PageState.MATCH_SUCCESS,
            "局外·匹配成功选队伍": PageState.MATCH_SELECT_TEAM,
            "局外·加入队伍确认": PageState.MATCH_JOIN_CONFIRM,
            "局外·匹配中": PageState.MATCHING,

            # ============ 局外状态(结算类) ============
            "局外·名次一览": PageState.RESULT_RANK,
            "局外·赛后互动": PageState.RESULT_POST_GAME,
            "局外·结算选择": PageState.RESULT_SELECT,
            "局外·队友仍在战斗": PageState.RESULT_TEAMMATE_FIGHTING,
            "局外·翻牌完成": PageState.RESULT_FLIP_DONE,
            "局外·段位得分": PageState.RESULT_RANK_SCORE,
            "局外·段位结算": PageState.RESULT_RANK_SETTLE,
            "局外·翻牌": PageState.RESULT_FLIP,

            # ============ 局外状态(其他) ============
            "局外·大厅": PageState.LOBBY,
            "局外·加载中": PageState.LOADING,
            "局外·角色选择": PageState.CHARACTER_SELECT,
            "局外·等待开局": PageState.WAITING,

            # ============ 兼容旧格式 ============
            "局外": PageState.STATE_LOBBY,
            "弹窗": PageState.POPUP,
            "未知": PageState.UNKNOWN,
        }
        return mapping.get(state_str, PageState.UNKNOWN)

    def extract_game_data(self, view: Image.Image,
                         state: PageState) -> GameData:
        """
        提取游戏数据

        Args:
            view: 游戏画面
            state: 当前状态

        Returns:
            GameData: 游戏数据
        """
        data = GameData()
        data.shop_expanded = state in [PageState.SHOP_OPEN, PageState.PREP]

        # ============ 读取基础信息 ============
        try:
            from wanxiangqi_strategy import read_round
            data.round_number = read_round(view)
        except Exception:
            pass

        if state in {
            PageState.PREP, PageState.BATTLE, PageState.AUCTION,
            PageState.SHOP_OPEN, PageState.SHOP_CLOSED,
        }:
            strategy_level = getattr(self.strategy, "level", None)
            if isinstance(strategy_level, int) and strategy_level > 0:
                data.level = strategy_level
            elif data.shop_expanded:
                try:
                    from wanxiangqi_strategy import read_shop_odds
                    data.level = read_shop_odds(view)
                except Exception:
                    pass

            try:
                import wanxiangqi_actions as wa
                config = getattr(self.strategy, "config", None)
                if not isinstance(config, dict):
                    config = wa.load_config()
                data.energy = wa.read_energy(view, config)
            except Exception:
                pass

        # ============ 读取场上英雄 ============
        if data.shop_expanded:
            # 商店展开时场上英雄不可见
            data.board_heroes = []
            data.data_available["board_heroes"] = False
        else:
            # 商店折叠时场上英雄可见
            try:
                from wanxiangqi_strategy import board_heroes_by_rings
                heroes = board_heroes_by_rings(view)
                data.board_heroes = [{"position": pos} for pos in heroes]
            except:
                pass

        # ============ 读取商店数据(仅商店展开时) ============
        if data.shop_expanded:
            try:
                # 读取商店卡牌
                from wanxiangqi_strategy import shop_cards
                data.shop_cards = shop_cards(view)

                # 读取免费刷新次数
                from wanxiangqi_strategy import free_refresh_count
                data.free_refresh_count = free_refresh_count(view)

            except:
                pass
        else:
            # 商店折叠时商店数据为空
            data.shop_cards = []
            data.free_refresh_count = None
            data.data_available["shop_cards"] = False

        # ============ 读取备战席 ============
        try:
            from wanxiangqi_strategy import bench_hero_order
            data.bench_cards = bench_hero_order(view)
        except:
            pass

        data.data_available["energy"] = data.energy is not None
        data.data_available["level"] = data.level is not None
        data.data_available["round_number"] = data.round_number is not None

        return data

    @property
    def state_category(self) -> str:
        """获取状态分类"""
        if self.state in [PageState.PREP, PageState.BATTLE, PageState.AUCTION,
                          PageState.TALENT, PageState.SHOP_OPEN, PageState.SHOP_CLOSED,
                          PageState.OVER, PageState.PREGAME]:
            return "ingame"
        elif self.state.value.startswith("局外·"):
            return "outside"
        else:
            return "unknown"


# ==================== 便捷函数 ====================

def detect_page_state(view: Image.Image,
                      strategy=None,
                      use_history: bool = True,
                      extract_data: bool = True) -> StateResult:
    """
    检测页面状态(便捷函数)
    
    Args:
        view: 游戏画面
        strategy: WanxiangStrategy 实例
        use_history: 是否使用历史记录
        extract_data: 是否提取游戏数据
    
    Returns:
        StateResult: 状态识别结果(包含游戏数据)
    """
    detector = StateDetector(strategy)
    return detector.detect(view, use_history, extract_data)


def get_state_name(view: Image.Image, strategy=None) -> str:
    """获取状态名称"""
    result = detect_page_state(view, strategy)
    return result.state_name


def get_state_type(view: Image.Image, strategy=None) -> str:
    """获取状态类型"""
    result = detect_page_state(view, strategy)
    return result.state_type


def is_state(view: Image.Image, target_state: PageState,
             strategy=None) -> bool:
    """判断是否为指定状态"""
    result = detect_page_state(view, strategy)
    return result.state == target_state


def wait_for_state(target_state: PageState,
                   get_view_func,
                   timeout: float = 30.0,
                   strategy=None) -> bool:
    """
    等待进入指定状态

    Args:
        target_state: 目标状态
        get_view_func: 获取画面的函数
        timeout: 超时时间
        strategy: WanxiangStrategy 实例

    Returns:
        bool: 是否成功进入目标状态
    """
    start = time.time()
    while time.time() - start < timeout:
        view = get_view_func()
        result = detect_page_state(view, strategy)
        if result.state == target_state:
            return True
    return False


detect_page_state = timed("页面状态识别")(detect_page_state)
wait_for_state = timed("等待页面状态")(wait_for_state)
