"""符号计算工具：解方程/不等式、微积分、化简。"""

from __future__ import annotations

import math
from typing import Any

import sympy as sp

from .base import ToolError, ToolOutcome, error_outcome, ok_outcome
from .common import (
    describe_set,
    format_value,
    infer_variables,
    parse_bound,
    parse_equation,
    parse_math,
    parse_relation,
    safe_complex,
    to_latex,
    to_text,
    variable_list,
)

DOMAINS = {
    "real": sp.S.Reals,
    "complex": sp.S.Complexes,
    "integer": sp.S.Integers,
}


def _symbol(name: str) -> sp.Symbol:
    return sp.Symbol(str(name).strip() or "x")


def _solution_dict(values: dict[sp.Symbol, Any]) -> dict:
    result: dict[str, Any] = {}
    latex_parts: list[str] = []
    for var, value in values.items():
        formatted = format_value(value)
        result[str(var)] = formatted["text"]
        result[f"{var}_latex"] = formatted["latex"]
        latex_parts.append(rf"{sp.latex(var)} = {formatted['latex']}")
    result["latex"] = r"\begin{cases} " + r" \\ ".join(latex_parts) + r" \end{cases}"
    return result


def _filter_positive(solution: sp.Set) -> sp.Set:
    try:
        return solution.intersect(sp.Interval.open(0, sp.oo))
    except Exception:  # noqa: BLE001
        return solution


def tool_solve(args: dict, ctx: Any = None) -> ToolOutcome:
    try:
        equations_raw = args.get("equations")
        if isinstance(equations_raw, str):
            equations_raw = [equations_raw]
        if not isinstance(equations_raw, list) or not equations_raw:
            raise ToolError("请提供至少一个方程或不等式")
        equations_raw = [str(item) for item in equations_raw if str(item).strip()]
        if not equations_raw:
            raise ToolError("方程列表为空")

        requested_vars = variable_list(args.get("variables") or [])
        domain_name = str(args.get("domain") or "real").lower()
        if domain_name not in DOMAINS and domain_name != "positive":
            raise ToolError("domain 只能是 real、complex、integer 或 positive")
        numeric = bool(args.get("numeric", False))

        relations = [parse_relation(text, [str(v) for v in requested_vars]) for text in equations_raw]
        is_inequality = any(
            isinstance(rel, sp.Rel) and not isinstance(rel, sp.Equality)
            for rel in relations
        )

        if is_inequality:
            if any(isinstance(rel, sp.Equality) for rel in relations):
                raise ToolError("不能把方程和不等式混在同一个求解请求里")
            if requested_vars:
                variables = requested_vars
            else:
                variables = infer_variables(relations)
            if len(variables) != 1:
                raise ToolError("不等式目前只支持一个未知数")
            var = variables[0]
            if len(relations) == 1:
                solution = sp.solve_univariate_inequality(relations[0], var, relational=False)
                relational = sp.solve_univariate_inequality(relations[0], var, relational=True)
                described = describe_set(solution)
                described["relational"] = to_text(relational)
                described["relational_latex"] = to_latex(relational)
                summary = f"解集：${described['relational_latex']}$"
                return ok_outcome(
                    summary,
                    {
                        "type": "inequality",
                        "equations": equations_raw,
                        "variable": str(var),
                        "solution_set": described,
                        "latex": described.get("relational_latex") or described["latex"],
                    },
                )
            combined = sp.reduce_inequalities(relations, var)
            described = {
                "text": to_text(combined),
                "latex": to_latex(combined),
            }
            return ok_outcome(
                f"解集：${described['latex']}$",
                {
                    "type": "inequality_system",
                    "equations": equations_raw,
                    "variable": str(var),
                    "solution_set": described,
                    "latex": described["latex"],
                },
            )

        equations: list[sp.Eq] = []
        for text, rel in zip(equations_raw, relations):
            if not isinstance(rel, sp.Equality):
                raise ToolError(f"无法识别方程：{text}")
            equations.append(rel)

        if requested_vars:
            variables = requested_vars
        else:
            variables = infer_variables(equations)
        if not variables:
            raise ToolError("没有找到未知数，请用 variables 指定")

        # 单方程单变量：优先使用 solveset，能处理定义域和无穷解集
        if len(equations) == 1 and len(variables) == 1:
            var = variables[0]
            domain = DOMAINS.get(domain_name, sp.S.Reals)
            solution = sp.solveset(equations[0], var, domain=domain)
            if domain_name == "positive":
                solution = _filter_positive(solution)
            if isinstance(solution, sp.ConditionSet):
                fallback = sp.solve(equations[0], var)
                if fallback:
                    solution = sp.FiniteSet(*fallback) if isinstance(fallback, list) else fallback
            described = describe_set(solution)
            data: dict[str, Any] = {
                "type": "equation",
                "equations": equations_raw,
                "variables": [str(v) for v in variables],
                "domain": domain_name,
                "solution_set": described,
                "latex": described["latex"],
            }
            if described.get("values"):
                data["solutions"] = [
                    {
                        "variable": str(var),
                        "value": value["text"],
                        "latex": value["latex"],
                        "numeric": value.get("numeric"),
                    }
                    for value in described["values"]
                ]
                if numeric:
                    data["note"] = "numeric 字段为数值近似"
                summary = "解得 $" + r",\; ".join(
                    f"{sp.latex(var)} = {value['latex']}"
                    for value in described["values"]
                ) + "$"
            elif described["type"] == "empty":
                summary = "方程无解"
            else:
                summary = f"解集为 ${described['latex']}$"
            return ok_outcome(summary, data)

        # 多方程/多变量
        solution = None
        try:
            solution = sp.solve(equations, variables, dict=True)
        except Exception:  # noqa: BLE001
            solution = None
        if not solution:
            try:
                solution = sp.solve(equations, variables)
            except Exception:  # noqa: BLE001
                solution = None
        if not solution:
            try:
                nonlin = sp.nonlinsolve(equations, variables)
                if nonlin is not sp.EmptySet:
                    tuples = list(nonlin) if isinstance(nonlin, sp.FiniteSet) else []
                    solution = [
                        dict(zip(variables, tuple(values)))
                        for values in tuples
                    ]
            except Exception:  # noqa: BLE001
                pass

        if isinstance(solution, dict):
            solution = [solution]
        if not solution:
            return ok_outcome(
                "方程组无解",
                {
                    "type": "system",
                    "equations": equations_raw,
                    "variables": [str(v) for v in variables],
                    "solutions": [],
                    "latex": r"\varnothing",
                },
            )

        formatted_solutions: list[dict] = []
        for item in solution:
            if isinstance(item, dict):
                formatted_solutions.append(_solution_dict(item))
            elif isinstance(item, (tuple, list)):
                formatted_solutions.append(
                    _solution_dict(dict(zip(variables, item)))
                )
            else:
                formatted_solutions.append({"text": to_text(item), "latex": to_latex(item)})

        if len(formatted_solutions) == 1 and "latex" in formatted_solutions[0]:
            summary = "解得 $" + formatted_solutions[0]["latex"] + "$"
        else:
            summary = f"共有 {len(formatted_solutions)} 组解"
        return ok_outcome(
            summary,
            {
                "type": "system",
                "equations": equations_raw,
                "variables": [str(v) for v in variables],
                "solutions": formatted_solutions,
                "latex": formatted_solutions[0].get("latex", "") if formatted_solutions else "",
            },
        )
    except ToolError as exc:
        return error_outcome(str(exc))
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"求解失败：{exc}")


