"""
游戏动作封装模块
将所有游戏操作封装为语义化方法
"""

from typing import Optional, Tuple, List, Dict, Any
from dataclasses import dataclass
from enum import Enum
import time
from page_state import StateDetector, PageState, StateResult, detect_page_state


class ActionType(Enum):
    """动作类型"""
    SHOP = "shop"
    HERO = "hero"
    CARD = "card"
    BATTLE = "battle"
    AUCTION = "auction"
    STATE = "state"


@dataclass
class ActionResult:
    """动作执行结果"""
    success: bool
    action_type: ActionType
    action_name: str
    message: str = ""
    data: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.data is None:
            self.data = {}


class GameActions:
    """游戏动作封装类"""
    
    def __init__(self, strategy):
        """
        初始化
        
        Args:
            strategy: WanxiangStrategy 实例
        """
        self.strategy = strategy
        self.logger = strategy.log if hasattr(strategy, 'log') else print
    
    # ==================== 商店操作 ====================
    
    def refresh_shop(self) -> ActionResult:
        """
        刷新商店（点击刷新按钮）
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            # 检查是否有免费刷新
            if self.strategy.free_refresh_count() > 0:
                self.logger("使用免费刷新")
            else:
                self.logger("使用付费刷新")
            
            # 点击刷新按钮
            self.strategy.click_refresh_button()
            
            return ActionResult(
                success=True,
                action_type=ActionType.SHOP,
                action_name="refresh_shop",
                message="商店已刷新"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.SHOP,
                action_name="refresh_shop",
                message=f"刷新失败: {e}"
            )
    
    def buy_hero(self, hero_name: Optional[str] = None, 
                 slot_index: Optional[int] = None) -> ActionResult:
        """
        购买英雄
        
        Args:
            hero_name: 英雄名字（按名字购买）
            slot_index: 槽位索引（按槽位购买，1-4）
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            if hero_name:
                # 按名字购买
                self.logger(f"购买英雄: {hero_name}")
                self.strategy.buy_hero_by_name(hero_name)
            elif slot_index:
                # 按槽位购买
                self.logger(f"购买英雄槽位: {slot_index}")
                self.strategy.buy_hero_by_slot(slot_index)
            else:
                return ActionResult(
                    success=False,
                    action_type=ActionType.SHOP,
                    action_name="buy_hero",
                    message="必须指定英雄名字或槽位"
                )
            
            return ActionResult(
                success=True,
                action_type=ActionType.SHOP,
                action_name="buy_hero",
                message=f"购买英雄成功",
                data={"hero_name": hero_name, "slot_index": slot_index}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.SHOP,
                action_name="buy_hero",
                message=f"购买失败: {e}"
            )
    
    def buy_effect_card(self, card_name: Optional[str] = None,
                        slot_index: Optional[int] = None) -> ActionResult:
        """
        购买效果牌
        
        Args:
            card_name: 效果牌名字
            slot_index: 槽位索引（1-4）
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            if card_name:
                self.logger(f"购买效果牌: {card_name}")
                self.strategy.buy_effect_by_name(card_name)
            elif slot_index:
                self.logger(f"购买效果牌槽位: {slot_index}")
                self.strategy.buy_effect_by_slot(slot_index)
            else:
                return ActionResult(
                    success=False,
                    action_type=ActionType.SHOP,
                    action_name="buy_effect_card",
                    message="必须指定效果牌名字或槽位"
                )
            
            return ActionResult(
                success=True,
                action_type=ActionType.SHOP,
                action_name="buy_effect_card",
                message="购买效果牌成功"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.SHOP,
                action_name="buy_effect_card",
                message=f"购买失败: {e}"
            )
    
    def expand_shop(self) -> ActionResult:
        """展开商店"""
        try:
            self.logger("展开商店")
            self.strategy.expand_shop()
            return ActionResult(
                success=True,
                action_type=ActionType.SHOP,
                action_name="expand_shop",
                message="商店已展开"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.SHOP,
                action_name="expand_shop",
                message=f"展开失败: {e}"
            )
    
    def collapse_shop(self) -> ActionResult:
        """收起商店"""
        try:
            self.logger("收起商店")
            self.strategy.collapse_shop()
            return ActionResult(
                success=True,
                action_type=ActionType.SHOP,
                action_name="collapse_shop",
                message="商店已收起"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.SHOP,
                action_name="collapse_shop",
                message=f"收起失败: {e}"
            )
    
    def lock_shop(self) -> ActionResult:
        """锁定商店"""
        try:
            self.logger("锁定商店")
            self.strategy.lock_shop()
            return ActionResult(
                success=True,
                action_type=ActionType.SHOP,
                action_name="lock_shop",
                message="商店已锁定"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.SHOP,
                action_name="lock_shop",
                message=f"锁定失败: {e}"
            )
    
    def unlock_shop(self) -> ActionResult:
        """解锁商店"""
        try:
            self.logger("解锁商店")
            self.strategy.unlock_shop()
            return ActionResult(
                success=True,
                action_type=ActionType.SHOP,
                action_name="unlock_shop",
                message="商店已解锁"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.SHOP,
                action_name="unlock_shop",
                message=f"解锁失败: {e}"
            )
    
    def read_shop_state(self) -> ActionResult:
        """读取商店状态"""
        try:
            state = self.strategy.read_shop_state()
            return ActionResult(
                success=True,
                action_type=ActionType.SHOP,
                action_name="read_shop_state",
                message="读取商店状态成功",
                data=state
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.SHOP,
                action_name="read_shop_state",
                message=f"读取失败: {e}"
            )
    
    # ==================== 英雄操作 ====================
    
    def deploy_hero(self, hero_name: str, 
                    position: Optional[Tuple[int, int]] = None) -> ActionResult:
        """
        拖拽英雄到指定位置
        
        Args:
            hero_name: 英雄名字
            position: 位置 (row, col)，可选
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"上场英雄: {hero_name} -> {position}")
            self.strategy.deploy_hero(hero_name, position)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="deploy_hero",
                message="英雄上场成功",
                data={"hero_name": hero_name, "position": position}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="deploy_hero",
                message=f"上场失败: {e}"
            )
    
    def deploy_hero_auto(self, hero_name: str) -> ActionResult:
        """
        随机选择位置上场
        
        Args:
            hero_name: 英雄名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"自动上场英雄: {hero_name}")
            self.strategy.deploy_hero_auto(hero_name)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="deploy_hero_auto",
                message="英雄自动上场成功",
                data={"hero_name": hero_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="deploy_hero_auto",
                message=f"自动上场失败: {e}"
            )
    
    def recall_hero(self, hero_name: str) -> ActionResult:
        """
        清空指定英雄（下场）
        
        Args:
            hero_name: 英雄名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"下场英雄: {hero_name}")
            self.strategy.recall_hero(hero_name)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="recall_hero",
                message="英雄下场成功",
                data={"hero_name": hero_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="recall_hero",
                message=f"下场失败: {e}"
            )
    
    def recall_position(self, position: Tuple[int, int]) -> ActionResult:
        """
        清空指定位置
        
        Args:
            position: 位置 (row, col)
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"清空位置: {position}")
            self.strategy.recall_position(position)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="recall_position",
                message="位置已清空",
                data={"position": position}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="recall_position",
                message=f"清空失败: {e}"
            )
    
    def sell_hero(self, hero_name: str) -> ActionResult:
        """
        出售指定英雄
        
        Args:
            hero_name: 英雄名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"出售英雄: {hero_name}")
            self.strategy.sell_hero(hero_name)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="sell_hero",
                message="英雄出售成功",
                data={"hero_name": hero_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="sell_hero",
                message=f"出售失败: {e}"
            )
    
    def sell_hero_from_bench(self, hero_name: str) -> ActionResult:
        """
        从备战席出售英雄
        
        Args:
            hero_name: 英雄名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"从备战席出售: {hero_name}")
            self.strategy.sell_hero_from_bench(hero_name)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="sell_hero_from_bench",
                message="英雄出售成功",
                data={"hero_name": hero_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="sell_hero_from_bench",
                message=f"出售失败: {e}"
            )
    
    def upgrade_hero(self, hero_name: str) -> ActionResult:
        """
        升级英雄
        
        Args:
            hero_name: 英雄名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"升级英雄: {hero_name}")
            self.strategy.upgrade_hero(hero_name)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="upgrade_hero",
                message="英雄升级成功",
                data={"hero_name": hero_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="upgrade_hero",
                message=f"升级失败: {e}"
            )
    
    def awaken_hero(self, hero_name: str) -> ActionResult:
        """
        觉醒英雄
        
        Args:
            hero_name: 英雄名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"觉醒英雄: {hero_name}")
            self.strategy.awaken_hero(hero_name)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="awaken_hero",
                message="英雄觉醒成功",
                data={"hero_name": hero_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="awaken_hero",
                message=f"觉醒失败: {e}"
            )
    
    # ==================== 装备操作 ====================
    
    def equip_item(self, item_name: str, hero_name: str) -> ActionResult:
        """
        给英雄穿戴装备
        
        Args:
            item_name: 装备名字
            hero_name: 英雄名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"装备: {item_name} -> {hero_name}")
            self.strategy.equip_item(item_name, hero_name)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="equip_item",
                message="装备成功",
                data={"item_name": item_name, "hero_name": hero_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="equip_item",
                message=f"装备失败: {e}"
            )
    
    def unequip_item(self, item_name: str, hero_name: str,
                     target_hero: Optional[str] = None) -> ActionResult:
        """
        卸下/转移装备
        
        Args:
            item_name: 装备名字
            hero_name: 原英雄名字
            target_hero: 目标英雄（转移装备）
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            if target_hero:
                self.logger(f"转移装备: {item_name} {hero_name} -> {target_hero}")
                self.strategy.transfer_equip(item_name, hero_name, target_hero)
            else:
                self.logger(f"卸下装备: {item_name} from {hero_name}")
                self.strategy.unequip_item(item_name, hero_name)
            
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="unequip_item",
                message="装备操作成功",
                data={"item_name": item_name, "hero_name": hero_name, "target_hero": target_hero}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="unequip_item",
                message=f"装备操作失败: {e}"
            )
    
    def compose_equip(self, material: str, target: str) -> ActionResult:
        """
        合成装备
        
        Args:
            material: 材料
            target: 目标装备
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"合成装备: {material} -> {target}")
            self.strategy.compose_equip(material, target)
            return ActionResult(
                success=True,
                action_type=ActionType.HERO,
                action_name="compose_equip",
                message="装备合成成功",
                data={"material": material, "target": target}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.HERO,
                action_name="compose_equip",
                message=f"合成失败: {e}"
            )
    
    # ==================== 卡牌操作 ====================
    
    def use_card(self, card_name: str) -> ActionResult:
        """
        使用指定卡牌
        
        Args:
            card_name: 卡牌名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"使用卡牌: {card_name}")
            self.strategy.use_card(card_name)
            return ActionResult(
                success=True,
                action_type=ActionType.CARD,
                action_name="use_card",
                message="卡牌使用成功",
                data={"card_name": card_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.CARD,
                action_name="use_card",
                message=f"使用失败: {e}"
            )
    
    def use_card_slot(self, slot_index: int) -> ActionResult:
        """
        使用指定槽位卡牌
        
        Args:
            slot_index: 槽位索引
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"使用卡牌槽位: {slot_index}")
            self.strategy.use_card_slot(slot_index)
            return ActionResult(
                success=True,
                action_type=ActionType.CARD,
                action_name="use_card_slot",
                message="卡牌使用成功",
                data={"slot_index": slot_index}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.CARD,
                action_name="use_card_slot",
                message=f"使用失败: {e}"
            )
    
    def use_mirror_card(self, card_name: str) -> ActionResult:
        """
        使用镜像卡牌
        
        Args:
            card_name: 镜像卡牌名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"使用镜像卡牌: {card_name}")
            self.strategy.use_mirror_card(card_name)
            return ActionResult(
                success=True,
                action_type=ActionType.CARD,
                action_name="use_mirror_card",
                message="镜像卡牌使用成功",
                data={"card_name": card_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.CARD,
                action_name="use_mirror_card",
                message=f"使用失败: {e}"
            )
    
    def use_effect_card(self, card_name: str) -> ActionResult:
        """
        使用指定效果牌
        
        Args:
            card_name: 效果牌名字
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"使用效果牌: {card_name}")
            self.strategy.use_effect_card(card_name)
            return ActionResult(
                success=True,
                action_type=ActionType.CARD,
                action_name="use_effect_card",
                message="效果牌使用成功",
                data={"card_name": card_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.CARD,
                action_name="use_effect_card",
                message=f"使用失败: {e}"
            )
    
    def select_effect_choice(self, choice_index: int) -> ActionResult:
        """
        选择效果牌选项
        
        Args:
            choice_index: 选项索引
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"选择效果牌选项: {choice_index}")
            self.strategy.select_effect_choice(choice_index)
            return ActionResult(
                success=True,
                action_type=ActionType.CARD,
                action_name="select_effect_choice",
                message="选项选择成功",
                data={"choice_index": choice_index}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.CARD,
                action_name="select_effect_choice",
                message=f"选择失败: {e}"
            )
    
    # ==================== 战斗操作 ====================
    
    def click_ready(self) -> ActionResult:
        """点击准备"""
        try:
            self.logger("点击准备")
            self.strategy.click_ready()
            return ActionResult(
                success=True,
                action_type=ActionType.BATTLE,
                action_name="click_ready",
                message="已点击准备"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.BATTLE,
                action_name="click_ready",
                message=f"点击失败: {e}"
            )
    
    def click_cancel_ready(self) -> ActionResult:
        """取消准备"""
        try:
            self.logger("取消准备")
            self.strategy.click_cancel_ready()
            return ActionResult(
                success=True,
                action_type=ActionType.BATTLE,
                action_name="click_cancel_ready",
                message="已取消准备"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.BATTLE,
                action_name="click_cancel_ready",
                message=f"取消失败: {e}"
            )
    
    def wait_for_battle_end(self) -> ActionResult:
        """等待战斗结束"""
        try:
            self.logger("等待战斗结束")
            self.strategy.wait_for_battle_end()
            return ActionResult(
                success=True,
                action_type=ActionType.BATTLE,
                action_name="wait_for_battle_end",
                message="战斗已结束"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.BATTLE,
                action_name="wait_for_battle_end",
                message=f"等待失败: {e}"
            )
    
    def read_battle_result(self) -> ActionResult:
        """读取战斗结果"""
        try:
            result = self.strategy.read_battle_result()
            return ActionResult(
                success=True,
                action_type=ActionType.BATTLE,
                action_name="read_battle_result",
                message="读取战斗结果成功",
                data=result
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.BATTLE,
                action_name="read_battle_result",
                message=f"读取失败: {e}"
            )
    
    # ==================== 回合操作 ====================
    
    def read_round_number(self) -> ActionResult:
        """读取当前回合"""
        try:
            round_num = self.strategy.read_round_number()
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="read_round_number",
                message="读取回合成功",
                data={"round_number": round_num}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="read_round_number",
                message=f"读取失败: {e}"
            )
    
    # ==================== 流程控制 ====================
    
    def wait_for_state(self, state_name: str, timeout: float = 30.0) -> ActionResult:
        """
        等待进入指定状态
        
        Args:
            state_name: 状态名字
            timeout: 超时时间（秒）
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"等待状态: {state_name}")
            self.strategy.wait_for_state(state_name, timeout)
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="wait_for_state",
                message=f"已进入状态: {state_name}",
                data={"state_name": state_name}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="wait_for_state",
                message=f"等待失败: {e}"
            )
    
    def skip_animation(self) -> ActionResult:
        """跳过动画"""
        try:
            self.logger("跳过动画")
            self.strategy.skip_animation()
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="skip_animation",
                message="动画已跳过"
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="skip_animation",
                message=f"跳过失败: {e}"
            )
    
    def close_popup(self, popup_type: Optional[str] = None) -> ActionResult:
        """
        关闭弹窗
        
        Args:
            popup_type: 弹窗类型（可选）
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"关闭弹窗: {popup_type}")
            self.strategy.close_popup(popup_type)
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="close_popup",
                message="弹窗已关闭",
                data={"popup_type": popup_type}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="close_popup",
                message=f"关闭失败: {e}"
            )
    
    # ==================== 拍卖操作 ====================
    
    def auction_bid(self, card_name: str, price: int) -> ActionResult:
        """
        对指定卡牌出价
        
        Args:
            card_name: 卡牌名字
            price: 出价
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            self.logger(f"拍卖出价: {card_name} -> {price}")
            self.strategy.auction_bid(card_name, price)
            return ActionResult(
                success=True,
                action_type=ActionType.AUCTION,
                action_name="auction_bid",
                message="出价成功",
                data={"card_name": card_name, "price": price}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.AUCTION,
                action_name="auction_bid",
                message=f"出价失败: {e}"
            )
    
    # ==================== 棋盘状态 ====================
    
    def read_board_heroes(self) -> ActionResult:
        """读取场上英雄列表"""
        try:
            heroes = self.strategy.read_board_heroes()
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="read_board_heroes",
                message="读取场上英雄成功",
                data={"heroes": heroes}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="read_board_heroes",
                message=f"读取失败: {e}"
            )
    
    def read_bench_cards(self) -> ActionResult:
        """读取备战席卡牌"""
        try:
            cards = self.strategy.read_bench_cards()
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="read_bench_cards",
                message="读取备战席成功",
                data={"cards": cards}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="read_bench_cards",
                message=f"读取失败: {e}"
            )
    
    def read_energy(self) -> ActionResult:
        """读取能量"""
        try:
            energy = self.strategy.read_energy()
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="read_energy",
                message="读取能量成功",
                data={"energy": energy}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="read_energy",
                message=f"读取失败: {e}"
            )
    
    def read_level(self) -> ActionResult:
        """读取等级"""
        try:
            level = self.strategy.read_level()
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="read_level",
                message="读取等级成功",
                data={"level": level}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="read_level",
                message=f"读取失败: {e}"
            )
    
    def read_gold(self) -> ActionResult:
        """读取金币"""
        try:
            gold = self.strategy.read_gold()
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="read_gold",
                message="读取金币成功",
                data={"gold": gold}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="read_gold",
                message=f"读取失败: {e}"
            )
    
    # ==================== 页面状态识别 ====================
    
    def recognize_page_state(self, image=None) -> ActionResult:
        """
        识别页面状态（最关键的方法）
        
        Args:
            image: 图像（可选，默认截图）
        
        Returns:
            ActionResult: 包含页面状态的执行结果
        """
        try:
            if image is None:
                image = self.strategy.get_screenshot()
            
            # 使用新的状态检测器
            from page_state import StateDetector
            detector = StateDetector(self.strategy)
            result = detector.detect(image)
            
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="recognize_page_state",
                message=f"页面状态: {result.state_name}",
                data={
                    "state": result.state_name,
                    "state_type": result.state_type,
                    "confidence": result.confidence,
                    "features": result.features,
                    "timestamp": result.timestamp
                }
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="recognize_page_state",
                message=f"识别失败: {e}"
            )
    
    def get_current_state(self) -> ActionResult:
        """
        获取当前页面状态（简化版）
        
        Returns:
            ActionResult: 当前状态
        """
        try:
            state = self.strategy.get_current_state()
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="get_current_state",
                message=f"当前状态: {state}",
                data={"state": state}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="get_current_state",
                message=f"获取失败: {e}"
            )
    
    def wait_for_state_change(self, timeout: float = 10.0) -> ActionResult:
        """
        等待页面状态变化
        
        Args:
            timeout: 超时时间（秒）
        
        Returns:
            ActionResult: 状态变化结果
        """
        try:
            old_state = self.strategy.get_current_state()
            self.strategy.wait_for_state_change(old_state, timeout)
            new_state = self.strategy.get_current_state()
            
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="wait_for_state_change",
                message=f"状态变化: {old_state} -> {new_state}",
                data={
                    "old_state": old_state,
                    "new_state": new_state
                }
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="wait_for_state_change",
                message=f"等待失败: {e}"
            )
    
    def is_state(self, state_name: str) -> ActionResult:
        """
        判断当前是否为指定状态
        
        Args:
            state_name: 状态名字
        
        Returns:
            ActionResult: 判断结果
        """
        try:
            current_state = self.strategy.get_current_state()
            is_match = current_state == state_name
            
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="is_state",
                message=f"当前状态 {current_state} {'是' if is_match else '不是'} {state_name}",
                data={
                    "current_state": current_state,
                    "target_state": state_name,
                    "is_match": is_match
                }
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="is_state",
                message=f"判断失败: {e}"
            )
    
    # ==================== 识别 ====================
    
    def recognize_hero(self, image) -> ActionResult:
        """
        识别英雄
        
        Args:
            image: 图像
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            hero = self.strategy.recognize_hero(image)
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="recognize_hero",
                message="英雄识别成功",
                data={"hero": hero}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="recognize_hero",
                message=f"识别失败: {e}"
            )
    
    def recognize_card(self, image) -> ActionResult:
        """
        识别卡牌
        
        Args:
            image: 图像
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            card = self.strategy.recognize_card(image)
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="recognize_card",
                message="卡牌识别成功",
                data={"card": card}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="recognize_card",
                message=f"识别失败: {e}"
            )
    
    def recognize_equipment(self, image) -> ActionResult:
        """
        识别装备
        
        Args:
            image: 图像
        
        Returns:
            ActionResult: 执行结果
        """
        try:
            equip = self.strategy.recognize_equipment(image)
            return ActionResult(
                success=True,
                action_type=ActionType.STATE,
                action_name="recognize_equipment",
                message="装备识别成功",
                data={"equipment": equip}
            )
        except Exception as e:
            return ActionResult(
                success=False,
                action_type=ActionType.STATE,
                action_name="recognize_equipment",
                message=f"识别失败: {e}"
            )
