"""工具返回值与错误类型。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


class ToolError(Exception):
    """工具内部可预期的错误，会作为错误结果返回给模型。"""


@dataclass
class ToolOutcome:
    ok: bool
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    plot: dict[str, Any] | None = None

    def model_content(self, limit: int = 12000) -> str:
        payload = dict(self.data)
        payload.setdefault("ok", self.ok)
        text = json.dumps(payload, ensure_ascii=False, default=str)
        if len(text) > limit:
            text = text[:limit] + "…（结果过长已截断）"
        return text


def error_outcome(message: str, hint: str | None = None) -> ToolOutcome:
    data: dict[str, Any] = {"ok": False, "error": message}
    if hint:
        data["hint"] = hint
    return ToolOutcome(ok=False, summary=f"工具出错：{message}", data=data)


def ok_outcome(summary: str, data: dict[str, Any], plot: dict | None = None) -> ToolOutcome:
    data.setdefault("ok", True)
    return ToolOutcome(ok=True, summary=summary, data=data, plot=plot)
