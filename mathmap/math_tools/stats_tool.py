"""统计与概率工具。"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .base import ToolError, ToolOutcome, error_outcome, ok_outcome


def _round(value: Any, digits: int = 6) -> float | None:
    try:
        number = float(value)
        if not math.isfinite(number):
            return None
        return float(f"{number:.{digits}g}")
    except (TypeError, ValueError):
        return None


def _array(value: Any, name: str, min_len: int = 1) -> np.ndarray:
    if isinstance(value, np.ndarray):
        raw = value.tolist()
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raise ToolError(f"{name} 需要数字数组")
    if len(raw) < min_len:
        raise ToolError(f"{name} 至少需要 {min_len} 个数字")
    if len(raw) > 20000:
        raise ToolError(f"{name} 数据点过多（最多 20000 个）")
    try:
        arr = np.asarray([float(item) for item in raw], dtype=float)
    except (TypeError, ValueError) as exc:
        raise ToolError(f"{name} 中包含非数字") from exc
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        raise ToolError(f"{name} 中没有有效数字")
    return arr


def _describe(arr: np.ndarray) -> dict:
    q1, q3 = np.percentile(arr, [25, 75])
    return {
        "count": int(arr.size),
        "mean": _round(arr.mean()),
        "median": _round(np.median(arr)),
        "std": _round(arr.std(ddof=1)) if arr.size > 1 else None,
        "variance": _round(arr.var(ddof=1)) if arr.size > 1 else None,
        "min": _round(arr.min()),
        "max": _round(arr.max()),
        "q1": _round(q1),
        "q3": _round(q3),
        "iqr": _round(q3 - q1),
        "sum": _round(arr.sum()),
    }


def _p_text(p: float, alpha: float) -> str:
    if p < alpha:
        return f"p = {p:.4g} < α = {alpha}，拒绝原假设"
    return f"p = {p:.4g} ≥ α = {alpha}，不拒绝原假设"


def tool_stats(args: dict, ctx: Any = None) -> ToolOutcome:
    try:
        operation = str(args.get("operation") or "").strip()
        allowed = {
            "describe",
            "linear_regression",
            "correlation",
            "distribution",
            "ttest",
            "chi2",
            "normality",
        }
        if operation not in allowed:
            raise ToolError(f"operation 只能是 {', '.join(sorted(allowed))}")
        alpha = float(args.get("alpha", 0.05) or 0.05)
        if not (0 < alpha < 1):
            raise ToolError("alpha 必须在 0 和 1 之间")

        if operation == "describe":
            arr = _array(args.get("data"), "data")
            stats = _describe(arr)
            data = {"type": "stats", "operation": operation, "statistics": stats}
            summary = (
                f"样本量 {stats['count']}，均值 {stats['mean']}，"
                f"中位数 {stats['median']}，标准差 {stats['std']}"
            )
            return ok_outcome(summary, data)

        if operation == "linear_regression":
            x = _array(args.get("data"), "data", 2)
            y = _array(args.get("data_y"), "data_y", 2)
            if x.size != y.size:
                raise ToolError("data 与 data_y 的长度必须相同")
            from scipy.stats import linregress

            result = linregress(x, y)
            data = {
                "type": "stats",
                "operation": operation,
                "n": int(x.size),
                "slope": _round(result.slope),
                "intercept": _round(result.intercept),
                "r": _round(result.rvalue),
                "r_squared": _round(result.rvalue**2),
                "p_value": _round(result.pvalue),
                "stderr": _round(result.stderr),
                "intercept_stderr": _round(result.intercept_stderr),
                "equation": f"y = {result.slope:.6g} x + {result.intercept:.6g}",
                "significant": bool(result.pvalue < alpha),
                "alpha": alpha,
            }
            summary = (
                f"回归方程 $y = {result.slope:.4g}x + {result.intercept:.4g}$，"
                f"$R^2 = {result.rvalue**2:.4f}$，{_p_text(result.pvalue, alpha)}"
            )
            return ok_outcome(summary, data)

        if operation == "correlation":
            x = _array(args.get("data"), "data", 2)
            y = _array(args.get("data_y"), "data_y", 2)
            if x.size != y.size:
                raise ToolError("data 与 data_y 的长度必须相同")
            from scipy.stats import pearsonr, spearmanr

            pearson = pearsonr(x, y)
            spearman = spearmanr(x, y)
            data = {
                "type": "stats",
                "operation": operation,
                "n": int(x.size),
                "pearson_r": _round(pearson.statistic),
                "pearson_p": _round(pearson.pvalue),
                "spearman_rho": _round(spearman.statistic),
                "spearman_p": _round(spearman.pvalue),
            }
            summary = (
                f"Pearson $r = {pearson.statistic:.4f}$（p = {pearson.pvalue:.4g}），"
                f"Spearman $\\rho = {spearman.statistic:.4f}$"
            )
            return ok_outcome(summary, data)

        if operation == "distribution":
            return _distribution(args)

        if operation == "ttest":
            x = _array(args.get("data"), "data", 2)
            test = str(args.get("test") or "one_sample")
            from scipy.stats import ttest_1samp, ttest_ind, ttest_rel

            if test == "one_sample":
                popmean = args.get("popmean")
                if popmean is None:
                    raise ToolError("单样本 t 检验需要 popmean")
                result = ttest_1samp(x, float(popmean))
                data = {
                    "type": "stats",
                    "operation": "ttest",
                    "test": test,
                    "n": int(x.size),
                    "popmean": _round(float(popmean)),
                    "statistic": _round(result.statistic),
                    "p_value": _round(result.pvalue),
                    "df": _round(getattr(result, "df", x.size - 1)),
                    "alpha": alpha,
                }
                summary = f"单样本 t 检验：$t = {result.statistic:.4g}$，{_p_text(result.pvalue, alpha)}"
                return ok_outcome(summary, data)

            y = _array(args.get("data_y"), "data_y", 2)
            if test == "paired":
                if x.size != y.size:
                    raise ToolError("配对检验要求两组数据长度相同")
                result = ttest_rel(x, y)
            elif test == "two_sample":
                result = ttest_ind(x, y)
            else:
                raise ToolError("test 只能是 one_sample、two_sample 或 paired")
            data = {
                "type": "stats",
                "operation": "ttest",
                "test": test,
                "n1": int(x.size),
                "n2": int(y.size),
                "statistic": _round(result.statistic),
                "p_value": _round(result.pvalue),
                "df": _round(getattr(result, "df", None)),
                "alpha": alpha,
            }
            summary = f"{test} t 检验：$t = {result.statistic:.4g}$，{_p_text(result.pvalue, alpha)}"
            return ok_outcome(summary, data)

        if operation == "chi2":
            table_raw = args.get("table")
            if not isinstance(table_raw, list) or len(table_raw) < 2:
                raise ToolError("chi2 需要二维列联表 table")
            try:
                table = np.asarray([[float(x) for x in row] for row in table_raw], dtype=float)
            except (TypeError, ValueError) as exc:
                raise ToolError("table 必须是二维数字数组") from exc
            if table.ndim != 2 or min(table.shape) < 2:
                raise ToolError("列联表至少需要 2 行 2 列")
            from scipy.stats import chi2_contingency

            result = chi2_contingency(table)
            data = {
                "type": "stats",
                "operation": "chi2",
                "statistic": _round(result.statistic),
                "p_value": _round(result.pvalue),
                "df": int(result.dof),
                "expected": [[_round(v) for v in row] for row in result.expected_freq.tolist()],
                "alpha": alpha,
            }
            summary = f"卡方检验：$\\chi^2 = {result.statistic:.4g}$，{_p_text(result.pvalue, alpha)}"
            return ok_outcome(summary, data)

        # normality
        arr = _array(args.get("data"), "data", 3)
        from scipy.stats import shapiro

        result = shapiro(arr)
        data = {
            "type": "stats",
            "operation": "normality",
            "n": int(arr.size),
            "statistic": _round(result.statistic),
            "p_value": _round(result.pvalue),
            "alpha": alpha,
            "normal": bool(result.pvalue >= alpha),
        }
        summary = f"Shapiro-Wilk 正态性检验：$W = {result.statistic:.4g}$，{_p_text(result.pvalue, alpha)}"
        return ok_outcome(summary, data)
    except ToolError as exc:
        return error_outcome(str(exc))
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"统计计算失败：{exc}")


def _distribution(args: dict) -> ToolOutcome:
    name = str(args.get("distribution") or "").strip().lower()
    params_raw = args.get("params") or {}
    if not isinstance(params_raw, dict):
        raise ToolError("params 需要是对象，例如 {\"loc\": 0, \"scale\": 1}")
    params: dict[str, float] = {}
    for key, value in params_raw.items():
        try:
            params[str(key)] = float(value)
        except (TypeError, ValueError) as exc:
            raise ToolError(f"分布参数 {key} 必须是数字") from exc

    from scipy import stats as st

    mapping = {
        "normal": (st.norm, {"loc", "scale"}),
        "uniform": (st.uniform, {"loc", "scale"}),
        "exponential": (st.expon, {"loc", "scale"}),
        "binomial": (st.binom, {"n", "p", "loc"}),
        "poisson": (st.poisson, {"mu", "loc"}),
        "t": (st.t, {"df", "loc", "scale"}),
        "chi2": (st.chi2, {"df", "loc", "scale"}),
        "f": (st.f, {"dfn", "dfd", "loc", "scale"}),
        "beta": (st.beta, {"a", "b", "loc", "scale"}),
        "gamma": (st.gamma, {"a", "loc", "scale"}),
    }
    if name not in mapping:
        raise ToolError(f"不支持的分布：{name}。可选：{', '.join(mapping)}")
    dist, allowed = mapping[name]
    unknown = set(params) - allowed
    if unknown:
        raise ToolError(f"分布 {name} 不支持参数：{', '.join(sorted(unknown))}")
    if name == "binomial":
        if "n" not in params or "p" not in params:
            raise ToolError("二项分布需要 n 和 p")
        params["n"] = int(params["n"])
    if name == "poisson" and "mu" not in params:
        raise ToolError("泊松分布需要 mu")
    if name in {"t", "chi2"} and "df" not in params:
        raise ToolError(f"{name} 分布需要 df")
    if name == "f" and ("dfn" not in params or "dfd" not in params):
        raise ToolError("F 分布需要 dfn 和 dfd")
    if name in {"beta", "gamma"} and "a" not in params:
        raise ToolError(f"{name} 分布需要 a")

    try:
        frozen = dist(**params)
        mean = frozen.mean()
        var = frozen.var()
        std = frozen.std()
    except Exception as exc:  # noqa: BLE001
        raise ToolError(f"分布参数无效：{exc}") from exc

    data: dict[str, Any] = {
        "type": "stats",
        "operation": "distribution",
        "distribution": name,
        "params": params,
        "mean": _round(mean),
        "variance": _round(var),
        "std": _round(std),
        "discrete": name in {"binomial", "poisson"},
    }
    x_raw = args.get("x")
    if isinstance(x_raw, (list, tuple)) and x_raw:
        points = _array(x_raw, "x")
        if name in {"binomial", "poisson"}:
            data["pmf"] = [_round(frozen.pmf(v)) for v in points.tolist()]
        else:
            data["pdf"] = [_round(frozen.pdf(v)) for v in points.tolist()]
        data["cdf"] = [_round(frozen.cdf(v)) for v in points.tolist()]
        data["x"] = [float(v) for v in points.tolist()]
    summary = (
        f"{name} 分布：均值 {data['mean']}，方差 {data['variance']}，"
        f"标准差 {data['std']}"
    )
    return ok_outcome(summary, data)
