"""绘图工具的规格构建与校验。"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import sympy as sp

from ..colors import is_color_like
from ..plotspec import (
    CMAPS,
    LINE_STYLES,
    PLOT_COLORS,
    TWO_PI,
    LayerSpec,
    PlotSpec,
    layer_label,
    new_id,
)
from .base import ToolError, ToolOutcome, error_outcome, ok_outcome
from .common import infer_variables, parse_math, to_latex


@dataclass
class PlotContext:
    current_plot_id: str | None = None
    plots: dict[str, dict] = field(default_factory=dict)


def _number(value: Any, name: str, default: float | None = None) -> float:
    if value is None:
        if default is None:
            raise ToolError(f"缺少参数 {name}")
        return default
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ToolError(f"{name} 必须是数字") from exc
    if not math.isfinite(result):
        raise ToolError(f"{name} 必须是有限数字")
    return result


def _range(
    data: dict,
    prefix: str,
    default_min: float,
    default_max: float,
) -> tuple[float, float]:
    lo = _number(data.get(f"{prefix}_min"), f"{prefix}_min", default_min)
    hi = _number(data.get(f"{prefix}_max"), f"{prefix}_max", default_max)
    if lo >= hi:
        raise ToolError(f"{prefix}_min 必须小于 {prefix}_max")
    return lo, hi


def _numeric_list(value: Any, name: str) -> list[float]:
    if not isinstance(value, (list, tuple)):
        raise ToolError(f"{name} 需要数字数组")
    if len(value) > 5000:
        raise ToolError(f"{name} 最多支持 5000 个点")
    result: list[float] = []
    for item in value:
        try:
            number = float(item)
        except (TypeError, ValueError) as exc:
            raise ToolError(f"{name} 中包含非数字") from exc
        if not math.isfinite(number):
            raise ToolError(f"{name} 中包含非有限数字")
        result.append(number)
    if not result:
        raise ToolError(f"{name} 不能为空")
    return result


def _strip_lhs(expr: str, names: set[str], what: str) -> str:
    expr = expr.strip()
    if not expr:
        raise ToolError(f"{what}表达式为空")
    if "=" in expr:
        left, right = expr.split("=", 1)
        if left.strip().lower() in names:
            expr = right.strip()
        else:
            raise ToolError(
                f"{what}表达式只写右侧，例如 sin(x)，不要写成 {left.strip()} = ..."
            )
    if not expr:
        raise ToolError(f"{what}表达式为空")
    return expr


def _validate_vars(expr: sp.Expr, allowed: set[str], what: str) -> sp.Expr:
    extra = {str(sym) for sym in expr.free_symbols} - allowed
    if extra:
        raise ToolError(
            f"{what}表达式包含未知变量：{', '.join(sorted(extra))}；"
            f"允许的变量是：{', '.join(sorted(allowed))}"
        )
    return expr


def _layer_from_dict(
    raw: Any,
    index: int,
    dimension: str,
) -> LayerSpec:
    if not isinstance(raw, dict):
        raise ToolError(f"第 {index + 1} 个图层必须是对象")
    kind = str(raw.get("kind") or "").strip()
    if dimension == "2d" and kind not in {
        "explicit",
        "parametric",
        "polar",
        "implicit",
        "data",
    }:
        raise ToolError(f"2D 图层类型不支持：{kind}")
    if dimension == "3d" and kind != "surface":
        raise ToolError("3D 绘图目前只支持 surface 图层")
    if not kind:
        raise ToolError(f"第 {index + 1} 个图层缺少 kind")

    layer = LayerSpec(kind=kind)
    layer.color = str(raw.get("color") or "").strip()
    if layer.color and not is_color_like(layer.color):
        layer.color = ""
    if not layer.color and kind != "surface":
        layer.color = PLOT_COLORS[index % len(PLOT_COLORS)]
    layer.label = str(raw.get("label") or "").strip()[:80]
    layer.line_width = min(
        max(_number(raw.get("line_width"), "line_width", 2.0), 0.5), 12.0
    )
    style = str(raw.get("line_style") or "-")
    layer.line_style = style if style in LINE_STYLES else "-"
    layer.visible = bool(raw.get("visible", True))

    if kind == "explicit":
        expr_text = _strip_lhs(str(raw.get("expr") or ""), {"y", "f(x)"}, "显式函数")
        expr = _validate_vars(parse_math(expr_text, ["x"]), {"x"}, "显式函数")
        layer.expr = expr_text
        layer.x_min, layer.x_max = _range(raw, "x", -10.0, 10.0)
        layer.samples = int(min(max(_number(raw.get("samples"), "samples", 1200), 100), 4000))
    elif kind == "parametric":
        x_text = _strip_lhs(str(raw.get("x_expr") or ""), {"x"}, "参数方程 x(t)")
        y_text = _strip_lhs(str(raw.get("y_expr") or ""), {"y"}, "参数方程 y(t)")
        _validate_vars(parse_math(x_text, ["t"]), {"t"}, "参数方程 x(t)")
        _validate_vars(parse_math(y_text, ["t"]), {"t"}, "参数方程 y(t)")
        layer.x_expr = x_text
        layer.y_expr = y_text
        layer.x_min, layer.x_max = _range(raw, "x", 0.0, TWO_PI)
        layer.samples = int(min(max(_number(raw.get("samples"), "samples", 1200), 100), 4000))
    elif kind == "polar":
        expr_text = _strip_lhs(str(raw.get("expr") or ""), {"r"}, "极坐标")
        theta = sp.Symbol("theta")
        t_symbol = sp.Symbol("t")
        expr = parse_math(expr_text, ["theta", "t"])
        syms = {str(sym) for sym in expr.free_symbols}
        if "t" in syms and "theta" not in syms:
            expr = expr.subs(t_symbol, theta)
        _validate_vars(expr, {"theta"}, "极坐标")
        layer.expr = expr_text
        layer.x_min, layer.x_max = _range(raw, "x", 0.0, TWO_PI)
        layer.samples = int(min(max(_number(raw.get("samples"), "samples", 1200), 100), 4000))
    elif kind == "implicit":
        original_text = str(raw.get("expr") or "").strip()
        if not original_text:
            raise ToolError("隐函数表达式为空")
        expr_text = original_text
        if "=" in expr_text:
            left, right = expr_text.split("=", 1)
            expr_text = f"({left}) - ({right})"
        expr = _validate_vars(parse_math(expr_text, ["x", "y"]), {"x", "y"}, "隐函数")
        layer.expr = expr_text
        if not layer.label:
            layer.label = original_text
        layer.x_min, layer.x_max = _range(raw, "x", -5.0, 5.0)
        layer.y_min, layer.y_max = _range(raw, "y", -5.0, 5.0)
    elif kind == "data":
        layer.data_x = _numeric_list(raw.get("data_x"), "data_x")
        layer.data_y = _numeric_list(raw.get("data_y"), "data_y")
        if len(layer.data_x) != len(layer.data_y):
            raise ToolError("data_x 与 data_y 的长度必须相同")
    elif kind == "surface":
        expr_text = _strip_lhs(str(raw.get("expr") or ""), {"z"}, "曲面")
        _validate_vars(parse_math(expr_text, ["x", "y"]), {"x", "y"}, "曲面")
        layer.expr = expr_text
        layer.x_min, layer.x_max = _range(raw, "x", -5.0, 5.0)
        layer.y_min, layer.y_max = _range(raw, "y", -5.0, 5.0)
        cmap = str(raw.get("cmap") or "viridis")
        layer.cmap = cmap if cmap in CMAPS else "viridis"
        layer.alpha = min(max(_number(raw.get("alpha"), "alpha", 0.9), 0.05), 1.0)
    return layer


def _view_from_raw(raw: Any, dimension: str) -> list[float] | None:
    if raw is None:
        return None
    if not isinstance(raw, (list, tuple)):
        raise ToolError("view 需要数字数组")
    values = []
    for item in raw:
        try:
            values.append(float(item))
        except (TypeError, ValueError) as exc:
            raise ToolError("view 中必须都是数字") from exc
    expected = 4 if dimension == "2d" else 6
    if len(values) != expected:
        raise ToolError(f"{dimension} 的 view 需要 {expected} 个数字")
    if dimension == "2d":
        if values[0] >= values[1] or values[2] >= values[3]:
            raise ToolError("view 的最小值必须小于最大值")
    else:
        if (
            values[0] >= values[1]
            or values[2] >= values[3]
            or values[4] >= values[5]
        ):
            raise ToolError("view 的最小值必须小于最大值")
    return values


def _build_plot(
    args: dict,
    dimension: str,
    ctx: PlotContext | None,
) -> tuple[PlotSpec, str, str]:
    ctx = ctx or PlotContext()
    layers_raw = args.get("layers")
    if isinstance(layers_raw, dict):
        layers_raw = [layers_raw]
    if not isinstance(layers_raw, list) or not layers_raw:
        raise ToolError("请提供至少一个图层 layers")
    if len(layers_raw) > 12:
        raise ToolError("一次最多绘制 12 个图层")

    layers: list[LayerSpec] = []
    for index, raw in enumerate(layers_raw):
        try:
            layers.append(_layer_from_dict(raw, index, dimension))
        except ToolError as exc:
            raise ToolError(f"第 {index + 1} 个图层：{exc}") from exc

    title = str(args.get("title") or "").strip()
    if not title:
        title = "3D 曲面" if dimension == "3d" else "函数图像"
    title = title[:80]

    mode = str(args.get("mode") or "new").strip().lower()
    if mode not in {"new", "append"}:
        mode = "new"
    plot_id = str(args.get("plot_id") or "").strip()
    if mode == "append":
        if not plot_id:
            plot_id = ctx.current_plot_id or ""
        if not plot_id:
            mode = "new"
        else:
            existing = ctx.plots.get(plot_id)
            if not existing:
                raise ToolError(
                    f"找不到绘图标签 {plot_id}；如果要新建图表，请用 mode=\"new\""
                )
            if existing.get("dimension") != dimension:
                raise ToolError(
                    f"绘图标签「{existing.get('title', plot_id)}」是 "
                    f"{existing.get('dimension')} 图，不能追加 {dimension} 图层"
                )
            title = str(existing.get("title") or title)

    spec = PlotSpec(
        id=plot_id if mode == "append" else new_id(),
        title=title,
        dimension=dimension,
        layers=layers,
        view=_view_from_raw(args.get("view"), dimension),
        show_grid=bool(args.get("show_grid", True)),
        show_legend=bool(args.get("show_legend", True)),
        aspect="equal" if args.get("aspect") == "equal" else "auto",
        annotate=bool(args.get("annotate", True)),
    )
    return spec, mode, plot_id


def _summary_for(spec: PlotSpec, mode: str, existing_title: str = "") -> str:
    labels = [layer_label(layer, i) for i, layer in enumerate(spec.layers)]
    preview = "、".join(labels[:4])
    if len(labels) > 4:
        preview += f" 等 {len(labels)} 个图层"
    if mode == "append":
        return f"已向图表《{existing_title or spec.title}》追加 {len(labels)} 个图层：{preview}。图像已更新。"
    return f"已创建 {spec.dimension.upper()} 图表《{spec.title}》，包含 {len(labels)} 个图层：{preview}。图像已显示在右侧。"


def validate_layer(raw: dict, index: int = 0, dimension: str = "2d") -> LayerSpec:
    """供图层编辑器复用的校验/规范化入口。"""
    return _layer_from_dict(raw, index, dimension)


def tool_plot(args: dict, ctx: Any = None) -> ToolOutcome:
    try:
        context = ctx if isinstance(ctx, PlotContext) else PlotContext()
        spec, mode, plot_id = _build_plot(args, "2d", context)
        existing_title = context.plots.get(plot_id, {}).get("title", "") if plot_id else ""
        summary = _summary_for(spec, mode, existing_title)
        data = {
            "type": "plot",
            "plot_id": spec.id,
            "title": spec.title,
            "dimension": spec.dimension,
            "mode": mode,
            "layers": [
                {"kind": layer.kind, "label": layer_label(layer, i)}
                for i, layer in enumerate(spec.layers)
            ],
            "message": summary,
        }
        return ok_outcome(
            summary,
            data,
            plot={"mode": mode, "spec": spec.to_dict()},
        )
    except ToolError as exc:
        return error_outcome(str(exc))
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"绘图失败：{exc}")


def tool_plot3d(args: dict, ctx: Any = None) -> ToolOutcome:
    try:
        context = ctx if isinstance(ctx, PlotContext) else PlotContext()
        spec, mode, plot_id = _build_plot(args, "3d", context)
        existing_title = context.plots.get(plot_id, {}).get("title", "") if plot_id else ""
        summary = _summary_for(spec, mode, existing_title)
        data = {
            "type": "plot3d",
            "plot_id": spec.id,
            "title": spec.title,
            "dimension": "3d",
            "mode": mode,
            "layers": [
                {"kind": layer.kind, "label": layer_label(layer, i)}
                for i, layer in enumerate(spec.layers)
            ],
            "message": summary,
        }
        return ok_outcome(
            summary,
            data,
            plot={"mode": mode, "spec": spec.to_dict()},
        )
    except ToolError as exc:
        return error_outcome(str(exc))
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"3D 绘图失败：{exc}")
