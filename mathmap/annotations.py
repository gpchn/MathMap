"""从显式函数推导讲解用关键点：零点、极值、交点。"""

from __future__ import annotations

import math
import warnings

import numpy as np
import sympy as sp

from .plotspec import LayerSpec, PlotSpec
from .math_tools.common import parse_math


MAX_POINTS = 24


def _safe_call(func, value):
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return func(value)


def _sym_roots(expr: sp.Expr, variable: sp.Symbol, lo: float, hi: float) -> list[float]:
    try:
        result = sp.solveset(expr, variable, domain=sp.Interval(lo, hi))
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(result, sp.FiniteSet):
        return []
    roots: list[float] = []
    for value in result:
        try:
            number = float(sp.N(value))
        except (TypeError, ValueError):
            continue
        if math.isfinite(number) and lo - 1e-9 <= number <= hi + 1e-9:
            roots.append(number)
    return roots


def _bisect(func, lo: float, hi: float, iterations: int = 70) -> float | None:
    try:
        y_lo = float(_safe_call(func, lo))
        y_hi = float(_safe_call(func, hi))
    except Exception:  # noqa: BLE001
        return None
    if not (math.isfinite(y_lo) and math.isfinite(y_hi)) or y_lo * y_hi > 0:
        return None
    for _ in range(iterations):
        mid = (lo + hi) * 0.5
        try:
            y_mid = float(_safe_call(func, mid))
        except Exception:  # noqa: BLE001
            return None
        if not math.isfinite(y_mid):
            return None
        if abs(y_mid) < 1e-12 or hi - lo < 1e-12:
            return mid
        if y_lo * y_mid <= 0:
            hi = mid
            y_hi = y_mid
        else:
            lo = mid
            y_lo = y_mid
    return (lo + hi) * 0.5


def _numeric_roots(func, lo: float, hi: float, samples: int = 900) -> list[float]:
    xs = np.linspace(lo, hi, samples)
    try:
        ys = np.asarray(_safe_call(func, xs), dtype=float)
    except Exception:  # noqa: BLE001
        return []
    if ys.ndim == 0:
        ys = np.full(xs.shape, float(ys))
    roots: list[float] = []
    for index in range(len(xs) - 1):
        y1 = ys[index]
        y2 = ys[index + 1]
        if not (np.isfinite(y1) and np.isfinite(y2)):
            continue
        if y1 == 0.0:
            roots.append(float(xs[index]))
            continue
        if y1 * y2 >= 0:
            continue
        root = _bisect(func, float(xs[index]), float(xs[index + 1]))
        if root is None:
            continue
        try:
            value = float(_safe_call(func, root))
        except Exception:  # noqa: BLE001
            continue
        scale = max(1.0, abs(y1), abs(y2))
        if math.isfinite(root) and abs(value) < 1e-5 * scale:
            roots.append(float(root))
    return roots


def _dedupe(values: list[float], tolerance: float = 1e-6) -> list[float]:
    result: list[float] = []
    for value in sorted(values):
        if not result or abs(value - result[-1]) > tolerance:
            result.append(value)
    return result


def _function(expr: sp.Expr, variable: sp.Symbol):
    try:
        return sp.lambdify(variable, expr, modules=["numpy"])
    except Exception:  # noqa: BLE001
        return None


def _evaluate(func, x: float) -> float | None:
    try:
        value = float(_safe_call(func, x))
    except Exception:  # noqa: BLE001
        return None
    return value if math.isfinite(value) else None


def _roots(
    expr: sp.Expr,
    variable: sp.Symbol,
    func,
    lo: float,
    hi: float,
) -> list[float]:
    roots: list[float] = []
    if expr.is_polynomial(variable):
        roots = _sym_roots(expr, variable, lo, hi)
    if not roots:
        roots = _numeric_roots(func, lo, hi)
    return _dedupe(roots)


def derive_annotations(spec: PlotSpec) -> list[dict]:
    """默认只处理显式函数；返回带名称的坐标点。"""
    if spec.dimension != "2d":
        return []
    explicit: list[tuple[int, LayerSpec, sp.Expr, float, float, object]] = []
    variable = sp.Symbol("x")
    for index, layer in enumerate(spec.layers):
        if not layer.visible or layer.kind != "explicit":
            continue
        try:
            expr = parse_math(layer.expr, ["x"])
        except Exception:  # noqa: BLE001
            continue
        lo = layer.x_min if layer.x_min is not None else -10.0
        hi = layer.x_max if layer.x_max is not None else 10.0
        if not (hi > lo):
            continue
        func = _function(expr, variable)
        if func is None:
            continue
        explicit.append((index, layer, expr, lo, hi, func))

    points: list[dict] = []

    for index, layer, expr, lo, hi, func in explicit:
        for root in _roots(expr, variable, func, lo, hi)[:MAX_POINTS]:
            y = _evaluate(func, root)
            if y is not None:
                points.append(
                    {"x": root, "y": y, "label": "零点", "source": "zeros", "layer": index}
                )

        derivative = sp.diff(expr, variable)
        if derivative != 0:
            derivative_func = _function(derivative, variable)
            if derivative_func is not None:
                for root in _roots(derivative, variable, derivative_func, lo, hi)[:12]:
                    y = _evaluate(func, root)
                    if y is not None:
                        points.append(
                            {
                                "x": root,
                                "y": y,
                                "label": "极值",
                                "source": "extrema",
                                "layer": index,
                            }
                        )

    for first in range(len(explicit)):
        for second in range(first + 1, len(explicit)):
            _, _, expr_a, lo_a, hi_a, func_a = explicit[first]
            _, _, expr_b, lo_b, hi_b, func_b = explicit[second]
            lo = max(lo_a, lo_b)
            hi = min(hi_a, hi_b)
            if hi <= lo:
                continue
            diff_func = _function(expr_a - expr_b, variable)
            if diff_func is None:
                continue

            def diff_value(value, _f=diff_func):
                try:
                    return _f(value)
                except Exception:  # noqa: BLE001
                    return np.nan

            for root in _numeric_roots(diff_value, lo, hi)[:MAX_POINTS]:
                y = _evaluate(func_a, root)
                if y is not None:
                    points.append(
                        {
                            "x": root,
                            "y": y,
                            "label": "交点",
                            "source": "intersections",
                            "layer": explicit[first][0],
                        }
                    )

    merged: dict[tuple[float, float], dict] = {}
    for point in points:
        key = (round(point["x"], 6), round(point["y"], 6))
        existing = merged.get(key)
        if existing is None:
            merged[key] = point
            continue
        labels = str(existing.get("label") or "").split("/")
        if str(point["label"]) not in labels:
            existing["label"] = "/".join(labels + [str(point["label"])])

    groups: dict[str, list[dict]] = {}
    for point in merged.values():
        groups.setdefault(str(point["source"]), []).append(point)

    selection: list[dict] = []
    limits = {"intersections": 6, "zeros": 6, "extrema": 6}
    for source, items in groups.items():
        items.sort(key=lambda item: item["x"])
        limit = limits.get(source, 4)
        if len(items) > limit:
            indexes = np.linspace(0, len(items) - 1, limit).round().astype(int)
            items = [items[index] for index in sorted(set(int(i) for i in indexes))]
        selection.extend(items)

    selection.sort(key=lambda item: item["x"])
    return selection
