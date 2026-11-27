"""matplotlib 渲染：把 PlotSpec 画到给定 Figure 上。"""

from __future__ import annotations

import math

import matplotlib

matplotlib.rcParams["font.sans-serif"] = [
    "Microsoft YaHei",
    "SimHei",
    "Noto Sans CJK SC",
    "DejaVu Sans",
]
matplotlib.rcParams["axes.unicode_minus"] = False

import matplotlib.colors as mcolors  # noqa: E402
import numpy as np  # noqa: E402
import sympy as sp  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from .math_tools.common import parse_math  # noqa: E402
from .plotspec import PLOT_COLORS, LayerSpec, PlotSpec, layer_label  # noqa: E402


class PlotRenderError(Exception):
    """渲染失败。"""


def _color(layer: LayerSpec, index: int) -> str:
    if layer.color and mcolors.is_color_like(layer.color):
        return layer.color
    return PLOT_COLORS[index % len(PLOT_COLORS)]


def _parse_for_layer(layer: LayerSpec) -> tuple[sp.Expr, list[sp.Symbol]]:
    if layer.kind == "explicit":
        return parse_math(layer.expr, ["x"]), [sp.Symbol("x")]
    if layer.kind == "parametric":
        return parse_math(layer.x_expr, ["t"]), [sp.Symbol("t")]
    if layer.kind == "polar":
        theta = sp.Symbol("theta")
        expr = parse_math(layer.expr, ["theta", "t"])
        if "t" in {str(s) for s in expr.free_symbols} and "theta" not in {
            str(s) for s in expr.free_symbols
        }:
            expr = expr.subs(sp.Symbol("t"), theta)
        return expr, [theta]
    if layer.kind == "implicit":
        return parse_math(layer.expr, ["x", "y"]), [sp.Symbol("x"), sp.Symbol("y")]
    if layer.kind == "surface":
        return parse_math(layer.expr, ["x", "y"]), [sp.Symbol("x"), sp.Symbol("y")]
    raise PlotRenderError(f"不支持的图层类型：{layer.kind}")


def _lambdify(expr: sp.Expr, var: sp.Symbol):
    try:
        return sp.lambdify(var, expr, modules=["numpy"])
    except Exception as exc:  # noqa: BLE001
        raise PlotRenderError(f"无法编译表达式：{exc}") from exc


def _eval_1d(expr: sp.Expr, var: sp.Symbol, values: np.ndarray) -> np.ndarray:
    func = _lambdify(expr, var)
    try:
        result = func(values)
    except Exception as exc:  # noqa: BLE001
        raise PlotRenderError(f"表达式求值失败：{exc}") from exc
    array = np.asarray(result)
    if array.ndim == 0:
        array = np.full(values.shape, array.item())
    try:
        array = array.astype(complex)
    except (TypeError, ValueError) as exc:
        raise PlotRenderError(f"表达式结果不是数值：{exc}") from exc
    if np.iscomplexobj(array) and np.nanmax(np.abs(array.imag)) > 1e-8:
        raise PlotRenderError("表达式在给定范围内产生复数，无法在实数平面绘制")
    return np.real(array).astype(float)


def _clean_y(y: np.ndarray) -> np.ndarray:
    y = np.asarray(y, dtype=float)
    y[~np.isfinite(y)] = np.nan
    finite = y[np.isfinite(y)]
    if finite.size:
        scale = float(np.nanpercentile(np.abs(finite), 90))
        limit = max(1e4, 100.0 * scale)
        y[np.abs(y) > limit] = np.nan
    return y


def _segments(x: np.ndarray, y: np.ndarray):
    segments = []
    start = None
    for i in range(len(y)):
        if np.isfinite(y[i]):
            if start is None:
                start = i
            elif i > start:
                dy = abs(y[i] - y[i - 1])
                if (
                    dy > 1e4
                    and abs(y[i]) > 100
                    and abs(y[i - 1]) > 100
                    and np.sign(y[i]) != np.sign(y[i - 1])
                ):
                    if i - start >= 2:
                        segments.append((start, i))
                    start = i
        else:
            if start is not None and i - start >= 2:
                segments.append((start, i))
            start = None
    if start is not None and len(y) - start >= 2:
        segments.append((start, len(y)))
    return segments


