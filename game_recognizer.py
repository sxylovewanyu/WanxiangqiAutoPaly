"""
游戏数据视觉识别模块
实现备战席、商店、场上英雄等完整识别功能
"""

from typing import Optional, Dict, Any, List

from wanxiangqi_env import ensure_dependencies

ensure_dependencies()

from PIL import Image
import numpy as np
from dataclasses import dataclass
from enum import Enum
from wanxiangqi_timing import time_methods, timed


@dataclass
class CardInfo:
    """卡牌信息"""
    name: str  # 卡牌名称
    x: float  # 横向位置 (0-1)
    y: float = 0.0  # 纵向位置 (0-1)
    kind: str = ""  # 类型（英雄/效果牌/装备）
    cost: int = 0  # 费用
    level: int = 0  # 等级
    confidence: float = 0.0  # 置信度
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "x": self.x,
            "y": self.y,
            "kind": self.kind,
            "cost": self.cost,
            "level": self.level,
            "confidence": self.confidence,
        }


@dataclass
class GameDataFull:
    """完整游戏数据"""
    
    # ============ 基础信息 ============
    round_number: Optional[int] = None  # 回合
    energy: Optional[int] = None  # 能量
    level: Optional[int] = None  # 等级
    player_hp: Optional[int] = None  # 角色血量
    player_name: Optional[str] = None  # 角色名
    
    # ============ 场上英雄 ============
    board_heroes: List[CardInfo] = None  # 场上英雄列表
    
    # ============ 商店数据 ============
    shop_cards: List[CardInfo] = None  # 商店卡牌（4张）
    free_refresh_count: Optional[int] = None  # 免费刷新剩余
    shop_locked: Optional[bool] = None  # 商店是否锁定
    
    # ============ 备战席 ============
    bench_cards: List[CardInfo] = None  # 备战席卡牌
    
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
            "board_heroes": [h.to_dict() for h in self.board_heroes],
            "shop_cards": [c.to_dict() for c in self.shop_cards] if self.shop_expanded else [],
            "free_refresh_count": self.free_refresh_count,
            "shop_locked": self.shop_locked,
            "bench_cards": [c.to_dict() for c in self.bench_cards],
            "shop_expanded": self.shop_expanded,
            "data_available": self.data_available,
        }


