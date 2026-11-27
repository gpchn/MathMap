"""数学表达式解析与格式化。"""

from __future__ import annotations

import math
import re
from typing import Iterable

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from .base import ToolError

TRANSFORMS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)

_BAD_TOKENS = (
    "__",
    "import ",
    "lambda",
    "eval(",
    "exec(",
    "open(",
    "os.",
    "sys.",
    "subprocess",
    "compile(",
    "globals(",
    "locals(",
    "getattr(",
    "setattr(",
    "delattr(",
)

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _build_local_dict(variables: Iterable[str] | None = None) -> dict:
    from sympy import (
        Abs,
        E,
        I,
        Max,
        Min,
        acos,
        acosh,
        asin,
        asinh,
        atan,
        atan2,
        atanh,
        beta,
        ceiling,
        conjugate,
        cos,
        cosh,
        cot,
        csc,
        exp,
        factorial,
        floor,
        gamma,
        im,
        log,
        oo,
        pi,
        re,
        sec,
        sign,
        sin,
        sinh,
        sqrt,
        tan,
        tanh,
    )

    local = {
        "sin": sin,
        "cos": cos,
        "tan": tan,
        "cot": cot,
        "sec": sec,
        "csc": csc,
        "asin": asin,
        "acos": acos,
        "atan": atan,
        "atan2": atan2,
        "sinh": sinh,
        "cosh": cosh,
        "tanh": tanh,
        "asinh": asinh,
        "acosh": acosh,
        "atanh": atanh,
        "exp": exp,
        "log": log,
        "ln": log,
        "log10": lambda x: log(x) / log(10),
        "sqrt": sqrt,
        "Abs": Abs,
        "abs": Abs,
        "pi": pi,
        "PI": pi,
        "E": E,
        "oo": oo,
        "inf": oo,
        "infinity": oo,
        "floor": floor,
        "ceil": ceiling,
        "ceiling": ceiling,
        "factorial": factorial,
        "gamma": gamma,
        "beta": beta,
        "Max": Max,
        "Min": Min,
        "sign": sign,
        "re": re,
        "im": im,
        "conjugate": conjugate,
        "I": I,
    }
    names = set(variables or [])
    if "e" not in names:
        local["e"] = E
    if "i" not in names:
        local["i"] = I
    return local


def check_identifier(name: str, what: str = "变量名") -> str:
    name = str(name).strip()
    if not _IDENT_RE.match(name):
        raise ToolError(f"{what}不合法：{name}")
    if name in {"sin", "cos", "tan", "exp", "log", "pi", "E", "I"}:
        raise ToolError(f"{what}不能使用内置名称：{name}")
    return name


def parse_math(text: str, variables: Iterable[str] | None = None) -> sp.Expr:
    """把用户/模型输入的数学表达式解析成 sympy 表达式。"""
    if not isinstance(text, str):
        raise ToolError("表达式必须是字符串")
    text = text.strip()
    if not text:
        raise ToolError("表达式为空")
    if len(text) > 4000:
        raise ToolError("表达式过长")
    lowered = text.lower()
    for bad in _BAD_TOKENS:
        if bad in lowered:
            raise ToolError("表达式包含不支持的语法")
    if "\n" in text or ";" in text:
        raise ToolError("表达式不能包含换行或分号")
    local = _build_local_dict(variables)
    try:
        expr = parse_expr(
            text,
            local_dict=local,
            transformations=TRANSFORMS,
            evaluate=True,
        )
    except Exception as exc:  # noqa: BLE001 - 解析错误需要友好提示
        raise ToolError(f"无法解析表达式「{text}」：{exc}") from exc
    return sp.sympify(expr)


def parse_equation(text: str, variables: Iterable[str] | None = None) -> sp.Eq:
    text = str(text).strip().replace("==", "=")
    if not text:
        raise ToolError("方程为空")
    if text.count("=") > 1:
        raise ToolError(f"方程格式不正确：{text}")
    if "=" in text:
        left, right = text.split("=", 1)
        return sp.Eq(parse_math(left, variables), parse_math(right, variables))
    return sp.Eq(parse_math(text, variables), 0)