def _plot_segments(ax, x, y, *, color, lw, ls, label):
    segments = _segments(x, y)
    if not segments:
        raise PlotRenderError("没有可绘制的点（可能全部超出定义域）")
    first = None
    for index, (start, end) in enumerate(segments):
        line = ax.plot(
            x[start:end],
            y[start:end],
            color=color,
            linewidth=lw,
            linestyle=ls,
            label=label if index == 0 else None,
        )[0]
        if first is None:
            first = line
    return first


def _draw_explicit(ax, layer: LayerSpec, index: int, spec: PlotSpec):
    expr, (var,) = _parse_for_layer(layer)
    lo = layer.x_min if layer.x_min is not None else -10.0
    hi = layer.x_max if layer.x_max is not None else 10.0
    samples = min(max(int(layer.samples or 1200), 100), 4000)
    x = np.linspace(lo, hi, samples)
    y = _clean_y(_eval_1d(expr, var, x))
    return _plot_segments(
        ax,
        x,
        y,
        color=_color(layer, index),
        lw=layer.line_width,
        ls=layer.line_style,
        label=layer_label(layer, index),
    )


def _draw_parametric(ax, layer: LayerSpec, index: int, spec: PlotSpec):
    t = sp.Symbol("t")
    x_expr = parse_math(layer.x_expr, ["t"])
    y_expr = parse_math(layer.y_expr, ["t"])
    lo = layer.x_min if layer.x_min is not None else 0.0
    hi = layer.x_max if layer.x_max is not None else 2 * math.pi
    samples = min(max(int(layer.samples or 1200), 100), 4000)
    values = np.linspace(lo, hi, samples)
    x = _eval_1d(x_expr, t, values)
    y = _eval_1d(y_expr, t, values)
    mask = np.isfinite(x) & np.isfinite(y)
    if not mask.any():
        raise PlotRenderError("参数曲线没有有效点")
    return ax.plot(
        x[mask],
        y[mask],
        color=_color(layer, index),
        linewidth=layer.line_width,
        linestyle=layer.line_style,
        label=layer_label(layer, index),
    )[0]


def _draw_polar(ax, layer: LayerSpec, index: int, spec: PlotSpec):
    expr, (theta,) = _parse_for_layer(layer)
    lo = layer.x_min if layer.x_min is not None else 0.0
    hi = layer.x_max if layer.x_max is not None else 2 * math.pi
    samples = min(max(int(layer.samples or 1200), 100), 4000)
    values = np.linspace(lo, hi, samples)
    r = _clean_y(_eval_1d(expr, theta, values))
    x = r * np.cos(values)
    y = r * np.sin(values)
    mask = np.isfinite(x) & np.isfinite(y)
    if not mask.any():
        raise PlotRenderError("极坐标曲线没有有效点")
    return ax.plot(
        x[mask],
        y[mask],
        color=_color(layer, index),
        linewidth=layer.line_width,
        linestyle=layer.line_style,
        label=layer_label(layer, index),
    )[0]


