"""识别结果的匹配键，保留原始文本供展示。"""
import re


def normalize(text: str) -> str:
    return re.sub(r"[^\w㐀-鿿]", "", text).lower()