def parse_relation(text: str, variables: Iterable[str] | None = None) -> sp.Rel:
    """解析方程或不等式。"""
    text = str(text).strip().replace("==", "=")
    if not text:
        raise ToolError("关系式为空")
    for op, ctor in (
        ("<=", sp.Le),
        (">=", sp.Ge),
        ("<", sp.Lt),
        (">", sp.Gt),
    ):
        if op in text:
            if text.count(op) > 1:
                raise ToolError(f"关系式格式不正确：{text}")
            left, right = text.split(op, 1)
            return ctor(parse_math(left, variables), parse_math(right, variables))
    return parse_equation(text, variables)


def parse_bound(text: str, variables: Iterable[str] | None = None) -> sp.Expr:
    return parse_math(text, variables)


def infer_variables(exprs: Iterable[sp.Basic]) -> list[sp.Symbol]:
    symbols: set[sp.Symbol] = set()
    for expr in exprs:
        try:
            symbols |= set(expr.free_symbols)
        except AttributeError:
            continue
    return sorted(symbols, key=lambda s: s.name)


def variable_list(names: Iterable[str] | None) -> list[sp.Symbol]:
    result: list[sp.Symbol] = []
    for name in names or []:
        clean = check_identifier(name)
        result.append(sp.Symbol(clean))
    return result


def to_latex(expr: object) -> str:
    try:
        return sp.latex(expr)
    except Exception:  # noqa: BLE001
        return str(expr)


def to_text(expr: object) -> str:
    try:
        return sp.sstr(expr)
    except Exception:  # noqa: BLE001
        return str(expr)


def safe_float(expr: object, digits: int = 12) -> float | None:
    try:
        value = complex(sp.N(expr, digits))
        if abs(value.imag) < 1e-10:
            result = float(value.real)
            if math.isfinite(result):
                return result
        return None
    except Exception:  # noqa: BLE001
        return None


def safe_complex(expr: object, digits: int = 12) -> str | None:
    try:
        value = complex(sp.N(expr, digits))
        if abs(value.imag) < 1e-10:
            result = float(value.real)
            if math.isfinite(result):
                return f"{result:.10g}"
        if math.isfinite(value.real) and math.isfinite(value.imag):
            return f"{value.real:.8g} + {value.imag:.8g}i"
        return None
    except Exception:  # noqa: BLE001
        return None


def format_value(expr: object) -> dict:
    """把 sympy 值格式化为 {text, latex, numeric}。"""
    text = to_text(expr)
    latex = to_latex(expr)
    numeric = safe_complex(expr)
    result = {"text": text, "latex": latex}
    if numeric is not None:
        result["numeric"] = numeric
    return result


def describe_set(solution: sp.Set) -> dict:
    """把解集格式化为友好的文本。"""
    if solution is sp.EmptySet or solution == sp.EmptySet:
        return {"type": "empty", "text": "无解", "latex": r"\varnothing"}
    if solution is sp.S.Reals or solution == sp.S.Reals:
        return {"type": "reals", "text": "全体实数", "latex": r"\mathbb{R}"}
    if solution is sp.S.Complexes or solution == sp.S.Complexes:
        return {"type": "complexes", "text": "全体复数", "latex": r"\mathbb{C}"}
    if solution is sp.S.Integers or solution == sp.S.Integers:
        return {"type": "integers", "text": "全体整数", "latex": r"\mathbb{Z}"}
    if isinstance(solution, sp.FiniteSet):
        values = [format_value(value) for value in solution]
        return {
            "type": "finite",
            "text": "{" + ", ".join(v["text"] for v in values) + "}",
            "latex": r"\left\{" + r",\; ".join(v["latex"] for v in values) + r"\right\}",
            "values": values,
        }
    if isinstance(solution, sp.ConditionSet):
        return {
            "type": "condition",
            "text": f"无法得到显式解：{to_text(solution)}",
            "latex": to_latex(solution),
        }
    return {
        "type": type(solution).__name__,
        "text": to_text(solution),
        "latex": to_latex(solution),
    }