def _draw_implicit(ax, layer: LayerSpec, index: int, spec: PlotSpec):
    expr, (x_var, y_var) = _parse_for_layer(layer)
    lo_x = layer.x_min if layer.x_min is not None else -5.0
    hi_x = layer.x_max if layer.x_max is not None else 5.0
    lo_y = layer.y_min if layer.y_min is not None else -5.0
    hi_y = layer.y_max if layer.y_max is not None else 5.0
    grid = 350
    x = np.linspace(lo_x, hi_x, grid)
    y = np.linspace(lo_y, hi_y, grid)
    X, Y = np.meshgrid(x, y)
    try:
        func = sp.lambdify((x_var, y_var), expr, modules=["numpy"])
        Z = func(X, Y)
    except Exception as exc:  # noqa: BLE001
        raise PlotRenderError(f"隐函数求值失败：{exc}") from exc
    Z = np.asarray(Z)
    if Z.ndim == 0:
        Z = np.full(X.shape, Z.item())
    Z = Z.astype(complex)
    if np.iscomplexobj(Z) and np.nanmax(np.abs(Z.imag)) > 1e-8:
        raise PlotRenderError("隐函数产生复数，无法绘制")
    Z = np.real(Z)
    Z = np.ma.masked_invalid(Z)
    color = _color(layer, index)
    try:
        contour = ax.contour(
            X,
            Y,
            Z,
            levels=[0],
            colors=[color],
            linewidths=layer.line_width,
        )
    except Exception as exc:  # noqa: BLE001
        raise PlotRenderError(f"隐函数等值线绘制失败：{exc}") from exc
    if not contour.allsegs or all(len(seg) == 0 for seg in contour.allsegs[0]):
        raise PlotRenderError("在给定范围内没有找到隐函数曲线（f=0）")
    proxy = Line2D([], [], color=color, linewidth=layer.line_width, label=layer_label(layer, index))
    return proxy


def _draw_data(ax, layer: LayerSpec, index: int, spec: PlotSpec):
    if len(layer.data_x) != len(layer.data_y) or not layer.data_x:
        raise PlotRenderError("数据图层需要等长的 x/y 数组")
    return ax.plot(
        layer.data_x,
        layer.data_y,
        color=_color(layer, index),
        linewidth=layer.line_width,
        linestyle=layer.line_style,
        marker="o",
        markersize=4,
        label=layer_label(layer, index),
    )[0]


def _draw_surface(ax, layer: LayerSpec, index: int, spec: PlotSpec):
    expr, (x_var, y_var) = _parse_for_layer(layer)
    lo_x = layer.x_min if layer.x_min is not None else -5.0
    hi_x = layer.x_max if layer.x_max is not None else 5.0
    lo_y = layer.y_min if layer.y_min is not None else -5.0
    hi_y = layer.y_max if layer.y_max is not None else 5.0
    grid = 80
    x = np.linspace(lo_x, hi_x, grid)
    y = np.linspace(lo_y, hi_y, grid)
    X, Y = np.meshgrid(x, y)
    try:
        func = sp.lambdify((x_var, y_var), expr, modules=["numpy"])
        Z = func(X, Y)
    except Exception as exc:  # noqa: BLE001
        raise PlotRenderError(f"曲面求值失败：{exc}") from exc
    Z = np.asarray(Z)
    if Z.ndim == 0:
        Z = np.full(X.shape, Z.item())
    Z = Z.astype(complex)
    if np.iscomplexobj(Z) and np.nanmax(np.abs(Z.imag)) > 1e-8:
        raise PlotRenderError("曲面表达式产生复数，无法绘制")
    Z = np.real(Z)
    Z[~np.isfinite(Z)] = np.nan
    if not np.isfinite(Z).any():
        raise PlotRenderError("曲面没有有效数值")
    cmap = layer.cmap if layer.cmap in matplotlib.colormaps else "viridis"
    surf = ax.plot_surface(
        X,
        Y,
        Z,
        cmap=cmap,
        alpha=layer.alpha,
        linewidth=0,
        antialiased=True,
        rcount=grid,
        ccount=grid,
    )
    return surf


