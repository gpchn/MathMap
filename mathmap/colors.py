"""颜色工具：不依赖 matplotlib 的 CSS 颜色校验。"""

from __future__ import annotations

import re

from PySide6.QtGui import QColor

_HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_FUNC_RE = re.compile(r"^(?:rgb|rgba|hsl|hsla)\(\s*[^()]*\)$", re.IGNORECASE)


def is_color_like(value: object) -> bool:
    """判断字符串是否是 Plotly / CSS 能识别的颜色。"""
    text = str(value or "").strip()
    if not text:
        return False
    if _HEX_RE.match(text):
        return True
    if _FUNC_RE.match(text):
        return True
    return QColor(text).isValid()
