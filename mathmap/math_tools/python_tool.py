"""Python 工具：调用沙箱前先向用户确认。"""

from __future__ import annotations

import threading
from typing import Any, Callable

from ..sandbox import run_python
from .base import ToolError, ToolOutcome, error_outcome, ok_outcome


def tool_python(args: dict, ctx: Any = None) -> ToolOutcome:
    try:
        code = args.get("code")
        if not isinstance(code, str) or not code.strip():
            raise ToolError("请提供要执行的 Python 代码")
        description = str(args.get("description") or "").strip()
        confirm: Callable[[str, str], bool] | None = getattr(ctx, "confirm_python", None)
        if confirm is None:
            raise ToolError("当前环境未启用 Python 执行确认，无法运行代码")
        try:
            allowed = confirm(code, description)
        except Exception as exc:  # noqa: BLE001
            raise ToolError(f"确认流程失败：{exc}") from exc
        if not allowed:
            return error_outcome("用户拒绝执行这段 Python 代码，请改用其他数学工具或询问用户")

        cancel_event: threading.Event | None = getattr(ctx, "cancel_event", None)
        result = run_python(code, timeout=20.0, cancel_event=cancel_event)
        data = {
            "type": "python",
            "ok": result.ok,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "result": result.result,
            "duration": round(result.duration, 2),
            "timed_out": result.timed_out,
            "cancelled": result.cancelled,
        }
        if result.cancelled:
            return error_outcome("Python 执行已被用户停止")
        if not result.ok:
            message = result.error or "执行失败"
            if result.stderr:
                message += f"：{result.stderr.strip().splitlines()[-1][:300]}"
            return error_outcome(message)
        preview_parts = []
        if result.stdout.strip():
            preview_parts.append(result.stdout.strip().splitlines()[0][:120])
        if result.result:
            preview_parts.append(f"result = {result.result[:120]}")
        preview = "；".join(preview_parts) if preview_parts else "无输出"
        return ok_outcome(f"Python 执行成功（{result.duration:.1f}s）：{preview}", data)
    except ToolError as exc:
        return error_outcome(str(exc))
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"Python 工具失败：{exc}")