def render_plot(fig: Figure, spec: PlotSpec) -> list[str]:
    """清空 Figure 并绘制 spec。返回图层错误列表。"""
    fig.clear()
    fig.patch.set_facecolor("#ffffff")
    is_3d = spec.dimension == "3d"
    if is_3d:
        ax = fig.add_subplot(111, projection="3d")
    else:
        ax = fig.add_subplot(111)
    ax.set_facecolor("#ffffff")
    errors: list[str] = []
    proxy_handles = []
    first_surface = None
    visible_count = 0

    for index, layer in enumerate(spec.layers):
        if not layer.visible:
            continue
        visible_count += 1
        try:
            if is_3d:
                if layer.kind != "surface":
                    raise PlotRenderError("3D 图只能包含曲面图层")
                surf = _draw_surface(ax, layer, index, spec)
                if first_surface is None:
                    first_surface = surf
            elif layer.kind == "explicit":
                _draw_explicit(ax, layer, index, spec)
            elif layer.kind == "parametric":
                _draw_parametric(ax, layer, index, spec)
            elif layer.kind == "polar":
                _draw_polar(ax, layer, index, spec)
            elif layer.kind == "implicit":
                proxy = _draw_implicit(ax, layer, index, spec)
                proxy_handles.append(proxy)
            elif layer.kind == "data":
                _draw_data(ax, layer, index, spec)
            else:
                raise PlotRenderError(f"不支持的图层类型：{layer.kind}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"图层 {index + 1}（{layer_label(layer, index)}）：{exc}")

    ax.set_title(spec.title or "函数图像", fontsize=12, pad=10)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    if is_3d:
        ax.set_zlabel("z")
        ax.view_init(elev=28, azim=-60)
    ax.grid(spec.show_grid, linestyle=":", linewidth=0.6, alpha=0.45)

    if spec.view:
        if is_3d and len(spec.view) >= 6:
            ax.set_xlim(spec.view[0], spec.view[1])
            ax.set_ylim(spec.view[2], spec.view[3])
            ax.set_zlim(spec.view[4], spec.view[5])
        elif not is_3d and len(spec.view) >= 4:
            ax.set_xlim(spec.view[0], spec.view[1])
            ax.set_ylim(spec.view[2], spec.view[3])
    else:
        try:
            ax.autoscale_view()
        except Exception:  # noqa: BLE001
            pass
        if not is_3d:
            x_ranges = [
                (layer.x_min, layer.x_max)
                for layer in spec.layers
                if layer.visible
                and layer.kind in {"explicit", "implicit"}
                and layer.x_min is not None
                and layer.x_max is not None
            ]
            if x_ranges:
                ax.set_xlim(min(r[0] for r in x_ranges), max(r[1] for r in x_ranges))
            y_ranges = [
                (layer.y_min, layer.y_max)
                for layer in spec.layers
                if layer.visible
                and layer.kind == "implicit"
                and layer.y_min is not None
                and layer.y_max is not None
            ]
            if y_ranges:
                ax.set_ylim(min(r[0] for r in y_ranges), max(r[1] for r in y_ranges))
        else:
            x_ranges = [
                (layer.x_min, layer.x_max)
                for layer in spec.layers
                if layer.visible and layer.kind == "surface"
            ]
            y_ranges = [
                (layer.y_min, layer.y_max)
                for layer in spec.layers
                if layer.visible and layer.kind == "surface"
            ]
            if x_ranges:
                ax.set_xlim(min(r[0] for r in x_ranges), max(r[1] for r in x_ranges))
            if y_ranges:
                ax.set_ylim(min(r[0] for r in y_ranges), max(r[1] for r in y_ranges))

    if not is_3d and spec.aspect == "equal":
        try:
            ax.set_aspect("equal", adjustable="box")
        except Exception:  # noqa: BLE001
            pass

    if is_3d and first_surface is not None:
        try:
            colorbar = fig.colorbar(first_surface, ax=ax, shrink=0.62, pad=0.08)
            colorbar.ax.tick_params(labelsize=8)
        except Exception:  # noqa: BLE001
            pass

    if not is_3d and spec.show_legend:
        handles, labels = ax.get_legend_handles_labels()
        handles += proxy_handles
        labels += [handle.get_label() for handle in proxy_handles]
        if labels:
            ax.legend(handles, labels, loc="best", fontsize=9, framealpha=0.9)

    if visible_count == 0:
        ax.text(
            0.5,
            0.5,
            "没有可显示的图层\n请添加图层或让 Agent 绘图",
            transform=ax.transAxes,
            ha="center",
            va="center",
            color="#9ca3af",
            fontsize=12,
        )
        ax.set_xticks([])
        ax.set_yticks([])

    if fig.get_layout_engine() is None:
        try:
            fig.tight_layout()
        except Exception:  # noqa: BLE001
            pass
    return errors