class GameDataRecognizer:
    """游戏数据识别器"""
    
    def __init__(self, strategy=None):
        """
        Args:
            strategy: WanxiangStrategy 实例（用于调用既存识别方法）
        """
        self.strategy = strategy
    
    def recognize(self, view: Image.Image, 
                  shop_expanded: bool = True) -> GameDataFull:
        """
        识别游戏数据
        
        Args:
            view: 游戏画面
            shop_expanded: 商店是否展开
        
        Returns:
            GameDataFull: 完整游戏数据
        """
        data = GameDataFull()
        data.shop_expanded = shop_expanded
        
        # ============ 识别基础信息 ============
        data.round_number = self._recognize_round(view)
        data.energy = self._recognize_energy(view)
        data.level = self._recognize_level(view)
        data.player_hp = self._recognize_player_hp(view)
        
        # ============ 识别场上英雄 ============
        if not shop_expanded:
            # 商店折叠时场上英雄可见
            data.board_heroes = self._recognize_board_heroes(view)
            data.data_available["board_heroes"] = True
        else:
            # 商店展开时场上英雄不可见
            data.board_heroes = []
            data.data_available["board_heroes"] = False
        
        # ============ 识别商店数据 ============
        if shop_expanded:
            # 商店展开时可读商店数据
            data.shop_cards = self._recognize_shop_cards(view)
            data.free_refresh_count = self._recognize_free_refresh(view)
            data.data_available["shop_cards"] = True
        else:
            # 商店折叠时商店数据为空
            data.shop_cards = []
            data.free_refresh_count = None
            data.data_available["shop_cards"] = False
        
        # ============ 识别备战席 ============
        data.bench_cards = self._recognize_bench_cards(view)
        data.data_available["energy"] = data.energy is not None
        data.data_available["level"] = data.level is not None
        data.data_available["round_number"] = data.round_number is not None

        return data
    
    def _recognize_round(self, view: Image.Image) -> Optional[int]:
        """识别回合号"""
        try:
            from wanxiangqi_strategy import read_round
            return read_round(view)
        except Exception as e:
            print(f"[识别] 回合号失败: {e}")
            return None
    
    def _recognize_energy(self, view: Image.Image) -> Optional[int]:
        """读取界面右下角的当前能量。"""
        try:
            import wanxiangqi_actions as wa
            config = getattr(self.strategy, "config", None)
            if not isinstance(config, dict):
                config = wa.load_config()
            return wa.read_energy(view, config)
        except Exception as e:
            print(f"[识别] 能量失败: {e}")
            return None

    def _recognize_level(self, view: Image.Image) -> Optional[int]:
        """读取策略已确认的棋手等级，商店展开时可从概率条补读。"""
        level = getattr(self.strategy, "level", None)
        if isinstance(level, int) and level > 0:
            return level
        try:
            if self.strategy is not None and getattr(self.strategy, "level", None) is not None:
                return None
            from wanxiangqi_strategy import read_shop_odds
            return read_shop_odds(view)
        except Exception as e:
            print(f"[识别] 等级失败: {e}")
            return None
    
    def _recognize_player_hp(self, view: Image.Image) -> Optional[int]:
        """识别角色血量"""
        # TODO: 实现血量识别（OCR 读取左上角）
        try:
            return None  # 待实现
        except Exception as e:
            print(f"[识别] 血量失败: {e}")
            return None
    
    def _recognize_board_heroes(self, view: Image.Image) -> List[CardInfo]:
        """识别场上英雄"""
        try:
            from wanxiangqi_strategy import board_heroes_by_rings
            positions = board_heroes_by_rings(view)
            
            heroes = []
            for pos in positions:
                hero = CardInfo(
                    name="未知英雄",  # TODO: OCR 识别英雄名
                    x=float(pos[0]) if isinstance(pos, (list, tuple)) else 0.0,
                    y=float(pos[1]) if isinstance(pos, (list, tuple)) else 0.0,
                    kind="英雄",
                    confidence=0.8,
                )
                heroes.append(hero)
            
            return heroes
        except Exception as e:
            print(f"[识别] 场上英雄失败: {e}")
            return []
    
    def _recognize_shop_cards(self, view: Image.Image) -> List[CardInfo]:
        """识别商店卡牌（小图标版式：四张牌居中，按牌位各裁窄窗）。"""
        try:
            from annotate_bench import read_visible_texts
            from wanxiangqi_strategy import (
                SHOP_CARD_CENTRES_NARROW,
                SHOP_NAME_HEIGHT_NARROW,
                SHOP_NAME_WINDOW_NARROW,
                SHOP_NAME_Y_NARROW,
            )

            width, height = view.size
            top = int(SHOP_NAME_Y_NARROW * height)
            bottom = int((SHOP_NAME_Y_NARROW + SHOP_NAME_HEIGHT_NARROW) * height)
            crops = {}
            for index, centre in enumerate(SHOP_CARD_CENTRES_NARROW):
                left = max(0, int((centre - SHOP_NAME_WINDOW_NARROW) * width))
                right = min(width, int((centre + SHOP_NAME_WINDOW_NARROW) * width))
                crops[f"c{index}"] = view.crop((left, top, right, bottom))
            readings = read_visible_texts(crops, cjk_only=False, dedupe=False)

            cards: List[CardInfo] = []
            for index, centre in enumerate(SHOP_CARD_CENTRES_NARROW):
                texts = [text.strip() for text, _left, _width in readings[f"c{index}"]]
                texts = [text for text in texts if text]
                if not texts:
                    continue
                cards.append(
                    CardInfo(
                        name=max(texts, key=len),
                        x=float(centre),
                        kind="卡牌",
                        confidence=0.9,
                    )
                )
            return cards
        except Exception as e:
            print(f"[识别] 商店卡牌失败: {e}")
            return []
    
    def _recognize_free_refresh(self, view: Image.Image) -> Optional[int]:
        """识别免费刷新剩余次数"""
        try:
            # 参照 free_refresh_count() 实现
            return None  # 待实现
        except Exception as e:
            print(f"[识别] 免费刷新失败: {e}")
            return None
    
    def _recognize_bench_cards(self, view: Image.Image) -> List[CardInfo]:
        """识别备战席卡牌"""
        try:
            # 参照 bench_cards() 实现
            from wanxiangqi_strategy import bench_cards
            
            # 创建 Frame 对象
            class Frame:
                def __init__(self, view):
                    self.view = view
            
            frame = Frame(view)
            
            # 识别备战席卡牌
            cards_raw = bench_cards(frame, {})
            
            cards = []
            for card_raw in cards_raw:
                card = CardInfo(
                    name=card_raw.get("text", "未知"),
                    x=float(card_raw.get("x", 0.0)),
                    kind="英雄" if card_raw.get("kind") == "英雄" else "卡牌",
                    confidence=0.85,
                )
                cards.append(card)
            
            return cards
        except Exception as e:
            print(f"[识别] 备战席失败: {e}")
            return []


def recognize_game_data(view: Image.Image, 
                       shop_expanded: bool = True,
                       strategy=None) -> GameDataFull:
    """
    识别游戏数据（便捷函数）
    
    Args:
        view: 游戏画面
        shop_expanded: 商店是否展开
        strategy: WanxiangStrategy 实例
    
    Returns:
        GameDataFull: 完整游戏数据
    """
    recognizer = GameDataRecognizer(strategy)
    return recognizer.recognize(view, shop_expanded)


time_methods(GameDataRecognizer, {"recognize": "完整游戏数据识别"})
recognize_game_data = timed("游戏数据识别入口")(recognize_game_data)
