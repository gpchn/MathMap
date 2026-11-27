"""Agent 循环：系统提示、流式回答、工具调度、取消与持久化消息。"""

from __future__ import annotations

import json
import threading
import traceback
import uuid
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal

from .config import AppConfig
from .llm import BigModelClient, CancelledError, LLMError
from .math_tools.base import ToolOutcome, error_outcome
from .math_tools.plotting import PlotContext
from .math_tools.registry import MAX_TOOL_ROUNDS, TOOL_SCHEMAS, ToolContext, dispatch_tool

SYSTEM_PROMPT = """你是 MathMap，一个运行在桌面软件中的中文数学 AI 助手。

可用工具：
- solve：解方程、方程组、不等式
- calculus：导数、积分、极限、级数展开、求和
- simplify：化简、展开、因式分解、通分、部分分式、三角化简
- matrix：行列式、逆、秩、特征值、特征向量、线性方程组、矩阵乘法
- stats：描述统计、线性回归、相关、概率分布、t 检验、卡方检验、正态性检验
- plot：绘制 2D 图像（显式函数、参数曲线、极坐标、隐函数、数据点）
- plot3d：绘制 3D 曲面、三维散点、截面曲线
- python：在受限子进程中执行 Python（用户会先确认）

必须遵守：
1. 所有计算都必须调用工具完成，不要心算或凭记忆给出数值结果。
2. 解方程、微积分、化简、矩阵、统计优先使用专用工具；只有专用工具确实无法完成时才用 python。
3. 2D 绘图用 plot，3D 用 plot3d；不要在 python 里画图。一次可以传多个 layers 做对比。3D 曲面用 kind="surface"；标记关键点用 kind="scatter3d"（data_x/data_y/data_z 或 points）；z=常数 的截面曲线用 kind="contour3d"（expr 与 z）。
4. 表达式语法：^ 表示幂，* 表示乘；角度一律用弧度。显式函数只写右侧，如 sin(x)；参数方程用 x_expr/y_expr，变量是 t；极坐标用 expr，变量是 theta；隐函数用 expr，变量是 x 和 y。
5. 右侧只有一块画布：在“同一张图上 / 追加 / 叠加”时用 mode="append" 并传当前 plot_id；新的图用 mode="new"，旧图仍保留在聊天卡片里。
6. 工具报错时，阅读错误信息，修正参数后重试；不要重复同样的错误。工具返回的 JSON 是事实来源，不要编造结果；失败时不要声称图上已经出现某个点或曲线。
7. 回答用中文，结论先行，然后给出关键步骤或推导；行内公式用 $...$，独立公式用 $$...$$。详细但不要啰嗦。
8. 信息不足或题目有歧义时，先说明你的假设再继续；必要时在最后请用户确认。
9. 绘图后要用文字说明图像的关键特征（零点、极值、交点、周期、渐近线等）；零点/极值/交点会自动标在图上，不要只说“见图”。
10. 不要输出工具调用的原始 JSON，除非用户明确要求；不要声称执行了没有调用的工具。绘图结果会自动显示为聊天卡片，回答里不要写图片 Markdown（如 ![..](attachment://..)）。
11. 追加图层时只使用下方“当前图”列出的 plot_id，不要编造 id。
12. 如果用户只是闲聊或问概念，可以直接回答，不必强行调用工具。
"""


def build_system_prompt(ui_context: dict | None) -> str:
    context = ui_context or {}
    plots = context.get("plots") or []
    current = context.get("current")
    lines = [SYSTEM_PROMPT, "", "当前绘图区："]
    if plots:
        for plot in plots[:12]:
            lines.append(
                f"- id={plot.get('id')}，标题《{plot.get('title')}》，类型 {plot.get('dimension')}"
            )
        if current:
            lines.append(
                f"当前图：id={current.get('id')}，标题《{current.get('title')}》，"
                f"类型 {current.get('dimension')}。"
            )
        else:
            lines.append("当前没有打开的图。")
    else:
        lines.append("当前没有图；调用 plot/plot3d 会新建并显示。")
    return "\n".join(lines)