def _numeric_definite_integral(expr: sp.Expr, var: sp.Symbol, lower: sp.Expr, upper: sp.Expr) -> float | None:
    try:
        import numpy as np
        from scipy.integrate import quad

        func = sp.lambdify(var, expr, modules=["numpy"])

        def f(x: float) -> float:
            value = func(x)
            if isinstance(value, complex):
                return float(value.real)
            return float(value)

        if lower is sp.oo:
            lo = float("inf")
        elif lower is -sp.oo:
            lo = float("-inf")
        else:
            lo = float(sp.N(lower))
        if upper is sp.oo:
            hi = float("inf")
        elif upper is -sp.oo:
            hi = float("-inf")
        else:
            hi = float(sp.N(upper))
        result, _ = quad(f, lo, hi, limit=200)
        if math.isfinite(result):
            return float(result)
    except Exception:  # noqa: BLE001
        return None
    return None


def tool_calculus(args: dict, ctx: Any = None) -> ToolOutcome:
    try:
        operation = str(args.get("operation") or "").strip()
        if operation not in {"derivative", "integral", "limit", "series", "sum"}:
            raise ToolError("operation 只能是 derivative、integral、limit、series、sum")
        expression_text = str(args.get("expression") or "").strip()
        if not expression_text:
            raise ToolError("请提供 expression")
        variable_arg = args.get("variable")
        var_name = str(variable_arg).strip() if variable_arg else ""
        expr = parse_math(expression_text, [var_name] if var_name else None)
        if not var_name:
            inferred = infer_variables([expr])
            if len(inferred) == 1:
                var = inferred[0]
                var_name = str(var)
            else:
                var_name = "x"
                var = _symbol(var_name)
        else:
            var = _symbol(var_name)
        if operation == "sum" and var not in expr.free_symbols:
            inferred = infer_variables([expr])
            if len(inferred) == 1:
                var = inferred[0]
                var_name = str(var)
            else:
                raise ToolError(f"求和表达式中没有变量 {var_name}，请用 variable 指定")

        order_raw = args.get("order", 1 if operation != "series" else 6)
        try:
            order = int(order_raw)
        except (TypeError, ValueError):
            order = 1 if operation != "series" else 6
        order = min(max(order, 1), 30)

        lower_text = args.get("lower")
        upper_text = args.get("upper")
        point_text = args.get("point")

        result: sp.Expr
        data: dict[str, Any] = {
            "type": "calculus",
            "operation": operation,
            "expression": expression_text,
            "variable": var_name,
        }

        if operation == "derivative":
            result = sp.diff(expr, var, order)
            data["order"] = order
        elif operation == "integral":
            if lower_text is not None or upper_text is not None:
                if lower_text is None or upper_text is None:
                    raise ToolError("定积分需要同时提供 lower 和 upper")
                lower = parse_bound(str(lower_text), [var_name])
                upper = parse_bound(str(upper_text), [var_name])
                result = sp.integrate(expr, (var, lower, upper))
                data["lower"] = to_text(lower)
                data["upper"] = to_text(upper)
                data["lower_latex"] = to_latex(lower)
                data["upper_latex"] = to_latex(upper)
                if result.has(sp.Integral) or not result.is_number:
                    numeric_value = _numeric_definite_integral(expr, var, lower, upper)
                    if numeric_value is not None:
                        data["numeric"] = numeric_value
                        data["note"] = "符号积分未得到闭式结果，numeric 为数值近似"
            else:
                result = sp.integrate(expr, var)
                data["indefinite"] = True
        elif operation == "limit":
            point = parse_bound(str(point_text if point_text is not None else "0"), [var_name])
            direction = str(args.get("direction") or "both")
            if direction not in {"+", "-", "both"}:
                raise ToolError("direction 只能是 +、- 或 both")
            data["point"] = to_text(point)
            data["point_latex"] = to_latex(point)
            if direction == "both":
                left = sp.limit(expr, var, point, "-")
                right = sp.limit(expr, var, point, "+")
                if left == right:
                    result = left
                    data["direction"] = "both"
                else:
                    data["left"] = format_value(left)
                    data["right"] = format_value(right)
                    data["latex"] = to_latex(left)
                    summary = (
                        f"左右极限不相等：左极限 ${to_latex(left)}$，"
                        f"右极限 ${to_latex(right)}$"
                    )
                    return ok_outcome(summary, data)
            else:
                result = sp.limit(expr, var, point, direction)
                data["direction"] = direction
        elif operation == "series":
            point = parse_bound(str(point_text if point_text is not None else "0"), [var_name])
            result = sp.series(expr, var, point, order).removeO()
            data["point"] = to_text(point)
            data["point_latex"] = to_latex(point)
            data["order"] = order
        else:  # sum
            if lower_text is None or upper_text is None:
                raise ToolError("求和需要同时提供 lower 和 upper（可以是 oo）")
            lower = parse_bound(str(lower_text), [var_name])
            upper = parse_bound(str(upper_text), [var_name])
            result = sp.summation(expr, (var, lower, upper))
            data["lower"] = to_text(lower)
            data["upper"] = to_text(upper)
            data["lower_latex"] = to_latex(lower)
            data["upper_latex"] = to_latex(upper)

        result = sp.simplify(result)
        data["result"] = to_text(result)
        data["latex"] = to_latex(result)
        numeric_value = safe_complex(result)
        if numeric_value is not None:
            data["numeric"] = numeric_value
        if operation == "derivative":
            summary = f"导数为 ${data['latex']}$"
        elif operation == "integral":
            summary = f"结果为 ${data['latex']}$"
        elif operation == "limit":
            summary = f"极限为 ${data['latex']}$"
        elif operation == "series":
            summary = f"展开式为 ${data['latex']}$"
        else:
            summary = f"求和结果为 ${data['latex']}$"
        if data.get("numeric") is not None and not result.is_number:
            summary += f"（数值约 {data['numeric']}）"
        return ok_outcome(summary, data)
    except ToolError as exc:
        return error_outcome(str(exc))
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"计算失败：{exc}")


