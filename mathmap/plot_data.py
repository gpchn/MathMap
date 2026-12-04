"""把 PlotSpec 转成 Plotly 图形数据。

这个模块只做数学解析、采样和等值线提取，不依赖任何 GUI 绘图后端。
前端 assets/plot.js 负责把这里生成的 data / layout / config 交给 Plotly 渲染。
"""

from __future__ import annotations

import math
import warnings
from typing import Any

import numpy as np
import sympy as sp
from contourpy import contour_generator

from .annotations import derive_annotations
from .colors import is_color_like
from .math_tools.common import parse_math
from .plotspec import PLOT_COLORS, LayerSpec, PlotSpec, layer_label
from .sampling import adaptive_sample, display_limits


class PlotDataError(Exception):
    """绘图数据生成失败。"""


DASH_STYLES = {"-": "solid", "--": "dash", ":": "dot", "-.": "dashdot"}

COLORSCALES = {
    "viridis": "Viridis",
    "plasma": "Plasma",
    "inferno": "Inferno",
    "magma": "Magma",
    "cividis": "Cividis",
    "coolwarm": "Coolwarm",
    "spectral": "Spectral",
}

_FONT_FAMILY = (
    "Microsoft YaHei, Microsoft YaHei UI, Segoe UI, Noto Sans CJK SC, sans-serif"
)


def _color(layer: LayerSpec, index: int) -> str:
    if layer.color and is_color_like(layer.color):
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
    raise PlotDataError(f"不支持的图层类型：{layer.kind}")


def _lambdify(expr: sp.Expr, variables: Any):
    try:
        return sp.lambdify(variables, expr, modules=["numpy"])
    except Exception as exc:  # noqa: BLE001
        raise PlotDataError(f"无法编译表达式：{exc}") from exc


def _real_array(values: Any, shape: tuple[int, ...], what: str) -> np.ndarray:
    array = np.asarray(values)
    if array.ndim == 0:
        array = np.full(shape, array.item())
    try:
        array = array.astype(complex)
    except (TypeError, ValueError) as exc:
        raise PlotDataError(f"{what}结果不是数值：{exc}") from exc
    with np.errstate(invalid="ignore"):
        imag = np.abs(array.imag)
        if imag.size and np.isfinite(imag).any() and np.nanmax(imag) > 1e-8:
            raise PlotDataError(f"{what}在给定范围内产生复数，无法在实数平面绘制")
    return np.real(array)


def _eval_1d(expr: sp.Expr, var: sp.Symbol, values: np.ndarray) -> np.ndarray:
    func = _lambdify(expr, var)
    try:
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            result = func(values)
    except Exception as exc:  # noqa: BLE001
        raise PlotDataError(f"表达式求值失败：{exc}") from exc
    return _real_array(result, values.shape, "表达式")


def _eval_grid(
    expr: sp.Expr,
    x_var: sp.Symbol,
    y_var: sp.Symbol,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    what: str,
) -> np.ndarray:
    func = _lambdify(expr, (x_var, y_var))
    try:
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            result = func(x_grid, y_grid)
    except Exception as exc:  # noqa: BLE001
        raise PlotDataError(f"{what}求值失败：{exc}") from exc
    return _real_array(result, x_grid.shape, what)


def _clean_y(y: np.ndarray) -> np.ndarray:
    y = np.asarray(y, dtype=float).copy()
    y[~np.isfinite(y)] = np.nan
    finite = y[np.isfinite(y)]
    if finite.size:
        scale = float(np.nanpercentile(np.abs(finite), 90))
        limit = max(1e4, 100.0 * scale)
        y[np.abs(y) > limit] = np.nan
    return y


def _segments(x: np.ndarray, y: np.ndarray) -> list[tuple[int, int]]:
    segments: list[tuple[int, int]] = []
    start: int | None = None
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


def _segmented_xy(x: np.ndarray, y: np.ndarray) -> tuple[list[float | None], list[float | None]]:
    segments = _segments(x, y)
    if not segments:
        raise PlotDataError("没有可绘制的点（可能全部超出定义域）")
    xs: list[float | None] = []
    ys: list[float | None] = []
    for start, end in segments:
        if xs:
            xs.append(None)
            ys.append(None)
        xs.extend(float(v) for v in x[start:end])
        ys.extend(float(v) for v in y[start:end])
    return xs, ys


