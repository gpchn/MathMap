"""曲线采样：自适应细分、断点/尖峰处理与稳健显示范围。"""

from __future__ import annotations

import numpy as np

ArrayLike = np.ndarray


def _robust_quartiles(values: np.ndarray) -> tuple[float, float, float] | None:
    finite = values[np.isfinite(values)]
    if finite.size < 8:
        return None
    q1, q3 = np.percentile(finite, [25, 75])
    return float(q1), float(q3), float(q3 - q1)


def display_limits(values: np.ndarray) -> tuple[float, float] | None:
    """只对“尖峰型”数据收紧 Y 范围，正常函数保持自动范围。"""
    stats = _robust_quartiles(values)
    if stats is None:
        return None
    q1, q3, iqr = stats
    finite = values[np.isfinite(values)]
    vmin = float(np.min(finite))
    vmax = float(np.max(finite))
    if iqr <= 0:
        iqr = max(abs(q3), 1.0) * 0.1
    lower_fence = q1 - 3.0 * iqr
    upper_fence = q3 + 3.0 * iqr
    spike = 20.0 * iqr
    lo = vmin
    hi = vmax
    if vmax > max(upper_fence, spike):
        hi = upper_fence
    if vmin < min(lower_fence, -spike):
        lo = lower_fence
    if lo == vmin and hi == vmax:
        return None
    pad = max((hi - lo) * 0.08, 1e-6)
    return float(lo - pad), float(hi + pad)


def adaptive_sample(
    evaluate,
    lo: float,
    hi: float,
    *,
    base_samples: int = 600,
    max_points: int = 4000,
    passes: int = 4,
) -> tuple[np.ndarray, np.ndarray]:
    """在 [lo, hi] 上按曲率细化采样；返回带 NaN 间断的 x/y。"""
    count = max(80, min(int(base_samples), int(max_points), 1200))
    x = np.linspace(lo, hi, count)
    y = np.asarray(evaluate(x), dtype=float)

    for _ in range(max(0, passes)):
        stats = _robust_quartiles(y)
        if stats is None:
            break
        _, _, iqr = stats
        span = max(iqr * 4.0, 1e-6)
        tol = span / 160.0
        mids = (x[:-1] + x[1:]) * 0.5
        values = np.asarray(evaluate(mids), dtype=float)
        linear = (y[:-1] + y[1:]) * 0.5
        error = np.abs(values - linear)
        error = np.where(np.isfinite(error), error, np.inf)
        jump = np.abs(np.diff(y))
        flag = (error > tol) | (jump > span / 6.0)
        flag |= ~np.isfinite(values) & (
            np.isfinite(y[:-1]) | np.isfinite(y[1:])
        )
        index = np.flatnonzero(flag)
        if index.size == 0:
            break
        room = max_points - x.size
        if room <= 0:
            break
        if index.size > room:
            order = np.argsort(error[index])[::-1][:room]
            index = np.sort(index[order])
        x = np.concatenate([x, mids[index]])
        y = np.concatenate([y, values[index]])
        order = np.argsort(x, kind="stable")
        x = x[order]
        y = y[order]
        keep = np.ones(x.size, dtype=bool)
        keep[1:] = np.diff(x) > 0
        x = x[keep]
        y = y[keep]

    stats = _robust_quartiles(y)
    if stats is not None:
        _, _, iqr = stats
        span = max(4.0 * iqr, 1e-6)
        threshold = max(50.0, 20.0 * span)
        for index in range(1, y.size):
            left = y[index - 1]
            right = y[index]
            if not (np.isfinite(left) and np.isfinite(right)):
                continue
            if abs(right - left) > threshold:
                y[index] = np.nan

    return x, y