def tool_simplify(args: dict, ctx: Any = None) -> ToolOutcome:
    try:
        expression_text = str(args.get("expression") or "").strip()
        if not expression_text:
            raise ToolError("请提供 expression")
        operation = str(args.get("operation") or "simplify").lower()
        allowed = {
            "simplify",
            "expand",
            "factor",
            "together",
            "apart",
            "trigsimp",
            "cancel",
            "ratsimp",
        }
        if operation not in allowed:
            raise ToolError(f"operation 只能是 {', '.join(sorted(allowed))}")
        var_name = str(args.get("variable") or "x").strip() or "x"
        var = _symbol(var_name)
        expr = parse_math(expression_text, [var_name])
        if operation == "simplify":
            result = sp.simplify(expr)
        elif operation == "expand":
            result = sp.expand(expr)
        elif operation == "factor":
            result = sp.factor(expr)
        elif operation == "together":
            result = sp.together(expr)
        elif operation == "apart":
            result = sp.apart(expr, var)
        elif operation == "trigsimp":
            result = sp.trigsimp(expr)
        elif operation == "cancel":
            result = sp.cancel(expr)
        else:
            result = sp.ratsimp(expr)
        data = {
            "type": "simplify",
            "operation": operation,
            "input": expression_text,
            "input_latex": to_latex(expr),
            "result": to_text(result),
            "latex": to_latex(result),
        }
        return ok_outcome(f"结果为 ${data['latex']}$", data)
    except ToolError as exc:
        return error_outcome(str(exc))
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"化简失败：{exc}")