def _pairs(x: np.ndarray, y: np.ndarray) -> tuple[list[float | None], list[float | None]]:
    xs: list[float | None] = []
    ys: list[float | None] = []
    for xv, yv in zip(x, y):
        xf = float(xv)
        yf = float(yv)
        if math.isfinite(xf) and math.isfinite(yf):
            xs.append(xf)
            ys.append(yf)
        else:
            xs.append(None)
            ys.append(None)
    if not any(value is not None for value in xs):
        raise PlotDataError("没有有效点（可能全部超出定义域）")
    return xs, ys


def _base_trace(
    layer: LayerSpec,
    index: int,
    *,
    mode: str,
    x: list[float | None],
    y: list[float | None],
) -> dict:
    label = layer_label(layer, index)
    return {
        "type": "scatter",
        "mode": mode,
        "x": x,
        "y": y,
        "name": label,
        "line": {
            "color": _color(layer, index),
            "width": float(layer.line_width),
            "dash": DASH_STYLES.get(layer.line_style, "solid"),
        },
        "hoverlabel": {"namelength": -1},
        "hovertemplate": f"{label}<br>x = %{{x:.6g}}<br>y = %{{y:.6g}}<extra></extra>",
    }


def _trace_explicit(layer: LayerSpec, index: int) -> dict:
    expr, (var,) = _parse_for_layer(layer)
    lo = layer.x_min if layer.x_min is not None else -10.0
    hi = layer.x_max if layer.x_max is not None else 10.0
    if lo >= hi:
        raise PlotDataError("x 范围无效")
    samples = min(max(int(layer.samples or 1200), 100), 4000)
    x, y = adaptive_sample(
        lambda values: _eval_1d(expr, var, values),
        lo,
        hi,
        base_samples=max(240, samples // 2),
        max_points=min(samples, 4000),
    )
    xs, ys = _segmented_xy(x, y)
    return _base_trace(layer, index, mode="lines", x=xs, y=ys)


def _trace_parametric(layer: LayerSpec, index: int) -> dict:
    t = sp.Symbol("t")
    x_expr = parse_math(layer.x_expr, ["t"])
    y_expr = parse_math(layer.y_expr, ["t"])
    lo = layer.x_min if layer.x_min is not None else 0.0
    hi = layer.x_max if layer.x_max is not None else 2 * math.pi
    if lo >= hi:
        raise PlotDataError("t 范围无效")
    samples = min(max(int(layer.samples or 1200), 100), 4000)
    values = np.linspace(lo, hi, samples)
    x = _eval_1d(x_expr, t, values)
    y = _eval_1d(y_expr, t, values)
    xs, ys = _pairs(x, y)
    return _base_trace(layer, index, mode="lines", x=xs, y=ys)


def _trace_polar(layer: LayerSpec, index: int) -> dict:
    expr, (theta,) = _parse_for_layer(layer)
    lo = layer.x_min if layer.x_min is not None else 0.0
    hi = layer.x_max if layer.x_max is not None else 2 * math.pi
    if lo >= hi:
        raise PlotDataError("θ 范围无效")
    samples = min(max(int(layer.samples or 1200), 100), 4000)
    values = np.linspace(lo, hi, samples)
    r = _clean_y(_eval_1d(expr, theta, values))
    x = r * np.cos(values)
    y = r * np.sin(values)
    xs, ys = _pairs(x, y)
    return _base_trace(layer, index, mode="lines", x=xs, y=ys)


def _trace_implicit(layer: LayerSpec, index: int) -> dict:
    expr, (x_var, y_var) = _parse_for_layer(layer)
    lo_x = layer.x_min if layer.x_min is not None else -5.0
    hi_x = layer.x_max if layer.x_max is not None else 5.0
    lo_y = layer.y_min if layer.y_min is not None else -5.0
    hi_y = layer.y_max if layer.y_max is not None else 5.0
    if lo_x >= hi_x or lo_y >= hi_y:
        raise PlotDataError("x / y 范围无效")
    grid = 320
    x = np.linspace(lo_x, hi_x, grid)
    y = np.linspace(lo_y, hi_y, grid)
    x_grid, y_grid = np.meshgrid(x, y)
    z = _eval_grid(expr, x_var, y_var, x_grid, y_grid, "隐函数")
    mask = ~np.isfinite(z)
    if mask.all():
        raise PlotDataError("隐函数在给定范围内没有有效数值")
    z = np.ma.masked_array(
        np.nan_to_num(z, nan=0.0, posinf=0.0, neginf=0.0),
        mask=mask,
    )
    try:
        generator = contour_generator(
            x=x,
            y=y,
            z=z,
            line_type="Separate",
        )
        lines = generator.lines(0.0)
    except Exception as exc:  # noqa: BLE001
        raise PlotDataError(f"隐函数等值线提取失败：{exc}") from exc
    xs: list[float | None] = []
    ys: list[float | None] = []
    for line in lines:
        if line is None or len(line) < 2:
            continue
        if xs:
            xs.append(None)
            ys.append(None)
        xs.extend(float(point[0]) for point in line)
        ys.extend(float(point[1]) for point in line)
    if not xs:
        raise PlotDataError("在给定范围内没有找到隐函数曲线（f=0）")
    return _base_trace(layer, index, mode="lines", x=xs, y=ys)


def _trace_data(layer: LayerSpec, index: int) -> dict:
    if len(layer.data_x) != len(layer.data_y) or not layer.data_x:
        raise PlotDataError("数据图层需要等长的 x/y 数组")
    trace = _base_trace(
        layer,
        index,
        mode="lines+markers",
        x=[float(v) for v in layer.data_x],
        y=[float(v) for v in layer.data_y],
    )
    trace["marker"] = {"size": 5, "color": _color(layer, index)}
    return trace


def _trace_surface(layer: LayerSpec, index: int, showscale: bool) -> dict:
    expr, (x_var, y_var) = _parse_for_layer(layer)
    lo_x = layer.x_min if layer.x_min is not None else -5.0
    hi_x = layer.x_max if layer.x_max is not None else 5.0
    lo_y = layer.y_min if layer.y_min is not None else -5.0
    hi_y = layer.y_max if layer.y_max is not None else 5.0
    if lo_x >= hi_x or lo_y >= hi_y:
        raise PlotDataError("x / y 范围无效")
    grid = 80
    x = np.linspace(lo_x, hi_x, grid)
    y = np.linspace(lo_y, hi_y, grid)
    x_grid, y_grid = np.meshgrid(x, y)
    z = _eval_grid(expr, x_var, y_var, x_grid, y_grid, "曲面")
    z[~np.isfinite(z)] = np.nan
    if not np.isfinite(z).any():
        raise PlotDataError("曲面没有有效数值")
    z_list = [
        [float(value) if math.isfinite(value) else None for value in row]
        for row in z
    ]
    label = layer_label(layer, index)
    colorscale = COLORSCALES.get((layer.cmap or "viridis").lower(), "Viridis")
    trace = {
        "type": "surface",
        "x": [float(v) for v in x],
        "y": [float(v) for v in y],
        "z": z_list,
        "name": label,
        "colorscale": colorscale,
        "opacity": float(layer.alpha),
        "showscale": bool(showscale),
        "hovertemplate": (
            f"{label}<br>x = %{{x:.4g}}<br>y = %{{y:.4g}}<br>z = %{{z:.4g}}"
            "<extra></extra>"
        ),
        "lighting": {
            "ambient": 0.7,
            "diffuse": 0.8,
            "specular": 0.2,
            "roughness": 0.6,
        },
    }
    if showscale:
        trace["colorbar"] = {
            "thickness": 12,
            "len": 0.7,
            "tickfont": {"size": 9},
        }
    return trace


def _trace_scatter3d(layer: LayerSpec, index: int) -> dict:
    count = min(len(layer.data_x), len(layer.data_y), len(layer.data_z))
    if count == 0:
        raise PlotDataError("三维散点需要等长的 data_x / data_y / data_z 数组")
    label = layer_label(layer, index)
    return {
        "type": "scatter3d",
        "mode": "markers",
        "x": [float(value) for value in layer.data_x[:count]],
        "y": [float(value) for value in layer.data_y[:count]],
        "z": [float(value) for value in layer.data_z[:count]],
        "name": label,
        "marker": {
            "size": float(layer.marker_size),
            "color": _color(layer, index),
            "opacity": float(layer.alpha),
        },
        "hovertemplate": (
            f"{label}<br>x = %{{x:.6g}}<br>y = %{{y:.6g}}"
            "<br>z = %{z:.6g}<extra></extra>"
        ),
    }


def _trace_contour3d(layer: LayerSpec, index: int) -> dict:
    text = (layer.expr or "").strip()
    if not text:
        raise PlotDataError("截面曲线表达式为空")
    if "=" in text:
        left, right = text.split("=", 1)
        text = f"({left}) - ({right})"
    expr = parse_math(text, ["x", "y"])
    x_var, y_var = sp.Symbol("x"), sp.Symbol("y")
    lo_x = layer.x_min if layer.x_min is not None else -5.0
    hi_x = layer.x_max if layer.x_max is not None else 5.0
    lo_y = layer.y_min if layer.y_min is not None else -5.0
    hi_y = layer.y_max if layer.y_max is not None else 5.0
    if lo_x >= hi_x or lo_y >= hi_y:
        raise PlotDataError("x / y 范围无效")
    grid = 240
    x = np.linspace(lo_x, hi_x, grid)
    y = np.linspace(lo_y, hi_y, grid)
    x_grid, y_grid = np.meshgrid(x, y)
    z = _eval_grid(expr, x_var, y_var, x_grid, y_grid, "截面曲线")
    mask = ~np.isfinite(z)
    if mask.all():
        raise PlotDataError("截面曲线在给定范围内没有有效数值")
    z = np.ma.masked_array(np.nan_to_num(z, nan=0.0, posinf=0.0, neginf=0.0), mask=mask)
    try:
        generator = contour_generator(x=x, y=y, z=z, line_type="Separate")
        lines = generator.lines(0.0)
    except Exception as exc:  # noqa: BLE001
        raise PlotDataError(f"截面曲线提取失败：{exc}") from exc
    level = layer.z_level if layer.z_level is not None else 0.0
    xs: list[float | None] = []
    ys: list[float | None] = []
    zs: list[float | None] = []
    for line in lines:
        if line is None or len(line) < 2:
            continue
        if xs:
            xs.append(None)
            ys.append(None)
            zs.append(None)
        xs.extend(float(point[0]) for point in line)
        ys.extend(float(point[1]) for point in line)
        zs.extend([float(level)] * len(line))
    if not xs:
        raise PlotDataError("在给定范围内没有找到截面曲线（f=0）")
    label = layer_label(layer, index)
    return {
        "type": "scatter3d",
        "mode": "lines",
        "x": xs,
        "y": ys,
        "z": zs,
        "name": label,
        "line": {
            "color": _color(layer, index),
            "width": float(layer.line_width),
        },
        "hovertemplate": (
            f"{label}<br>x = %{{x:.6g}}<br>y = %{{y:.6g}}"
            "<br>z = %{z:.6g}<extra></extra>"
        ),
    }


def _trace_for_layer(layer: LayerSpec, index: int) -> dict:
    if layer.kind == "explicit":
        return _trace_explicit(layer, index)
    if layer.kind == "parametric":
        return _trace_parametric(layer, index)
    if layer.kind == "polar":
        return _trace_polar(layer, index)
    if layer.kind == "implicit":
        return _trace_implicit(layer, index)
    if layer.kind == "data":
        return _trace_data(layer, index)
    raise PlotDataError(f"不支持的图层类型：{layer.kind}")


ANNOTATION_COLORS = {
    "zeros": "#7c3aed",
    "extrema": "#d97706",
    "intersections": "#0891b2",
}


def _annotation_trace(points: list[dict]) -> dict:
    return {
        "type": "scatter",
        "mode": "markers",
        "x": [point["x"] for point in points],
        "y": [point["y"] for point in points],
        "marker": {
            "size": 7,
            "color": [
                ANNOTATION_COLORS.get(str(point.get("source")), "#7c3aed")
                for point in points
            ],
            "line": {"width": 1.2, "color": "#ffffff"},
        },
        "customdata": [str(point.get("label") or "关键点") for point in points],
        "hovertemplate": (
            "%{customdata}<br>x = %{x:.6g}<br>y = %{y:.6g}<extra></extra>"
        ),
        "name": "关键点",
        "showlegend": False,
    }


def _layout(
    spec: PlotSpec,
    is_3d: bool,
    has_data: bool,
    y_limits: tuple[float, float] | None = None,
) -> dict:
    layout: dict[str, Any] = {
        "paper_bgcolor": "#ffffff",
        "plot_bgcolor": "#ffffff",
        "font": {"family": _FONT_FAMILY, "size": 12, "color": "#1e1b4b"},
        "colorway": list(PLOT_COLORS),
        "margin": (
            {"l": 8, "r": 8, "t": 12, "b": 8}
            if is_3d
            else {"l": 58, "r": 22, "t": 18, "b": 46}
        ),
        "showlegend": bool(spec.show_legend and not is_3d and has_data),
        "legend": {
            "orientation": "v",
            "x": 0.99,
            "y": 0.99,
            "xanchor": "right",
            "yanchor": "top",
            "bgcolor": "rgba(255,255,255,0.86)",
            "bordercolor": "#e7e0fb",
            "borderwidth": 1,
            "font": {"size": 10},
        },
        "hovermode": "closest",
        "dragmode": "orbit" if is_3d else "pan",
    }
    if not has_data:
        layout["annotations"] = [
            {
                "text": "没有可显示的图层<br>请添加图层或让 Agent 绘图",
                "xref": "paper",
                "yref": "paper",
                "x": 0.5,
                "y": 0.5,
                "showarrow": False,
                "font": {"size": 13, "color": "#8b86a8"},
                "align": "center",
            }
        ]

    if is_3d:
        view = spec.view if spec.view and len(spec.view) >= 6 else None
        scene_axis = {
            "showgrid": bool(spec.show_grid),
            "gridcolor": "#efeafb",
            "zeroline": True,
            "zerolinecolor": "#d9cef8",
            "showbackground": True,
            "backgroundcolor": "rgba(250,245,255,0.7)",
            "showspikes": False,
            "automargin": False,
        }
        scene: dict[str, Any] = {
            "xaxis": {**scene_axis, "title": {"text": "x"}},
            "yaxis": {**scene_axis, "title": {"text": "y"}},
            "zaxis": {**scene_axis, "title": {"text": "z"}},
            "aspectmode": "data" if spec.aspect == "equal" else "auto",
            "camera": {"eye": {"x": 1.5, "y": 1.5, "z": 1.0}},
            "bgcolor": "#ffffff",
        }
        if view:
            scene["xaxis"]["range"] = [view[0], view[1]]
            scene["yaxis"]["range"] = [view[2], view[3]]
            scene["zaxis"]["range"] = [view[4], view[5]]
            scene["xaxis"]["autorange"] = False
            scene["yaxis"]["autorange"] = False
            scene["zaxis"]["autorange"] = False
        else:
            scene["xaxis"]["autorange"] = True
            scene["yaxis"]["autorange"] = True
            scene["zaxis"]["autorange"] = True
        if not has_data:
            scene["xaxis"]["visible"] = False
            scene["yaxis"]["visible"] = False
            scene["zaxis"]["visible"] = False
        layout["scene"] = scene
        return layout

    axis_base = {
        "showgrid": bool(spec.show_grid),
        "gridcolor": "#efeafb",
        "gridwidth": 1,
        "zeroline": True,
        "zerolinecolor": "#d9cef8",
        "zerolinewidth": 1,
        "linecolor": "#e7e0fb",
        "ticks": "outside",
        "tickcolor": "#e7e0fb",
        "automargin": False,
    }
    xaxis = {**axis_base, "title": {"text": "x"}}
    yaxis = {**axis_base, "title": {"text": "y"}}
    view = spec.view if spec.view and len(spec.view) >= 4 else None
    if view:
        xaxis["range"] = [view[0], view[1]]
        yaxis["range"] = [view[2], view[3]]
        xaxis["autorange"] = False
        yaxis["autorange"] = False
    else:
        x_ranges = [
            (layer.x_min, layer.x_max)
            for layer in spec.layers
            if layer.visible
            and layer.kind in {"explicit", "implicit"}
            and layer.x_min is not None
            and layer.x_max is not None
        ]
        y_ranges = [
            (layer.y_min, layer.y_max)
            for layer in spec.layers
            if layer.visible
            and layer.kind == "implicit"
            and layer.y_min is not None
            and layer.y_max is not None
        ]
        if x_ranges:
            xaxis["range"] = [
                min(lo for lo, _ in x_ranges),
                max(hi for _, hi in x_ranges),
            ]
            xaxis["autorange"] = False
        else:
            xaxis["autorange"] = True
        if y_ranges:
            yaxis["range"] = [
                min(lo for lo, _ in y_ranges),
                max(hi for _, hi in y_ranges),
            ]
            yaxis["autorange"] = False
        else:
            yaxis["autorange"] = True

    if not view and y_limits is not None:
        yaxis["range"] = [y_limits[0], y_limits[1]]
        yaxis["autorange"] = False

    if spec.aspect == "equal":
        yaxis["scaleanchor"] = "x"
        yaxis["scaleratio"] = 1
        xaxis["constrain"] = "domain"
    if not has_data:
        xaxis["visible"] = False
        yaxis["visible"] = False
    layout["xaxis"] = xaxis
    layout["yaxis"] = yaxis
    return layout


def _config(is_3d: bool) -> dict:
    remove = ["toImage", "sendDataToCloud"]
    if not is_3d:
        remove += [
            "select2d",
            "lasso2d",
            "toggleSpikelines",
            "hoverClosestCartesian",
            "hoverCompareCartesian",
        ]
    return {
        "responsive": True,
        "displaylogo": False,
        "displayModeBar": True,
        "scrollZoom": bool(is_3d),
        "doubleClick": "reset",
        "modeBarButtonsToRemove": remove,
    }


def build_figure(spec: PlotSpec) -> tuple[dict, list[str]]:
    """把 PlotSpec 转成 Plotly figure。返回 (figure, 图层错误列表)。"""
    is_3d = spec.dimension == "3d"
    data: list[dict] = []
    errors: list[str] = []
    surface_seen = False
    explicit_y: list[float] = []
    visible_layers = [layer for layer in spec.layers if layer.visible]
    for index, layer in enumerate(spec.layers):
        if not layer.visible:
            continue
        try:
            if is_3d:
                if layer.kind == "surface":
                    trace = _trace_surface(
                        layer, index, showscale=not surface_seen
                    )
                    data.append(trace)
                    surface_seen = True
                elif layer.kind == "scatter3d":
                    data.append(_trace_scatter3d(layer, index))
                elif layer.kind == "contour3d":
                    data.append(_trace_contour3d(layer, index))
                else:
                    raise PlotDataError(f"不支持的 3D 图层类型：{layer.kind}")
            else:
                trace = _trace_for_layer(layer, index)
                data.append(trace)
                if layer.kind == "explicit":
                    explicit_y.extend(
                        value for value in trace["y"] if value is not None
                    )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"图层 {index + 1}（{layer_label(layer, index)}）：{exc}")

    if not is_3d and data and spec.annotate:
        points = derive_annotations(spec)
        if points:
            data.append(_annotation_trace(points))

    y_limits = None
    if (
        not is_3d
        and visible_layers
        and all(layer.kind == "explicit" for layer in visible_layers)
        and explicit_y
    ):
        y_limits = display_limits(np.asarray(explicit_y, dtype=float))

    figure = {
        "data": data,
        "layout": _layout(spec, is_3d, bool(data), y_limits),
        "config": _config(is_3d),
    }
    return figure, errors