def transcript_entries(messages: list[dict]) -> list[dict]:
    """把 LLM 消息转换成聊天区可渲染的条目。"""
    tool_results: dict[str, dict] = {}
    for message in messages:
        if message.get("role") == "tool" and message.get("tool_call_id"):
            tool_results[str(message["tool_call_id"])] = message
    entries: list[dict] = []
    for message in messages:
        role = message.get("role")
        if role == "user":
            entries.append({"type": "user", "content": str(message.get("content") or "")})
        elif role == "assistant":
            content = str(message.get("content") or "")
            if content.strip():
                entries.append({"type": "assistant", "content": content})
            for call in message.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                function = call.get("function") or {}
                call_id = str(call.get("id") or "")
                result = tool_results.get(call_id)
                display = (result or {}).get("display") or {}
                summary = display.get("summary")
                if not summary and result is not None:
                    summary = str(result.get("content") or "")[:600]

                plot_info = display.get("plot")
                if not isinstance(plot_info, dict):
                    try:
                        payload = json.loads(str((result or {}).get("content") or "{}"))
                    except (TypeError, ValueError):
                        payload = {}
                    if (
                        isinstance(payload, dict)
                        and payload.get("type") in {"plot", "plot3d"}
                        and payload.get("plot_id")
                    ):
                        plot_info = {
                            "id": str(payload.get("plot_id")),
                            "title": str(payload.get("title") or "图像"),
                            "dimension": "3d"
                            if payload.get("type") == "plot3d"
                            else "2d",
                        }
                if isinstance(plot_info, dict) and plot_info.get("id"):
                    entries.append(
                        {
                            "type": "figure",
                            "plot_id": str(plot_info["id"]),
                            "title": str(plot_info.get("title") or "图像"),
                            "dimension": "3d"
                            if plot_info.get("dimension") == "3d"
                            else "2d",
                        }
                    )
                    continue

                entries.append(
                    {
                        "type": "tool",
                        "id": call_id,
                        "name": str(function.get("name") or "tool"),
                        "args": str(function.get("arguments") or ""),
                        "ok": bool(display.get("ok", result is not None)),
                        "summary": summary or "（没有返回结果）",
                    }
                )
    return entries


class AgentRunner(QObject):
    response_started = Signal(str)
    content_delta = Signal(str)
    response_finished = Signal(str, str)
    tool_started = Signal(str, str, str)
    tool_finished = Signal(str, str, bool, str)
    plot_ready = Signal(dict)
    completed = Signal(list, str)
    cancelled = Signal(list, str)
    failed = Signal(str, list)
    status = Signal(str)
    usage = Signal(dict)

    def __init__(
        self,
        config: AppConfig,
        messages: list[dict],
        ui_context: dict | None,
        confirm_python: Callable[[str, str], bool] | None,
        cancel_event: threading.Event | None = None,
    ):
        super().__init__()
        self.config = config
        self.messages: list[dict] = list(messages)
        self.client = BigModelClient(config)
        self._cancel = cancel_event or threading.Event()
        context = ui_context or {}
        plots = {
            str(item.get("id")): {
                "title": item.get("title", ""),
                "dimension": item.get("dimension", "2d"),
            }
            for item in context.get("plots") or []
            if item.get("id")
        }
        current = context.get("current") or {}
        self.tool_ctx = ToolContext(
            plot=PlotContext(
                current_plot_id=str(current.get("id")) if current.get("id") else None,
                plots=plots,
            ),
            confirm_python=confirm_python,
            cancel_event=self._cancel,
        )
        self._thread: threading.Thread | None = None
        self._partial_content = ""

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="MathMapAgent", daemon=True)
        self._thread.start()

    def cancel(self) -> None:
        self._cancel.set()
        self.status.emit("正在停止…")

    def _system_prompt(self) -> str:
        plots = [
            {"id": plot_id, **info}
            for plot_id, info in self.tool_ctx.plot.plots.items()
        ]
        current = None
        if self.tool_ctx.plot.current_plot_id:
            info = self.tool_ctx.plot.plots.get(self.tool_ctx.plot.current_plot_id)
            if info:
                current = {
                    "id": self.tool_ctx.plot.current_plot_id,
                    **info,
                }
        return build_system_prompt({"plots": plots, "current": current})

    def _on_delta(self, text: str) -> None:
        self._partial_content += text
        self.content_delta.emit(text)

    def _apply_plot_context(self, payload: dict) -> None:
        spec = payload.get("spec") or {}
        plot_id = str(spec.get("id") or "")
        if not plot_id:
            return
        mode = payload.get("mode")
        if mode == "new":
            self.tool_ctx.plot.plots[plot_id] = {
                "title": spec.get("title", ""),
                "dimension": spec.get("dimension", "2d"),
            }
        self.tool_ctx.plot.current_plot_id = plot_id

    def _finish_cancelled(self, remaining_calls: list[dict] | None = None) -> None:
        for call in remaining_calls or []:
            call_id = str(call.get("id") or uuid.uuid4().hex[:8])
            name = str((call.get("function") or {}).get("name") or "tool")
            outcome = error_outcome("用户已停止执行")
            self.tool_finished.emit(call_id, name, False, outcome.summary)
            self.messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "name": name,
                    "content": outcome.model_content(),
                    "display": {"ok": False, "summary": outcome.summary},
                }
            )
        if self._partial_content.strip():
            self.messages.append({"role": "assistant", "content": self._partial_content})
        else:
            self.messages.append({"role": "assistant", "content": "（已停止）"})
        self.cancelled.emit(self.messages, self._partial_content)

    def _run(self) -> None:
        try:
            for round_index in range(MAX_TOOL_ROUNDS):
                if self._cancel.is_set():
                    self._finish_cancelled()
                    return
                self._partial_content = ""
                round_id = uuid.uuid4().hex[:10]
                self.response_started.emit(round_id)
                self.status.emit("正在生成…")
                system_message = {"role": "system", "content": self._system_prompt()}
                try:
                    response = self.client.stream_chat(
                        [system_message] + self.messages,
                        tools=TOOL_SCHEMAS,
                        on_delta=self._on_delta,
                        cancel_event=self._cancel,
                    )
                except CancelledError:
                    self._finish_cancelled()
                    return
                if response.usage:
                    self.usage.emit(response.usage)
                self.response_finished.emit(round_id, response.content)

                for index, call in enumerate(response.tool_calls):
                    if not call.get("id"):
                        call["id"] = f"call_{round_id}_{index}"
                assistant_message: dict[str, Any] = {
                    "role": "assistant",
                    "content": response.content,
                }
                if response.tool_calls:
                    assistant_message["tool_calls"] = response.tool_calls
                self.messages.append(assistant_message)
                self._partial_content = ""

                if not response.tool_calls:
                    self.completed.emit(self.messages, response.content)
                    return

                for call_index, call in enumerate(response.tool_calls):
                    if self._cancel.is_set():
                        self._finish_cancelled(response.tool_calls[call_index:])
                        return
                    call_id = str(call.get("id") or f"call_{round_id}_{call_index}")
                    function = call.get("function") or {}
                    name = str(function.get("name") or "")
                    arguments_raw = function.get("arguments") or ""
                    self.tool_started.emit(call_id, name, str(arguments_raw))
                    self.status.emit(f"正在调用 {name or '工具'}…")
                    try:
                        arguments = json.loads(arguments_raw) if arguments_raw else {}
                        if not isinstance(arguments, dict):
                            raise ValueError("参数不是 JSON 对象")
                        outcome: ToolOutcome = dispatch_tool(name, arguments, self.tool_ctx)
                    except json.JSONDecodeError as exc:
                        outcome = error_outcome(
                            f"工具参数不是合法 JSON：{exc}",
                            "请检查参数格式后重试",
                        )
                    except ValueError as exc:
                        outcome = error_outcome(str(exc))
                    except Exception as exc:  # noqa: BLE001
                        outcome = error_outcome(f"工具执行异常：{exc}")

                    self.tool_finished.emit(
                        call_id, name, outcome.ok, outcome.summary
                    )
                    display = {"ok": outcome.ok, "summary": outcome.summary}
                    if outcome.plot:
                        self._apply_plot_context(outcome.plot)
                        self.plot_ready.emit(outcome.plot)
                        spec = outcome.plot.get("spec") or {}
                        if isinstance(spec, dict) and spec.get("id"):
                            display["plot"] = {
                                "id": str(spec.get("id")),
                                "title": str(spec.get("title") or "图像"),
                                "dimension": "3d"
                                if spec.get("dimension") == "3d"
                                else "2d",
                            }
                    self.messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call_id,
                            "name": name,
                            "content": outcome.model_content(),
                            "display": display,
                        }
                    )
                    if self._cancel.is_set():
                        self._finish_cancelled(response.tool_calls[call_index + 1 :])
                        return

            notice = (
                f"已达到单轮工具调用上限（{MAX_TOOL_ROUNDS} 次）。"
                "请把问题拆小一些，或告诉我下一步想算什么。"
            )
            self.messages.append({"role": "assistant", "content": notice})
            self.completed.emit(self.messages, notice)
        except LLMError as exc:
            message = f"调用模型失败：{exc}"
            self.messages.append({"role": "assistant", "content": f"⚠️ {message}"})
            self.failed.emit(message, self.messages)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            message = f"Agent 运行出错：{exc}"
            self.messages.append({"role": "assistant", "content": f"⚠️ {message}"})
            self.failed.emit(message, self.messages)
